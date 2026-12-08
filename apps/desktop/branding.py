"""Reusable transparent MagIDE wordmark panel, shared by native app surfaces."""
from pathlib import Path
from functools import lru_cache

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout


from .window_controls import AppDialog as QDialog


PANEL_PATH = Path(__file__).resolve().parent / "assets" / "branding" / "magide-panel.png"
ICON_PATH = PANEL_PATH.with_name("magide-icon.ico")


@lru_cache(maxsize=1)
def app_icon():
    return QIcon(str(ICON_PATH if ICON_PATH.is_file() else ICON_PATH.with_suffix(".png")))


class BrandPanel(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("magideBrandPanel")
        self.setAccessibleName("MagIDE — logo bò và đám mây")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(180, 60)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._artwork = QPixmap(str(PANEL_PATH))
        if self._artwork.isNull():
            self.setText("MagIDE")

    def sizeHint(self):
        return QSize(600, 200)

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
        self.setWindowTitle("Giới thiệu MagIDE")
        self.resize(660, 340)
        self.setMinimumSize(380, 260)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)
        layout.addWidget(BrandPanel(self), 1)
        description = QLabel("Viết mã, chạy thử, chấm bài và tạo đề trong một không gian làm việc.")
        description.setWordWrap(True)
        description.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(description)
        actions = QHBoxLayout()
        actions.addStretch()
        close = QPushButton("Đóng")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        actions.addWidget(close)
        layout.addLayout(actions)
