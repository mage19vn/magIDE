"""Real Qt popup resizing, zoom isolation, keyboard routing and screen bounds."""
from pathlib import Path
import sys, unittest
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_m2 import APP, CORE, SLOT_ERRORS, wait_for
from PySide6.QtCore import QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QLineEdit, QPlainTextEdit, QSpinBox, QVBoxLayout, QScrollArea
from apps.desktop.window_controls import AppDialog, fit_window
from apps.desktop.main_window import MainWindow
from apps.desktop.statement_view import MarkdownView
from apps.desktop.dialogs import ToolchainDialog


class PopupTests(unittest.TestCase):
    def tearDown(self):
        APP.processEvents()
        self.assertFalse(SLOT_ERRORS, SLOT_ERRORS)

    def test_popup_layout_is_prepared_before_show_and_reused(self):
        dialog=AppDialog();layout=QVBoxLayout(dialog);edit=QLineEdit('keep draft');layout.addWidget(edit)
        dialog.ensurePolished()
        self.assertFalse(dialog.isVisible())
        self.assertIsNotNone(dialog.popup_controls)
        scroll=dialog.findChild(QScrollArea,'popupScrollArea')
        control=dialog.popup_controls
        for _ in range(3):
            dialog.show();APP.processEvents();dialog.hide()
            self.assertIs(dialog.popup_controls,control)
            self.assertEqual(dialog.findChildren(QScrollArea,'popupScrollArea'),[scroll])
            self.assertEqual(edit.text(),'keep draft')
        dialog.close()

    def test_form_field_named_size_does_not_break_initial_geometry(self):
        dialog=AppDialog();layout=QVBoxLayout(dialog)
        dialog.size=QSpinBox();layout.addWidget(dialog.size)
        dialog.ensurePolished();dialog.show();APP.processEvents()
        self.assertIsNotNone(dialog.popup_controls)
        self.assertTrue(dialog.screen().availableGeometry().contains(dialog.frameGeometry()))
        dialog.close()

    def test_dialog_fonts_reset_without_accumulation_or_parent_changes(self):
        parent=AppDialog(); parent.setWindowTitle('Parent')
        row=QVBoxLayout(parent); parent_label=QLabel('Parent text');row.addWidget(parent_label)
        dialog=AppDialog(parent);layout=QVBoxLayout(dialog)
        label=QLabel('Heading'); label.setStyleSheet('font-size: 13pt; color: #99e9dc;')
        edit=QLineEdit('Keep this text');layout.addWidget(label);layout.addWidget(edit)
        parent.show();dialog.show();APP.processEvents()
        initial=label.font().pointSizeF();parent_font=parent_label.font().pointSizeF()
        for value in (150,200,125,100,200,100):dialog.popup_controls.set_zoom(value);APP.processEvents()
        self.assertAlmostEqual(label.font().pointSizeF(),initial,delta=.1)
        self.assertEqual(label.styleSheet(),'font-size: 13pt; color: #99e9dc;')
        dialog.popup_controls.set_zoom(150);APP.processEvents()
        self.assertAlmostEqual(label.font().pointSizeF(),initial*1.5,delta=.2)
        self.assertEqual(parent_label.font().pointSizeF(),parent_font)
        self.assertEqual(edit.text(),'Keep this text')
        dialog.close();parent.close()

    def test_keyboard_zoom_targets_modal_popup_and_escape_restores(self):
        dialog=AppDialog();layout=QVBoxLayout(dialog);edit=QLineEdit('unchanged');layout.addWidget(edit)
        dialog.resize(600,400);dialog.show();edit.setFocus();APP.processEvents()
        QTest.keyClick(edit,Qt.Key.Key_Plus,Qt.KeyboardModifier.ControlModifier);APP.processEvents()
        self.assertEqual(dialog.popup_controls.percent,110)
        QTest.keyClick(edit,Qt.Key.Key_0,Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(dialog.popup_controls.percent,100)
        before=dialog.size();QTest.keyClick(edit,Qt.Key.Key_F11);APP.processEvents()
        self.assertTrue(dialog.isMaximized())
        QTest.keyClick(edit,Qt.Key.Key_Escape);APP.processEvents()
        self.assertFalse(dialog.isMaximized());self.assertTrue(dialog.isVisible())
        self.assertEqual(dialog.size(),before);self.assertEqual(edit.text(),'unchanged')
        dialog.close()

    def test_large_form_scrolls_inside_small_screen(self):
        dialog=AppDialog();layout=QVBoxLayout(dialog)
        for index in range(35):layout.addWidget(QLineEdit('Field '+str(index)))
        dialog.setMinimumSize(1200,1000);dialog.resize(1400,1200);dialog.show();APP.processEvents()
        area=QRect(0,0,640,480);fit_window(dialog,area);APP.processEvents()
        self.assertTrue(area.contains(dialog.frameGeometry()),dialog.frameGeometry())
        scroll=dialog.findChild(QScrollArea,'popupScrollArea')
        self.assertGreater(scroll.verticalScrollBar().maximum(),0)
        dialog.popup_controls.set_zoom(200);APP.processEvents()
        self.assertGreater(scroll.verticalScrollBar().maximum(),0)
        dialog.close()

    def test_rich_markdown_scales_and_resets(self):
        dialog=AppDialog();layout=QVBoxLayout(dialog);view=MarkdownView();layout.addWidget(view)
        view.show_markdown('# Heading\n\nSome readable content.');dialog.show();APP.processEvents()
        initial=view.text_size;original=view.toPlainText()
        dialog.popup_controls.set_zoom(200);self.assertEqual(view.text_size,initial*2)
        dialog.popup_controls.set_zoom(100);self.assertEqual(view.text_size,initial)
        self.assertEqual(view.toPlainText(),original);dialog.close()

    def test_all_floating_panels_maximize_restore_and_zoom_without_editor_changes(self):
        window=MainWindow(CORE,test_mode=True);window.show();wait_for(lambda:window.core.ready)
        try:
            editor_size=window.editor.font().pointSizeF()
            for key,dock in window.panels.items():
                window.toggle_panel(dock);APP.processEvents();control=dock.popup_controls
                before=dock.geometry();control.toggle_maximized();APP.processEvents()
                self.assertTrue(dock.isMaximized(),key)
                window.clamp_panels(include_window=False);self.assertTrue(dock.isMaximized(),key)
                control.toggle_maximized();APP.processEvents()
                self.assertFalse(dock.isMaximized(),key)
                self.assertEqual(dock.size(),before.size(),key)
                control.set_zoom(125);control.set_zoom(100);dock.hide()
            self.assertEqual(window.editor.font().pointSizeF(),editor_size)
        finally:window.close();window.deleteLater();APP.processEvents()

    def test_dynamic_chat_keeps_zoom_during_streaming(self):
        from apps.desktop.agent.widgets import ChatWindow
        from apps.desktop.agent.conversation import Bubble
        chat=ChatWindow();chat.show();APP.processEvents()
        try:
            bubble=Bubble(chat.messages.widget())
            entry=dict(who='Gam',text='## Heading\n\nHello **world**.\n\n```python\nprint(1)\n```')
            bubble.update_entry(entry);bubble.show();APP.processEvents()
            chat.popup_controls.set_zoom(150);APP.processEvents()
            self.assertEqual(bubble.popup_zoom,150)
            self.assertAlmostEqual(bubble.text.document().defaultFont().pointSizeF(),15,delta=.1)
            bubble.update_entry(dict(entry,text=entry['text']+'\nNew streamed text.'))
            self.assertAlmostEqual(bubble.text.document().defaultFont().pointSizeF(),15,delta=.1)
            self.assertIn('New streamed text.',bubble.text.toPlainText())
            chat.popup_controls.set_zoom(100);APP.processEvents()
            self.assertAlmostEqual(bubble.text.document().defaultFont().pointSizeF(),10,delta=.1)
        finally:chat.close()

    def test_new_widgets_inherit_zoom_once(self):
        dialog=AppDialog();layout=QVBoxLayout(dialog);label=QLabel('Existing');layout.addWidget(label)
        dialog.show();APP.processEvents();base=label.font().pointSizeF()
        dialog.popup_controls.set_zoom(150)
        added=QLabel('New');layout.addWidget(added);added.show();APP.processEvents()
        self.assertAlmostEqual(added.font().pointSizeF(),base*1.5,delta=.2)
        dialog.popup_controls.set_zoom(100);APP.processEvents()
        self.assertAlmostEqual(added.font().pointSizeF(),base,delta=.2);dialog.close()

    def test_run_workbench_float_header_and_restore(self):
        window=MainWindow(CORE,test_mode=True);window.show();wait_for(lambda:window.core.ready)
        try:
            window.workspace.set_preset('code')
            window.workspace.toggle_float();APP.processEvents()
            dock=window.workspace.run_dock
            self.assertTrue(dock.isFloating())
            self.assertIsNotNone(dock.titleBarWidget().findChild(type(dock.popup_controls.zoom_button),'popupZoom'))
            before=dock.size();dock.popup_controls.toggle_maximized();APP.processEvents()
            self.assertTrue(dock.isMaximized())
            dock.popup_controls.toggle_maximized();APP.processEvents()
            self.assertEqual(dock.size(),before)
            window.workspace.toggle_float();APP.processEvents()
            self.assertFalse(dock.isFloating())
            self.assertEqual(dock.titleBarWidget().height(),0)
        finally:window.close();window.deleteLater();APP.processEvents()

    def test_ctrl_wheel_and_fixed_height_text_preserve_contents(self):
        dialog=AppDialog();layout=QVBoxLayout(dialog);edit=QPlainTextEdit('line 1\nline 2')
        edit.setFixedHeight(80);layout.addWidget(edit);dialog.show();APP.processEvents()
        event=QWheelEvent(QPointF(5,5),QPointF(edit.mapToGlobal(QPoint(5,5))),QPoint(),QPoint(0,120),
                          Qt.MouseButton.NoButton,Qt.KeyboardModifier.ControlModifier,Qt.ScrollPhase.ScrollUpdate,False)
        APP.sendEvent(edit.viewport(),event)
        self.assertEqual(dialog.popup_controls.percent,110)
        dialog.popup_controls.set_zoom(200);APP.processEvents();self.assertEqual(edit.height(),160)
        dialog.popup_controls.set_zoom(100);self.assertEqual(edit.height(),80)
        self.assertEqual(edit.toPlainText(),'line 1\nline 2');dialog.close()

    def test_existing_dialog_has_window_buttons_and_zoom(self):
        dialog=ToolchainDialog(dict(cpp='g++',python=sys.executable,gdb='gdb'))
        dialog.show();APP.processEvents()
        self.assertTrue(dialog.windowFlags() & Qt.WindowType.WindowMinimizeButtonHint)
        self.assertFalse(dialog.windowFlags() & Qt.WindowType.WindowMaximizeButtonHint)
        self.assertIsNone(dialog.findChild(type(dialog.popup_controls.zoom_button), "popupMaximize"))
        self.assertIsNotNone(dialog.popup_controls)
        self.assertTrue(dialog.isSizeGripEnabled());dialog.close()

    def test_text_panel_copy_clear_undo_and_wrap_preserve_document(self):
        from apps.desktop.panel_widgets import TextPanel
        from PySide6.QtWidgets import QApplication
        edit = QPlainTextEdit('1 2 3\n4 5 6')
        panel = TextPanel(edit, editable=True)
        panel.show(); APP.processEvents()
        try:
            original = edit.toPlainText()
            document = edit.document()
            panel.copy_button.click()
            self.assertEqual(QApplication.clipboard().text(), original)
            self.assertEqual(edit.toPlainText(), original)
            panel.clear_button.click()
            self.assertEqual(edit.toPlainText(), '')
            self.assertFalse(panel.copy_button.isEnabled())
            edit.undo()
            self.assertEqual(edit.toPlainText(), original)
            self.assertIs(edit.document(), document)
            self.assertEqual(panel.counter.text(), '2 dòng')
        finally:
            panel.close()
        output = QPlainTextEdit('a long result' * 40)
        output.setReadOnly(True)
        output.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        panel = TextPanel(output)
        original = output.toPlainText()
        panel.wrap_button.click()
        self.assertEqual(output.lineWrapMode(), QPlainTextEdit.LineWrapMode.WidgetWidth)
        panel.wrap_button.click()
        self.assertEqual(output.lineWrapMode(), QPlainTextEdit.LineWrapMode.NoWrap)
        self.assertEqual(output.toPlainText(), original)
        panel.close()

    def test_panel_header_size_hide_reopen_and_narrow_layout(self):
        from PySide6.QtWidgets import QToolButton
        from apps.desktop.panel_widgets import PanelHeader
        window = MainWindow(CORE, test_mode=True)
        window.show(); wait_for(lambda: window.core.ready)
        try:
            window.input_box.setPlainText('keep stdin')
            window.show_panel('input'); APP.processEvents()
            dock = window.panels['input']
            header = dock.titleBarWidget()
            self.assertIsInstance(header, PanelHeader)
            self.assertIsNone(dock.findChild(QToolButton, 'popupMaximize'))
            self.assertTrue(all(button.accessibleName() for button in header.findChildren(QToolButton)))
            header.size_actions[1].trigger(); APP.processEvents()
            self.assertFalse(dock.isMaximized())
            self.assertEqual(window.input_box.toPlainText(), 'keep stdin')
            dock.resize(340, 300); APP.processEvents()
            self.assertTrue(header.caption.isHidden())
            button_size = window.input_surface.copy_button.size()
            dock.popup_controls.set_zoom(200); APP.processEvents()
            self.assertEqual(window.input_surface.copy_button.size(), button_size)
            self.assertTrue(dock.rect().contains(window.input_surface.copy_button.mapTo(dock, QPoint(0, 0))))
            dock.popup_controls.set_zoom(100); APP.processEvents()
            QTest.mouseDClick(header, Qt.MouseButton.LeftButton); APP.processEvents()
            self.assertFalse(dock.isMaximized())
            header.compact.click(); APP.processEvents()
            self.assertTrue(dock.isHidden())
            window.show_panel('input'); APP.processEvents()
            self.assertEqual(window.input_box.toPlainText(), 'keep stdin')
            window.workspace.set_preset('code')
            window.workspace.set_preset('legacy')
            self.assertIs(window.input_surface.editor, window.input_box)
            self.assertEqual(window.input_box.toPlainText(), 'keep stdin')
        finally:
            window.close(); window.deleteLater(); APP.processEvents()


if __name__=='__main__':unittest.main(verbosity=2)
