"""Five-second branded startup, with a gentle zoom and real initialization status."""
from .ui_config import ui_caption, ui_text, ui_value
from PySide6.QtCore import QElapsedTimer, QEasingCurve, QEventLoop, Property, QPropertyAnimation, Qt, QTimer
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QApplication, QLabel, QProgressBar, QVBoxLayout, QWidget

from .branding import BrandPanel

SPLASH_DURATION_MS = ui_value('startup.duration_ms')


class AnimatedBrandPanel(BrandPanel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._logo_scale = .72

    def get_logo_scale(self):
        return self._logo_scale

    def set_logo_scale(self, value):
        self._logo_scale = float(value)
        self.update()

    logoScale = Property(float, get_logo_scale, set_logo_scale)

    def paintEvent(self, event):
        if self._artwork.isNull():
            return super().paintEvent(event)
        size = self._artwork.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio) * self._logo_scale
        target = self.rect()
        target.setSize(size)
        target.moveCenter(self.rect().center())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(target, self._artwork)


class StartupSplash(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("startupSplash")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setWindowTitle(ui_text(ui_value('startup.StartupSplash.__init__.setWindowTitle.1.0')))
        self.setAccessibleName(ui_text(ui_value('startup.StartupSplash.__init__.setAccessibleName.1.0')))
        self.resize(ui_value('startup.StartupSplash.__init__.resize.1.0'), ui_value('startup.StartupSplash.__init__.resize.1.1'))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(ui_value('startup.StartupSplash.__init__.setContentsMargins.1.0'), ui_value('startup.StartupSplash.__init__.setContentsMargins.1.1'), ui_value('startup.StartupSplash.__init__.setContentsMargins.1.2'), ui_value('startup.StartupSplash.__init__.setContentsMargins.1.3'))
        layout.setSpacing(ui_value('startup.StartupSplash.__init__.setSpacing.1.0'))
        self.elapsed = QElapsedTimer()
        self.logo = AnimatedBrandPanel(self)
        layout.addWidget(self.logo, 1)
        self.animation = QPropertyAnimation(self.logo, b"logoScale", self)
        self.animation.setDuration(SPLASH_DURATION_MS)
        self.animation.setStartValue(.72)
        self.animation.setEndValue(1.)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.status = QLabel(ui_text(ui_value('startup.StartupSplash.__init__.QLabel.1.0')))
        self.status.setObjectName("splashStatus")
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setRange(0, 4)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(ui_value('startup.StartupSplash.__init__.setFixedHeight.1.0'))
        layout.addWidget(self.progress)
        screen = QApplication.primaryScreen()
        if screen:
            available = screen.availableGeometry()
            self.resize(min(660, available.width() - 40), min(310, available.height() - 40))
            self.move(available.center() - self.rect().center())

    def showEvent(self, event):
        super().showEvent(event)
        if not self.elapsed.isValid():
            self.elapsed.start()
            if QApplication.instance().property('popupAnimations') is not False:
                self.animation.start()
            else:
                self.logo.set_logo_scale(1.)

    def stage(self, value, text):
        self.status.setText(ui_caption(self.status, text))
        self.progress.setValue(value)
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)


def launch_window(app, core_path, *, minimum_ms=SPLASH_DURATION_MS):
    if app.property('popupAnimations') is False:
        minimum_ms=0
    splash = StartupSplash()
    splash.show()
    splash.stage(1, "Đang nạp trình soạn thảo…")
    from .main_window import MainWindow
    splash.stage(2, "Đang khôi phục tài liệu và bố cục…")
    try:
        window = MainWindow(core_path)
    except Exception:
        splash.close()
        raise
    window.startup_splash = splash
    splash.stage(3, "Đang kết nối bộ chạy và chấm bài…")
    completed = [False]
    release = QTimer(window)
    release.setSingleShot(True)

    def finish(*_):
        if completed[0]:
            return
        remaining = minimum_ms - splash.elapsed.elapsed()
        if remaining > 0:
            splash.progress.setValue(4)
            splash.status.setText(ui_caption(splash.status, "Sẵn sàng · đang mở MagIDE…" if window.core.ready else "Đang mở editor · bộ chạy chưa sẵn sàng…"))
            if not release.isActive():
                release.start(remaining)
            return
        completed[0] = True
        splash.progress.setValue(4)
        window.showMaximized()
        splash.close()
        window.raise_()
        window.activateWindow()

    release.timeout.connect(finish)

    def status_changed(_text, ready):
        if ready or window.core.failure or not core_path.is_file():
            finish()

    window.core.became_ready.connect(finish)
    window.core.status_changed.connect(status_changed)
    # Core's own deadline is 5s. A fallback also releases the editor if startup fails.
    QTimer.singleShot(6500, window, finish)
    if window.core.ready or window.core.failure or not core_path.is_file():
        QTimer.singleShot(0, window, finish)
    return window
