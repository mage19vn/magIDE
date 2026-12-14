"""Shared window sizing and independent content zoom for application popups."""
from .ui_config import ui_caption, ui_text, ui_value
import os

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPropertyAnimation, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QDockWidget, QFrame, QHBoxLayout, QLabel, QMenu,
    QPlainTextEdit, QScrollArea, QTextEdit, QToolButton, QVBoxLayout, QWidget,
)


def fit_window(window, area=None):
    if window.isMaximized() or window.isMinimized():
        return
    screen = QApplication.screenAt(window.frameGeometry().center()) or window.screen()
    if area is None:
        if screen is None:
            return
        area = screen.availableGeometry()
    from .ui_config import ui_config
    margin = ui_config().data['popup']['screen_margin']
    bounds = area.adjusted(margin, margin, -margin, -margin)
    # Some forms use `size` for a field (QSpinBox); call QWidget explicitly.
    extra = window.frameGeometry().size() - QWidget.size(window)
    maximum = (bounds.size() - extra).expandedTo(QSize(ui_value('window_controls.fit_window.QSize.1.0'), ui_value('window_controls.fit_window.QSize.1.1')))
    window.setMinimumSize(window.minimumSize().boundedTo(maximum))
    window.resize(QWidget.size(window).boundedTo(maximum))
    frame = window.frameGeometry()
    QWidget.move(window, max(bounds.left(), min(frame.left(), bounds.right() - frame.width() + 1)),
                max(bounds.top(), min(frame.top(), bounds.bottom() - frame.height() + 1)))


def fade_in(window, duration=None):
    """Short opacity ramp so popups appear without a hard pop; skipped for tests/automation."""
    app = QApplication.instance()
    if duration is None:
        from .ui_config import ui_config
        duration = ui_config().data['motion']['popup_duration_ms']
    if (app is None or app.property('popupAnimations') is False or window.isMaximized()
            or app.platformName() in ('offscreen', 'minimal') or os.environ.get('MAGIDE_NO_ANIMATIONS')):
        return
    previous = getattr(window, '_popup_fade', None)
    if previous is not None:
        previous.stop()
        previous.deleteLater()
    window.setWindowOpacity(0.0)
    animation = QPropertyAnimation(window, b'windowOpacity', window)
    animation.setDuration(duration)
    animation.setStartValue(0.0)
    animation.setEndValue(1.0)
    animation.setEasingCurve(QEasingCurve.Type.OutCubic)
    animation.finished.connect(lambda: window.setWindowOpacity(1.0))
    window._popup_fade = animation
    animation.start()


