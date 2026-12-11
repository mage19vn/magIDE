"""Regression checks for split documents, real file routing and layout migration."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_editor import APP, SLOT_ERRORS
from PySide6.QtCore import QMimeData, QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent, QTextCursor
from PySide6.QtTest import QTest
from apps.desktop.document_workspace import MIME
from apps.desktop.main_window import MainWindow
from apps.desktop.ui_config import UIConfig


class DocumentWorkspaceTests(unittest.TestCase):
    def setUp(self):
        SLOT_ERRORS.clear()
        self.temp = tempfile.TemporaryDirectory()
        self.w = MainWindow(Path('missing-test-core'), test_mode=True)
        self.w.workspace.set_preset('sublime')
        self.w.resize(1280, 800)
        self.w.show()
        self.w.activateWindow()
        APP.processEvents()

    def tearDown(self):
        for i in range(self.w.tabs.count()):
            self.w.tabs.widget(i).document().setModified(False)
        self.w.close()
        self.w.deleteLater()
        APP.processEvents()
        self.temp.cleanup()
        self.assertFalse(SLOT_ERRORS, SLOT_ERRORS)

    def file(self, name, text):
        path = Path(self.temp.name) / name
        path.write_text(text, encoding='utf-8')
        self.assertTrue(self.w.open_document(path))
        return self.w.editor

    def test_sublime_geometry_and_separate_statement_page(self):
        w = self.w
        self.assertEqual([g.key for g in w.tabs.groups()], ['code', 'input', 'output'])
        self.assertTrue(w.input_box.isVisible())
        self.assertTrue(w.output.isVisible())
        self.assertTrue(w.workspace.run_dock.isHidden())
        self.assertGreater(w.editor.width(), w.input_box.width())
        w.show_panel('statement')
        APP.processEvents()
        self.assertTrue(w.problem_widget.isVisible())
        self.assertFalse(w.editor.isVisible())
        w.workspace.pages.setCurrentIndex(0)
        APP.processEvents()
        self.assertTrue(w.editor.isVisible())
        self.assertFalse(w.problem_widget.isVisible())

    def test_open_io_files_route_all_tabs_and_guard_run(self):
        source = self.file('main.cpp', 'int main() {}')
        inp = self.file('first.inp', '42\n')
        out = self.file('first.out', '84\n')
        other = self.file('second.inp', '1\n')
        self.assertIs(self.w.tabs.group_for(inp), self.w.tabs.group_for(other))
        self.assertEqual(self.w.tabs.group_for(out).key, 'output')
        self.assertEqual(self.w.tabs.group_for(source).key, 'code')
        self.assertTrue(self.w.data_document)
        with patch.object(self.w.core, 'start_job') as start:
            self.w.run_code()
            self.assertFalse(self.w.submit_code())
            start.assert_not_called()
        self.assertEqual(inp.toPlainText(), '42\n')

    def test_split_preserves_undo_cursor_breakpoint_and_active_editor(self):
        w = self.w
        w.workspace.set_preset('free')
        first = w.editor
        first.setPlainText('int x;')
        first.toggle_breakpoint(1)
        cursor = first.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText('// tail')
        second = w.new_document()
        w.tabs.move(first, w.tabs.group_for(second), 'right')
        self.assertEqual(len(w.tabs.groups()), 2)
        self.assertIs(w.editor, first)
        self.assertEqual(first.breakpoints, [1])
        first.undo()
        self.assertEqual(first.toPlainText(), 'int x;')
        w.activateWindow()
        APP.processEvents()
        second.setFocus()
        APP.processEvents()
        self.assertIs(w.editor, second)
        w.tabs.move(first, w.tabs.group_for(second))
        self.assertEqual(len(w.tabs.groups()), 1)

    def test_qt_drop_splits_and_external_payload_is_rejected(self):
        w = self.w
        w.workspace.set_preset('free')
        first = w.editor
        w.new_document()
        group = w.tabs.groups()[0]
        mime = QMimeData()
        mime.setData(MIME, w.tabs.token.encode())
        w.tabs.dragged = first
        point = QPoint(group.width()-3, group.height()//2)
        enter = QDragEnterEvent(point, Qt.DropAction.MoveAction, mime,
                                Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        APP.sendEvent(group, enter)
        self.assertTrue(enter.isAccepted())
        move = QDragMoveEvent(point, Qt.DropAction.MoveAction, mime,
                              Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        APP.sendEvent(group, move)
        drop = QDropEvent(QPointF(point), Qt.DropAction.MoveAction, mime,
                          Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        APP.sendEvent(group, drop)
        self.assertTrue(drop.isAccepted())
        self.assertEqual(len(w.tabs.groups()), 2)
        self.assertIs(w.editor, first)
        mime.setData(MIME, b'another-window')
        self.assertFalse(group.accepts(enter))

    def test_preset_roundtrip_keeps_all_documents_and_live_panels(self):
        w = self.w
        inp = self.file('task.inp', '42\n')
        source = self.file('task.cpp', 'int main() {}')
        w.input_box.setPlainText('13\n')
        for mode in ('legacy', 'code', 'free', 'sublime', 'solve', 'sublime'):
            w.workspace.set_preset(mode)
            self.assertEqual(w.tabs.count(), 2)
            self.assertIs(w.editor, source)
            self.assertEqual(inp.toPlainText(), '42\n')
            self.assertEqual(w.input_box.toPlainText(), '13\n')
            w.show_panel('statement')
            APP.processEvents()
            self.assertTrue(w.problem_widget.isVisible())
        w.workspace.pages.setCurrentIndex(0)
        w.show_panel('terminal')
        APP.processEvents()
        self.assertTrue(w.terminal_tabs.isVisible())

    def test_save_close_and_autosave_use_registry_not_group_indices(self):
        w = self.w
        w.workspace.set_preset('free')
        first = self.file('one.cpp', 'first')
        second = self.file('two.cpp', 'second')
        w.tabs.move(first, w.tabs.group_for(second), 'bottom')
        first.textCursor().insertText('edited ')
        w.activateWindow()
        APP.processEvents()
        second.setFocus()
        APP.processEvents()
        w.autosave_now()
        self.assertIs(w.editor, second)
        self.assertEqual((Path(self.temp.name)/'one.cpp').read_text(), 'edited first')
        w.close_tab(w.tabs.indexOf(first))
        self.assertIs(w.editor, second)
        self.assertEqual(w.tabs.count(), 1)
        self.assertEqual(len(w.tabs.groups()), 1)

    def test_saved_split_restores_and_routes_reopened_files(self):
        w = self.w
        w.workspace.set_preset('free')
        first = self.file('one.cpp', 'first')
        second = self.file('two.cpp', 'second')
        w.tabs.move(first, w.tabs.group_for(second), 'right')
        APP.processEvents()
        w.tabs.root.setSizes([300, 700])
        settings = QSettings(str(Path(self.temp.name)/'layout.ini'), QSettings.Format.IniFormat)
        w.workspace.save(settings)
        tree = w.tabs.snapshot()
        w.workspace.set_preset('code')
        w.workspace.restore(settings)
        APP.processEvents()
        self.assertEqual(w.workspace.preset, 'free')
        self.assertEqual(len(w.tabs.groups()), 2)
        self.assertIsNot(w.tabs.group_for(first), w.tabs.group_for(second))
        sizes = w.tabs.snapshot()['sizes']
        self.assertAlmostEqual(sizes[0]/sum(sizes), tree['sizes'][0]/sum(tree['sizes']), delta=.02)
        other = MainWindow(Path('missing-test-core'), test_mode=True)
        try:
            other.workspace.restore(settings)
            other.open_document(Path(self.temp.name)/'one.cpp')
            self.assertEqual(other.tabs.group_for(other.editor).key, w.tabs.group_for(first).key)
        finally:
            other.close()
            other.deleteLater()

    def test_bad_state_falls_back_and_reset_only_affects_current_preset(self):
        w = self.w
        w.tabs.saved['sublime'] = {'group': 'missing-io'}
        w.workspace.set_preset('code')
        w.tabs.saved['sublime'] = {'group': 'missing-io'}
        w.workspace.set_preset('sublime')
        self.assertEqual([g.key for g in w.tabs.groups()], ['code', 'input', 'output'])
        w.tabs.saved['free'] = {'group': 'keep'}
        first = w.editor
        second = w.new_document()
        w.tabs.move(second, w.tabs.group_for(first), 'right')
        self.assertEqual(len(w.tabs.groups()), 4)
        w.workspace.reset()
        self.assertIs(w.tabs.group_for(w.input_surface).widget(0), w.input_surface)
        self.assertEqual(w.tabs.count(), 2)
        self.assertEqual(len(w.tabs.groups()), 3)
        self.assertEqual(w.tabs.saved['free'], {'group': 'keep'})

    def test_config_accepts_new_presets_without_color_changes(self):
        for mode in ('sublime', 'free'):
            path = Path(self.temp.name)/'ui.json'
            path.write_text(json.dumps({'workspace': {'mode': 'docked', 'preset': mode}}))
            config = UIConfig()
            self.assertTrue(config.load(path))
            self.assertFalse(config.errors)
            self.assertEqual(config.data['themes'], config.defaults['themes'])

    def test_fresh_profile_defaults_to_code_only(self):
        settings = QSettings(str(Path(self.temp.name)/'fresh.ini'), QSettings.Format.IniFormat)
        self.w.workspace.restore(settings)
        self.assertEqual(self.w.workspace.preset, 'free')
        self.assertEqual(len(self.w.tabs.groups()), 1)
        self.assertTrue(self.w.workspace.run_dock.isHidden())

    def test_focus_restores_io_groups_and_ratios(self):
        w = self.w
        before = w.tabs.root.sizes()
        w.workspace.toggle_focus(True)
        APP.processEvents()
        self.assertFalse(w.input_box.isVisible())
        self.assertTrue(w.editor.isVisible())
        settings = QSettings(str(Path(self.temp.name)/'focus.ini'), QSettings.Format.IniFormat)
        w.workspace.save(settings)
        saved = json.loads(settings.value('workspace/document-layouts'))
        self.assertEqual(saved['sublime']['sizes'], before)
        APP.processEvents()
        self.assertTrue(w.input_box.isVisible())
        self.assertEqual(w.tabs.root.sizes(), before)

    def test_nested_splits_collapse_without_losing_documents(self):
        w = self.w
        w.workspace.set_preset('free')
        first = w.editor
        second, third = w.new_document(), w.new_document()
        w.tabs.move(first, w.tabs.group_for(third), 'right')
        w.tabs.move(second, w.tabs.group_for(first), 'bottom')
        self.assertEqual(len(w.tabs.groups()), 3)
        w.tabs.move(third, w.tabs.group_for(first))
        self.assertEqual(len(w.tabs.groups()), 2)
        w.tabs.move(second, w.tabs.group_for(first))
        self.assertEqual(len(w.tabs.groups()), 1)
        self.assertEqual(w.tabs.count(), 3)


if __name__ == '__main__':
    unittest.main(verbosity=2)
