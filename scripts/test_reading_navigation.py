"""Reading/navigation states, library entry paths and local details without data loss."""
from pathlib import Path
from types import SimpleNamespace
import sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_m2 import APP,SLOT_ERRORS,fixture
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel,QDialog,QListWidget
from apps.desktop.contest_ui import ContestReader
from apps.desktop.contest_library import ContestLibraryDialog
from apps.desktop.problem_ui import ProblemPanel

class ReadingNavigationTests(unittest.TestCase):
    def tearDown(self):
        APP.processEvents()
        self.assertFalse(SLOT_ERRORS,SLOT_ERRORS)

    def contest(self):
        return SimpleNamespace(title='Bộ đề thử',description='Chọn một bài để luyện tập.',duration_minutes=90,
            problems=[SimpleNamespace(info=dict(id=f'TEST{i}',title=f'Bài toán {i}',difficulty_stars=i,
                limits=dict(wall_ms=1000,memory_mib=256))) for i in range(3)])

    def test_compact_list_single_selector_busy_and_search_survive_return(self):
        reader=ContestReader(QLabel('Nội dung đang đọc'))
        reader.resize(420,640);reader.show()
        requested=[];reader.problem_requested.connect(requested.append)
        try:
            reader.load(self.contest());APP.processEvents()
            self.assertEqual(reader.cards.viewMode(),QListWidget.ViewMode.ListMode)
            self.assertLess(reader.cards.sizeHintForRow(0),100)
            self.assertFalse(reader.navigation.isVisible())
            reader.search.setText('TEST1')
            self.assertTrue(reader.cards.item(0).isHidden())
            reader.show_problem(1);APP.processEvents()
            self.assertTrue(reader.navigation.isVisible())
            self.assertEqual(reader.problem_choice.currentIndex(),1)
            reader.problem_choice.activated.emit(2)
            self.assertEqual(requested,[2])
            self.assertEqual(reader.problem_choice.currentIndex(),1)
            reader.set_busy(True)
            reader.problem_choice.activated.emit(0)
            self.assertEqual(requested,[2])
            self.assertFalse(reader.next.isEnabled())
            self.assertFalse(reader.open_action.isEnabled())
            reader.set_busy(False)
            reader.overview_button.click();APP.processEvents()
            self.assertEqual(reader.stack.currentIndex(),0)
            self.assertEqual(reader.search.text(),'TEST1')
            self.assertFalse(reader.cards.item(1).isHidden())
        finally:reader.close();reader.deleteLater()

    def test_loading_failure_restores_current_contest_and_primary_actions(self):
        reader=ContestReader(QLabel('Keep this document'))
        reader.show();reader.load(self.contest());reader.show_problem(1)
        old=reader.contest
        edits=[];exports=[]
        reader.edit_requested.connect(lambda:edits.append(True))
        reader.export_requested.connect(lambda:exports.append(True))
        try:
            reader.show_loading();APP.processEvents()
            self.assertEqual(reader.stack.currentIndex(),2)
            self.assertTrue(reader.header.isHidden())
            reader.fail_loading('Tệp không hợp lệ');APP.processEvents()
            self.assertIs(reader.contest,old)
            self.assertEqual(reader.current,1)
            self.assertEqual(reader.stack.currentIndex(),1)
            self.assertTrue(reader.opening_notice.isVisible())
            reader.edit_button.trigger();reader.export_button.trigger()
            self.assertEqual((len(edits),len(exports)),(1,1))
            reader.load(self.contest());APP.processEvents()
            self.assertTrue(reader.opening_notice.isHidden())
        finally:reader.close();reader.deleteLater()

    def test_library_starts_collapsed_and_legacy_group_expands_explicitly(self):
        dialog=ContestLibraryDialog();dialog.show();APP.processEvents()
        try:
            self.assertFalse(dialog.errors,dialog.errors)
            dialog.resize(600,600);APP.processEvents()
            self.assertTrue(dialog.preview_panel.isHidden())
            dialog.resize(980,640);APP.processEvents()
            self.assertTrue(dialog.preview_panel.isVisible())
            self.assertGreater(dialog.preview_panel.width(),100)
            self.assertTrue(all(not dialog.tree.topLevelItem(i).isExpanded() for i in range(dialog.tree.topLevelItemCount())))
            group=next(dialog.tree.topLevelItem(i) for i in range(dialog.tree.topLevelItemCount()) if not dialog.tree.topLevelItem(i).data(0,Qt.ItemDataRole.UserRole).get('package'))
            dialog.tree.setCurrentItem(group)
            self.assertEqual(dialog.open_button.text(),'Xem các bài')
            dialog.choose();APP.processEvents()
            self.assertTrue(group.isExpanded())
            self.assertIs(dialog.tree.currentItem().parent(),group)
            self.assertIsNone(dialog.selected_path)
            self.assertEqual(dialog.open_button.text(),'Mở bài này')
            dialog.search.setText('does-not-exist')
            self.assertFalse(dialog.open_button.isEnabled())
            dialog.search.clear()
            self.assertTrue(all(not dialog.tree.topLevelItem(i).isExpanded() for i in range(dialog.tree.topLevelItemCount())))
        finally:dialog.close();dialog.deleteLater()

    def test_library_opens_external_contest_and_cancel_keeps_selection(self):
        dialog=ContestLibraryDialog()
        try:
            with patch('apps.desktop.contest_library.QFileDialog.getOpenFileName',return_value=('', '')):
                dialog.choose_file()
            self.assertIsNone(dialog.selected_path)
            with patch('apps.desktop.contest_library.QFileDialog.getOpenFileName',return_value=('C:/fixtures/test.mgc','')):
                dialog.choose_file()
            self.assertEqual(dialog.selected_path,Path('C:/fixtures/test.mgc'))
            self.assertEqual(dialog.result(),QDialog.DialogCode.Accepted)
        finally:dialog.close();dialog.deleteLater()

    def test_problem_details_toggle_preserves_statement_and_switch_resets_details(self):
        panel=ProblemPanel();panel.resize(420,680)
        panel.load_problem(fixture(),'fixture.json');panel.show();APP.processEvents()
        try:
            text=panel.statement.toPlainText()
            self.assertTrue(panel.stats.isHidden())
            panel.details_button.click();APP.processEvents()
            self.assertTrue(panel.stats.isVisible())
            self.assertTrue(panel.io_details.text())
            self.assertEqual(panel.statement.toPlainText(),text)
            panel.load_problem(fixture(),'second.json');APP.processEvents()
            self.assertFalse(panel.details_button.isChecked())
            self.assertFalse(panel.audience_label.isVisible())
            self.assertFalse(panel.difficulty_label.isVisible())
            self.assertTrue(panel.stats.isHidden())
            self.assertFalse(panel.reader_page.sidebar.isVisible())
        finally:panel.close();panel.deleteLater()

if __name__=='__main__':unittest.main(verbosity=2)