class PopupControls(QObject):
    """Keep zoom local to its owning popup, including nested modal dialogs."""
    def __init__(self, host, content=None):
        super().__init__(host)
        self.host = host
        self.content = content or host
        self.percent = 100
        self.normal_geometry = None
        self._changing_state = False
        self.zoom_button = None
        host.popup_controls = self
        app = QApplication.instance()
        if not hasattr(app, '_popup_events'):
            app._popup_events = PopupEvents(app)
            app.installEventFilter(app._popup_events)

    def add_buttons(self, layout):
        self.zoom_button = QToolButton(self.host)
        self.zoom_button.setObjectName('popupZoom')
        self.zoom_button.setFont(QApplication.font())
        self.zoom_button.setText(ui_caption(self.zoom_button, ui_value('window_controls.PopupControls.add_buttons.setText.1.0')))
        self.zoom_button.setAccessibleName(ui_text(ui_value('window_controls.PopupControls.add_buttons.setAccessibleName.1.0')))
        self.zoom_button.setToolTip(ui_text(ui_value('window_controls.PopupControls.add_buttons.setToolTip.1.0')))
        self.zoom_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(ui_text(self.zoom_button))
        for label, value in [('Phóng to', 10), ('Thu nhỏ', -10), ('Cỡ mặc định · 100%', 0)]:
            action = menu.addAction(ui_text(label))
            action.triggered.connect(lambda checked=False, step=value: self.set_zoom(100 if step == 0 else self.percent + step))
        menu.addSeparator()
        for value in (75, 100, 125, 150, 175, 200):
            action = menu.addAction(ui_text(str(value) + '%'))
            action.triggered.connect(lambda checked=False, value=value: self.set_zoom(value))
        self.zoom_button.setMenu(menu)
        if layout is not None:
            layout.addWidget(self.zoom_button)
        self.zoom_button.setProperty('popupChrome', True)
        self.zoom_button.setFixedSize(ui_value('window_controls.PopupControls.add_buttons.setFixedSize.1.0'), ui_value('window_controls.PopupControls.add_buttons.setFixedSize.1.1'))

    def resize_window(self, width, height):
        """Choose a comfortable size without entering maximized/full-screen state."""
        if self.host.isMaximized():
            self.host.setProperty("popupRedock", False)
            self.toggle_maximized()
        self.host.resize(width, height)
        fit_window(self.host)

    def toggle_maximized(self):
        self._changing_state = True
        try:
            if self.host.isMaximized():
                self.host.showNormal()
                if self.normal_geometry is not None:
                    self.host.setGeometry(self.normal_geometry)
                fit_window(self.host)
            else:
                self.normal_geometry = QRect(self.host.geometry())
                if isinstance(self.host, QDockWidget) and not self.host.isFloating():
                    self.host.setFloating(True)
                    self.host.setProperty('popupRedock', True)
                self.host.showMaximized()
            if not self.host.isMaximized() and self.host.property('popupRedock'):
                self.host.setProperty('popupRedock', False)
                self.host.setFloating(False)
        finally:
            self._changing_state = False

    def set_zoom(self, percent):
        percent = max(75, min(200, int(percent)))
        self.percent = percent
        if self.zoom_button is not None:
            self.zoom_button.setText(ui_caption(self.zoom_button, str(percent) + '%'))
        self.apply_zoom(self.content)
        callback = getattr(self.host, 'popup_zoom_changed', None)
        if callback is not None:
            callback(percent)

    def apply_zoom(self, root):
        widgets = [root, *root.findChildren(QWidget)]
        # Snapshot every font before changing an ancestor's inherited font.
        for widget in widgets:
            if widget.window() is self.host.window() and widget.property('_popupBaseFont') is None:
                base_font = QFont(widget.font())
                parent = widget.parentWidget()
                inherited_zoom = parent.property('_popupAppliedZoom') if parent is not None else None
                if (inherited_zoom and not widget.testAttribute(Qt.WidgetAttribute.WA_SetFont)
                        and base_font.pointSizeF() > 0
                        and abs(base_font.pointSizeF() - parent.font().pointSizeF()) < .01):
                    base_font.setPointSizeF(base_font.pointSizeF() * 100 / inherited_zoom)
                widget.setProperty('_popupBaseFont', base_font)
                widget.setProperty('_popupBaseStyle', widget.styleSheet())
                if isinstance(widget, (QPlainTextEdit, QTextEdit)) and widget.minimumHeight() == widget.maximumHeight():
                    widget.setProperty('_popupFixedHeight', widget.height())
        for widget in widgets:
            if widget.window() is not self.host.window():
                continue
            # Chrome keeps its normal size so reset stays reachable at every zoom.
            if widget.property('popupChrome') or widget is self.zoom_button:
                continue
            if widget.property('_popupAppliedZoom') == self.percent:
                continue
            if widget.property('_popupBaseFont') is None:
                font = QFont(widget.font())
                widget.setProperty('_popupBaseFont', font)
                widget.setProperty('_popupBaseStyle', widget.styleSheet())
            if hasattr(widget, 'set_content_zoom'):
                widget.set_content_zoom(self.percent)
            font = QFont(widget.property('_popupBaseFont'))
            size = font.pointSizeF()
            if size <= 0:
                size = max(1, font.pixelSize()) * 72 / widget.logicalDpiY()
            font.setPointSizeF(size * self.percent / 100)
            if hasattr(widget, 'set_text_size') and hasattr(widget, 'text_size'):
                base = widget.property('_popupMarkdownSize')
                if base is None:
                    base = widget.text_size
                    widget.setProperty('_popupMarkdownSize', base)
                widget.set_text_size(round(base * self.percent / 100))
            elif widget.inherits('QWebEngineView'):
                widget.setZoomFactor(self.percent / 100)
            else:
                widget.setFont(font)
                # Local rules override theme heading sizes without altering colors.
                if isinstance(widget, (QLabel, QToolButton)) or isinstance(widget, (QPlainTextEdit, QTextEdit)):
                    original = widget.property('_popupBaseStyle') or ''
                    style = original if not original or '{' in original else '* {' + original + '}'
                    widget.setStyleSheet(original if self.percent == 100 else style + '\n* {font-size: %.3fpt;}' % font.pointSizeF())
                if isinstance(widget, (QPlainTextEdit, QTextEdit)):
                    widget.document().setDefaultFont(font)
                    fixed = widget.property('_popupFixedHeight')
                    if fixed is not None:
                        widget.setFixedHeight(round(fixed * self.percent / 100))
                    if hasattr(widget, 'resized'):
                        widget.resized.emit()
            widget.setProperty('_popupAppliedZoom', self.percent)
            widget.updateGeometry()
            if hasattr(widget, 'fit_height'):
                widget.fit_height()
        self.content.updateGeometry()


