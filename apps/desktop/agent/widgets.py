"""Independent transparent pet and draggable chat. Animation never owns AI work."""
from ..ui_config import ui_caption, ui_format, ui_text, ui_value
import html
import math
import random
import time
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBitmap, QColor, QCursor, QFont, QPainter, QPainterPath, QPen, QPixmap, QRegion, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel,
    QMenu, QPlainTextEdit, QPushButton, QScrollArea, QSizeGrip, QSizePolicy,
    QTextBrowser, QToolButton, QVBoxLayout, QWidget,
)

from ..theme_tokens import colors, events
from ..window_controls import PopupControls
from ..icons import icon
from .motion import ACTIVITIES, Bounds, Motion, pose_for
from .conversation import Conversation


from ..window_controls import AppDialog as QDialog


ASSETS = Path(__file__).resolve().parents[1] / "assets" / "gam"
SKINS = {"pixel": "A · Bò pixel", "round": "B · Pet game tròn", "ink": "C · Nét vẽ tay"}


def clamp_position(position, size, screen=None):
    screen = screen or QApplication.screenAt(position) or QApplication.primaryScreen()
    if not screen:
        return position
    area = screen.availableGeometry()
    return QPoint(max(area.left(), min(position.x(), area.right() - size.width() + 1)),
                  max(area.top(), min(position.y(), area.bottom() - size.height() + 1)))


