"""Shared window sizing and independent content zoom for application popups."""
from PySide6.QtCore import QEvent, QObject, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication, QDialog, QDockWidget, QFrame, QHBoxLayout, QLabel, QMenu,
    QPlainTextEdit, QScrollArea, QTextEdit, QToolButton, QVBoxLayout, QWidget,
)
from .icons import icon


def fit_window(window, area=None):
    if window.isMaximized() or window.isMinimized():
        return
    screen = QApplication.screenAt(window.frameGeometry().center()) or window.screen()
    if area is None:
        if screen is None:
            return
        area = screen.availableGeometry()
    bounds = area.adjusted(12, 12, -12, -12)
    extra = window.frameGeometry().size() - window.size()
    maximum = (bounds.size() - extra).expandedTo(QSize(1, 1))
    window.setMinimumSize(window.minimumSize().boundedTo(maximum))
    window.resize(window.size().boundedTo(maximum))
    frame = window.frameGeometry()
    QWidget.move(window, max(bounds.left(), min(frame.left(), bounds.right() - frame.width() + 1)),
                max(bounds.top(), min(frame.top(), bounds.bottom() - frame.height() + 1)))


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
        self.maximize_button = None
        host.popup_controls = self
        app = QApplication.instance()
        if not hasattr(app, '_popup_events'):
            app._popup_events = PopupEvents(app)
            app.installEventFilter(app._popup_events)

    def add_buttons(self, layout, maximize=True):
        self.zoom_button = QToolButton(self.host)
        self.zoom_button.setObjectName('popupZoom')
        self.zoom_button.setFont(QApplication.font())
        self.zoom_button.setText('100%')
        self.zoom_button.setAccessibleName('Cỡ nội dung cửa sổ')
        self.zoom_button.setToolTip('Cỡ nội dung · Ctrl + / Ctrl − / Ctrl 0 · Ctrl + cuộn chuột')
        self.zoom_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.zoom_button)
        for label, value in [('Phóng to', 10), ('Thu nhỏ', -10), ('Cỡ mặc định · 100%', 0)]:
            action = menu.addAction(label)
            action.triggered.connect(lambda checked=False, step=value: self.set_zoom(100 if step == 0 else self.percent + step))
        menu.addSeparator()
        for value in (75, 100, 125, 150, 175, 200):
            action = menu.addAction(str(value) + '%')
            action.triggered.connect(lambda checked=False, value=value: self.set_zoom(value))
        self.zoom_button.setMenu(menu)
        layout.addWidget(self.zoom_button)
        if maximize:
            self.maximize_button = QToolButton(self.host)
            self.maximize_button.setObjectName('popupMaximize')
            self.maximize_button.setFont(QApplication.font())
            self.maximize_button.clicked.connect(self.toggle_maximized)
            layout.addWidget(self.maximize_button)
        self.update_state()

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
        self.update_state()

    def update_state(self):
        expanded = self.host.isMaximized()
        if self.maximize_button is not None:
            self.maximize_button.setIcon(icon('collapse' if expanded else 'expand'))
            text = 'Khôi phục kích thước · F11 / Esc' if expanded else 'Phóng to cửa sổ · F11'
            self.maximize_button.setToolTip(text)
            self.maximize_button.setAccessibleName(text)
        for widget in self.host.findChildren(QWidget):
            button = getattr(widget, 'focus_button', None)
            if button is not None:
                button.setChecked(expanded)
                button.setIcon(icon('collapse' if expanded else 'expand'))
                button.setToolTip('Thu về kích thước trước · Esc' if expanded else 'Mở rộng khung đọc đề')

    def set_zoom(self, percent):
        percent = max(75, min(200, int(percent)))
        self.percent = percent
        if self.zoom_button is not None:
            self.zoom_button.setText(str(percent) + '%')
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
            if widget.property('popupChrome') or widget is self.zoom_button or widget is self.maximize_button:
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
            control.update_state()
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
        flags |= (Qt.WindowType.WindowMinMaxButtonsHint | Qt.WindowType.WindowCloseButtonHint)
        flags &= ~Qt.WindowType.WindowContextHelpButtonHint
        super().__init__(parent, flags)
        self.setSizeGripEnabled(True)
        self.popup_controls = None

    def showEvent(self, event):
        if self.popup_controls is None and self.layout() is not None:
            content = QWidget()
            content.setLayout(self.layout())
            scroll = QScrollArea(self)
            scroll.setObjectName('popupScrollArea')
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setWidgetResizable(True)
            scroll.setWidget(content)
            outer = QVBoxLayout(self)
            outer.setContentsMargins(4, 4, 4, 4)
            control = PopupControls(self, content)
            custom_row = getattr(self, 'popup_toolbar_layout', None)
            if custom_row is None:
                row = QHBoxLayout()
                row.addStretch()
                control.add_buttons(row)
                outer.addLayout(row)
            else:
                control.add_buttons(custom_row, maximize=False)
                control.maximize_button = getattr(self, 'expand', None)
                control.update_state()
            outer.addWidget(scroll, 1)
            # Scroll the form instead of forcing the top-level beyond the screen.
            self.setMinimumSize(280, 180)
            initial_zoom = self.property('popupInitialZoom') or 100
            if initial_zoom != 100:
                control.set_zoom(initial_zoom)
        super().showEvent(event)
        if self.popup_controls is not None and not self.popup_controls._changing_state:
            QTimer.singleShot(0, self, lambda: fit_window(self))