class PopupEvents(QObject):
    def controller(self, widget):
        if not isinstance(widget, QWidget):
            return None
        while widget is not None:
            control = getattr(widget, 'popup_controls', None)
            if control is not None:
                if isinstance(widget, QDockWidget) and not widget.isFloating():
                    return None
                return control
            widget = widget.parentWidget()
        return None

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind not in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress, QEvent.Type.Wheel,
                        QEvent.Type.WindowStateChange, QEvent.Type.Show):
            return False
        control = self.controller(watched)
        if control is None:
            return False
        if kind == QEvent.Type.WindowStateChange and watched is control.host:
            if watched.isMaximized() and not control._changing_state and not event.oldState() & Qt.WindowState.WindowMaximized:
                control.normal_geometry = QRect(watched.normalGeometry())
        elif kind == QEvent.Type.Show:
            if watched is control.host and not control._changing_state:
                QTimer.singleShot(0, watched, lambda: fit_window(watched))
            elif control.percent != 100:
                control.apply_zoom(watched)
        elif kind == QEvent.Type.Wheel and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta:
                control.set_zoom(control.percent + (10 if delta > 0 else -10))
                event.accept()
                return True
        elif kind in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress):
            key = event.key()
            modifiers = event.modifiers()
            # Qt's ControlModifier maps to Command on macOS; Meta maps to physical Ctrl.
            zoom = bool(modifiers & Qt.KeyboardModifier.ControlModifier) and not modifiers & (Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier)
            action = None
            if zoom and key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal, Qt.Key.Key_Minus, Qt.Key.Key_0):
                action = lambda: control.set_zoom(100 if key == Qt.Key.Key_0 else control.percent + (-10 if key == Qt.Key.Key_Minus else 10))
            elif key == Qt.Key.Key_F11 and modifiers == Qt.KeyboardModifier.NoModifier:
                action = control.toggle_maximized
            elif key == Qt.Key.Key_Escape and modifiers == Qt.KeyboardModifier.NoModifier and control.host.isMaximized():
                action = control.toggle_maximized
            if action is not None:
                if kind == QEvent.Type.KeyPress:
                    action()
                event.accept()
                return True
        return False


