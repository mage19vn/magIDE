"""Shared floating panel chrome and text tools, using the existing live editors."""
from .ui_config import ui_caption, ui_text, ui_value
from PySide6.QtCore import QEvent, QRectF, Qt
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QMenu, QPlainTextEdit, QSizePolicy,
    QToolButton, QVBoxLayout, QWidget,
)
from PySide6.QtGui import QColor, QPainter, QPen
from .icons import icon
from .window_controls import PopupControls
from .theme_tokens import colors, events


def tool_button(parent, text, name, callback):
    button = QToolButton(parent)
    button.setText(ui_caption(button, text))
    button.setIcon(icon(name))
    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    button.setToolTip(ui_text(text))
    button.setAccessibleName(ui_text(text))
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setMinimumHeight(ui_value('panel_widgets.tool_button.setMinimumHeight.1.0'))
    button.clicked.connect(callback)
    return button


class PanelOutline(QWidget):
    """Draw above the dock children so floating-window chrome cannot hide the border."""
    def __init__(self, dock):
        super().__init__(dock)
        self.setObjectName('popupOutline')
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        dock.installEventFilter(self)
        events.changed.connect(self.update)
        self.sync_geometry()

    def sync_geometry(self):
        self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self.show()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self.sync_geometry()
        return False

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(QPen(QColor(colors()['muted']), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5))


class PanelHeader(QWidget):
    """A quiet draggable title, named size choices and one clear hide action."""
    def __init__(self, dock, title, caption, name, content, detach=None):
        super().__init__(dock)
        self.setObjectName('popupPanelHeader')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self.setToolTip(ui_text(ui_value('panel_widgets.PanelHeader.__init__.setToolTip.1.0')))
        self.drag_offset = None
        self.full_title = title
        row = QHBoxLayout(self)
        row.setContentsMargins(ui_value('panel_widgets.PanelHeader.__init__.setContentsMargins.1.0'), ui_value('panel_widgets.PanelHeader.__init__.setContentsMargins.1.1'), ui_value('panel_widgets.PanelHeader.__init__.setContentsMargins.1.2'), ui_value('panel_widgets.PanelHeader.__init__.setContentsMargins.1.3'))
        row.setSpacing(ui_value('panel_widgets.PanelHeader.__init__.setSpacing.1.0'))
        mark = self.mark = QLabel(ui_text(self))
        self.icon_name = name
        mark.setPixmap(icon(name).pixmap(18, 18))
        events.changed.connect(self.refresh_icon)
        mark.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(mark)
        self.title = QLabel(ui_text(title))
        self.title.setObjectName('popupPanelTitle')
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.title.setMinimumWidth(ui_value('panel_widgets.PanelHeader.__init__.setMinimumWidth.1.0'))
        self.title.setToolTip(ui_text(caption))
        # Keep explanations available without reserving a second title row.
        self.caption = QLabel(ui_text(caption), ui_text(self))
        self.caption.setObjectName('popupPanelCaption')
        self.caption.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.caption.hide()
        self.title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(self.title, 1)
        self.controls = PopupControls(dock, content)
        self.controls.add_buttons(row)
        self.options = QToolButton(self)
        self.options.setObjectName('popupPanelOptions')
        self.options.setIcon(icon('more'))
        self.options.setFixedSize(ui_value('panel_widgets.PanelHeader.__init__.setFixedSize.1.0'), ui_value('panel_widgets.PanelHeader.__init__.setFixedSize.1.1'))
        self.options.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.options.setToolTip(ui_text(ui_value('panel_widgets.PanelHeader.__init__.setToolTip.3.0')))
        self.options.setAccessibleName(ui_text('Tùy chọn khung ' + title))
        menu = QMenu(ui_text(self.options))
        menu.addSection(ui_text('Kích thước cửa sổ'))
        self.size_actions = []
        from .ui_config import ui_config
        for preset in ui_config().data['popup']['size_presets']:
            label, width, height = preset['label'], preset['width'], preset['height']
            action = menu.addAction(ui_text(label))
            action.triggered.connect(lambda checked=False, w=width, h=height: self.controls.resize_window(w, h))
            self.size_actions.append(action)
        self.detach_action = None
        if detach is not None:
            menu.addSeparator()
            self.detach_action = menu.addAction(ui_text(ui_value('panel_widgets.PanelHeader.__init__.addAction.2.0')), ui_text(detach))
        menu.aboutToShow.connect(self.update_menu)
        self.options.setMenu(menu)
        row.addWidget(self.options)
        self.compact = QToolButton(self)
        self.compact.setObjectName('compactPanel')
        self.compact.setIcon(icon('minus'))
        self.compact.setFixedSize(ui_value('panel_widgets.PanelHeader.__init__.setFixedSize.2.0'), ui_value('panel_widgets.PanelHeader.__init__.setFixedSize.2.1'))
        self.compact.setToolTip(ui_text('Thu khung ' + title + ' · mở lại từ thanh công cụ'))
        self.compact.setAccessibleName(ui_text('Thu khung ' + title))
        self.compact.clicked.connect(dock.hide)
        row.addWidget(self.compact)
        for button in (self.options, self.compact):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        dock.windowTitleChanged.connect(self.set_title)
        self.outline = PanelOutline(dock)

    def refresh_icon(self, *_):
        self.mark.setPixmap(icon(self.icon_name).pixmap(18, 18))

    def set_title(self, text):
        self.full_title = text
        self.title.setText(ui_caption(self.title, text))
        self.title.setToolTip(ui_text(text))

    def update_menu(self):
        dock = self.parentWidget()
        for action in self.size_actions:
            action.setEnabled(dock.isFloating())
        if self.detach_action is not None:
            window = dock.parentWidget()
            workspace = getattr(window, 'workspace', None)
            self.detach_action.setEnabled(workspace is not None and not workspace.legacy)
            self.detach_action.setText(ui_caption(self.detach_action, 'Ghim vào bố cục' if dock.isFloating() else 'Tách thành cửa sổ'))
            self.detach_action.setToolTip(ui_text(ui_value('panel_widgets.PanelHeader.update_menu.setToolTip.1.0')))

    def resizeEvent(self, event):
        self.title.setText(ui_caption(self.title, self.title.fontMetrics().elidedText(self.full_title, Qt.TextElideMode.ElideRight, self.title.width())))
        super().resizeEvent(event)

    def mousePressEvent(self, event):
        if not self.parentWidget().isFloating():
            event.ignore()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_offset = event.globalPosition().toPoint() - self.parentWidget().pos()
        event.accept()

    def mouseMoveEvent(self, event):
        dock = self.parentWidget()
        if not dock.isFloating():
            event.ignore()
            return
        if self.drag_offset is not None and not dock.isMaximized() and event.buttons() & Qt.MouseButton.LeftButton:
            dock.move(event.globalPosition().toPoint() - self.drag_offset)
        event.accept()

    def mouseReleaseEvent(self, event):
        self.drag_offset = None
        from .window_controls import fit_window
        if self.parentWidget().isFloating():
            fit_window(self.parentWidget())
        event.accept()

    def mouseDoubleClickEvent(self, event):
        # A second click on the drag area must not unexpectedly fill the screen.
        event.accept()


