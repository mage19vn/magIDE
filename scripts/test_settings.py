"""Settings behavior: isolated previews, explicit saving, layout choices and small windows."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QScrollArea
from apps.desktop import ui_config as config_module
from apps.desktop.editor_dialogs import EditorSettingsDialog
from apps.desktop.main_window import MainWindow
from apps.desktop.theme import apply_theme, load_theme
from apps.desktop.preferences import DEFAULTS

APP = QApplication.instance() or QApplication([])


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='MagIDE settings test ')
        self.previous = config_module._config
        config_module._config = config_module.UIConfig()
        self.config = config_module.ui_config()
        self.config.path = Path(self.temp.name) / 'ui.json'
        self.config.export(self.config.path)
        apply_theme(APP, 'dark')
        self.window = MainWindow(ROOT / 'missing-test-core', test_mode=True,
                                 recovery_dir=Path(self.temp.name) / 'recovery')
        self.dialogs = []

    def tearDown(self):
        for dialog in self.dialogs:
            dialog.reject()
            dialog.deleteLater()
        self.window.close()
        self.window.deleteLater()
        APP.processEvents()
        config_module._config = self.previous
        apply_theme(APP, 'dark')
        self.temp.cleanup()

    def dialog(self):
        dialog = EditorSettingsDialog(self.window.preferences, self.window,
                                      workspace=dict(mode='docked', preset='free'), gam=self.window.gam)
        self.dialogs.append(dialog)
        return dialog

    def test_preview_font_buttons_cancel_and_live_undo_are_independent(self):
        self.window.editor.insertPlainText('my source')
        raw = self.config.path.read_bytes()
        dialog = self.dialog()
        dialog.font_size_buttons[16].click()
        self.assertEqual(dialog.code_preview.font().pointSize(), 16)
        self.assertEqual(self.window.editor.font().pointSize(), DEFAULTS['font_size'])
        dialog.preview_language.setCurrentIndex(1)
        self.assertIn('def hello', dialog.code_preview.toPlainText())
        dialog.reject()
        self.assertEqual(self.config.path.read_bytes(), raw)
        self.assertEqual(self.window.editor.toPlainText(), 'my source')
        self.window.editor.undo()
        self.assertEqual(self.window.editor.toPlainText(), '')

    def test_selected_font_button_remains_selected_and_custom_size_clears_presets(self):
        dialog = self.dialog()
        dialog.font_size_buttons[14].click()
        dialog.font_size_buttons[14].click()
        self.assertTrue(dialog.font_size_buttons[14].isChecked())
        self.assertEqual(dialog.values()['font_size'], 14)
        dialog.size.setValue(19)
        self.assertFalse(any(b.isChecked() for b in dialog.font_size_buttons.values()))
        self.assertEqual(dialog.code_preview.font().pointSize(), 19)

    def test_explicit_font_choice_overrides_config_only_after_save(self):
        self.config.write_patch({'editor_font': {'size': 18}})
        self.window.set_editor_preferences(DEFAULTS)
        self.window.editor.insertPlainText('keep source')
        raw = self.config.path.read_bytes()
        dialog = self.dialog()
        dialog.font_size_buttons[16].click()
        dialog.theme_page.preset_buttons['ocean'].click()
        self.assertEqual(dialog.code_preview.font().pointSize(), 16)
        self.assertEqual(self.window.editor.font().pointSize(), 18)
        self.assertEqual(self.config.path.read_bytes(), raw)
        with patch('apps.desktop.main_window.EditorSettingsDialog', return_value=dialog), \
                patch.object(dialog, 'exec', return_value=QDialog.DialogCode.Accepted):
            self.window.configure_editor()
        self.assertEqual(self.window.editor.font().pointSize(), 16)
        self.assertEqual(self.config.data['editor_font']['size'], 16)
        self.assertEqual(self.window.editor.toPlainText(), 'keep source')
        self.window.editor.undo()
        self.assertEqual(self.window.editor.toPlainText(), '')

    def test_layout_buttons_update_diagram_without_moving_live_panels(self):
        dialog = self.dialog()
        original = self.window.workspace.preset
        for key, button in dialog.layout_buttons.items():
            button.click()
            self.assertEqual(dialog.layout_preview.preset, key)
            self.assertEqual(dialog.workspace_values(), dict(mode='docked', preset=key))
            self.assertTrue(button.isChecked())
            self.assertEqual(self.window.workspace.preset, original)
        dialog.floating_layout.click()
        self.assertEqual(dialog.layout_preview.preset, 'floating')
        self.assertFalse(dialog.docked_options.isEnabled())
        dialog.docked_layout.click()
        self.assertTrue(dialog.docked_options.isEnabled())
        self.assertEqual(dialog.layout_preview.preset, 'free')

    def test_palette_buttons_stay_selected_and_advanced_controls_start_collapsed(self):
        dialog = self.dialog()
        page = dialog.theme_page
        page.preset_buttons['paper'].click()
        page.preset_buttons['paper'].click()
        self.assertTrue(page.preset_buttons['paper'].isChecked())
        self.assertEqual(page.preview.tokens['bg'], '#faf6ed')
        self.assertTrue(page.advanced.isHidden())
        page.advanced_toggle.click()
        self.assertFalse(page.advanced.isHidden())

    def test_small_window_has_no_horizontal_scroll_and_save_stays_visible(self):
        dialog = self.dialog()
        dialog.show()
        QTest.qWait(30)
        dialog.resize(540, 620)
        for index in range(dialog.pages.count()):
            dialog.pages.setCurrentIndex(index)
            APP.processEvents()
            page = dialog.pages.currentWidget()
            scroll = page if isinstance(page, QScrollArea) else page.findChild(QScrollArea)
            self.assertEqual(scroll.horizontalScrollBar().maximum(), 0, dialog.pages.tabText(index))
            scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum())
            APP.processEvents()
            save = dialog.buttons.button(QDialogButtonBox.StandardButton.Save)
            self.assertTrue(save.isVisible())
            self.assertTrue(dialog.rect().contains(save.mapTo(dialog, save.rect().bottomRight())))

    def test_escape_discards_pending_choices(self):
        dialog = self.dialog()
        raw = self.config.path.read_bytes()
        dialog.show()
        dialog.font_size_buttons[16].click()
        QTest.keyClick(dialog, Qt.Key.Key_Escape)
        self.assertFalse(dialog.isVisible())
        self.assertEqual(dialog.result(), QDialog.DialogCode.Rejected)
        self.assertEqual(self.config.path.read_bytes(), raw)

    def test_restore_defaults_is_a_draft_until_save(self):
        dialog = self.dialog()
        raw = self.config.path.read_bytes()
        dialog.font_size_buttons[16].click()
        dialog.buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).click()
        self.assertEqual(dialog.values()['font_size'], DEFAULTS['font_size'])
        self.assertEqual(dialog.workspace_values(), dict(mode='docked', preset='free'))
        self.assertIn('Lưu', dialog.save_note.text())
        self.assertEqual(self.config.path.read_bytes(), raw)

    def test_polish_is_loaded_with_saved_custom_stylesheet(self):
        self.config.path.with_suffix('.qss').write_text('QLabel {color: @TEXT@;}', encoding='utf-8')
        source = load_theme('dark')
        self.assertIn('QLabel {color:', source)
        self.assertIn('QFrame#settingsCard', source)
        self.assertIn('border-radius: 6px', source)
        self.assertNotIn('@ACCENT@', source)

    def test_shared_settings_keeps_native_mac_window_flags(self):
        with patch.object(sys, 'platform', 'darwin'):
            dialog = self.dialog()
            self.assertFalse(dialog.windowFlags() & Qt.WindowType.FramelessWindowHint)
            self.assertFalse(dialog.windowFlags() & Qt.WindowType.CustomizeWindowHint)
            self.assertEqual(len(dialog.layout_buttons), 5)
            self.assertEqual(dialog.buttons.button(QDialogButtonBox.StandardButton.Save).text(), 'Lưu thay đổi')

    def test_floating_tools_overlay_a_full_width_editor_without_reserving_columns(self):
        window = self.window
        window.workspace.set_preset('legacy')
        window.resize(1366, 768)
        window.show()
        APP.processEvents()
        self.assertTrue(window.files_dock.isHidden())
        before = window.editor.width()
        self.assertGreater(before, window.centralWidget().width() * .97)
        window.input_box.setPlainText('keep stdin')
        window.show_panel('input')
        APP.processEvents()
        self.assertTrue(window.panels['input'].isFloating())
        self.assertGreaterEqual(window.panels['input'].width(), 540)
        self.assertEqual(window.editor.width(), before)
        self.assertEqual(window.input_box.toPlainText(), 'keep stdin')


if __name__ == '__main__':
    unittest.main(verbosity=2)
