"""Offscreen regression checks for editing, shortcuts, preferences and templates.

Run: .venv/Scripts/python.exe scripts/test_editor.py
"""
import os
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import traceback
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QTextCursor, QTextOption
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QPlainTextEdit

from apps.desktop.editor import CodeEditor
from apps.desktop.editor_dialogs import CommandDialog, EditorSettingsDialog, TemplateDialog
from apps.desktop.main_window import MainWindow
from apps.desktop.preferences import (
    BUILTIN_TEMPLATES, DEFAULTS, load_preferences, load_templates, save_preferences,
    save_templates, validated_preferences,
)
from apps.desktop.theme import load_theme
from apps.desktop.recovery import RecoveryStore

APP = QApplication.instance() or QApplication([])
APP.setStyle("Fusion")
APP.setStyleSheet(load_theme())
SLOT_ERRORS = []


def slot_exception(kind, value, tb):
    SLOT_ERRORS.append(value)
    traceback.print_exception(kind, value, tb)


sys.excepthook = slot_exception


class EditingTests(unittest.TestCase):
    def setUp(self):
        self.editor = CodeEditor()
        self.editor.apply_preferences(DEFAULTS)
        self.editor.show()
        self.editor.setFocus()

    def tearDown(self):
        self.editor.close()
        self.editor.deleteLater()

    def set_text(self, text, line=0, column=0):
        self.editor.setPlainText(text)
        cursor = QTextCursor(self.editor.document().findBlockByNumber(line))
        cursor.setPosition(cursor.position() + column)
        self.editor.setTextCursor(cursor)

    def key(self, key, modifiers=Qt.KeyboardModifier.NoModifier):
        QTest.keyClick(self.editor, key, modifiers)

    def test_tab_is_literal_and_undoable(self):
        self.key(Qt.Key.Key_Tab)
        self.assertEqual(self.editor.toPlainText(), "\t")
        self.editor.undo()
        self.assertEqual(self.editor.toPlainText(), "")

    def test_multiline_tab_dedent_and_selection_boundary(self):
        self.set_text("a\nb\nc")
        cursor = self.editor.textCursor()
        cursor.setPosition(4, QTextCursor.MoveMode.KeepAnchor)
        self.editor.setTextCursor(cursor)
        self.key(Qt.Key.Key_Tab)
        self.assertEqual(self.editor.toPlainText(), "\ta\n\tb\nc")
        self.key(Qt.Key.Key_Backtab)
        self.assertEqual(self.editor.toPlainText(), "a\nb\nc")

    def test_dedent_legacy_spaces(self):
        self.set_text("    a\n\tb\n  c")
        self.editor.selectAll()
        self.editor.indent_selection(True)
        self.assertEqual(self.editor.toPlainText(), "a\nb\nc")
        self.editor.undo()
        self.assertEqual(self.editor.toPlainText(), "    a\n\tb\n  c")

    def test_python_enter_indents(self):
        self.editor.set_language("python")
        self.set_text("if True:", column=8)
        self.key(Qt.Key.Key_Return)
        self.assertEqual(self.editor.toPlainText(), "if True:\n\t")
        self.editor.undo()
        self.assertEqual(self.editor.toPlainText(), "if True:")

    def test_python_preserves_existing_spaces(self):
        self.editor.set_language("python")
        self.set_text("    if True:", column=12)
        self.key(Qt.Key.Key_Return)
        self.assertEqual(self.editor.toPlainText(), "    if True:\n        ")

    def test_cpp_enter_between_braces(self):
        self.set_text("int main() {}", column=12)
        self.key(Qt.Key.Key_Return)
        self.assertEqual(self.editor.toPlainText(), "int main() {\n\t\n}")
        self.assertEqual(self.editor.textCursor().blockNumber(), 1)
        self.assertEqual(self.editor.textCursor().positionInBlock(), 1)

    def test_unicode_newline(self):
        self.editor.set_language("python")
        self.set_text("# 😀\nx = 'é'", line=1, column=7)
        self.key(Qt.Key.Key_Return)
        self.assertEqual(self.editor.toPlainText(), "# 😀\nx = 'é'\n")

    def test_insert_lines_above_below(self):
        self.set_text("\tvalue = 1", column=4)
        self.editor.insert_newline("above")
        self.assertEqual(self.editor.toPlainText(), "\t\n\tvalue = 1")
        self.assertEqual(self.editor.textCursor().position(), 1)
        self.editor.undo()
        self.editor.insert_newline("below")
        self.assertEqual(self.editor.toPlainText(), "\tvalue = 1\n\t")

    def test_auto_indent_can_be_disabled(self):
        self.editor.apply_preferences(dict(DEFAULTS, auto_indent=False))
        self.set_text("\tif (true) {", column=12)
        self.key(Qt.Key.Key_Return)
        self.assertEqual(self.editor.toPlainText(), "\tif (true) {\n")

    def test_pairs_backspace_and_skip(self):
        self.key(Qt.Key.Key_ParenLeft)
        self.assertEqual(self.editor.toPlainText(), "()")
        self.key(Qt.Key.Key_ParenRight)
        self.assertEqual(self.editor.toPlainText(), "()")
        self.set_text("[]", column=1)
        self.key(Qt.Key.Key_Backspace)
        self.assertEqual(self.editor.toPlainText(), "")
        self.editor.undo()
        self.assertEqual(self.editor.toPlainText(), "[]")

    def test_quote_wraps_unicode_selection(self):
        self.set_text("😀 tiếng Việt")
        self.editor.selectAll()
        self.key(Qt.Key.Key_QuoteDbl)
        self.assertEqual(self.editor.toPlainText(), '"😀 tiếng Việt"')
        self.assertEqual(self.editor.textCursor().selectedText(), "😀 tiếng Việt")

    def test_pairs_can_be_disabled(self):
        self.editor.apply_preferences(dict(DEFAULTS, auto_pairs=False))
        self.key(Qt.Key.Key_ParenLeft)
        self.assertEqual(self.editor.toPlainText(), "(")

    def test_backspace_legacy_indent(self):
        self.set_text("      value", column=6)
        self.key(Qt.Key.Key_Backspace)
        self.assertEqual(self.editor.toPlainText(), "    value")

    def test_smart_home(self):
        self.set_text("\t  value", column=7)
        self.key(Qt.Key.Key_Home)
        self.assertEqual(self.editor.textCursor().positionInBlock(), 3)
        self.key(Qt.Key.Key_Home)
        self.assertEqual(self.editor.textCursor().positionInBlock(), 0)

    def test_toggle_comments_one_undo(self):
        self.set_text("\ta\n\t\tb\n\n")
        self.editor.selectAll()
        self.editor.toggle_comment()
        self.assertEqual(self.editor.toPlainText(), "\t// a\n\t// \tb\n\n")
        self.editor.toggle_comment()
        self.assertEqual(self.editor.toPlainText(), "\ta\n\t\tb\n\n")
        self.editor.undo()
        self.assertEqual(self.editor.toPlainText(), "\t// a\n\t// \tb\n\n")

    def test_python_comments(self):
        self.editor.set_language("python")
        self.set_text("x = 1")
        self.editor.toggle_comment()
        self.assertEqual(self.editor.toPlainText(), "# x = 1")

    def test_move_line_and_breakpoints(self):
        self.set_text("a\nb\nc\nd", line=1, column=1)
        self.editor.toggle_breakpoint(2)
        self.editor.toggle_breakpoint(3)
        self.editor.transform_lines("move", 1)
        self.assertEqual(self.editor.toPlainText(), "a\nc\nb\nd")
        self.assertEqual(self.editor.breakpoints, [2, 3])
        self.assertEqual(self.editor.textCursor().blockNumber(), 2)
        self.editor.undo()
        self.assertEqual(self.editor.toPlainText(), "a\nb\nc\nd")

    def test_move_selected_lines_and_boundary(self):
        self.set_text("a\nb\nc\nd", line=1)
        cursor = self.editor.textCursor()
        cursor.setPosition(6, QTextCursor.MoveMode.KeepAnchor)
        self.editor.setTextCursor(cursor)
        self.editor.transform_lines("move", -1)
        self.assertEqual(self.editor.toPlainText(), "b\nc\na\nd")
        self.assertEqual(self.editor.textCursor().selectedText(), "b\u2029c")
        self.editor.transform_lines("move", -1)
        self.assertEqual(self.editor.toPlainText(), "b\nc\na\nd")

    def test_duplicate_and_delete_last_line(self):
        self.set_text("a\nb", line=1)
        self.editor.transform_lines("duplicate", 1)
        self.assertEqual(self.editor.toPlainText(), "a\nb\nb")
        self.assertEqual(self.editor.textCursor().blockNumber(), 2)
        self.editor.transform_lines("delete")
        self.assertEqual(self.editor.toPlainText(), "a\nb")
        self.editor.undo()
        self.assertEqual(self.editor.toPlainText(), "a\nb\nb")

    def test_delete_entire_document(self):
        self.set_text("a\nb\n")
        self.editor.selectAll()
        self.editor.transform_lines("delete")
        self.assertEqual(self.editor.toPlainText(), "")

    def test_readonly_blocks_editing_helpers(self):
        self.set_text("source", column=2)
        self.editor.setReadOnly(True)
        self.editor.toggle_comment()
        self.editor.transform_lines("delete")
        self.editor.insert_newline()
        self.editor.indent_selection(False)
        self.key(Qt.Key.Key_Tab)
        self.assertEqual(self.editor.toPlainText(), "source")

    def test_preferences_wrap_whitespace_font_and_zoom(self):
        self.editor.apply_preferences(dict(DEFAULTS, font_size=16, tab_size=8, show_whitespace=True, word_wrap=True))
        self.assertEqual(self.editor.font().pointSize(), 16)
        self.assertEqual(self.editor.lineWrapMode(), QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.assertTrue(self.editor.document().defaultTextOption().flags() & QTextOption.Flag.ShowTabsAndSpaces)
        self.editor.zoomIn(100)
        self.assertEqual(self.editor.font().pointSize(), 32)
        self.editor.zoomOut(100)
        self.assertEqual(self.editor.font().pointSize(), 8)


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.window = MainWindow(Path("missing-test-core"), test_mode=True)
        self.window.show()
        APP.processEvents()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        APP.processEvents()

    def test_actual_shortcuts_follow_active_tab(self):
        first = self.window.editor
        first.setPlainText("first")
        second = self.window.new_document()
        second.setPlainText("second")
        self.window.activateWindow()
        second.setFocus()
        APP.processEvents()
        QTest.keyClick(second, Qt.Key.Key_Slash, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(second.toPlainText(), "// second")
        self.assertEqual(first.toPlainText(), "first")
        QTest.keyClick(second, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(second.toPlainText(), "// second\n// second")

    def test_settings_apply_to_all_and_new_tabs(self):
        first = self.window.editor
        second = self.window.new_document()
        self.window.set_editor_preferences(dict(DEFAULTS, font_size=17, tab_size=2, word_wrap=True, line_ending="CRLF"))
        third = self.window.new_document()
        for editor in (first, second, third):
            self.assertEqual(editor.font().pointSize(), 17)
            self.assertEqual(editor.preferences["tab_size"], 2)
        self.assertEqual(first.line_ending, "LF")
        self.assertEqual(third.line_ending, "CRLF")
        dialog = EditorSettingsDialog(self.window.preferences, self.window)
        self.assertEqual(dialog.values()["font_size"], 17)
        dialog.deleteLater()

    def test_recovery_preserves_solve_layout_until_user_switches_tabs(self):
        from apps.desktop.author_model import ProblemDraft
        from apps.desktop.problem_editor import ProblemEditor

        restore = MainWindow.restore_drafts
        def restore_in_solve(window):
            window.workspace.set_preset("solve")
            restore(window)

        record = dict(path="", disk_hash="", language="python", line_ending="LF")
        drafts = [dict(record, source="a"), dict(record, source="b"),
                  dict(record, kind="problem", source=json.dumps(ProblemDraft().payload))]
        with patch.object(RecoveryStore, "recover", return_value=drafts), \
                patch.object(MainWindow, "restore_drafts", restore_in_solve):
            window = MainWindow(Path("missing-test-core"), test_mode=True)
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        self.assertEqual(window.tabs.count(), 3)
        self.assertIsInstance(window.editor, ProblemEditor)
        self.assertEqual(window.workspace.preset, "solve")
        window.showMaximized()
        APP.processEvents()
        self.assertTrue(window.isVisible())
        window.tabs.setCurrentIndex(0)
        window.tabs.setCurrentIndex(2)
        self.assertEqual(window.workspace.preset, "author")

    def test_switching_to_author_defers_hidden_dock_layout(self):
        self.window.hide()
        self.window.workspace.set_preset("code")
        self.assertTrue(self.window.workspace._pending_tabify)
        editor = self.window.new_problem_editor()
        self.assertIs(self.window.editor, editor)
        self.assertEqual(self.window.workspace.preset, "author")
        self.assertTrue(self.window.workspace._pending_tabify)
        self.window.show()
        APP.processEvents()
        self.assertFalse(self.window.workspace._pending_tabify)

    def test_crlf_save_open_and_conversion(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "windows.py"
            original = b"print(1)\r\nprint(2)\r\n"
            path.write_bytes(original)
            self.assertTrue(self.window.open_document(path))
            self.assertEqual(self.window.editor.line_ending, "CRLF")
            self.assertEqual(self.window.editor.toPlainText(), "print(1)\nprint(2)\n")
            self.assertTrue(self.window.save_document())
            self.assertEqual(path.read_bytes(), original)
            self.window.set_line_ending("LF")
            self.assertTrue(self.window.editor.document().isModified())
            self.assertTrue(self.window.save_document())
            self.assertEqual(path.read_bytes(), original.replace(b"\r\n", b"\n"))

    def test_find_options_and_undo(self):
        self.window.editor.setPlainText("Cat cat scatter cat")
        self.window.find_text()
        dialog = self.window.find_dialog
        dialog.query.setText("cat")
        dialog.replacement.setText("dog")
        dialog.case_sensitive.setChecked(True)
        dialog.whole_words.setChecked(True)
        dialog.replace_all()
        self.assertEqual(self.window.editor.toPlainText(), "Cat dog scatter dog")
        self.window.editor.undo()
        self.assertEqual(self.window.editor.toPlainText(), "Cat cat scatter cat")
        dialog.close()

    def test_templates_create_edit_save_open_and_search(self):
        dialog = TemplateDialog([], DEFAULTS, self.window)
        dialog.templates_saved.connect(self.window.store_templates)
        dialog.template_opened.connect(self.window.open_template)
        self.assertTrue(dialog.preview.isReadOnly())
        dialog.clone()
        self.assertFalse(dialog.preview.isReadOnly())
        dialog.name.setText("Mẫu tiếng Việt")
        dialog.language.setCurrentIndex(1)
        dialog.preview.setPlainText("print('custom')\n")
        self.assertTrue(dialog.save())
        self.assertEqual(len(self.window.custom_templates), 1)
        old = self.window.editor
        old.setPlainText("keep this code")
        dialog.open_template()
        self.assertEqual(old.toPlainText(), "keep this code")
        self.assertEqual(self.window.editor.toPlainText(), "print('custom')\n")
        self.assertEqual(self.window.editor.language, "python")
        self.assertTrue(self.window.editor.document().isModified())
        self.assertIsNone(self.window.file_path)
        dialog.search.setText("no results")
        self.assertEqual(dialog.list.count(), 0)
        self.assertFalse(dialog.open_button.isEnabled())
        dialog.deleteLater()

    def test_template_from_current_buffer(self):
        source = dict(name="My solution", language="python", source="\tprint(1)\n")
        dialog = TemplateDialog([], DEFAULTS, self.window, source=source)
        self.assertEqual(dialog.preview.toPlainText(), source["source"])
        self.assertEqual(dialog.custom[0]["language"], "python")
        dialog.save()
        dialog.close()

    def test_command_palette_filters_and_keyboard_navigation(self):
        dialog = CommandDialog(self.window)
        dialog.show()
        dialog.query.setText("Ctrl+G")
        self.assertEqual(dialog.list.count(), 1)
        self.assertIn("Đi đến dòng", dialog.list.item(0).text())
        dialog.query.setText("dòng")
        self.assertGreater(dialog.list.count(), 1)
        QTest.keyClick(dialog.query, Qt.Key.Key_Down)
        self.assertEqual(dialog.list.currentRow(), 1)
        dialog.query.setText("Ngắt dòng tự động")
        dialog.execute()
        self.assertTrue(self.window.preferences["word_wrap"])
        dialog.deleteLater()


class PersistenceTests(unittest.TestCase):
    def test_settings_and_custom_templates_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "settings.ini")
            settings = QSettings(path, QSettings.Format.IniFormat)
            values = dict(DEFAULTS, tab_size=8, auto_pairs=False, line_ending="CRLF", font_size=15)
            templates = [dict(id="custom-one", name="Mẫu cá nhân", language="python", source="\tprint('é')\n")]
            save_preferences(values, settings)
            save_templates(templates, settings)
            settings.sync()
            reopened = QSettings(path, QSettings.Format.IniFormat)
            self.assertEqual(load_preferences(reopened), values)
            self.assertEqual(load_templates(reopened), templates)
            self.assertEqual(len(BUILTIN_TEMPLATES), 5)

    def test_malformed_preferences_and_templates(self):
        self.assertEqual(validated_preferences(dict(tab_size="broken", font_size=300, line_ending="bad"))["font_size"], 32)
        with tempfile.TemporaryDirectory() as folder:
            settings = QSettings(str(Path(folder) / "bad.ini"), QSettings.Format.IniFormat)
            for raw in ("invalid json", '{}', '[{"name": 7}]'):
                settings.setValue("templates/custom", raw)
                self.assertEqual(load_templates(settings), [])


class AutosaveTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix="magide-autosave-")
        self.root = Path(self.folder.name)
        self.windows = []
        self.window = self.make_window()

    def make_window(self):
        window = MainWindow(Path("missing-test-core"), test_mode=True, recovery_dir=self.root / "drafts")
        self.windows.append(window)
        window.show()
        APP.processEvents()
        return window

    def tearDown(self):
        for window in self.windows:
            window.test_mode = True
            window.close()
            window.deleteLater()
        APP.processEvents()
        self.folder.cleanup()

    def named(self, name="source.py", data=b"print(1)\n"):
        path = self.root / name
        path.write_bytes(data)
        self.assertTrue(self.window.open_document(path))
        return path, self.window.editor

    def test_idle_timer_saves_named_file_after_delay(self):
        path, editor = self.named()
        editor.moveCursor(QTextCursor.MoveOperation.End)
        editor.insertPlainText("# Tiếng Việt\n")
        QTest.qWait(500)
        self.assertEqual(path.read_bytes(), b"print(1)\n")
        editor.insertPlainText("print(2)\n")
        QTest.qWait(650)
        self.assertEqual(path.read_bytes(), b"print(1)\n")
        QTest.qWait(500)
        self.assertEqual(path.read_text(encoding="utf-8"), "print(1)\n# Tiếng Việt\nprint(2)\n")
        self.assertFalse(editor.document().isModified())
        self.assertEqual(self.window.autosave_status.text(), "Đã tự lưu")

    def test_all_tabs_are_saved_without_switching_and_keep_crlf(self):
        first_path, first = self.named("first.py", b"print(1)\r\n")
        first.insertPlainText("# first\n")
        second_path, second = self.named("second.cpp", b"int main() {}\n")
        second.insertPlainText("// second\n")
        active = self.window.tabs.currentIndex()
        self.assertTrue(self.window.autosave_now())
        self.assertEqual(first_path.read_bytes(), b"# first\r\nprint(1)\r\n")
        self.assertEqual(second_path.read_bytes(), b"// second\nint main() {}\n")
        self.assertEqual(self.window.tabs.currentIndex(), active)
        self.assertIs(self.window.editor, second)
        self.assertFalse(first.document().isModified())

    def test_external_change_keeps_disk_and_recovers_draft(self):
        path, editor = self.named()
        editor.insertPlainText("# my changes\n")
        path.write_bytes(b"# external changes\n")
        with patch.object(QMessageBox, "question", side_effect=AssertionError("Autosave must not prompt")):
            self.assertTrue(self.window.autosave_now())
        self.assertEqual(path.read_bytes(), b"# external changes\n")
        self.assertTrue(editor.document().isModified())
        self.assertIn("cần kiểm tra", self.window.autosave_status.text())
        self.window.close()
        restored = self.make_window()
        self.assertEqual(restored.file_path, path)
        self.assertEqual(restored.editor.toPlainText(), "# my changes\nprint(1)\n")
        restored.autosave_now()
        self.assertEqual(path.read_bytes(), b"# external changes\n")

    def test_deleted_file_is_not_recreated(self):
        path, editor = self.named()
        editor.insertPlainText("# draft\n")
        path.unlink()
        self.assertTrue(self.window.autosave_now())
        self.assertFalse(path.exists())
        self.assertTrue(self.window.recovery.path.is_file())

    def test_failed_file_write_keeps_original_and_draft(self):
        path, editor = self.named()
        editor.insertPlainText("# cannot write\n")
        with patch("apps.desktop.main_window.QSaveFile") as factory:
            writer = factory.return_value
            writer.open.return_value = False
            writer.errorString.return_value = "Permission denied"
            self.assertTrue(self.window.autosave_now())
            writer.cancelWriting.assert_called_once()
        self.assertEqual(path.read_bytes(), b"print(1)\n")
        self.assertTrue(editor.document().isModified())
        self.assertEqual(self.window.draft_records()[0]["source"], "# cannot write\nprint(1)\n")
        self.assertIn("Permission denied", self.window.autosave_status.toolTip())

    def test_direct_shutdown_flushes_drafts_and_releases_lock(self):
        self.window.editor.insertPlainText("print('shutdown draft')\n")
        self.window.shutdown_autosave()
        self.assertFalse(self.window.autosave_timer.isActive())
        restored = self.make_window()
        self.assertEqual(restored.editor.toPlainText(), "print('shutdown draft')\n")

    def test_untitled_drafts_survive_normal_close_with_language_and_eol(self):
        editor = self.window.editor
        editor.set_language("python")
        editor.line_ending = "CRLF"
        editor.insertPlainText("# 😀 Tiếng Việt\nprint(2)\n")
        second = self.window.new_document()
        second.insertPlainText("int main() {}")
        self.assertTrue(self.window.autosave_now())
        settings = QSettings(str(self.root / "window.ini"), QSettings.Format.IniFormat)
        self.window.test_mode = False
        with patch("apps.desktop.main_window.QSettings", return_value=settings), \
             patch.object(QMessageBox, "question", side_effect=AssertionError("Saved drafts need no close prompt")):
            self.assertTrue(self.window.close())
        restored = self.make_window()
        self.assertEqual(restored.tabs.count(), 2)
        first = restored.tabs.widget(0)
        self.assertEqual(first.toPlainText(), "# 😀 Tiếng Việt\nprint(2)\n")
        self.assertEqual(first.language, "python")
        self.assertEqual(first.line_ending, "CRLF")
        self.assertIsNone(restored.file_path)

    def test_explicitly_discarded_tab_is_not_recovered(self):
        self.window.editor.insertPlainText("discard me")
        self.window.autosave_now()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Discard):
            self.window.close_tab(0)
        self.assertFalse(self.window.recovery.path.exists())
        self.window.close()
        restored = self.make_window()
        self.assertEqual(restored.editor.toPlainText(), "")

    def test_manual_save_removes_stale_draft(self):
        self.window.editor.insertPlainText("print('draft')\n")
        self.window.autosave_now()
        self.assertTrue(self.window.recovery.path.exists())
        destination = self.root / "named.py"
        self.assertTrue(self.window.save_document(destination))
        self.assertFalse(self.window.recovery.path.exists())
        self.assertEqual(destination.read_bytes(), b"print('draft')\n")

    def test_disable_autosave_stops_pending_timer_and_persists_preference(self):
        path, editor = self.named()
        editor.insertPlainText("# pending\n")
        self.window.autosave_action.trigger()
        self.assertFalse(self.window.preferences["auto_save"])
        self.assertFalse(self.window.autosave_action.isChecked())
        self.assertFalse(self.window.autosave_timer.isActive())
        self.assertFalse(self.window.autosave_now())
        self.assertEqual(path.read_bytes(), b"print(1)\n")
        settings = QSettings(str(self.root / "settings.ini"), QSettings.Format.IniFormat)
        save_preferences(self.window.preferences, settings)
        self.assertFalse(load_preferences(settings)["auto_save"])
        self.window.autosave_action.trigger()
        self.assertTrue(self.window.autosave_now())
        self.assertEqual(path.read_bytes(), b"# pending\nprint(1)\n")

    def test_debug_readonly_editor_is_only_backed_up(self):
        path, editor = self.named()
        editor.insertPlainText("# debug snapshot\n")
        editor.setReadOnly(True)
        self.window.autosave_now()
        self.assertEqual(path.read_bytes(), b"print(1)\n")
        self.assertEqual(self.window.draft_records()[0]["source"], "# debug snapshot\nprint(1)\n")
        editor.setReadOnly(False)
        self.window.autosave_now()
        self.assertEqual(path.read_bytes(), b"# debug snapshot\nprint(1)\n")

    def test_autosave_preserves_undo_history(self):
        path, editor = self.named()
        editor.insertPlainText("# change\n")
        self.window.autosave_now()
        editor.undo()
        self.assertEqual(editor.toPlainText(), "print(1)\n")
        self.assertTrue(editor.document().isModified())
        self.window.autosave_now()
        self.assertEqual(path.read_bytes(), b"print(1)\n")

    def test_recovery_write_failure_keeps_editor_and_blocks_silent_close(self):
        self.window.editor.insertPlainText("do not lose")
        self.window.test_mode = False
        with patch.object(self.window.recovery, "write", side_effect=OSError("disk full")), \
             patch.object(self.window, "maybe_save", return_value=False) as prompt:
            self.assertFalse(self.window.autosave_now())
            self.assertIn("disk full", self.window.autosave_status.toolTip())
            self.assertFalse(self.window.close())
            prompt.assert_called_once()
            self.assertEqual(self.window.editor.toPlainText(), "do not lose")
        self.window.test_mode = True

    def test_disabled_autosave_discard_on_exit_is_respected(self):
        self.window.editor.insertPlainText("discard on exit")
        self.window.autosave_now()
        self.window.toggle_autosave()
        self.window.test_mode = False
        settings = QSettings(str(self.root / "window.ini"), QSettings.Format.IniFormat)
        with patch("apps.desktop.main_window.QSettings", return_value=settings), \
             patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Discard):
            self.assertTrue(self.window.close())
        restored = self.make_window()
        self.assertEqual(restored.editor.toPlainText(), "")


