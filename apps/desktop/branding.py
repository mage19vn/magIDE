"""Reusable transparent MagIDE wordmark panel, shared by native app surfaces."""
from .ui_config import ui_caption, ui_text, ui_value
from pathlib import Path
from functools import lru_cache

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout


from .window_controls import AppDialog as QDialog


PANEL_PATH = Path(__file__).resolve().parent / "assets" / "branding" / "magide-panel.png"
ICON_PATH = PANEL_PATH.with_name("magide-icon.ico")


@lru_cache(maxsize=1)
def _bundled_icon():
    return QIcon(str(ICON_PATH if ICON_PATH.is_file() else ICON_PATH.with_suffix(".png")))


def app_icon():
    from .ui_config import ui_config
    custom=ui_config().icon_path('app')
    if custom and custom.is_file():
        image=QIcon(str(custom))
        if not image.isNull(): return image
    return _bundled_icon()


class BrandPanel(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("magideBrandPanel")
        self.setAccessibleName(ui_text(ui_value('branding.BrandPanel.__init__.setAccessibleName.1.0')))
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(ui_value('branding.BrandPanel.__init__.setMinimumSize.1.0'), ui_value('branding.BrandPanel.__init__.setMinimumSize.1.1'))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        from .ui_config import ui_config
        custom=ui_config().icon_path('brand')
        self._artwork = QPixmap(str(custom if custom and custom.is_file() else PANEL_PATH))
        if self._artwork.isNull():
            self.setText(ui_caption(self, ui_value('branding.BrandPanel.__init__.setText.1.0')))

    def sizeHint(self):
        return QSize(ui_value('branding.BrandPanel.sizeHint.QSize.1.0'), ui_value('branding.BrandPanel.sizeHint.QSize.1.1'))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self._artwork.isNull():
            ratio = self.devicePixelRatioF()
            rendered = self._artwork.scaled(
                self.size() * ratio,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            rendered.setDevicePixelRatio(ratio)
            self.setPixmap(rendered)


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(ui_text(ui_value('branding.AboutDialog.__init__.setWindowTitle.1.0')))
        self.resize(ui_value('branding.AboutDialog.__init__.resize.1.0'), ui_value('branding.AboutDialog.__init__.resize.1.1'))
        self.setMinimumSize(ui_value('branding.AboutDialog.__init__.setMinimumSize.1.0'), ui_value('branding.AboutDialog.__init__.setMinimumSize.1.1'))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(ui_value('branding.AboutDialog.__init__.setContentsMargins.1.0'), ui_value('branding.AboutDialog.__init__.setContentsMargins.1.1'), ui_value('branding.AboutDialog.__init__.setContentsMargins.1.2'), ui_value('branding.AboutDialog.__init__.setContentsMargins.1.3'))
        layout.setSpacing(ui_value('branding.AboutDialog.__init__.setSpacing.1.0'))
        layout.addWidget(BrandPanel(self), 1)
        description = QLabel(ui_text(ui_value('branding.AboutDialog.__init__.QLabel.1.0')))
        description.setWordWrap(True)
        description.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(description)
        actions = QHBoxLayout()
        actions.addStretch()
        close = QPushButton(ui_text(ui_value('branding.AboutDialog.__init__.QPushButton.1.0')))
        close.setDefault(True)
        close.clicked.connect(self.accept)
        actions.addWidget(close)
        layout.addLayout(actions)
