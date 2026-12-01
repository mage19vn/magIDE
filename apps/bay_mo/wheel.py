"""Mo's native lucky wheel: one screen, two inputs, a fair draw and a little joy."""
import math
import random
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QShortcut
from PySide6.QtWidgets import (
    QApplication, QBoxLayout, QCheckBox, QDialog, QFrame, QHBoxLayout,
    QLabel, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QStackedWidget, QVBoxLayout, QWidget,
)

from .art import Art, heart_path, star_polygon
from .model import THEMES
from .wheel_model import NUMBER_LIMIT, ExhaustedPool, WheelPool
from .wheel_sound import WheelSound
from .widgets import clamp_window, stylesheet


def plain_label(text="", name=None):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    if name:
        label.setObjectName(name)
    return label


def blend(a, b, fraction):
    a, b = QColor(a), QColor(b)
    return QColor(round(a.red() * (1 - fraction) + b.red() * fraction),
                  round(a.green() * (1 - fraction) + b.green() * fraction),
                  round(a.blue() * (1 - fraction) + b.blue() * fraction))


class WheelCanvas(QWidget):
    spin_requested = Signal()
    tick = Signal()
    landed = Signal()

    def __init__(self, preferences, parent=None):
        super().__init__(parent)
        self.preferences = preferences
        self.theme = THEMES[preferences["theme"]]
        self.setMinimumSize(260, 260)
        self.setAccessibleName("Vòng quay của Mo")
        self.pool = None
        self.angle = 0.0
        self.winner = None
        self.busy = False
        self.face = None
        self.face_key = None
        self.started = 0.0
        self.party_started = None
        self.kick = 0.0
        self.last_tick = 0.0
        self.last_sector = None
        self.particles = []
        self.art = Art()
        self.art.load(preferences["skin"])
        self.hub = QPushButton(self)
        self.hub.setAccessibleName("Quay vòng quay của Mo")
        self.hub.setToolTip("Bấm Mo để quay · Ctrl+Enter cũng được")
        self.hub.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hub.setStyleSheet("QPushButton{background:transparent;border:0;border-radius:40px;} QPushButton:hover{background:rgba(255,255,255,35);} QPushButton:pressed{background:rgba(195,110,134,35);}")
        self.hub.clicked.connect(self.spin_requested.emit)
        self.animation = QVariantAnimation(self)
        self.animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.animation.valueChanged.connect(self.advance)
        self.animation.finished.connect(self.finish)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.animate_effects)

    def set_pool(self, pool):
        self.pool = pool
        self.winner = None
        self.face_key = None
        self.angle = 0.0
        self.kick = 0.0
        self.party_started = None
        self.timer.stop()
        self.update()

    def start(self, angle):
        if self.busy:
            return
        self.busy = True
        self.winner = None
        self.party_started = None
        self.started = time.monotonic()
        self.last_sector = self.pool.sector_at(self.angle)
        self.last_tick = 0
        self.hub.setEnabled(False)
        reduced = self.preferences["reduced_motion"]
        self.animation.setDuration(280 if reduced else 5400)
        # QVariantAnimation requires matching QVariant types. An integer zero
        # mixed with a floating endpoint silently skips interpolation in Qt.
        self.animation.setStartValue(float(self.angle))
        self.animation.setEndValue(float(angle))
        self.timer.start()
        self.animation.start()

    def advance(self, angle):
        self.angle = float(angle)
        sector = self.pool.sector_at(self.angle)
        now = time.monotonic()
        if sector != self.last_sector:
            # Throttle fast ticks, but let each slow final notch ring distinctly.
            if not self.preferences["reduced_motion"] and now - self.last_tick >= .045:
                self.tick.emit()
                self.last_tick = now
                self.kick = 1.0
            self.last_sector = sector
        self.update()

    def finish(self):
        if not self.busy:
            return
        self.angle %= 360
        self.busy = False
        self.hub.setEnabled(True)
        self.winner = self.pool.sector_at(self.angle)
        if not self.preferences["reduced_motion"]:
            self.party_started = time.monotonic()
            rng = random.Random()
            self.particles = [(rng.uniform(-1, 1), rng.uniform(.45, 1), rng.uniform(0, math.tau),
                               rng.uniform(3, 7), rng.randrange(3)) for _ in range(58)]
            self.timer.start()
        else:
            self.timer.stop()
        self.update()
        self.landed.emit()

    def animate_effects(self):
        self.kick *= .77
        if not self.busy and (self.party_started is None or time.monotonic() - self.party_started > 2.6):
            self.party_started = None
            self.timer.stop()
        self.update()

    def cancel(self):
        self.animation.stop()
        self.timer.stop()
        self.busy = False
        self.party_started = None

    def resizeEvent(self, event):
        side = min(self.width(), self.height()) * .22
        self.hub.setGeometry(round((self.width() - side) / 2), round((self.height() - side) / 2), round(side), round(side))
        super().resizeEvent(event)

    def wheel_face(self, radius):
        dpr = self.devicePixelRatioF()
        key = (round(radius), dpr, id(self.pool))
        if self.face_key == key:
            return self.face
        logical = round(radius * 2 + 4)
        image = QPixmap(round(logical * dpr), round(logical * dpr))
        image.setDevicePixelRatio(dpr)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(logical / 2, logical / 2)
        rect = QRectF(-radius, -radius, radius * 2, radius * 2)
        sectors = self.pool.sectors if self.pool else WheelPool(low=1, high=8).sectors
        colors = [blend(self.theme["accent"], self.theme["surface"], n) for n in (.22, .60, .83, .43)]
        for i, sector in enumerate(sectors):
            painter.setPen(QPen(QColor(self.theme["surface"]), 1.4))
            painter.setBrush(colors[i % len(colors)])
            painter.drawPie(rect, round((90 - sector.start) * 16), -round(sector.span * 16))
            painter.save()
            mid = sector.start + sector.span / 2
            painter.rotate(mid)
            painter.translate(0, -radius * .65)
            painter.rotate(-90)
            if 180 < mid % 360 < 360:
                painter.rotate(180)
            grouped = self.pool and self.pool.count > 24
            size = max(8, min(11, radius / (16 if grouped else 14)))
            font = QFont("Segoe UI", round(size), QFont.Weight.DemiBold)
            painter.setFont(font)
            painter.setPen(QColor(self.theme["text"]) if i % 4 in (1, 2) else QColor("#fffafc"))
            available = radius * .66
            label = QFontMetrics(font).elidedText(sector.label, Qt.TextElideMode.ElideRight, round(available))
            painter.drawText(QRectF(-available / 2, -12, available, 24), Qt.AlignmentFlag.AlignCenter, label)
            painter.restore()
        painter.end()
        self.face = image
        self.face_key = key
        return image

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.translate(self.width() / 2, self.height() / 2)
        radius = min(self.width(), self.height()) * .405
        theme = self.theme
        # Stationary dotted orbit and tiny hand-drawn stars frame the spinning disc.
        painter.setPen(QPen(QColor(theme["line"]), 1, Qt.PenStyle.DotLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(0, 0), radius + 23, radius + 23)
        for x, y, r in ((-.88, -.89, 7), (.94, .80, 6), (-1.02, .58, 4)):
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme["accent"]))
            painter.drawPolygon(star_polygon(x * radius, y * radius, r))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(blend(theme["line"], theme["bg"], .35))
        painter.drawEllipse(QPointF(0, 7), radius + 10, radius + 10)
        painter.setBrush(QColor(theme["surface"]))
        painter.setPen(QPen(QColor(theme["accent"]), 2))
        painter.drawEllipse(QPointF(0, 0), radius + 9, radius + 9)
        painter.save()
        painter.rotate(self.angle)
        face = self.wheel_face(radius)
        size = face.deviceIndependentSize()
        painter.drawPixmap(QPointF(-size.width() / 2, -size.height() / 2), face)
        if self.winner is not None and self.pool:
            sector = self.pool.sectors[self.winner]
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(theme["text"]), 3))
            painter.drawPie(QRectF(-radius + 2, -radius + 2, radius * 2 - 4, radius * 2 - 4),
                            round((90 - sector.start) * 16), -round(sector.span * 16))
        painter.restore()
        # Pearl markers are stationary, like a small mechanical fairground wheel.
        for i in range(36):
            a = math.tau * i / 36
            x, y = math.sin(a) * (radius + 5), -math.cos(a) * (radius + 5)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme["accent"] if i % 3 == 0 else theme["line"]))
            painter.drawEllipse(QPointF(x, y), 1.7, 1.7)
        hub_radius = radius * .29
        painter.setBrush(QColor(theme["surface"]))
        painter.setPen(QPen(QColor(theme["line"]), 3))
        painter.drawEllipse(QPointF(0, 3), hub_radius, hub_radius)
        painter.setPen(QPen(QColor(theme["accent"]), 1))
        painter.drawEllipse(QPointF(0, 0), hub_radius, hub_radius)
        elapsed = time.monotonic() - self.started if self.busy else 0
        if self.party_started:
            elapsed = time.monotonic() - self.party_started
        frame = (int(elapsed * 6) % len(self.art.frames)) if self.busy or self.party_started else 0
        sprite = self.art.sprite(frame, hub_radius * 1.72, self.devicePixelRatioF())
        side = hub_radius * 1.72
        painter.drawPixmap(QRectF(-side / 2, -side / 2, side, side), sprite, QRectF(sprite.rect()))
        # The pointer springs backwards as notches pass, then settles at twelve.
        painter.save()
        painter.translate(0, -radius - 16)
        painter.rotate(-self.kick * 22)
        path = QPainterPath(QPointF(-10, -5))
        path.quadTo(0, -10, 10, -5)
        path.lineTo(0, 19)
        path.closeSubpath()
        painter.setPen(QPen(QColor(theme["surface"]), 2))
        painter.setBrush(QColor(theme["text"]))
        painter.drawPath(path)
        painter.restore()
        if self.party_started:
            age = time.monotonic() - self.party_started
            if age < .8:
                painter.setOpacity(1 - age / .8)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor(theme["accent"]), 2))
                painter.drawEllipse(QPointF(0, 0), hub_radius + age * radius, hub_radius + age * radius)
            painter.setOpacity(max(0, 1 - age / 2.6))
            for vx, vy, phase, size, kind in self.particles:
                x = vx * radius * age * 1.5
                y = -vy * radius * age * 1.9 + radius * age * age * .95
                painter.save()
                painter.translate(x, y)
                painter.rotate(math.degrees(phase) + age * 170)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(theme["accent"] if kind != 1 else theme["muted"]))
                if kind == 0:
                    painter.drawPath(heart_path(0, 0, size))
                elif kind == 1:
                    painter.drawPolygon(star_polygon(0, 0, size))
                else:
                    painter.drawRoundedRect(QRectF(-size / 2, -size, size, size * 1.6), 1, 1)
                painter.restore()
        painter.end()


