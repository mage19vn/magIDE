"""A collapsible launcher group that leaves live floating panels untouched."""
from .ui_config import ui_caption, ui_text, ui_value
from PySide6.QtCore import Qt, QSize, Signal
from PySide6.QtWidgets import QBoxLayout, QHBoxLayout, QToolButton, QWidget

from .icons import icon


class PanelLaunchers(QWidget):
    expanded_changed = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("panelBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._expanded = True
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(ui_value('panel_launchers.PanelLaunchers.__init__.setContentsMargins.1.0'), ui_value('panel_launchers.PanelLaunchers.__init__.setContentsMargins.1.1'), ui_value('panel_launchers.PanelLaunchers.__init__.setContentsMargins.1.2'), ui_value('panel_launchers.PanelLaunchers.__init__.setContentsMargins.1.3'))
        self.row.setSpacing(ui_value('panel_launchers.PanelLaunchers.__init__.setSpacing.1.0'))
        self.group = QWidget(self)
        self.group.setObjectName("panelIconGroup")
        self.icons_layout = QHBoxLayout(self.group)
        self.icons_layout.setContentsMargins(ui_value('panel_launchers.PanelLaunchers.__init__.setContentsMargins.2.0'), ui_value('panel_launchers.PanelLaunchers.__init__.setContentsMargins.2.1'), ui_value('panel_launchers.PanelLaunchers.__init__.setContentsMargins.2.2'), ui_value('panel_launchers.PanelLaunchers.__init__.setContentsMargins.2.3'))
        self.icons_layout.setSpacing(ui_value('panel_launchers.PanelLaunchers.__init__.setSpacing.2.0'))
        self.row.addWidget(self.group)
        self.toggle = QToolButton(self)
        self.toggle.setObjectName("panelGroupToggle")
        self.toggle.setText(ui_caption(self.toggle, ui_value('panel_launchers.PanelLaunchers.__init__.setText.1.0')))
        self.toggle.setIcon(icon("panels"))
        self.toggle.setIconSize(QSize(ui_value('panel_launchers.PanelLaunchers.__init__.QSize.1.0'), ui_value('panel_launchers.PanelLaunchers.__init__.QSize.1.1')))
        self.toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.toggle.setAccessibleName(ui_text(ui_value('panel_launchers.PanelLaunchers.__init__.setAccessibleName.1.0')))
        self.toggle.setCheckable(True)
        self.toggle.setChecked(True)
        self.toggle.toggled.connect(self.set_expanded)
        self.row.addWidget(self.toggle, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.refresh_tooltip()

    @property
    def expanded(self):
        return self._expanded

    def set_expanded(self, expanded):
        expanded = bool(expanded)
        changed = expanded != self._expanded
        self._expanded = expanded
        self.group.setVisible(expanded)
        self.toggle.setChecked(expanded)
        self.refresh_tooltip()
        self.row.invalidate()
        self.row.activate()
        self.adjustSize()
        if changed:
            self.expanded_changed.emit(expanded)

    def refresh_tooltip(self):
        self.toggle.setToolTip(ui_text("Thu toàn bộ icon công cụ" if self._expanded else "Hiện các icon Input, Output, Đề bài, Terminal, Debug và Online"))

    def fit_to_width(self, available):
        count = max(1, self.icons_layout.count())
        toggle_width = self.toggle.sizeHint().width()
        horizontal = not self._expanded or available >= toggle_width + count * 32 + (count - 1) * 4 + 22
        self.row.setDirection(QBoxLayout.Direction.LeftToRight if horizontal else QBoxLayout.Direction.TopToBottom)
        icon_space = available - (toggle_width + 14 if horizontal else 8)
        size = max(28, min(44, (icon_space - 8 - (count - 1) * 4) // count))
        for index in range(self.icons_layout.count()):
            button = self.icons_layout.itemAt(index).widget()
            button.setFixedSize(size, size)
            button.setIconSize(QSize(24 if size >= 40 else 20, 24 if size >= 40 else 20))
        self.icons_layout.invalidate()
        self.icons_layout.activate()
        self.group.adjustSize()
        self.row.invalidate()
        self.row.activate()
        self.adjustSize()

    def restore(self, settings):
        self.set_expanded(str(settings.value("workspace/launchers_expanded", True)).lower() == "true")

    def save(self, settings):
        settings.setValue("workspace/launchers_expanded", self.expanded)
