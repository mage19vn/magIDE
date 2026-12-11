"""Behavioral checks for live workspace moves, migration, theme and startup failure."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_m2 import APP, CORE, SLOT_ERRORS, fixture, wait_for
from PySide6.QtCore import QSettings
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from apps.desktop.main_window import MainWindow
from apps.desktop.startup import StartupSplash, launch_window
from apps.desktop.theme import apply_theme


class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="magide-workbench-")
        self.window = MainWindow(CORE, test_mode=True)
        self.window.workspace.set_preset("code")
        self.window.resize(1366, 768)
        self.window.show()
        wait_for(lambda: self.window.core.ready)

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        APP.processEvents()
        apply_theme(APP, "dark")
        self.temp.cleanup()

    def test_layout_moves_live_widgets_and_preserves_undo_breakpoints(self):
        w = self.window
        editor = w.editor
        editor.setPlainText("print(1)\n")
        editor.toggle_breakpoint(1)
        cursor = editor.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText("# tail\n")
        w.input_box.setPlainText("3\n")
        for name in ("solve", "legacy", "code", "author", "code"):
            w.workspace.set_preset(name)
            self.assertIs(w.editor, editor)
            self.assertEqual(editor.breakpoints, [1])
            self.assertEqual(w.input_box.toPlainText(), "3\n")
        editor.undo()
        self.assertEqual(editor.toPlainText(), "print(1)\n")

    def test_input_and_output_share_view_and_results_move_to_bottom(self):
        w = self.window
        w.show_panel("input")
        APP.processEvents()
        self.assertTrue(w.input_box.isVisible())
        self.assertTrue(w.output.isVisible())
        w.problem_widget.load_problem(fixture(), "fixture.json")
        w.problem_widget.start_submission("abc123")
        self.assertIs(w.workspace.run_tabs.currentWidget(), w.problem_widget.results_page)
        self.assertEqual(w.problem_widget.tabs.indexOf(w.problem_widget.results_page), -1)
        w.workspace.set_preset("legacy")
        self.assertEqual(w.problem_widget.tabs.indexOf(w.problem_widget.results_page), 2)
        w.workspace.set_preset("code")
        self.assertGreaterEqual(w.workspace.run_tabs.indexOf(w.problem_widget.results_page), 0)

    def test_migration_backs_up_old_layout_and_restores_modern_state(self):
        w = self.window
        settings = QSettings(str(Path(self.temp.name) / "layout.ini"), QSettings.Format.IniFormat)
        w.workspace.set_preset("legacy")
        w.show_panel("input")
        old = w.saveState(2)
        settings.setValue("window/state", old)
        w.workspace.restore(settings)
        self.assertEqual(w.workspace.preset, "legacy")
        self.assertEqual(settings.value("workspace/legacy-v2-backup"), old)
        w.workspace.set_preset("legacy")
        self.assertFalse(w.panels["input"].isHidden())
        w.workspace.set_preset("solve")
        w.show_panel("input")
        w.workspace.save(settings)
        w.workspace.set_preset("code")
        w.workspace.restore(settings)
        self.assertEqual(w.workspace.preset, "solve")
        self.assertFalse(w.workspace.run_dock.isHidden())

    def test_focus_and_float_round_trip(self):
        w = self.window
        w.show_panel("input")
        w.workspace.toggle_focus(True)
        self.assertTrue(w.workspace.run_dock.isHidden())
        w.workspace.leave_focus()
        self.assertFalse(w.workspace.run_dock.isHidden())
        w.workspace.toggle_float()
        self.assertTrue(w.workspace.run_dock.isFloating())
        w.workspace.toggle_float()
        self.assertFalse(w.workspace.run_dock.isFloating())

    def test_theme_does_not_edit_code_or_author_document(self):
        w = self.window
        w.editor.setPlainText("int x = 42;\n")
        author = w.new_problem_editor()
        before = author.toPlainText()
        modified = author.document().isModified()
        for name in ("light", "dark"):
            w.set_theme(name)
            QTest.qWait(30)
            self.assertEqual(author.toPlainText(), before)
            self.assertEqual(author.document().isModified(), modified)
        self.assertFalse(w.code_tools.isVisible())
        w.new_document()
        self.assertTrue(w.code_tools.isVisible())

    def test_reader_examples_fit_docked_width(self):
        w = self.window
        w.problem_widget.load_problem(fixture(), "fixture.json")
        w.show_panel("statement")
        w.problem_widget.tabs.setCurrentIndex(1)
        QTest.qWait(100)
        self.assertEqual(w.problem_widget.samples.horizontalScrollBar().maximum(), 0)

    def test_code_area_at_reference_size(self):
        w = self.window
        w.resize(1280, 720)
        QTest.qWait(30)
        visible_lines = w.editor.viewport().height() / w.editor.fontMetrics().lineSpacing()
        self.assertGreaterEqual(visible_lines, 24)

    def test_startup_shows_editor_if_core_is_missing(self):
        splash = StartupSplash()
        splash.show()
        splash.stage(2, "Loading workspace")
        self.assertEqual(splash.progress.value(), 2)
        splash.close()
        with patch("apps.desktop.main_window.MainWindow", side_effect=lambda path: MainWindow(path, test_mode=True)):
            other = launch_window(APP, Path(self.temp.name) / "missing-core.exe", minimum_ms=30)
        try:
            wait_for(lambda: other.isVisible(), seconds=2)
            self.assertFalse(other.startup_splash.isVisible())
            self.assertFalse(other.core.ready)
        finally:
            other.close()

    def test_real_debug_opens_sidebar_and_releases_editor(self):
        w = self.window
        w.tools['python'] = sys.executable
        w.editor.set_language('python')
        w.editor.setPlainText('n = 1\nn += 1\nprint(n)\n')
        w.editor.toggle_breakpoint(2)
        w.run_code(debug=True)
        wait_for(lambda: w.debug_paused, seconds=10)
        self.assertFalse(w.panels['debug'].isHidden())
        self.assertTrue(w.editor.isReadOnly())
        stopped_at_breakpoint = w.editor.debug_line == 2
        for _ in range(4):
            if w.core.active_job is None:
                break
            if w.debug_paused:
                stopped_at_breakpoint |= w.editor.debug_line == 2
                w.debug_control('continue')
            wait_for(lambda: w.debug_paused or w.core.active_job is None, seconds=8)
        self.assertIsNone(w.core.active_job)
        self.assertTrue(stopped_at_breakpoint)
        self.assertFalse(w.editor.isReadOnly())
        self.assertEqual(w.output.toPlainText().strip(), '2')

    def test_sublime_run_keeps_source_owner_when_selecting_io_file(self):
        w = self.window
        w.workspace.set_preset('sublime')
        source = w.editor
        source.set_language('python')
        source.setPlainText('print(int(input()) * 2)\n')
        path = Path(self.temp.name)/'example.inp'
        path.write_text('99\n', encoding='utf-8')
        w.open_document(path)
        data = w.editor
        w.tabs.setCurrentWidget(source)
        w.tools['python'] = sys.executable
        w.input_box.setPlainText('21\n')
        w.run_code()
        w.tabs.setCurrentWidget(data)
        wait_for(lambda: w.core.active_job is None)
        self.assertIs(w.job_editor, source)
        self.assertEqual(w.output.toPlainText().strip(), '42')
        self.assertEqual(path.read_text(encoding='utf-8'), '99\n')
        self.assertTrue(w.workspace.run_dock.isHidden())

    def test_free_debug_follows_source_across_split_groups(self):
        w = self.window
        w.workspace.set_preset('free')
        source = w.editor
        source.set_language('python')
        source.setPlainText('n = 1\nn += 1\nprint(n)\n')
        source.toggle_breakpoint(2)
        other = w.new_document()
        w.tabs.move(source, w.tabs.group_for(other), 'right')
        w.tools['python'] = sys.executable
        w.run_code(debug=True)
        wait_for(lambda: w.debug_paused, seconds=10)
        self.assertIs(w.editor, source)
        self.assertTrue(source.isReadOnly())
        w.tabs.setCurrentWidget(other)
        for _ in range(4):
            if w.core.active_job is None: break
            if w.debug_paused: w.debug_control('continue')
            wait_for(lambda: w.debug_paused or w.core.active_job is None, seconds=8)
        self.assertIsNone(w.core.active_job)
        self.assertFalse(source.isReadOnly())
        self.assertEqual(w.output.toPlainText().strip(), '2')

    def test_startup_finishes_after_real_core_handshake(self):
        import time
        started = time.monotonic()
        with patch("apps.desktop.main_window.MainWindow", side_effect=lambda path: MainWindow(path, test_mode=True)):
            other = launch_window(APP, CORE)
        try:
            QTest.qWait(200)
            self.assertFalse(other.isVisible())
            start_scale = other.startup_splash.logo.logoScale
            QTest.qWait(250)
            self.assertGreater(other.startup_splash.logo.logoScale, start_scale)
            wait_for(lambda: other.isVisible(), seconds=7)
            self.assertGreaterEqual(time.monotonic() - started, 4.95)
            self.assertTrue(other.core.ready)
            self.assertFalse(other.startup_splash.isVisible())
        finally:
            other.close()

    def test_floating_is_default_and_input_output_stay_separate(self):
        other = MainWindow(CORE, test_mode=True)
        try:
            other.show()
            self.assertTrue(other.workspace.legacy)
            self.assertFalse(hasattr(other, "layout_choice"))
            other.show_panel('input')
            APP.processEvents()
            self.assertTrue(other.input_box.isVisible())
            self.assertFalse(other.output.isVisible())
            self.assertIs(other.panels['input'].widget(), other.input_surface)
            self.assertIs(other.input_surface.editor, other.input_box)
            other.show_panel('output')
            APP.processEvents()
            self.assertTrue(other.input_box.isVisible())
            self.assertTrue(other.output.isVisible())
            self.assertIsNot(other.panels['input'], other.panels['output'])
        finally:
            other.close()

    def test_docked_layout_is_selected_and_applied_from_settings(self):
        from apps.desktop.editor_dialogs import EditorSettingsDialog
        from PySide6.QtWidgets import QDialog
        w = self.window
        w.workspace.set_preset('legacy')
        dialog = EditorSettingsDialog(w.preferences, w, workspace=dict(mode='floating',preset='code'))
        self.assertTrue(dialog.floating_layout.isChecked())
        self.assertFalse(dialog.docked_options.isEnabled())
        dialog.docked_layout.setChecked(True)
        dialog.docked_preset.setCurrentIndex(dialog.docked_preset.findData('solve'))
        with patch('apps.desktop.main_window.EditorSettingsDialog', return_value=dialog), patch.object(dialog,'exec',return_value=QDialog.DialogCode.Accepted):
            w.configure_editor()
        self.assertEqual(w.workspace.preset,'solve')
        self.assertTrue(w.problem_widget.results_external)
        dialog.floating_layout.setChecked(True)
        with patch('apps.desktop.main_window.EditorSettingsDialog', return_value=dialog), patch.object(dialog,'exec',return_value=QDialog.DialogCode.Rejected):
            w.configure_editor()
        self.assertEqual(w.workspace.preset,'solve')

    def test_launcher_group_collapses_without_closing_panels_or_changing_code(self):
        w = self.window
        w.workspace.set_preset('legacy')
        w.input_box.setPlainText('42\n')
        w.editor.setPlainText('print(input())\n')
        editor_size = w.editor.size()
        w.show_panel('input')
        w.show_panel('output')
        w.panel_bar.toggle.click()
        APP.processEvents()
        self.assertFalse(w.panel_bar.expanded)
        self.assertFalse(w.panel_buttons['input'][1].isVisible())
        self.assertFalse(w.online_chip.isVisible())
        self.assertTrue(w.panel_bar.toggle.isVisible())
        self.assertTrue(w.input_box.isVisible())
        self.assertTrue(w.output.isVisible())
        self.assertEqual(w.input_box.toPlainText(),'42\n')
        self.assertEqual(w.editor.size(),editor_size)
        w.panel_bar.toggle.click()
        APP.processEvents()
        self.assertTrue(w.online_chip.isVisible())
        self.assertTrue(w.panel_buttons['input'][1].isVisible())
        self.assertEqual(w.editor.toPlainText(),'print(input())\n')

    def test_launcher_group_state_roundtrip_and_mode_changes(self):
        w = self.window
        w.workspace.set_preset('legacy')
        settings = QSettings(str(Path(self.temp.name)/'launchers.ini'),QSettings.Format.IniFormat)
        w.panel_bar.set_expanded(False)
        w.panel_bar.save(settings)
        w.panel_bar.set_expanded(True)
        w.panel_bar.restore(settings)
        self.assertFalse(w.panel_bar.expanded)
        w.workspace.set_preset('code')
        self.assertFalse(w.panel_bar.isVisible())
        w.workspace.set_preset('legacy')
        APP.processEvents()
        self.assertTrue(w.panel_bar.toggle.isVisible())
        self.assertFalse(w.panel_bar.group.isVisible())
        w.reset_layout()
        self.assertTrue(w.panel_bar.expanded)

    def test_launcher_group_fits_narrow_editor_and_opens_panels_when_collapsed(self):
        w = self.window
        w.workspace.set_preset('legacy')
        w.resize(800,520)
        QTest.qWait(50)
        self.assertTrue(w.tabs.rect().contains(w.panel_bar.geometry()))
        w.panel_bar.set_expanded(False)
        w.show_panel('input')
        self.assertTrue(w.input_box.isVisible())
        self.assertFalse(w.panel_bar.expanded)
        w.panel_bar.set_expanded(True)
        QTest.qWait(30)
        self.assertTrue(w.tabs.rect().contains(w.panel_bar.geometry()))


if __name__ == "__main__":
    result = unittest.main(verbosity=2, exit=False).result
    sys.exit(0 if result.wasSuccessful() and not SLOT_ERRORS else 1)