class PetWindow(QWidget):
    clicked = Signal()
    moved = Signal()
    preferences_requested = Signal()
    hide_requested = Signal()
    reset_requested = Signal()
    stationary_changed = Signal(bool)

    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setObjectName("gamPet")
        self.setAccessibleName(ui_text(ui_value('agent.widgets.PetWindow.__init__.setAccessibleName.1.0')))
        self.setToolTip(ui_text(ui_value('agent.widgets.PetWindow.__init__.setToolTip.1.0')))
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.resize(ui_value('agent.widgets.PetWindow.__init__.resize.1.0'), ui_value('agent.widgets.PetWindow.__init__.resize.1.1'))
        self.frames = []
        self.skin = "pixel"
        self.load_skin(self.skin)
        self.phase = 0
        self.state = "idle"
        self.dragging = False
        self.press_position = None
        self.drag_offset = QPoint()
        self.hovered = False
        self.chat_open = False
        self.walk_enabled = True
        self.motion=Motion();self.last_tick=time.monotonic();self.last_state="idle";self.speed=62
        self.next_action=time.monotonic()+random.uniform(16,30)
        self.reduced_motion = False
        self.direction = 1
        self.badge = False
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.tick)
        self.rendered = QPixmap()
        self.cloud_rect = QRect()
        self.scaled_frames = {}

    def load_skin(self, skin):
        self.skin = skin if skin in SKINS else "pixel"
        self.frames = []
        if hasattr(self, "scaled_frames"):
            self.scaled_frames.clear()
        atlas = QPixmap(str(ASSETS / (self.skin + ".png")))
        if not atlas.isNull():
            for row in range(3):
                for col in range(4):
                    left, top = round(col * atlas.width() / 4), round(row * atlas.height() / 3)
                    right, bottom = round((col + 1) * atlas.width() / 4), round((row + 1) * atlas.height() / 3)
                    self.frames.append(atlas.copy(left, top, right - left, bottom - top))

    def tick(self):
        self.phase += 1
        now=time.monotonic();dt=min(.12,max(.001,now-self.last_tick));self.last_tick=now
        if self.state!=self.last_state:
            self.motion.play({"working":"read","done":"celebrate","error":"shy"}.get(self.state,"walk" if self.walk_enabled else "idle"));self.last_state=self.state
        self.motion.paused=not self.walk_enabled
        if self.motion.action=="walk" and not self.walk_enabled:self.motion.play("idle")
        elif self.motion.action=="idle" and self.walk_enabled:self.motion.play("walk")
        if not self.dragging:
            area=self.screen().availableGeometry();bounds=Bounds(area.x(),area.y(),area.width(),area.height())
            if self.motion.position is None:self.motion.reset(bounds,self.width(),self.x())
            old=self.pos()
            x,y=self.motion.step(dt,bounds,self.width(),self.speed,hold=self.chat_open or self.hovered or self.state!="idle",reduced=self.reduced_motion)
            self.move(round(x),round(y));self.direction=self.motion.direction
            if self.pos()!=old:self.moved.emit()
            if now>=self.next_action and self.state=="idle" and self.motion.on_floor and not self.chat_open and not self.reduced_motion:
                self.motion.play(random.choice(["wave","hearts","jump","graze","stretch","sleep","dance"]))
                self.next_action=now+random.uniform(20,40)
        self.render_frame(self.motion.moving)

    def play(self,action):
        if action in ACTIVITIES:self.motion.play(action);self.next_action=time.monotonic()+30;self.render_frame()

    def sync_position(self):
        area=self.screen().availableGeometry()
        self.motion.drag_to(self.x(),self.y(),Bounds(area.x(),area.y(),area.width(),area.height()),self.width())

    def render_frame(self, walking=False):
        if not self.frames:
            return
        if self.dragging:
            index = 11
        elif self.state == "working":
            index = 8
        elif self.state == "done":
            index = 9
        elif self.state == "error":
            index = 10
        elif walking:
            index = 4 + (self.phase // 4) % 4
        elif self.reduced_motion:
            index = 0
        else:
            # Long neutral pause, brief breath and blink; no constant rapid cycling.
            phase = self.phase % 128
            index = 2 if 100 <= phase <= 103 else 1 if 48 <= phase <= 60 else 0
        phase=self.motion.phase;progress=self.motion.phase_progress
        pose=pose_for(self.skin,self.motion.action,self.motion.clock,self.motion.progress)
        if self.state=="idle" and not self.dragging:
            index=pose["frame"] if (walking or self.motion.action not in ("walk","idle")) else index
        if phase in ("bump","slip"):index=10
        elif phase=="fall":index=11
        elif phase=="climb":index=4+(self.phase//4)%4
        key = (index, self.width(), self.height(),self.devicePixelRatioF())
        if key not in self.scaled_frames:
            mode = Qt.TransformationMode.FastTransformation if self.skin == "pixel" else Qt.TransformationMode.SmoothTransformation
            self.scaled_frames[key] = self.frames[index].scaled(self.size() * .74 *self.devicePixelRatioF(), Qt.AspectRatioMode.KeepAspectRatio, mode)
            self.scaled_frames[key].setDevicePixelRatio(self.devicePixelRatioF())
        sprite=self.scaled_frames[key];ratio=self.devicePixelRatioF()
        self.rendered=QPixmap(round(self.width()*ratio),round(self.height()*ratio));self.rendered.setDevicePixelRatio(ratio);self.rendered.fill(Qt.GlobalColor.transparent)
        painter=QPainter(self.rendered);painter.setRenderHint(QPainter.RenderHint.Antialiasing);painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,self.skin!="pixel")
        lift=0 if self.reduced_motion else pose["lift"]*self.width()/140
        sx,sy=(1.,1.) if self.reduced_motion else (pose["sx"],pose["sy"])
        if phase=="bump":sx*=1-.18*math.sin(progress*math.pi);sy*=1+.1*math.sin(progress*math.pi)
        elif phase=="land":sx*=1+.22*math.sin(progress*math.pi);sy*=1-.22*math.sin(progress*math.pi);lift+=abs(math.sin(progress*math.pi*2))*3
        elif phase=="slip":lift+=math.sin(progress*24)*2
        painter.save();painter.translate(self.width()/2,self.height()*.55-lift)
        painter.rotate(self.motion.rotation+(0 if self.reduced_motion else pose["angle"]))
        facing=self.motion.facing;painter.scale((max(.08,abs(facing))*(1 if facing>=0 else -1))*sx,sy)
        painter.drawPixmap(round(-sprite.deviceIndependentSize().width()/2),round(-sprite.deviceIndependentSize().height()/2),sprite);painter.restore()
        self.draw_effects(painter,phase,progress);painter.end()
        small=self.rendered.toImage().scaled(self.size());region=QRegion(QBitmap.fromImage(small.createAlphaMask()))
        angle = -.9 if self.reduced_motion else self.phase * .024
        cloud_width = max(18, round(self.width() * .23))
        self.cloud_rect = QRect(round(self.width() * .5 + self.width() * .34 * math.cos(angle) - cloud_width / 2),
                                round(self.height() * .44 + self.height() * .25 * math.sin(angle) - cloud_width * .3),
                                cloud_width, round(cloud_width * .66))
        self.cloud_in_front = math.sin(angle) > 0
        region |= QRegion(self.cloud_rect, QRegion.RegionType.Ellipse)
        if self.badge:
            region |= QRegion(QRect(self.width() - 23, 10, 16, 16), QRegion.RegionType.Ellipse)
        if QApplication.platformName()!="offscreen":self.setMask(region)
        self.update()

    def draw_effects(self,painter,phase,progress):
        painter.save();painter.scale(self.width()/120,self.height()/120)
        painter.setPen(QPen(QColor(ui_value('agent.widgets.color.2')),2,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
        if phase in ("climb","slip","fall"):
            for i in range(3):
                x=13+i*8 if self.direction>0 else 107-i*8
                painter.drawLine(x,75-i*12,x+3,65-i*12)
        elif phase=="land":
            for direction in(-1,1):painter.drawEllipse(round(60+direction*(24+progress*18)),101,round(8*(1-progress)+1),3)
        elif phase=="bump":
            x=106 if self.direction>0 else 14
            for i in range(3):painter.drawLine(x,34+i*8,x-self.direction*5,31+i*8)
        action=self.motion.action;t=self.motion.clock
        if action in ("hearts","hug","celebrate"):
            painter.setPen(QColor(ui_value('agent.widgets.color.3')));painter.setFont(QFont(ui_value('agent.widgets.PetWindow.draw_effects.QFont.1.0'),ui_value('agent.widgets.PetWindow.draw_effects.QFont.1.1')))
            for i in range(3):painter.drawText(18+i*35,round(34-(t*15+i*8)%25),"♥")
        elif action=="graze":
            painter.setPen(QPen(QColor(ui_value('agent.widgets.color.5')),2))
            for i in range(7):painter.drawLine(33+i*8,105,30+i*8,95-i%3*3)
        elif action=="sleep":
            painter.setPen(QColor(ui_value('agent.widgets.color.6')));painter.drawText(82,27,"z Z")
        painter.restore()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not getattr(self, "cloud_in_front", False):
            self.draw_cloud(painter)
        if not self.rendered.isNull():
            painter.drawPixmap(0,0,self.rendered)
        if getattr(self, "cloud_in_front", False):
            self.draw_cloud(painter)
        if self.badge:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colors()["accent"]))
            painter.drawEllipse(self.width() - 23, 10, 16, 16)

    def draw_cloud(self, painter):
        r = self.cloud_rect
        if r.isEmpty():
            return
        painter.save()
        painter.translate(r.topLeft())
        painter.scale(r.width() / 30, r.height() / 20)
        painter.setPen(QPen(QColor(ui_value('agent.widgets.color.4')), 1.2))
        painter.setBrush(QColor(ui_value('agent.widgets.color.1')))
        if self.skin == "pixel":
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            path = QPainterPath()
            path.moveTo(2, 9)
            for x, y in [(7, 9), (7, 4), (12, 4), (12, 1), (20, 1), (20, 5), (25, 5),
                         (25, 9), (29, 9), (29, 16), (25, 16), (25, 19), (5, 19), (5, 16), (2, 16)]:
                path.lineTo(x, y)
            path.closeSubpath()
        else:
            path = QPainterPath()
            path.moveTo(7, 18)
            path.cubicTo(-2, 18, -1, 7, 7, 7)
            path.cubicTo(7, -1, 20, -2, 22, 7)
            path.cubicTo(32, 5, 33, 18, 23, 18)
            path.closeSubpath()
        painter.drawPath(path)
        painter.restore()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.render_frame()

    def showEvent(self, event):
        super().showEvent(event)
        self.last_tick=time.monotonic()
        self.timer.start(800 if self.reduced_motion else 40)
        self.render_frame()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def enterEvent(self, event):
        self.hovered = True
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hovered = False
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.press_position = event.globalPosition().toPoint()
            self.drag_offset = self.press_position - self.pos()
        event.accept()

    def mouseMoveEvent(self, event):
        if self.press_position is not None and event.buttons() & Qt.MouseButton.LeftButton:
            point = event.globalPosition().toPoint()
            if (point - self.press_position).manhattanLength() >= QApplication.startDragDistance():
                self.dragging = True
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                self.move(clamp_position(point - self.drag_offset, self.size()))
                self.render_frame()
                self.moved.emit()
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            was_dragging = self.dragging
            self.press_position = None
            self.dragging = False
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.render_frame()
            if was_dragging:
                self.sync_position()
                self.moved.emit()
            else:
                self.clicked.emit()
        event.accept()

    def contextMenuEvent(self, event):
        menu = QMenu()
        menu.addAction(ui_text(ui_value('agent.widgets.PetWindow.contextMenuEvent.addAction.1.0')), ui_text(self.clicked.emit))
        menu.addAction(ui_text(ui_value('agent.widgets.PetWindow.contextMenuEvent.addAction.2.0')), ui_text(self.preferences_requested.emit))
        menu.addAction(ui_text(ui_value('agent.widgets.PetWindow.contextMenuEvent.addAction.3.0')), ui_text(self.reset_requested.emit))
        stationary=menu.addAction(ui_text(ui_value('agent.widgets.PetWindow.contextMenuEvent.addAction.4.0')));stationary.setCheckable(True);stationary.setChecked(not self.walk_enabled)
        stationary.toggled.connect(self.stationary_changed.emit)
        activities=menu.addMenu(ui_text(ui_value('agent.widgets.PetWindow.contextMenuEvent.addMenu.1.0')))
        for action in ("wave","jump","dance","hearts","graze","sleep","stretch","spin"):
            activities.addAction(ui_text(ACTIVITIES[action][0]),ui_text(lambda checked=False,a=action:self.play(a)))
        menu.addSeparator()
        menu.addAction(ui_text(ui_value('agent.widgets.PetWindow.contextMenuEvent.addAction.5.0')), ui_text(self.hide_requested.emit))
        menu.exec(event.globalPos())


class DragHeader(QFrame):
    dragged = Signal()
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.offset = None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.offset = event.globalPosition().toPoint() - self.host.pos()

    def mouseMoveEvent(self, event):
        if self.host.isMaximized():
            return
        if self.offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.host.move(clamp_position(event.globalPosition().toPoint() - self.offset, self.host.size()))
            self.dragged.emit()

    def mouseReleaseEvent(self, event):
        self.offset = None


class ChatInput(QPlainTextEdit):
    submitted = Signal()
    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.submitted.emit()
        else:
            super().keyPressEvent(event)


class ChatWindow(QWidget):
    sent = Signal()
    hidden = Signal()
    settings_requested = Signal()
    new_session = Signal()
    history_requested = Signal()
    context_requested = Signal()
    review_requested = Signal()
    branches_requested = Signal()
    stop_requested = Signal()
    run_requested = Signal()
    connect_requested = Signal()

    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setObjectName("gamChatWindow")
        self.setWindowTitle(ui_text(ui_value('agent.widgets.ChatWindow.__init__.setWindowTitle.1.0')))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMinimumSize(ui_value('agent.widgets.ChatWindow.__init__.setMinimumSize.1.0'), ui_value('agent.widgets.ChatWindow.__init__.setMinimumSize.1.1'))
        self.resize(ui_value('agent.widgets.ChatWindow.__init__.resize.1.0'), ui_value('agent.widgets.ChatWindow.__init__.resize.1.1'))
        self.open_animation=None;self.reduced_motion=False
        root = QVBoxLayout(self); root.setContentsMargins(ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.1.0'), ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.1.1'), ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.1.2'), ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.1.3'))
        surface = QFrame(); surface.setObjectName("gamSurface")
        root.addWidget(surface)
        layout = QVBoxLayout(surface); layout.setContentsMargins(ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.2.0'), ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.2.1'), ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.2.2'), ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.2.3')); layout.setSpacing(ui_value('agent.widgets.ChatWindow.__init__.setSpacing.1.0'))
        self.header = DragHeader(self); row = QHBoxLayout(self.header); row.setContentsMargins(ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.3.0'), ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.3.1'), ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.3.2'), ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.3.3'))
        self.avatar=QLabel();self.avatar.setFixedSize(ui_value('agent.widgets.ChatWindow.__init__.setFixedSize.1.0'),ui_value('agent.widgets.ChatWindow.__init__.setFixedSize.1.1'));self.avatar.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents);row.addWidget(self.avatar)
        name = QLabel(ui_text(ui_value('agent.widgets.ChatWindow.__init__.QLabel.2.0'))); name.setObjectName("gamName"); name.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(name); row.addStretch()
        self.popup_controls = PopupControls(self, surface)
        self.popup_controls.add_buttons(row)
        for text, tooltip, callback in [("···", "Hội thoại, tác vụ và cài đặt", self.options), ("−", "Thu chat · tác vụ tiếp tục chạy", self.hide)]:
            button = QToolButton(); button.setText(ui_caption(button, text)); button.setToolTip(ui_text(tooltip)); button.clicked.connect(callback); row.addWidget(button)
            if text == "⚙":
                button.setText(ui_caption(button, "")); button.setIcon(icon("settings")); button.setIconSize(QSize(ui_value('agent.widgets.ChatWindow.__init__.QSize.1.0'), ui_value('agent.widgets.ChatWindow.__init__.QSize.1.1')))
        layout.addWidget(self.header)
        self.choice = QComboBox(); self.choice.setAccessibleName(ui_text(ui_value('agent.widgets.ChatWindow.__init__.setAccessibleName.1.0')))
        self.choice.setPlaceholderText(ui_text(ui_value('agent.widgets.ChatWindow.__init__.setPlaceholderText.1.0')))
        self.choice.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        layout.addWidget(self.choice)
        self.mode_label = QLabel(ui_text(ui_value('agent.widgets.ChatWindow.__init__.QLabel.3.0')))
        self.mode_label.setObjectName("readerCaption"); self.mode_label.setWordWrap(True)
        layout.addWidget(self.mode_label)
        self.connect_button=QPushButton(ui_text(ui_value('agent.widgets.ChatWindow.__init__.QPushButton.1.0')));self.connect_button.setObjectName("groqConnect")
        self.connect_button.clicked.connect(self.connect_requested.emit);self.connect_button.hide();layout.addWidget(self.connect_button)
        self.messages = Conversation()
        self.messages.setObjectName("gamMessages")
        layout.addWidget(self.messages, 1)
        self.new_messages = QPushButton(ui_text(ui_value('agent.widgets.ChatWindow.__init__.QPushButton.2.0'))); self.new_messages.hide()
        self.new_messages.clicked.connect(self.scroll_bottom); layout.addWidget(self.new_messages)
        self.progress = QLabel(ui_text(ui_value('agent.widgets.ChatWindow.__init__.QLabel.4.0'))); self.progress.setWordWrap(True); self.progress.setObjectName("readerCaption")
        layout.addWidget(self.progress)
        actions = QHBoxLayout(); actions.setSpacing(ui_value('agent.widgets.ChatWindow.__init__.setSpacing.2.0'))
        self.details_button = QPushButton(ui_text(ui_value('agent.widgets.ChatWindow.__init__.QPushButton.3.0'))); self.details_button.clicked.connect(self.branches_requested.emit)
        self.review_button = QPushButton(ui_text(ui_value('agent.widgets.ChatWindow.__init__.QPushButton.4.0'))); self.review_button.clicked.connect(self.review_requested.emit); self.review_button.setEnabled(False)
        self.run_button = QPushButton(ui_text(ui_value('agent.widgets.ChatWindow.__init__.QPushButton.5.0'))); self.run_button.clicked.connect(self.run_requested.emit)
        actions.addWidget(self.details_button); actions.addWidget(self.review_button); actions.addWidget(self.run_button)
        self.task_actions=QWidget();self.task_actions.setLayout(actions);layout.addWidget(self.task_actions)
        self.details_button.hide();self.review_button.hide();self.run_button.hide();self.task_actions.hide()
        attachments=QHBoxLayout();attachments.setContentsMargins(ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.4.0'),ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.4.1'),ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.4.2'),ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.4.3'))
        self.context_toggle=QToolButton();self.context_toggle.setText(ui_caption(self.context_toggle, ui_value('agent.widgets.ChatWindow.__init__.setText.1.0')));self.context_toggle.setCheckable(True)
        self.context_toggle.setToolTip(ui_text(ui_value('agent.widgets.ChatWindow.__init__.setToolTip.1.0')));attachments.addWidget(self.context_toggle)
        attachments.addStretch();layout.addLayout(attachments)
        self.context_panel=QWidget();self.context_panel.hide();context_layout=QVBoxLayout(self.context_panel);context_layout.setContentsMargins(ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.5.0'),ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.5.1'),ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.5.2'),ui_value('agent.widgets.ChatWindow.__init__.setContentsMargins.5.3'));context_layout.setSpacing(ui_value('agent.widgets.ChatWindow.__init__.setSpacing.3.0'))
        self.context_toggle.toggled.connect(self.context_panel.setVisible)
        self.contexts = {}
        chips = QHBoxLayout(); chips.setSpacing(ui_value('agent.widgets.ChatWindow.__init__.setSpacing.4.0'))
        for key, title in [("document", "Tài liệu"), ("problem", "Đề"), ("input", "Input"), ("results", "Kết quả")]:
            check = QCheckBox(ui_text(title)); check.setChecked(key in ("document", "problem")); check.setToolTip(ui_text(ui_value('agent.widgets.ChatWindow.__init__.setToolTip.6.0')))
            self.contexts[key] = check; chips.addWidget(check)
        context_layout.addLayout(chips)
        bottom = QHBoxLayout()
        self.preview_button = QPushButton(ui_text(ui_value('agent.widgets.ChatWindow.__init__.QPushButton.6.0'))); self.preview_button.clicked.connect(self.context_requested.emit)
        self.include_history = QCheckBox(ui_text(ui_value('agent.widgets.ChatWindow.__init__.QCheckBox.1.0'))); self.include_history.setToolTip(ui_text(ui_value('agent.widgets.ChatWindow.__init__.setToolTip.2.0')))
        self.include_history.setChecked(True)
        bottom.addWidget(self.preview_button); bottom.addStretch(); bottom.addWidget(self.include_history)
        context_layout.addLayout(bottom)
        self.allow_tools = QCheckBox(ui_text(ui_value('agent.widgets.ChatWindow.__init__.QCheckBox.2.0')))
        self.allow_tools.setChecked(True)
        self.allow_tools.setToolTip(ui_text(ui_value('agent.widgets.ChatWindow.__init__.setToolTip.3.0')))
        context_layout.addWidget(self.allow_tools)
        layout.addWidget(self.context_panel)
        compose=QHBoxLayout();compose.setSpacing(ui_value('agent.widgets.ChatWindow.__init__.setSpacing.5.0'))
        self.input = ChatInput(); self.input.setFixedHeight(ui_value('agent.widgets.ChatWindow.__init__.setFixedHeight.1.0'))
        self.input.document().setDocumentMargin(0);self.input.textChanged.connect(self.resize_input)
        self.input.setPlaceholderText(ui_text(ui_value('agent.widgets.ChatWindow.__init__.setPlaceholderText.2.0')))
        self.input.submitted.connect(self.sent.emit)
        compose.addWidget(self.input,1)
        self.quick = QComboBox(self); self.quick.addItems(["Gợi ý tác vụ…", "Giải thích code", "Tìm lỗi & đề xuất sửa", "Rà đề & ràng buộc", "Viết file sinh test", "Cấu hình NoCode"])
        self.quick.currentIndexChanged.connect(self.quick_prompt)
        self.quick.hide()
        self.stop_button = QPushButton(ui_text(ui_value('agent.widgets.ChatWindow.__init__.QPushButton.7.0'))); self.stop_button.clicked.connect(self.stop_requested.emit); self.stop_button.setEnabled(False)
        self.stop_button.hide()
        self.send_button = QPushButton(ui_text(ui_value('agent.widgets.ChatWindow.__init__.QPushButton.8.0'))); self.send_button.setObjectName("gamSend"); self.send_button.clicked.connect(self.sent.emit)
        self.send_button.setFixedSize(ui_value('agent.widgets.ChatWindow.__init__.setFixedSize.2.0'),ui_value('agent.widgets.ChatWindow.__init__.setFixedSize.2.1'));self.send_button.setToolTip(ui_text(ui_value('agent.widgets.ChatWindow.__init__.setToolTip.4.0')));self.send_button.setAccessibleName(ui_text(ui_value('agent.widgets.ChatWindow.__init__.setAccessibleName.2.0')))
        compose.addWidget(self.stop_button);compose.addWidget(self.send_button)
        layout.addLayout(compose)
        grip=QSizeGrip(self);grip.setFixedSize(ui_value('agent.widgets.ChatWindow.__init__.setFixedSize.3.0'),ui_value('agent.widgets.ChatWindow.__init__.setFixedSize.3.1'));layout.addWidget(grip,0,Qt.AlignmentFlag.AlignRight)
        events.changed.connect(self.apply_style)
        self.apply_style()

    def apply_style(self, *_):
        c = colors()
        self.setStyleSheet(ui_format('agent.widgets.stylesheet.1', v0=c['surface'], v1=c['line'], v2=c['text'], v3=c['text'], v4=c['raised'], v5=c['text'], v6=c['accent'], v7=c['line'], v8=c['selection'], v9=c['text'], v10=c['raised']))

    def options(self):
        menu=QMenu(ui_text(self));menu.addAction(ui_text(ui_value('agent.widgets.ChatWindow.options.addAction.1.0')),ui_text(self.new_session.emit));menu.addAction(ui_text(ui_value('agent.widgets.ChatWindow.options.addAction.2.0')),ui_text(self.history_requested.emit))
        tasks=menu.addMenu(ui_text(ui_value('agent.widgets.ChatWindow.options.addMenu.1.0')))
        for index in range(1,self.quick.count()):tasks.addAction(ui_text(self.quick.itemText(index)),ui_text(lambda checked=False,i=index:self.quick_prompt(i)))
        menu.addAction(ui_text(ui_value('agent.widgets.ChatWindow.options.addAction.3.0')),ui_text(self.branches_requested.emit));menu.addAction(ui_text(ui_value('agent.widgets.ChatWindow.options.addAction.4.0')),ui_text(self.run_requested.emit))
        menu.addSeparator();menu.addAction(ui_text(ui_value('agent.widgets.ChatWindow.options.addAction.5.0')),ui_text(self.settings_requested.emit))
        menu.exec(self.header.mapToGlobal(QPoint(self.header.width()-25,self.header.height())))

    def resize_input(self):
        lines=max(1,self.input.document().blockCount());height=min(106,max(42,lines*self.input.fontMetrics().lineSpacing()+20))
        self.input.setFixedHeight(height)

    def showEvent(self,event):
        super().showEvent(event);self.messages.follow_tail=True;QTimer.singleShot(0,self,self.scroll_bottom)
        if not self.reduced_motion:
            from PySide6.QtCore import QPropertyAnimation, QEasingCurve
            if self.open_animation:self.open_animation.stop();self.open_animation.deleteLater()
            self.open_animation=QPropertyAnimation(self,b"windowOpacity",self);self.open_animation.setDuration(160)
            self.open_animation.setStartValue(.4);self.open_animation.setEndValue(1);self.open_animation.setEasingCurve(QEasingCurve.Type.OutCubic);self.open_animation.start()
        else:self.setWindowOpacity(1)

    def quick_prompt(self, index):
        prompts = {1: "Giải thích code đang chọn và độ phức tạp.",
                   2: "Tìm lỗi trong tài liệu đính kèm, rà trường hợp biên và đề xuất bản sửa đầy đủ để review.",
                   3: "Rà đề bài: Input, Output, ràng buộc, ví dụ và những chỗ còn mơ hồ. Đề xuất Markdown cải thiện nếu có.",
                   4: "Viết file sinh test Python cho đề đính kèm, có seed, phân bổ random và các trường hợp biên. Trả khối magide-file.",
                   5: "Đề xuất cấu hình NoCode phù hợp đề đính kèm: cận, ràng buộc, seed, nhóm biên và random. Trả khối magide-generator để mở UI xem trước."}
        if index in prompts:
            self.input.setPlainText(prompts[index]); self.input.setFocus(); self.quick.setCurrentIndex(0)

    def set_transcript(self, entries):
        self.messages.reduced_motion=self.reduced_motion
        self.messages.sync(entries)
        self.new_messages.setVisible(not self.messages.follow_tail)

    def scroll_bottom(self):
        bar = self.messages.verticalScrollBar();self.messages.follow_tail=True;bar.setValue(bar.maximum());self.new_messages.hide()

    def hideEvent(self, event):
        self.hidden.emit()
        super().hideEvent(event)

    def closeEvent(self, event):
        event.ignore(); self.hide()


def message_html(who, text, user=False):
    import re
    c = colors()
    text = re.sub(r"```magide-(?:edit|file|generator)\s*\n.*?\n```", "[Có bản đề xuất · bấm Xem bản sửa để review]", text, flags=re.S)
    safe = html.escape(text)
    return (f'<table width="100%" cellspacing="0" cellpadding="10"><tr><td bgcolor="{c["selection"] if user else c["surface"]}" align="{"right" if user else "left"}">'
            f'<span style="color:{c["muted"]};font-size:11px">{html.escape(who)}</span><br>'
            f'<span style="color:{c["text"]};white-space:pre-wrap">{safe.replace(chr(10), "<br>")}</span>'
            '</td></tr></table>')
