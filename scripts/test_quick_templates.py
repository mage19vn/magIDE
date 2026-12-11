"""Ctrl+J inserts legacy saved templates in place, preserving undo and ownership."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_editor import APP, SLOT_ERRORS
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from apps.desktop.main_window import MainWindow
from apps.desktop.preferences import (BUILTIN_TEMPLATES, load_templates, save_templates,
                                      load_quick_template, save_quick_template)


class QuickTemplateTests(unittest.TestCase):
    def setUp(self):
        SLOT_ERRORS.clear()
        self.window = MainWindow(Path('missing-test-core'), test_mode=True)
        self.window.show()
        APP.processEvents()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        APP.processEvents()
        self.assertFalse(SLOT_ERRORS, SLOT_ERRORS)

    def test_actual_shortcut_pastes_existing_custom_template_in_current_tab(self):
        w = self.window
        w.custom_templates = [dict(id='old-cpp', name='Mẫu đã lưu', language='cpp', source='// saved\n\tint n;\n')]
        editor = w.editor
        editor.setPlainText('before\nafter')
        cursor = editor.textCursor()
        cursor.setPosition(7)
        editor.setTextCursor(cursor)
        w.activateWindow()
        editor.setFocus()
        QTest.qWait(40)
        QTest.keyClick(editor, Qt.Key.Key_J, Qt.KeyboardModifier.ControlModifier)
        self.assertIs(w.editor, editor)
        self.assertEqual(w.tabs.count(), 1)
        self.assertEqual(editor.toPlainText(), 'before\n// saved\n\tint n;\nafter')
        editor.undo()
        self.assertEqual(editor.toPlainText(), 'before\nafter')

    def test_language_filter_and_builtin_fallback(self):
        w = self.window
        w.custom_templates = [dict(id='old-cpp', name='C++ only', language='cpp', source='int n;')]
        w.editor.set_language('python')
        self.assertTrue(w.insert_template())
        builtin = next(t for t in BUILTIN_TEMPLATES if t['id'] == 'python-main')
        self.assertEqual(w.editor.toPlainText(), builtin['source'])

    def test_multiple_custom_templates_are_chosen_once(self):
        w = self.window
        w.custom_templates = [dict(id=str(i), name='Template', language='cpp', source=str(i)) for i in range(2)]
        with patch('apps.desktop.main_window.QInputDialog.getItem', return_value=('2 · Template', True)) as chooser:
            self.assertTrue(w.insert_template())
            self.assertTrue(w.insert_template())
        self.assertEqual(chooser.call_count, 1)
        self.assertEqual(w.editor.toPlainText(), '11')

    def test_cancel_and_readonly_data_or_author_tabs_do_not_change_source(self):
        w = self.window
        w.custom_templates = [dict(id=str(i), name=str(i), language='cpp', source='sample') for i in range(2)]
        with patch('apps.desktop.main_window.QInputDialog.getItem', return_value=('', False)):
            self.assertFalse(w.insert_template())
        self.assertEqual(w.editor.toPlainText(), '')
        w.editor.setReadOnly(True)
        self.assertFalse(w.insert_template())
        w.editor.setReadOnly(False)
        w.file_path = Path('data.inp')
        self.assertFalse(w.insert_template())
        w.new_problem_editor()
        before = w.editor.toPlainText()
        self.assertFalse(w.insert_template())
        self.assertEqual(w.editor.toPlainText(), before)

    def test_replace_selection_is_one_undo_and_keeps_problem_key(self):
        w = self.window
        w.editor.setProperty('problemKey', 'a'*32)
        w.editor.setPlainText('replace me')
        cursor = w.editor.textCursor()
        cursor.select(QTextCursor.SelectionType.Document)
        w.editor.setTextCursor(cursor)
        w.custom_templates = [dict(id='my', name='Mine', language='cpp', source='int main() {}')]
        self.assertTrue(w.insert_template())
        self.assertEqual(w.editor.toPlainText(), 'int main() {}')
        self.assertEqual(w.editor.property('problemKey'), 'a'*32)
        w.editor.undo()
        self.assertEqual(w.editor.toPlainText(), 'replace me')

    def test_legacy_store_and_preferred_selection_survive_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder)/'settings.ini')
            settings = QSettings(path, QSettings.Format.IniFormat)
            template = dict(id='saved-in-old-version', name='Old template', language='cpp', source='int n;')
            save_templates([template], settings)
            save_quick_template('cpp', template['id'], settings)
            settings.sync()
            reopened = QSettings(path, QSettings.Format.IniFormat)
            self.assertEqual(load_templates(reopened), [template])
            self.assertEqual(load_quick_template('cpp', reopened), template['id'])
            self.window.custom_templates = load_templates(reopened)
            self.window.quick_template_ids['cpp'] = load_quick_template('cpp', reopened)
            self.assertTrue(self.window.insert_template())
            self.assertEqual(self.window.editor.toPlainText(), template['source'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