class TextPanel(QWidget):
    """Actions above the existing text widget; hide/reparent never replaces its document."""
    def __init__(self, editor, *, editable=False):
        super().__init__()
        self.setObjectName('popupTextSurface')
        self.editor = editor
        layout = QVBoxLayout(self)
        layout.setContentsMargins(ui_value('panel_widgets.TextPanel.__init__.setContentsMargins.1.0'), ui_value('panel_widgets.TextPanel.__init__.setContentsMargins.1.1'), ui_value('panel_widgets.TextPanel.__init__.setContentsMargins.1.2'), ui_value('panel_widgets.TextPanel.__init__.setContentsMargins.1.3'))
        layout.setSpacing(ui_value('panel_widgets.TextPanel.__init__.setSpacing.1.0'))
        toolbar = QWidget(self)
        toolbar.setObjectName('popupTextToolbar')
        row = QHBoxLayout(toolbar)
        row.setContentsMargins(ui_value('panel_widgets.TextPanel.__init__.setContentsMargins.2.0'), ui_value('panel_widgets.TextPanel.__init__.setContentsMargins.2.1'), ui_value('panel_widgets.TextPanel.__init__.setContentsMargins.2.2'), ui_value('panel_widgets.TextPanel.__init__.setContentsMargins.2.3'))
        row.setSpacing(ui_value('panel_widgets.TextPanel.__init__.setSpacing.2.0'))
        self.counter = QLabel()
        self.counter.setObjectName('popupTextCounter')
        self.counter.setMinimumWidth(ui_value('panel_widgets.TextPanel.__init__.setMinimumWidth.1.0'))
        self.counter.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.counter, 1)
        self.copy_button = tool_button(toolbar, 'Sao chép', 'copy', self.copy_all)
        row.addWidget(self.copy_button)
        if editable:
            self.clear_button = tool_button(toolbar, 'Xóa', 'close', self.clear_input)
            self.clear_button.setToolTip(ui_text(ui_value('panel_widgets.TextPanel.__init__.setToolTip.1.0')))
            row.addWidget(self.clear_button)
        else:
            self.wrap_button = tool_button(toolbar, 'Ngắt dòng', 'wrap', self.toggle_wrap)
            self.wrap_button.setCheckable(True)
            row.addWidget(self.wrap_button)
        toolbar.setFont(QApplication.font())
        for chrome in [toolbar, *toolbar.findChildren(QWidget)]:
            chrome.setProperty('popupChrome', True)
        layout.addWidget(toolbar)
        editor.setObjectName('popupTextEditor')
        layout.addWidget(editor, 1)
        editor.textChanged.connect(self.update_count)
        self.update_count()

    def update_count(self):
        document = self.editor.document()
        count = max(0, document.characterCount() - 1)
        self.counter.setText(ui_caption(self.counter, f'{document.blockCount() if count else 0} dòng'))
        self.copy_button.setEnabled(count > 0)
        if hasattr(self, 'clear_button'):
            self.clear_button.setEnabled(count > 0)

    def copy_all(self):
        # Preserve selection and scroll position; no stdout buffer is modified.
        QApplication.clipboard().setText(self.editor.toPlainText())

    def clear_input(self):
        cursor = self.editor.textCursor()
        cursor.select(cursor.SelectionType.Document)
        cursor.removeSelectedText()
        self.editor.setTextCursor(cursor)
        self.editor.setFocus()

    def toggle_wrap(self, checked):
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth if checked else QPlainTextEdit.LineWrapMode.NoWrap)
