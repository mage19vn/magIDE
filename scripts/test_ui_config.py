"""Configuration compatibility, failure recovery and real Qt overrides."""
import ast
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
import os
import subprocess
import sys

from test_m2 import APP, CORE, ROOT, SLOT_ERRORS, wait_for
from PySide6.QtCore import QCoreApplication, QEvent, QSize, Qt
from PySide6.QtGui import QAction, QPixmap
from PySide6.QtWidgets import QLabel, QLineEdit, QVBoxLayout, QWidget
from apps.desktop import ui_config as module
from apps.desktop.ui_config import UIConfig, apply_ui, initialize_ui, ui_format
from apps.desktop.window_controls import AppDialog
from apps.desktop.theme import apply_theme
from apps.desktop.theme_tokens import colors


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.original = module._config
        module._config = UIConfig()
        self.config = module._config
        self.folder = tempfile.TemporaryDirectory(prefix='magide-ui-config-')
        self.path = Path(self.folder.name)/'ui.json'
        self.widgets = []

    def tearDown(self):
        for widget in self.widgets:
            widget.close(); widget.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
        APP.processEvents()
        module._config = self.original or UIConfig()
        apply_ui(APP); apply_theme(APP,'dark')
        APP._ui_config_rules.apply_all()
        self.folder.cleanup()
        self.assertFalse(SLOT_ERRORS,SLOT_ERRORS)

    def write(self, data):
        self.path.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
        return self.config.load(self.path)

    def test_full_export_round_trips_all_defaults(self):
        self.config.export(self.path)
        self.assertTrue(self.config.load(self.path))
        self.assertEqual(self.config.data,self.config.defaults)
        self.assertEqual(self.config.errors,[])

    def test_hiding_system_buttons_preserves_custom_window_chrome(self):
        flags=module.ui_window_flags(Qt.WindowType.Tool,'online')
        self.assertTrue(flags & Qt.WindowType.CustomizeWindowHint)
        self.assertFalse(flags & Qt.WindowType.WindowCloseButtonHint)
        self.assertFalse(flags & Qt.WindowType.WindowSystemMenuHint)
        self.assertEqual(flags & Qt.WindowType.WindowType_Mask,Qt.WindowType.Tool)

    def test_bad_json_does_not_overwrite_file_or_live_settings(self):
        self.write({'appearance':{'font_size':14}})
        original=deepcopy(self.config.data)
        self.path.write_text('{ broken config',encoding='utf-8')
        self.assertFalse(self.config.load(self.path))
        self.assertEqual(self.config.data,original)
        self.assertEqual(self.path.read_text(),'{ broken config')

    def test_invalid_values_fall_back_individually(self):
        key='panel_widgets.PanelHeader.__init__.setContentsMargins.1.0'
        self.write({'appearance':{'font_size':False,'theme':'unknown'},'editor_font':{'size':999},
                    'motion':{'popup_duration_ms':-50},'themes':{'dark':{'bg':'invalid','accent':'#123456'}},
                    'values':{key:'huge'},'widgets':'not a list'})
        self.assertEqual(self.config.data['themes']['dark']['accent'],'#123456')
        self.assertEqual(self.config.data['appearance']['font_size'],10)
        self.assertEqual(self.config.data['values'][key],self.config.defaults['values'][key])
        self.assertGreaterEqual(len(self.config.errors),6)

    def test_new_profile_creates_editable_json_and_qss(self):
        config=initialize_ui(APP,self.path)
        self.assertTrue(self.path.is_file());self.assertTrue(self.path.with_suffix('.qss').is_file())
        self.assertEqual(config.errors,[])
        self.path.with_suffix('.qss').write_text('QLabel { color: @ACCENT@; }',encoding='utf-8')
        self.assertIn('@ACCENT@',config.stylesheet())

    def test_lazy_dialog_rules_and_reload_restore_original_geometry_and_font(self):
        self.write({'widgets':[{'selector':{'class':'QLabel','name':'customCaption'},
                    'properties':{'text':'Configured','minimumSize':[90,25],
                    'font':{'family':'Consolas','size':16},'alignment':'AlignRight|AlignVCenter'}},
                    {'selector':{'name':'customDialog'},'layout':{'margins':[2,3,4,5],'spacing':2}}]})
        apply_ui(APP)
        dialog=AppDialog();dialog.setObjectName('customDialog');self.widgets.append(dialog)
        layout=QVBoxLayout(dialog);label=QLabel('Original');label.setObjectName('customCaption');layout.addWidget(label)
        original=label.font().pointSizeF()
        dialog.show();APP.processEvents()
        self.assertEqual(label.text(),'Configured')
        self.assertEqual(label.minimumSize(),QSize(90,25))
        self.assertEqual(label.font().pointSizeF(),16)
        self.assertTrue(label.alignment() & Qt.AlignmentFlag.AlignRight)
        self.write({});apply_ui(APP)
        self.assertEqual(label.text(),'Original')
        self.assertEqual(label.font().pointSizeF(),original)
        self.assertEqual(label.minimumSize(),QSize(0,0))

    def test_action_rules_and_bad_properties_do_not_break_widget_creation(self):
        self.write({'widgets':[{'selector':{'class':'QAction','name':'customAction'},'properties':{'text':'Run now'}},
                  {'selector':{'class':'QLabel'},'properties':{'font':{'size':'bad'},'imaginary':12}}]})
        apply_ui(APP)
        widget=QWidget();self.widgets.append(widget)
        action=QAction('Run',widget);action.setObjectName('customAction');widget.addAction(action)
        label=QLabel('Label',widget);widget.show();APP.processEvents()
        self.assertEqual(action.text(),'Run now')
        self.assertEqual(label.text(),'Label')
        self.assertTrue(any('Unknown Qt property' in message for message in self.config.errors))

    def test_caption_overrides_do_not_change_editor_data(self):
        self.write({'labels':{'Input':'My input'},'editor_font':{'family':'Consolas','size':18}})
        self.assertEqual(module.ui_text('Input'),'My input')
        field=QLineEdit();self.widgets.append(field)
        field.setText(module.ui_caption(field,'Input'))
        label=QLabel();self.widgets.append(label)
        label.setText(module.ui_caption(label,'Input'))
        self.assertEqual(field.text(),'Input')
        self.assertEqual(label.text(),'My input')
        from apps.desktop.editor import CodeEditor
        editor=CodeEditor();self.widgets.append(editor);editor.apply_preferences({})
        editor.setPlainText('Input\nprint(1)')
        self.assertEqual(editor.toPlainText(),'Input\nprint(1)')
        self.assertEqual(editor.font().pointSizeF(),18)

    def test_palette_and_relative_icon_override(self):
        self.write({'themes':{'dark':{'bg':'#102030'}},'icons':{'copy':'copy.png'}})
        image=QPixmap(8,8);image.fill(Qt.GlobalColor.red);image.save(str(self.path.parent/'copy.png'))
        apply_theme(APP,'dark')
        self.assertEqual(colors()['bg'],'#102030')
        self.assertTrue(self.config.icon_path('copy').samefile(self.path.parent/'copy.png'))
        from apps.desktop.icons import icon
        self.assertFalse(icon('copy').isNull())

    def test_bad_style_template_uses_default_without_evaluating_fields(self):
        key='agent.widgets.stylesheet.1'
        self.write({'values':{key:'{v0.__class__}'}})
        values={'v'+str(i):'#123456' for i in range(11)}
        result=ui_format(key,**values)
        self.assertIn('#123456',result)
        self.assertNotIn('__class__',result)
        self.assertTrue(self.config.errors)

    def test_all_source_references_exist_in_defaults(self):
        for path in (ROOT/'apps/desktop').rglob('*.py'):
            tree=ast.parse(path.read_text(encoding='utf-8-sig'))
            for node in ast.walk(tree):
                if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id in ('ui_value','ui_format') and node.args and isinstance(node.args[0],ast.Constant):
                    self.assertIn(node.args[0].value,self.config.defaults['values'],str(path))

    def test_main_window_reload_keeps_unsaved_code_and_last_valid_config(self):
        from apps.desktop.main_window import MainWindow
        self.write({'appearance':{'theme':'light'},'widgets':[{'selector':{'name':'popupZoom'},'properties':{'toolTip':'Custom zoom'}}]})
        apply_ui(APP)
        window=MainWindow(CORE,test_mode=True);self.widgets.append(window)
        window.show();wait_for(lambda:window.core.ready)
        window.editor.setPlainText('unsaved code')
        self.assertTrue(window.reload_ui_config())
        self.assertEqual(window.editor.toPlainText(),'unsaved code')
        self.assertEqual(window.panels['input'].popup_controls.zoom_button.toolTip(),'Custom zoom')
        self.path.write_text('broken',encoding='utf-8')
        self.assertFalse(window.reload_ui_config())
        self.assertEqual(window.editor.toPlainText(),'unsaved code')

    def test_cli_export_and_startup_with_custom_config(self):
        result=subprocess.run([sys.executable,'-B',str(ROOT/'run.py'),'--export-ui-config',str(self.path)],
                              cwd=ROOT,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=15)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertTrue(self.path.with_suffix('.qss').is_file())
        self.assertTrue(self.path.with_suffix('.blockly.css').is_file())
        self.write({'appearance':{'theme':'light','font_size':11},'labels':{'Input':'Configured input'},'motion':{'enabled':False}})
        report=self.path.parent/'smoke.json'
        env=dict(os.environ,QT_QPA_PLATFORM='offscreen')
        result=subprocess.run([sys.executable,'-B',str(ROOT/'run.py'),'--ui-config',str(self.path),
                               '--ui-smoke','--core',str(CORE),'--smoke-report',str(report)],
                              cwd=ROOT,env=env,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=30)
        self.assertEqual(result.returncode,0,result.stderr)
        result=json.loads(report.read_text(encoding='utf-8'))
        self.assertEqual(result['status'],'ok')
        self.assertEqual(result['ui']['theme'],'light')
        self.assertEqual(result['ui']['font_size'],11)
        self.assertEqual(result['ui']['input_title'],'Configured input')


if __name__=='__main__':
    unittest.main(verbosity=2)
