"""Small shared settings components, rendered by Qt on Windows and macOS."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from .theme_tokens import colors
from .ui_config import ui_text


def description(text):
    label = QLabel(ui_text(text))
    label.setObjectName('settingsDescription')
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


class SettingsCard(QFrame):
    def __init__(self, title, hint='', parent=None):
        super().__init__(parent)
        self.setObjectName('settingsCard')
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(10, 8, 10, 8)
        self.body.setSpacing(6)
        heading = QLabel(ui_text(title))
        heading.setObjectName('settingsSectionTitle')
        heading.setWordWrap(True)
        self.body.addWidget(heading)
        if hint:
            self.body.addWidget(description(hint))


LAYOUTS = {
    'code': ('Viết code', 'Editor rộng, Input và Output ở dưới để chạy thử nhanh.'),
    'solve': ('Giải bài', 'Code bên trái, đề bài bên phải. Mở Input và Output ở dưới khi chạy thử.'),
    'author': ('Soạn đề', 'Vùng soạn đề rộng, các công cụ hỗ trợ ở bên cạnh.'),
    'sublime': ('Code + kết quả', 'Code bên trái, Input và Output bên phải. Đề bài ở trang riêng.'),
    'free': ('Tự sắp xếp', 'Bắt đầu với vùng code rộng. Kéo tab tới cạnh để chia vùng theo ý bạn.'),
    'floating': ('Khung nổi', 'Code phủ toàn bộ vùng làm việc. Input, Output và đề bài nổi đè lên code khi mở, không chia cột editor.'),
}


class LayoutPreview(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('settingsLayoutPreview')
        self.setMinimumHeight(210)
        self.preset = 'free'
        self.set_preset('free')

    def set_preset(self, preset):
        self.preset = preset if preset in LAYOUTS else 'free'
        name, hint = LAYOUTS[self.preset]
        self.setAccessibleName(ui_text('Minh họa bố cục: ') + ui_text(name))
        self.setAccessibleDescription(ui_text(hint))
        self.update()

    def paintEvent(self, event):
        c = colors()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        painter.setPen(QPen(QColor(c['line']), 1))
        painter.setBrush(QColor(c['bg']))
        painter.drawRoundedRect(bounds, 8, 8)
        painter.setPen(QColor(c['muted']))
        painter.drawText(QRectF(14, 5, self.width()-28, 28), Qt.AlignmentFlag.AlignVCenter,
                         ui_text('Không gian làm việc · ') + ui_text(LAYOUTS[self.preset][0]))
        x, y, w, h = 12., 38., self.width()-24., self.height()-50.

        def panel(rx, ry, rw, rh, label, primary=False):
            rect = QRectF(x+rx*w, y+ry*h, rw*w-5, rh*h-5)
            painter.setPen(QPen(QColor(c['accent'] if primary else c['line']), 1))
            painter.setBrush(QColor(c['selection'] if primary else c['surface']))
            painter.drawRoundedRect(rect, 5, 5)
            painter.setPen(QColor(c['text'] if primary else c['muted']))
            painter.drawText(rect.adjusted(5, 4, -5, -4), Qt.AlignmentFlag.AlignCenter, ui_text(label))

        if self.preset == 'floating':
            panel(0, 0, 1, 1, 'Code · toàn bộ vùng làm việc', True)
            panel(.65, .08, .34, .32, 'Input · nổi')
            panel(.56, .64, .43, .34, 'Output · nổi')
        elif self.preset == 'sublime':
            panel(0, 0, .7, 1, 'Code / Đề bài', True)
            panel(.7, 0, .3, .5, 'Input')
            panel(.7, .5, .3, .5, 'Output')
        elif self.preset == 'solve':
            panel(.7, 0, .3, 1, 'Đề bài')
            panel(0, 0, .7, .68, 'Code', True)
            panel(0, .68, .35, .32, 'Input')
            panel(.35, .68, .35, .32, 'Output')
        elif self.preset == 'author':
            panel(0, 0, .72, 1, 'Soạn đề / Xem trước', True)
            panel(.72, 0, .28, 1, 'Công cụ')
        elif self.preset == 'code':
            panel(0, 0, 1, .68, 'Code', True)
            panel(0, .68, .5, .32, 'Input')
            panel(.5, .68, .5, .32, 'Output')
        else:
            panel(0, 0, 1, 1, 'Code · Kéo tab tới cạnh để chia vùng', True)
