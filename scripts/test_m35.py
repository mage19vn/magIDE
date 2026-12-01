"""Selecting and deleting author tests, including proxy filters and persisted drafts."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

from test_m2 import APP, CORE, SLOT_ERRORS, wait_for
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from apps.desktop.author_model import ProblemDraft, digest
from apps.desktop.author_tests import TestManager
from apps.desktop.main_window import MainWindow


class TestSelectionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='magide-m35-');self.root=Path(self.temp.name)
        self.window=MainWindow(CORE,test_mode=True,recovery_dir=self.root/'recovery');self.window.show()
        wait_for(lambda:self.window.core.ready)
        self.editor=self.window.new_problem_editor()
        self.editor.draft.add_tests([dict(id=f't{i}',input=f'{i}\n',answer=f'{i}\n',
            visibility='sample' if i in (0,2,4) else 'private',answer_origin=dict(kind='manual',input_hash=digest(f'{i}\n')))for i in range(6)])
        # add_tests assigns the first three samples when starting with an empty draft.
        # Use interleaved sample IDs to verify proxy mapping rather than row-number coincidence.
        for i,test in enumerate(self.editor.draft.tests):test['visibility']='sample' if i in (0,2,4)else'private'
        self.editor.mark_modified()
        self.manager=TestManager(self.editor);self.editor.test_manager=self.manager
        self.manager.show();self.manager.activateWindow();APP.processEvents()

    def tearDown(self):
        self.manager.close();self.window.close();self.window.deleteLater();APP.processEvents();self.temp.cleanup()

    def click(self,row,column=0,modifier=Qt.KeyboardModifier.NoModifier):
        table=self.manager.table;point=table.visualRect(self.manager.proxy.index(row,column)).center()
        QTest.mouseClick(table.viewport(),Qt.MouseButton.LeftButton,modifier,point);APP.processEvents()

    def test_checkboxes_toggle_multiple_tests_without_changing_samples_or_document(self):
        revision=self.editor.revision;original=deepcopy(self.editor.draft.tests)
        self.click(0);self.click(3)
        self.assertEqual(self.manager.selected_ids(),['t0','t3'])
        self.assertIn('2 / 6',self.manager.selection_label.text());self.assertTrue(self.manager.delete_button.isEnabled())
        self.assertFalse(self.manager.edit_button.isEnabled())
        self.click(0);self.assertEqual(self.manager.selected_ids(),['t3'])
        self.assertEqual(self.manager.model.index(3,0).data(Qt.ItemDataRole.CheckStateRole),Qt.CheckState.Checked)
        self.assertEqual(self.editor.draft.tests,original);self.assertEqual(self.editor.revision,revision)
        self.manager.clear_selection_button.click();self.assertFalse(self.manager.selected_ids())
        self.assertFalse(self.manager.delete_button.isEnabled())

    def test_row_selection_ctrl_and_shift_stay_in_sync_with_checkboxes(self):
        self.click(0,2);self.click(3,2,Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.manager.selected_ids(),['t0','t3'])
        self.click(1,2,Qt.KeyboardModifier.ShiftModifier)
        self.assertTrue({'t1','t2','t3'}<=set(self.manager.selected_ids()))
        for row in range(6):
            checked=self.manager.model.index(row,0).data(Qt.ItemDataRole.CheckStateRole)==Qt.CheckState.Checked
            self.assertEqual(checked,f't{row}' in self.manager.selected_ids())

    def test_select_all_filtered_and_delete_exact_visible_ids(self):
        self.manager.filter.setCurrentIndex(self.manager.filter.findData('sample'))
        self.manager.select_all_button.click();self.assertEqual(self.manager.selected_ids(),['t0','t2','t4'])
        self.manager.delete_button.click()
        self.assertEqual([t['id']for t in self.editor.draft.tests],['t1','t3','t5'])
        self.assertEqual(self.manager.proxy.rowCount(),0);self.assertFalse(self.manager.delete_button.isEnabled())
        self.assertFalse(self.manager.select_all_button.isEnabled());self.assertIn('Đã xóa 3',self.manager.message.text())
        self.manager.filter.setCurrentIndex(0);self.assertEqual(self.manager.proxy.rowCount(),3)

    def test_filter_change_clears_selection_and_empty_delete_does_nothing(self):
        self.click(1);self.manager.filter.setCurrentIndex(self.manager.filter.findData('sample'))
        self.assertFalse(self.manager.selected_ids());original=deepcopy(self.editor.draft.tests);revision=self.editor.revision
        self.manager.delete_tests();self.assertEqual(self.editor.draft.tests,original);self.assertEqual(self.editor.revision,revision)
        self.manager.filter.setCurrentIndex(0);self.assertFalse(self.manager.selected_ids())

    def test_delete_persists_and_updates_sample_counts(self):
        path=self.root/'draft.magide.json';self.assertTrue(self.window.save_document(path))
        self.click(1);self.click(4);self.manager.delete_tests()
        self.assertEqual([t['id']for t in self.editor.draft.tests],['t0','t2','t3','t5'])
        self.assertTrue(self.editor.state_document.isModified());self.assertIn('2/3',self.manager.summary.text())
        self.assertFalse(self.manager.selected_ids());self.assertTrue(self.window.save_document(path))
        saved=ProblemDraft.from_json(path.read_text(encoding='utf-8'))
        self.assertEqual(saved.tests,self.editor.draft.tests)
        self.assertTrue(all(saved.ready(t)for t in saved.tests))

    def test_refresh_preserves_selection_by_id_after_rows_change(self):
        self.click(3)
        self.editor.draft.document['tests']=self.editor.draft.tests[1:];self.editor.mark_modified();self.manager.refresh()
        self.assertEqual(self.manager.selected_ids(),['t3'])
        self.assertEqual(self.manager.table.selectionModel().selectedRows()[0].row(),2)
        self.manager.delete_tests();self.assertEqual([t['id']for t in self.editor.draft.tests],['t1','t2','t4','t5'])

    def test_busy_blocks_delete_and_restores_selection_controls(self):
        self.click(1);original=deepcopy(self.editor.draft.tests)
        self.editor.set_busy(True)
        self.assertFalse(self.manager.delete_button.isEnabled());self.assertFalse(self.manager.select_all_button.isEnabled())
        self.manager.delete_tests();self.assertEqual(self.editor.draft.tests,original)
        self.assertFalse(self.manager.model.setData(self.manager.model.index(0,0),Qt.CheckState.Checked,Qt.ItemDataRole.CheckStateRole))
        self.editor.set_busy(False);self.assertTrue(self.manager.delete_button.isEnabled())
        self.manager.clear_selection();self.manager.set_busy(True);self.manager.set_busy(False)
        self.assertFalse(self.manager.delete_button.isEnabled())

    def test_delete_key_and_select_all_can_empty_the_draft(self):
        self.click(1);self.manager.table.setFocus();QTest.qWait(30)
        QTest.keyClick(self.manager.table,Qt.Key.Key_Delete);APP.processEvents()
        self.assertNotIn('t1',[t['id']for t in self.editor.draft.tests])
        self.manager.select_visible();self.manager.delete_button.click()
        self.assertEqual(self.editor.draft.tests,[]);self.assertIn('0 test',self.manager.summary.text())
        self.assertFalse(self.manager.delete_button.isEnabled())


if __name__=='__main__':
    result=unittest.main(verbosity=2,exit=False).result
    sys.exit(0 if result.wasSuccessful() and not SLOT_ERRORS else 1)
