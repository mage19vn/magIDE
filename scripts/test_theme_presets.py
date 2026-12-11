"""Theme samples, isolated previews, manual JSON coexistence and embedded AI guide."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_m2 import APP, ROOT, SLOT_ERRORS
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QDialog
from apps.desktop import ui_config as module
from apps.desktop.ui_config import UIConfig, apply_ui, initialize_ui
from apps.desktop.theme import apply_theme, load_theme
from apps.desktop.theme_tokens import colors, theme_name
from apps.desktop.theme_presets import import_preset, load_presets, parse_preset, read_preset, user_presets_folder
from apps.desktop.editor_dialogs import EditorSettingsDialog
from apps.desktop.main_window import MainWindow
from apps.desktop.preferences import DEFAULTS


def contrast(a, b):
    def luminance(value):
        rgb = [int(value[i:i+2], 16)/255 for i in (1, 3, 5)]
        linear = [c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4 for c in rgb]
        return sum(a*b for a, b in zip(linear, (.2126, .7152, .0722)))
    x, y = sorted((luminance(a), luminance(b)))
    return (y+.05)/(x+.05)


class ThemePresetTests(unittest.TestCase):
    def setUp(self):
        SLOT_ERRORS.clear()
        self.previous = module._config
        module._config = UIConfig()
        self.config = module._config
        self.temp = tempfile.TemporaryDirectory()
        # CI may expose TEMP through an 8.3 alias; compare the same canonical
        # destination used by UIConfig.load(), including inside failure mocks.
        self.path = Path(self.temp.name).resolve()/'ui.json'
        self.path.write_text('{}', encoding='utf-8')
        self.config.load(self.path)
        apply_ui(APP)
        apply_theme(APP, 'dark')
        self.widgets = []

    def tearDown(self):
        for widget in reversed(self.widgets):
            widget.close()
            widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        APP.processEvents()
        module._config = self.previous
        apply_ui(APP)
        apply_theme(APP, 'dark')
        self.temp.cleanup()
        self.assertFalse(SLOT_ERRORS, SLOT_ERRORS)

    def presets(self):
        presets, errors = load_presets(self.config)
        self.assertFalse(errors, errors)
        return presets

    def window(self):
        window = MainWindow(Path('missing-test-core'), test_mode=True)
        self.widgets.append(window)
        window.show()
        APP.processEvents()
        return window

    def dialog(self, window=None):
        dialog = EditorSettingsDialog(window.preferences if window else DEFAULTS, window)
        self.widgets.append(dialog)
        return dialog

    def test_builtin_samples_validate_and_have_readable_contrast(self):
        presets = self.presets()
        self.assertEqual(len(presets), 5)
        for preset in presets:
            data = preset.preview(self.config.data)
            tokens = data['themes'][data['appearance']['theme']]
            self.assertGreaterEqual(contrast(tokens['text'], tokens['bg']), 4.5, preset.name)
            self.assertGreaterEqual(contrast(tokens['muted'], tokens['surface']), 4.5, preset.name)
            self.assertGreaterEqual(contrast(tokens['text'], tokens['selection']), 4.5, preset.name)
            for key in ('keyword', 'number', 'comment', 'string', 'success', 'warning', 'error',
                        'type', 'function', 'builtin', 'constant', 'variable', 'operator',
                        'bracket', 'preprocessor', 'decorator', 'namespace'):
                self.assertGreaterEqual(contrast(tokens[key], tokens['bg']), 4.5, (preset.name, key))

    def test_preview_and_cancel_never_change_live_config_or_editor(self):
        window = self.window()
        window.editor.insertPlainText('student source')
        editor = window.editor
        before, raw, active = deepcopy(self.config.data), self.path.read_bytes(), theme_name()
        dialog = self.dialog(window)
        dialog.theme_page.refresh_samples('paper')
        dialog.pages.setCurrentWidget(dialog.theme_page)
        dialog.show()
        APP.processEvents()
        self.assertEqual(dialog.theme_page.preview.tokens['bg'], '#faf6ed')
        self.assertEqual(self.config.data, before)
        self.assertEqual(theme_name(), active)
        self.assertEqual(self.path.read_bytes(), raw)
        dialog.reject()
        self.assertIs(window.editor, editor)
        self.assertEqual(editor.toPlainText(), 'student source')
        editor.undo()
        self.assertEqual(editor.toPlainText(), '')

    def test_write_patch_rebases_manual_edits_and_keeps_other_groups(self):
        source = {'appearance': {'font_size': 12}, 'workspace': {'mode': 'floating'},
                  'themes': {'light': {'bg': '#ffffee'}}, 'icons': {'copy': 'custom.svg'},
                  'widgets': [{'selector': {'name': 'popupPanelTitle'}, 'properties': {'toolTip': 'mine'}}]}
        self.path.write_text(json.dumps(source), encoding='utf-8')
        self.config.load(self.path)
        source['appearance']['font_size'] = 15  # Changed while the settings dialog was open.
        self.path.write_text(json.dumps(source), encoding='utf-8')
        qss = self.path.with_suffix('.qss')
        qss.write_text('QLabel { color: @TEXT@; }', encoding='utf-8')
        preset = next(p for p in self.presets() if p.identifier == 'ocean')
        self.config.write_patch(preset.patch)
        saved = json.loads(self.path.read_text(encoding='utf-8'))
        self.assertEqual(saved['appearance']['font_size'], 15)
        for key in ('workspace', 'icons', 'widgets'): self.assertEqual(saved[key], source[key])
        self.assertEqual(saved['themes']['light']['bg'], '#ffffee')
        self.assertEqual(saved['themes']['dark']['bg'], '#14212b')
        self.assertNotIn('values', saved)
        self.assertEqual(qss.read_text(), 'QLabel { color: @TEXT@; }')
        self.assertEqual(json.loads(self.path.with_name('ui.json.bak').read_text()), source)

    def test_bad_json_or_failed_commit_keeps_file_and_live_config(self):
        before = deepcopy(self.config.data)
        preset = self.presets()[2]
        self.path.write_text('{broken', encoding='utf-8')
        with self.assertRaises(ValueError): self.config.write_patch(preset.patch)
        self.assertEqual(self.path.read_text(), '{broken')
        self.path.write_text('{}', encoding='utf-8')
        real_replace = module.os.replace
        def fail(source, destination):
            if Path(destination) == self.path: raise OSError('disk full')
            return real_replace(source, destination)
        with patch.object(module.os, 'replace', side_effect=fail):
            with self.assertRaises(OSError): self.config.write_patch(preset.patch)
        self.assertEqual(self.path.read_text(), '{}')
        self.assertEqual(self.config.data, before)
        self.assertEqual(list(self.path.parent.glob('*.tmp')), [])

    def test_concurrent_manual_change_is_not_overwritten(self):
        writer = UIConfig._write_json
        edited = {'appearance': {'font_size': 19}}
        def race(path, data, **options):
            if Path(path) == self.path:
                self.path.write_text(json.dumps(edited), encoding='utf-8')
            return writer(path, data, **options)
        with patch.object(UIConfig, '_write_json', side_effect=race):
            with self.assertRaises(OSError): self.config.write_patch(self.presets()[2].patch)
        self.assertEqual(json.loads(self.path.read_text()), edited)

    def test_imported_plain_config_is_persistent_and_has_embedded_guide(self):
        source = Path(self.temp.name)/'incoming.json'
        data = {'_preset': {'id': '../../unsafe', 'name': 'My palette'},
                'appearance': {'theme': 'dark'}, 'themes': {'dark': {'accent': '#aabbcc'}}}
        source.write_text(json.dumps(data), encoding='utf-8')
        preset = import_preset(source, self.config)
        folder = user_presets_folder(self.config)
        files = list(folder.glob('*.json'))
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].parent, folder)
        self.assertIn('_ai_guide', json.loads(files[0].read_text(encoding='utf-8')))
        self.assertEqual(json.loads(source.read_text()), data)
        loaded = next(p for p in self.presets() if p.identifier == preset.identifier)
        self.assertEqual(loaded.preview(self.config.data)['themes']['dark']['accent'], '#aabbcc')

    def test_invalid_sample_is_rejected_before_writing_library(self):
        path = Path(self.temp.name)/'invalid.json'
        for data in ({'appearance': {'theme': 'ocean'}}, {'themes': {'dark': {'bg': 'red'}}}, {'unknown': 1}):
            path.write_text(json.dumps(data), encoding='utf-8')
            with self.assertRaises(ValueError): import_preset(path, self.config)
        self.assertFalse(user_presets_folder(self.config).exists())

    def test_existing_config_gets_guide_without_changing_manual_values(self):
        source = {'appearance': {'font_size': 14}, 'labels': {'Input': 'Custom input'}}
        self.path.write_text(json.dumps(source), encoding='utf-8')
        initialize_ui(APP, self.path)
        saved = json.loads(self.path.read_text(encoding='utf-8'))
        guide = saved.pop('_ai_guide')
        saved.pop('version')
        self.assertEqual(saved, source)
        self.assertGreater(len(json.dumps(guide, ensure_ascii=False)), 10000)
        self.assertIn('workflow', guide)
        self.assertIn('workspace', guide)
        self.assertIn('stylesheet_files', guide)
        raw = self.path.read_bytes()
        self.config.ensure_ai_guide()
        self.assertEqual(raw, self.path.read_bytes())

    def test_save_selection_applies_palette_without_changing_document(self):
        window = self.window()
        window.editor.insertPlainText('keep this source')
        editor = window.editor
        dialog = self.dialog(window)
        dialog.theme_page.refresh_samples('paper')
        with patch('apps.desktop.main_window.EditorSettingsDialog', return_value=dialog), \
                patch.object(dialog, 'exec', return_value=QDialog.DialogCode.Accepted):
            window.configure_editor()
        self.assertEqual(theme_name(), 'light')
        self.assertEqual(colors()['bg'], '#faf6ed')
        self.assertIn('close-light.svg', load_theme())
        self.assertIs(window.editor, editor)
        self.assertEqual(editor.toPlainText(), 'keep this source')
        editor.undo()
        self.assertEqual(editor.toPlainText(), '')
        self.assertEqual(json.loads(self.path.read_text(encoding='utf-8'))['appearance']['theme'], 'light')

    def test_sample_layout_is_not_overridden_by_unchanged_dialog_layout(self):
        window = self.window()
        dialog = self.dialog(window)
        sample = parse_preset({'workspace': {'mode': 'docked', 'preset': 'sublime'}})
        dialog.theme_page.presets.append(sample)
        dialog.theme_page.choice.addItem(sample.name)
        dialog.theme_page.choice.setCurrentIndex(len(dialog.theme_page.presets))
        with patch('apps.desktop.main_window.EditorSettingsDialog', return_value=dialog), \
                patch.object(dialog, 'exec', return_value=QDialog.DialogCode.Accepted):
            window.configure_editor()
        self.assertEqual(window.workspace.preset, 'sublime')

    def test_copy_prompt_and_example_config(self):
        dialog = self.dialog()
        dialog.theme_page.copy_guide()
        guide = json.loads(APP.clipboard().text())
        self.assertEqual(guide, self.config.defaults['_ai_guide'])
        sample = read_preset(ROOT/'config/ui.theme.example.json')
        self.assertEqual(sample.patch['_ai_guide'], guide)

    def test_explicit_layout_choice_wins_over_template_layout(self):
        window = self.window()
        dialog = self.dialog(window)
        sample = parse_preset({'workspace': {'mode': 'docked', 'preset': 'sublime',
                                            'split': {'code_percent': 72}}})
        dialog.theme_page.presets.append(sample)
        dialog.theme_page.choice.addItem(sample.name)
        dialog.theme_page.choice.setCurrentIndex(len(dialog.theme_page.presets))
        dialog.docked_layout.setChecked(True)
        dialog.docked_preset.setCurrentIndex(dialog.docked_preset.findData('free'))
        with patch('apps.desktop.main_window.EditorSettingsDialog', return_value=dialog), \
                patch.object(dialog, 'exec', return_value=QDialog.DialogCode.Accepted):
            window.configure_editor()
        self.assertEqual(window.workspace.preset, 'free')
        saved = json.loads(self.path.read_text(encoding='utf-8'))
        self.assertEqual(saved['workspace']['preset'], 'free')
        self.assertEqual(saved['workspace']['split']['code_percent'], 72)


if __name__ == '__main__':
    unittest.main(verbosity=2)