class RecoveryTests(unittest.TestCase):
    @staticmethod
    def record():
        return dict(source="print('draft')\n", path="", disk_hash="", language="python", line_ending="LF", cursor=3)

    def test_running_windows_do_not_steal_each_others_drafts(self):
        with tempfile.TemporaryDirectory() as folder:
            first = RecoveryStore(folder)
            second = RecoveryStore(folder)
            try:
                first.write([self.record()])
                self.assertEqual(second.recover(), [])
                first.close()
                self.assertEqual(second.recover(), [self.record()])
                self.assertTrue(first.path.exists())
                second.write([self.record()])
                self.assertFalse(first.path.exists())
            finally:
                first.close()
                second.close()

    def test_crashed_process_draft_lock_can_be_recovered(self):
        with tempfile.TemporaryDirectory() as folder:
            script = "from apps.desktop.recovery import RecoveryStore\nimport os,sys,json\ns=RecoveryStore(sys.argv[1])\ns.write([json.loads(sys.argv[2])])\nos._exit(0)"
            result = subprocess.run([sys.executable, "-c", script, folder, json.dumps(self.record())],
                                    cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=15,
                                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            self.assertEqual(result.returncode, 0, result.stderr)
            restored = RecoveryStore(folder)
            try:
                self.assertEqual(restored.recover(), [self.record()])
            finally:
                restored.close()

    def test_bad_snapshot_is_retained_and_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "invalid.json"
            for source in ('invalid json', '{"version":1,"documents":[{}]}'):
                path.write_text(source, encoding="utf-8")
                store = RecoveryStore(folder)
                try:
                    self.assertEqual(store.recover(), [])
                    self.assertTrue(store.errors)
                    self.assertTrue(path.exists())
                finally:
                    store.close()


if __name__ == "__main__":
    result = unittest.main(verbosity=2, exit=False).result
    if SLOT_ERRORS:
        print(f"FAIL: {len(SLOT_ERRORS)} exceptions in Qt signal handlers", file=sys.stderr)
    sys.exit(0 if result.wasSuccessful() and not SLOT_ERRORS else 1)