class WheelDialog(QDialog):
    def __init__(self, controller):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.controller = controller
        self.preferences = controller.preferences
        self.theme = THEMES[self.preferences["theme"]]
        self.pool = None
        self.pending = None
        self.result = None
        self.draw_count = 0
        self.disposed = False
        self.setWindowTitle("Vòng quay của Mo · Bầy Mo")
        self.setFont(QFont("Segoe UI", 10))
        self.resize(820, 600)
        self.setMinimumSize(390, 540)
        self.setStyleSheet(stylesheet(self.theme) + f"""
            QWidget {{font-family:'Segoe UI';font-size:13px;}}
            QLabel#heading {{font-family:'{self.preferences['font']}';font-size:25px;}}
            QPushButton#mode {{padding:9px 8px;border-radius:10px;}}
            QPushButton#mode:checked {{background:{self.theme['soft']};border:1px solid {self.theme['accent']};color:{self.theme['text']};font-weight:600;}}
            QPushButton#primary {{font-size:17px;font-weight:600;padding:13px;}}
            QLabel#eyebrow {{font-size:10px;font-weight:600;color:{self.theme['accent']};}}
            QLabel#result {{font-size:23px;font-weight:600;}}
            QLabel#error {{font-size:12px;color:{self.theme['text']};}}
            QSpinBox {{font-size:15px;font-weight:600;min-height:27px;}}
        """)
        draft = getattr(controller, "wheel_draft", {})
        self.number_range = (draft.get("low", 1), draft.get("high", 100))
        self.number_excluded = set(draft.get("excluded", ()))
        self.group_depleted = draft.get("group_depleted", False)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 16)
        root.setSpacing(6)
        header = QHBoxLayout()
        brand = plain_label("BẦY MO  /  GÓC MAY MẮN", "eyebrow")
        header.addWidget(brand, 1)
        self.sound_button = QCheckBox("Âm thanh")
        self.sound_button.setToolTip("Tiếng nấc và giai điệu khi Mo chọn xong")
        self.sound_button.setChecked(controller.store.settings.value("wheel/sound", True, type=bool))
        header.addWidget(self.sound_button)
        root.addLayout(header)
        title = plain_label("Để Mo chọn cho.", "heading")
        title.setFont(QFont(self.preferences["font"], 21, QFont.Weight.DemiBold))
        root.addWidget(title)
        subtitle = plain_label(f"{self.preferences['recipient']}, nhập xong là quay được rồi.", "caption")
        subtitle.setWordWrap(True)
        root.addWidget(subtitle)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        host = QWidget()
        host.setObjectName("scrollContents")
        scroll.setWidget(host)
        self.body = QBoxLayout(QBoxLayout.Direction.LeftToRight, host)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(22)
        root.addWidget(scroll, 1)
        self.stage = QWidget()
        stage_layout = QVBoxLayout(self.stage)
        stage_layout.setContentsMargins(0, 0, 0, 0)
        stage_layout.setSpacing(3)
        self.canvas = WheelCanvas(self.preferences)
        stage_layout.addWidget(self.canvas, 1)
        self.result_caption = plain_label("MO ĐANG ĐỢI BẠN", "eyebrow")
        self.result_caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        stage_layout.addWidget(self.result_caption)
        self.result_label = plain_label("Một vòng quay, một chút vui.", "result")
        self.result_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.result_label.setWordWrap(True)
        self.result_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.result_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        stage_layout.addWidget(self.result_label)
        self.body.addWidget(self.stage, 3)
        self.controls = QWidget()
        self.controls.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.controls.setMaximumWidth(300)
        controls = QVBoxLayout(self.controls)
        controls.setContentsMargins(0, 12, 0, 0)
        controls.setSpacing(8)
        modes = QHBoxLayout()
        modes.setSpacing(6)
        self.mode_buttons = []
        for index, label in enumerate(("Quay số", "Chọn trong nhóm")):
            button = QPushButton(label)
            button.setObjectName("mode")
            button.setCheckable(True)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _=False, i=index: self.set_mode(i))
            modes.addWidget(button)
            self.mode_buttons.append(button)
        controls.addLayout(modes)
        self.pages = QStackedWidget()
        self.pages.setMinimumWidth(0)
        self.pages.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        numbers = QWidget()
        number_layout = QVBoxLayout(numbers)
        number_layout.setContentsMargins(0, 0, 0, 0)
        number_layout.setSpacing(8)
        number_row = QHBoxLayout()
        self.low = QSpinBox()
        self.high = QSpinBox()
        for spin, label, value in ((self.low, "Từ số", draft.get("low", 1)),
                                   (self.high, "Đến số", draft.get("high", 100))):
            spin.setRange(-NUMBER_LIMIT, NUMBER_LIMIT)
            spin.setValue(value)
            spin.setMinimumWidth(0)
            spin.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            spin.setKeyboardTracking(False)
            spin.setAccessibleName(label)
            column = QVBoxLayout()
            text = plain_label(label, "caption")
            text.setBuddy(spin)
            column.addWidget(text)
            column.addWidget(spin)
            number_row.addLayout(column)
        number_layout.addLayout(number_row)
        number_hint = plain_label("Lấy cả hai đầu, hỗ trợ số âm. Số đã trúng tự loại khỏi lượt sau.", "caption")
        number_hint.setWordWrap(True)
        number_layout.addWidget(number_hint)
        number_layout.addStretch()
        self.pages.addWidget(numbers)
        items = QWidget()
        item_layout = QVBoxLayout(items)
        item_layout.setContentsMargins(0, 0, 0, 0)
        item_layout.setSpacing(7)
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Mỗi dòng một lựa chọn…\nTrà sữa\nCà phê\nĐi dạo cùng Mo\n\nDán bằng dấu phẩy / chấm phẩy cũng được.")
        self.editor.setPlainText(draft.get("items", ""))
        self.editor.setMinimumHeight(110)
        self.editor.setMaximumHeight(140)
        self.editor.setAccessibleName("Các lựa chọn, mỗi dòng một mục")
        self.editor.setTabChangesFocus(True)
        label = plain_label("Bạn muốn Mo chọn trong…", "caption")
        label.setBuddy(self.editor)
        item_layout.addWidget(label)
        item_layout.addWidget(self.editor)
        self.pages.addWidget(items)
        controls.addWidget(self.pages)
        self.summary = plain_label("", "caption")
        self.summary.setWordWrap(True)
        controls.addWidget(self.summary)
        self.error = plain_label("", "error")
        self.error.setWordWrap(True)
        self.error.setAccessibleName("Thông báo nhập liệu")
        controls.addWidget(self.error)
        self.spin_button = QPushButton("Quay cùng Mo")
        self.spin_button.setObjectName("primary")
        self.spin_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.spin_button.setDefault(True)
        self.spin_button.clicked.connect(self.spin)
        controls.addWidget(self.spin_button)
        self.copy_button = QPushButton("Sao chép kết quả")
        self.copy_button.setAutoDefault(False)
        self.copy_button.clicked.connect(self.copy_result)
        self.copy_button.hide()
        controls.addWidget(self.copy_button)
        controls.addStretch()
        self.body.addWidget(self.controls, 2)
        footer = QHBoxLayout()
        self.note = plain_label("Bốc đều từng lựa chọn · bấm Mo hoặc Ctrl+Enter để quay.", "caption")
        self.note.setWordWrap(True)
        footer.addWidget(self.note, 1)
        close = QPushButton("Thu lại")
        close.setAutoDefault(False)
        close.clicked.connect(self.close)
        footer.addWidget(close)
        root.addLayout(footer)
        self.sound = WheelSound(self, silent=controller.test_mode)
        self.sound.set_enabled(self.sound_button.isChecked())
        self.sound.unavailable.connect(self.audio_unavailable)
        if self.sound.failed:
            self.audio_unavailable()
        self.sound_button.toggled.connect(self.toggle_sound)
        self.canvas.tick.connect(lambda: self.sound.play("tick"))
        self.canvas.landed.connect(self.reveal)
        self.canvas.spin_requested.connect(self.spin)
        self.shortcut = QShortcut(QKeySequence("Ctrl+Return"), self)
        self.shortcut.activated.connect(self.spin)
        self.editor.textChanged.connect(self.items_edited)
        self.low.valueChanged.connect(self.refresh)
        self.high.valueChanged.connect(self.refresh)
        self.set_mode(draft.get("mode", 0))
        screen = QApplication.screenAt(controller.pet.geometry().center()) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        self.resize(min(self.width(), area.width() - 20), min(self.height(), area.height() - 20))
        self.move(clamp_window(area.center() - self.rect().center(), self.size(), screen))

    def set_mode(self, mode):
        if self.canvas.busy:
            return
        self.mode = mode
        self.pages.setCurrentIndex(mode)
        self.pages.setFixedHeight(175 if mode else 108)
        for i, button in enumerate(self.mode_buttons):
            button.setChecked(i == mode)
        self.refresh()

    def read_pool(self):
        if self.mode == 0:
            self.low.interpretText()
            self.high.interpretText()
            bounds = (self.low.value(), self.high.value())
            if bounds != self.number_range:
                self.number_range = bounds
                self.number_excluded.clear()
            return WheelPool(low=bounds[0], high=bounds[1], excluded=self.number_excluded)
        if self.group_depleted and not self.editor.toPlainText().strip():
            raise ExhaustedPool("Đã quay hết nhóm này. Dán nhóm mới để Mo chọn tiếp nhé.")
        return WheelPool.from_text(self.editor.toPlainText())

    def items_edited(self):
        self.group_depleted = False
        self.refresh()

    def refresh(self, *_, update_canvas=True, keep_caption=False):
        if self.canvas.busy or self.disposed:
            return
        old_pool = self.canvas.pool
        exhausted = False
        try:
            pool = self.read_pool()
        except ExhaustedPool as error:
            exhausted = True
            self.pool = None
            self.error.setText("")
            self.summary.setText(str(error))
        except ValueError as error:
            self.pool = None
            self.error.setText(str(error))
            self.summary.setText("Dán danh sách là dùng được ngay." if self.mode else "Mo cần một khoảng số hợp lệ.")
        else:
            self.pool = pool
            self.error.setText("")
            if self.mode:
                message = f"Còn {pool.count} lựa chọn · mục trúng tự loại khỏi nhóm."
                if pool.duplicates:
                    message += f" Đã gộp {pool.duplicates} mục trùng."
                if pool.count > 24:
                    message += " Vành chia nhóm theo thứ tự nhập."
            else:
                message = f"Còn {pool.count:,} số trong khoảng {pool.low} đến {pool.high}.".replace(",", ".")
                if pool.excluded:
                    message += f" Đã loại {len(pool.excluded)} số trúng."
                if pool.count > 24:
                    message += " Vành chia nhóm; bốc đều từng số."
            self.summary.setText(message)
        changed = ((old_pool is None) != (self.pool is None) or
                   old_pool is not None and self.pool is not None and
                   (old_pool.low, old_pool.high, old_pool.items, old_pool.excluded) !=
                   (self.pool.low, self.pool.high, self.pool.items, self.pool.excluded))
        if update_canvas and (changed or self.canvas.pool is None):
            self.canvas.set_pool(self.pool)
        self.spin_button.setText("Đã quay hết" if exhausted else "Quay thêm một vòng" if self.draw_count else "Quay cùng Mo")
        self.spin_button.setEnabled(self.pool is not None)
        self.error.setVisible(bool(self.error.text()))
        self.canvas.hub.setEnabled(self.pool is not None)
        if self.result is not None and not keep_caption:
            self.result_caption.setText("KẾT QUẢ VÒNG TRƯỚC")

    def spin(self):
        if self.canvas.busy or self.disposed:
            return
        # Interpret pending spinbox edits and paste immediately, without waiting
        # for debounce or requiring an extra Apply button.
        self.refresh()
        if self.pool is None:
            return
        self.pending = self.pool.draw(self.canvas.angle)
        self.pending_value = self.pool.value(self.pending[0])
        self.draw_pool = self.pool
        for widget in (*self.mode_buttons, self.pages):
            widget.setEnabled(False)
        self.spin_button.setEnabled(False)
        self.spin_button.setText("Mo đang chọn…")
        self.copy_button.hide()
        self.result_caption.setText("HỒI HỘP MỘT CHÚT NHA")
        self.result_label.setText("Mo quay rồi đây…")
        self.result_label.setToolTip("")
        self.result_label.setStyleSheet("font-size:23px;")
        self.sound.play("start")
        self.canvas.start(self.pending[2])

    def reveal(self):
        if self.disposed or self.pending is None:
            return
        previous = self.result
        self.result = self.pending_value
        self.draw_count += 1
        self.result_caption.setText("MO CHỌN ĐƯỢC RỒI !")
        self.result_label.setText(self.result)
        self.result_label.setToolTip(self.result)
        size = 23 if len(self.result) < 30 else 17 if len(self.result) < 80 else 13
        self.result_label.setStyleSheet(f"font-size:{size}px;")
        self.spin_button.setText("Quay thêm một vòng")
        self.spin_button.setEnabled(True)
        self.copy_button.setText("Sao chép kết quả")
        self.copy_button.show()
        for widget in (*self.mode_buttons, self.pages):
            widget.setEnabled(True)
        history = f"Vòng {self.draw_count} · trước đó: {previous}" if previous is not None else "Thích thì quay thêm, Mo vẫn ở đây."
        self.result_caption.setToolTip(history)
        self.sound.play("win")
        self.controller.play("celebrate")
        self.pending = None
        if self.draw_pool.items is None:
            self.number_excluded.add(int(self.result))
        else:
            remaining = [item for item in self.draw_pool.items if item != self.result]
            blocked = self.editor.blockSignals(True)
            self.editor.setPlainText("\n".join(remaining))
            self.editor.blockSignals(blocked)
            self.group_depleted = not remaining
        # Keep the landed wheel/celebration visible while the next pool updates.
        self.refresh(update_canvas=False, keep_caption=True)

    def copy_result(self):
        if self.result is not None:
            QApplication.clipboard().setText(self.result)
            self.copy_button.setText("Đã sao chép")

    def toggle_sound(self, enabled):
        self.sound.set_enabled(enabled)
        self.controller.store.settings.setValue("wheel/sound", enabled)
        self.controller.store.settings.sync()

    def audio_unavailable(self):
        self.sound_button.setToolTip("Máy chưa phát được âm thanh. Bạn vẫn quay bình thường nhé.")
        self.note.setText("Âm thanh chưa sẵn sàng · vòng quay vẫn dùng bình thường.")

    def resizeEvent(self, event):
        if hasattr(self, "body"):
            compact = self.width() < 700
            self.body.setDirection(QBoxLayout.Direction.TopToBottom if compact else QBoxLayout.Direction.LeftToRight)
            self.controls.setMaximumWidth(16777215 if compact else 300)
            self.canvas.setMinimumSize(220 if compact else 260, 220 if compact else 260)
            self.editor.setMaximumHeight(115 if compact else 180)
            self.body.setSpacing(6 if compact else 22)
        super().resizeEvent(event)

    def done(self, result):
        self.dispose()
        super().done(result)

    def closeEvent(self, event):
        self.dispose()
        super().closeEvent(event)

    def dispose(self):
        if self.disposed:
            return
        self.disposed = True
        self.controller.wheel_draft = dict(mode=self.mode, low=self.low.value(), high=self.high.value(), items=self.editor.toPlainText(),
                                          excluded=sorted(self.number_excluded), group_depleted=self.group_depleted)
        self.canvas.cancel()
        self.sound.stop()
        self.pending = None