class AppDialog(QDialog):
    def __init__(self, parent=None, flags=Qt.WindowType.Dialog):
        from .ui_config import ui_window_flags
        flags = ui_window_flags(flags)
        super().__init__(parent, flags)
        self.setSizeGripEnabled(True)
        self.popup_controls = None
        self._popup_preparing = False

    def event(self, event):
        # Polish runs before Qt computes the initial size and maps the native
        # window. Build chrome here so the first visible frame has its final layout.
        if event.type() == QEvent.Type.Polish:
            self.prepare_popup()
        return super().event(event)

    def prepare_popup(self):
        if self.popup_controls is not None or self._popup_preparing or self.layout() is None:
            return
        self._popup_preparing = True
        try:
            self._prepare_popup()
        finally:
            self._popup_preparing = False

    def _prepare_popup(self):
        embedded = getattr(self, 'popup_embedded_content', None)
        if self.popup_controls is None and embedded is not None and self.layout() is not None:
            # Live content (e.g. a web view) scrolls by itself: zoom only that widget, keep chrome fixed.
            control = PopupControls(self, embedded)
            control.add_buttons(self.popup_toolbar_layout)
            initial_zoom = self.property('popupInitialZoom') or 100
            if initial_zoom != 100:
                control.set_zoom(initial_zoom)
        elif self.popup_controls is None and self.layout() is not None:
            content = QWidget()
            content.setLayout(self.layout())
            scroll = QScrollArea(self)
            scroll.setObjectName('popupScrollArea')
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setWidgetResizable(True)
            scroll.setWidget(content)
            outer = QVBoxLayout(self)
            outer.setContentsMargins(ui_value('window_controls.AppDialog._prepare_popup.setContentsMargins.1.0'), ui_value('window_controls.AppDialog._prepare_popup.setContentsMargins.1.1'), ui_value('window_controls.AppDialog._prepare_popup.setContentsMargins.1.2'), ui_value('window_controls.AppDialog._prepare_popup.setContentsMargins.1.3'))
            outer.setSpacing(ui_value('window_controls.AppDialog._prepare_popup.setSpacing.1.0'))
            control = PopupControls(self, content)
            custom_row = getattr(self, 'popup_toolbar_layout', None)
            if custom_row is None:
                form = content.layout()
                first = form.itemAt(0).widget() if form.count() else None
                buttons = content.findChildren(QDialogButtonBox)
                if isinstance(first, QLabel) and first.objectName() == 'dialogHeading' and isinstance(form, QVBoxLayout):
                    # Use the existing heading rather than adding display chrome.
                    form.takeAt(0)
                    row = QHBoxLayout()
                    row.addWidget(first, 1)
                    control.add_buttons(row)
                    form.insertLayout(0, row)
                elif buttons:
                    control.add_buttons(None)
                    buttons[-1].addButton(control.zoom_button, QDialogButtonBox.ButtonRole.ActionRole)
                else:
                    row = QHBoxLayout()
                    row.addStretch()
                    control.add_buttons(row)
                    outer.addLayout(row)
            else:
                control.add_buttons(custom_row)
            outer.addWidget(scroll, 1)
            # Scroll the form instead of forcing the top-level beyond the screen.
            self.setMinimumSize(ui_value('window_controls.AppDialog._prepare_popup.setMinimumSize.1.0'), ui_value('window_controls.AppDialog._prepare_popup.setMinimumSize.1.1'))
            initial_zoom = self.property('popupInitialZoom') or 100
            if initial_zoom != 100:
                control.set_zoom(initial_zoom)
        self.layout().activate()
        fit_window(self)

    def showEvent(self, event):
        self.prepare_popup()
        super().showEvent(event)
        if self.popup_controls is not None and not self.popup_controls._changing_state:
            QTimer.singleShot(0, self, lambda: fit_window(self))
            # Native web surfaces must remain opaque, particularly on Windows.
            if not self.isMaximized() and getattr(self, 'popup_embedded_content', None) is None:
                fade_in(self)

    def hideEvent(self, event):
        animation = getattr(self, '_popup_fade', None)
        if animation is not None:
            animation.stop()
            self.setWindowOpacity(1.0)
        super().hideEvent(event)
