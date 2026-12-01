"""Pastel pet surfaces, a tiny notice and a private two-way letter corner."""

from PySide6.QtCore import QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBitmap, QFont, QFontDatabase, QIcon, QPixmap, QRegion
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout,
    QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QPlainTextEdit,
    QPushButton, QScrollArea, QSizeGrip, QSlider, QSpinBox, QTabWidget, QTextBrowser,
    QToolButton, QVBoxLayout, QWidget,
)

from .art import Art, glyph
from .model import ACTIVITIES, SKINS, THEMES, SHARING_SESSION_SECONDS


def clamp_window(point, size, screen=None):
    screen = screen or QApplication.screenAt(point) or QApplication.primaryScreen()
    if not screen: return point
    area = screen.availableGeometry()
    return QPoint(max(area.left(),min(point.x(),area.right()-size.width()+1)),
                  max(area.top(),min(point.y(),area.bottom()-size.height()+1)))


def stylesheet(theme):
    return f"""
    QWidget {{ color:{theme['text']}; }}
    QDialog {{ background:{theme['bg']}; }}
    QFrame#paper {{ background:{theme['bg']}; border:1px solid {theme['line']};border-radius:22px; }}
    QFrame#gift {{ background:{theme['soft']};border-radius:12px; }}
    QLabel#heading {{font-size:22px;font-weight:600;}}
    QLabel#caption {{color:{theme['muted']};font-size:12px;}}
    QTextBrowser {{background:{theme['surface']};border:0;border-radius:12px;padding:10px;}}
    QPlainTextEdit,QLineEdit,QComboBox,QSpinBox {{background:{theme['surface']};border:1px solid {theme['line']};border-radius:9px;padding:7px;selection-background-color:{theme['selection']};}}
    QComboBox {{min-height:24px;}} QComboBox QAbstractItemView {{background:{theme['surface']};selection-background-color:{theme['selection']};}}
    QPushButton {{background:{theme['surface']};border:1px solid {theme['line']};border-radius:11px;padding:8px 13px;}}
    QPushButton:hover {{background:{theme['soft']};border-color:{theme['accent']};}}
    QPushButton:pressed {{background:{theme['selection']};}}
    QPushButton#primary {{background:{theme['accent']};color:#fffafc;border:0;}}
    QPushButton#primary:hover {{background:{theme['text']};}}
    QPushButton:disabled {{color:{theme['muted']};}}
    QToolButton {{background:transparent;border:0;border-radius:8px;padding:6px;}}
    QToolButton:hover {{background:{theme['soft']};}}
    QTabWidget::pane {{border:0;}}
    QTabBar::tab {{padding:10px 12px;border-bottom:2px solid transparent;}}
    QTabBar::tab:selected {{color:{theme['accent']};border-bottom-color:{theme['accent']};}}
    QScrollArea {{border:0;background:transparent;}}
    QWidget#scrollContents {{background:{theme['bg']};}}
    QComboBox::drop-down {{border:0;width:24px;}}
    QSpinBox::up-button,QSpinBox::down-button {{border:0;width:21px;}}
    QCheckBox {{spacing:10px;padding:5px 0;}}
    QCheckBox::indicator {{width:17px;height:17px;border:1px solid {theme['line']};border-radius:5px;background:{theme['surface']};}}
    QCheckBox::indicator:checked {{background:{theme['accent']};border-color:{theme['accent']};}}
    QSlider::groove:horizontal {{height:5px;border-radius:2px;background:{theme['line']};}}
    QSlider::handle:horizontal {{width:16px;margin:-6px 0;border-radius:8px;background:{theme['accent']};}}
    """


class PetWindow(QWidget):
    clicked = Signal()
    action_requested = Signal(str)
    settings_requested = Signal()
    gallery_requested = Signal()
    wheel_requested = Signal()
    hide_requested = Signal()
    quit_requested = Signal()
    stationary_changed = Signal(bool)
    moved = Signal(QPoint, bool)

    def __init__(self, art, preferences):
        super().__init__(None, Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Bầy Mo")
        self.setAccessibleName("Bầy Mo — bấm để trò chuyện, kéo để di chuyển")
        self.setToolTip("Bầy Mo · bấm để mở góc nhỏ · kéo để di chuyển · chuột phải để chọn trò")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.art = art; self.preferences = preferences; self.image = None; self.hit_region = QRegion()
        self.dragging = False; self.hovered = False; self.press = None; self.offset = QPoint(); self.suppress_release = False; self.ticks=0

    def update_art(self, motion, *, badge=False):
        self.image = self.art.render(self.width(),motion,self.preferences,dragging=self.dragging,badge=badge,dpr=self.devicePixelRatioF())
        self.ticks += 1
        if self.ticks % 3 == 0 or self.hit_region.isEmpty():
            # Mouse hit testing uses logical pixels even on mixed-DPI monitors.
            small=self.image.scaled(self.width(),self.height(),Qt.AspectRatioMode.IgnoreAspectRatio,Qt.TransformationMode.FastTransformation)
            small.setDevicePixelRatio(1)
            self.hit_region=QRegion(QBitmap.fromImage(small.createAlphaMask(Qt.ImageConversionFlag.ThresholdDither)))
            if QApplication.platformName() != "offscreen": self.setMask(self.hit_region)
        self.update()

    def paintEvent(self, event):
        from PySide6.QtGui import QPainter
        if self.image is not None:
            painter=QPainter(self);painter.drawImage(QPoint(0,0),self.image)

    def enterEvent(self,event): self.hovered=True;super().enterEvent(event)
    def leaveEvent(self,event): self.hovered=False;super().leaveEvent(event)

    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            self.press=event.globalPosition().toPoint();self.offset=self.press-self.pos()
        event.accept()

    def mouseMoveEvent(self,event):
        if self.press is not None and event.buttons()&Qt.MouseButton.LeftButton:
            point=event.globalPosition().toPoint()
            if (point-self.press).manhattanLength()>=QApplication.startDragDistance():
                self.dragging=True;self.setCursor(Qt.CursorShape.ClosedHandCursor)
                self.move(clamp_window(point-self.offset,self.size()))
                self.moved.emit(self.pos(),False)
        event.accept()

    def mouseReleaseEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            was=self.dragging;self.dragging=False;self.press=None;self.setCursor(Qt.CursorShape.OpenHandCursor)
            if self.suppress_release:self.suppress_release=False
            elif was:self.moved.emit(self.pos(),True)
            else:self.clicked.emit()
        event.accept()

    def mouseDoubleClickEvent(self,event):
        self.suppress_release=True;self.action_requested.emit("hearts");event.accept()

    def context_menu(self):
        menu=QMenu()
        menu.addAction("Mở / thu góc nhỏ",self.clicked.emit)
        menu.addAction("Vòng quay của Mo…",self.wheel_requested.emit)
        stationary=menu.addAction("Pet đứng yên");stationary.setObjectName("stationary")
        stationary.setCheckable(True);stationary.setChecked(not self.preferences["wander"])
        stationary.toggled.connect(self.stationary_changed.emit)
        menu.addSeparator()
        for key in ("hearts","hug","graze","jump","lick","sleep"):
            menu.addAction(ACTIVITIES[key][0],lambda k=key:self.action_requested.emit(k))
        menu.addAction("Tất cả 24 trò…",self.gallery_requested.emit)
        menu.addSeparator();menu.addAction("Cài đặt…",self.settings_requested.emit)
        menu.addAction("Ẩn Mo vào khay",self.hide_requested.emit)
        menu.addSeparator();menu.addAction("Tạm biệt Mo",self.quit_requested.emit)
        return menu

    def contextMenuEvent(self,event):self.context_menu().exec(event.globalPos())


from .chat_ui import ChatWindow, NoticeBubble


class Gallery(QDialog):
    def __init__(self,controller,parent=None):
        super().__init__(parent)
        self.setWindowTitle("Bầy Mo chơi gì hôm nay?");self.resize(560,640)
        theme=THEMES[controller.preferences["theme"]];self.setStyleSheet(stylesheet(theme))
        root=QVBoxLayout(self);root.setContentsMargins(20,18,20,16)
        heading=QLabel("Chọn một trò cho Mo");heading.setObjectName("heading");root.addWidget(heading)
        hint=QLabel("Mo có thể làm cả khi góc nhỏ đang mở. Bấm một trò rồi nhìn lên chú bò nhé.");hint.setWordWrap(True);hint.setObjectName("caption");root.addWidget(hint)
        wheel=QPushButton("Vòng quay của Mo · quay số / chọn trong nhóm");wheel.setObjectName("primary")
        wheel.clicked.connect(controller.show_wheel);root.addWidget(wheel)
        scroll=QScrollArea();scroll.setWidgetResizable(True);host=QWidget();host.setObjectName("scrollContents");grid=QGridLayout(host);grid.setSpacing(9);scroll.setWidget(host);root.addWidget(scroll,1)
        art=Art();art.load(controller.preferences["skin"])
        from .motion import pose_for
        for index,(key,(label,_)) in enumerate(ACTIVITIES.items()):
            frame=pose_for(art.skin,key,1.0,.4)["frame"]
            icon=QIcon(art.frames[frame%len(art.frames)])
            button=QPushButton(icon,label);button.setIconSize(QSize(46,46));button.setMinimumHeight(66)
            button.clicked.connect(lambda _=False,k=key:(controller.play(k,reply=True),self.accept()))
            grid.addWidget(button,index//2,index%2)
        close=QPushButton("Để Mo tự chơi");close.clicked.connect(self.accept);root.addWidget(close)


class SettingsDialog(QDialog):
    def __init__(self,controller):
        super().__init__(controller.chat if controller.chat.isVisible() else None)
        self.controller=controller;self.preferences=controller.preferences
        self.setWindowTitle("Góc chăm Mo");self.resize(720,650);self.setMinimumSize(590,510)
        self.setStyleSheet(stylesheet(THEMES[self.preferences["theme"]]))
        root=QVBoxLayout(self);root.setContentsMargins(22,18,22,18);root.setSpacing(12)
        title=QLabel("Chăm Bầy Mo một chút");title.setObjectName("heading");root.addWidget(title)
        self.tabs=QTabWidget();root.addWidget(self.tabs,1)
        self.appearance_page();self.behavior_page();self.letters_page();self.sharing_page();self.notifications_page();self.gift_page()
        self.message=QLabel("Tùy chọn lưu ngay; riêng Đường thư cần bấm Lưu kết nối.");self.message.setObjectName("caption");self.message.setWordWrap(True);root.addWidget(self.message)
        bottom=QHBoxLayout();bottom.addStretch();close=QPushButton("Xong rồi");close.setObjectName("primary");close.clicked.connect(self.accept);bottom.addWidget(close);root.addLayout(bottom)

    def page(self,title):
        scroll=QScrollArea();scroll.setWidgetResizable(True);host=QWidget();host.setObjectName("scrollContents");layout=QVBoxLayout(host);layout.setContentsMargins(7,15,12,12);layout.setSpacing(13);scroll.setWidget(host);self.tabs.addTab(scroll,title)
        return layout

    def choose(self,form,label,key,items):
        choice=QComboBox()
        for value,text in items:choice.addItem(text,value)
        choice.setCurrentIndex(max(0,choice.findData(self.preferences[key])))
        choice.currentIndexChanged.connect(lambda:self.change(key,choice.currentData()));form.addRow(label,choice);return choice

    def check(self,layout,key,label):
        check=QCheckBox(label);check.setChecked(self.preferences[key]);check.toggled.connect(lambda value:self.change(key,value));layout.addWidget(check);return check

    def change(self,key,value):
        try:
            self.controller.set_preference(key,value)
            if key in ("theme","font"):self.setStyleSheet(stylesheet(THEMES[self.preferences["theme"]]))
            if hasattr(self,"message"):self.message.setText("Đã lưu cho Mo.")
        except (OSError,ValueError) as error:
            if hasattr(self,"message"):self.message.setText(str(error))

    def appearance_page(self):
        layout=self.page("Ngoại hình")
        row=QHBoxLayout();art=Art()
        for key,(name,_,_) in SKINS.items():
            item=QToolButton();item.setIcon(QIcon(art.thumbnail(key,88)));item.setIconSize(QSize(72,72));item.setText(name);item.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            item.clicked.connect(lambda _=False,k=key:self.change("skin",k));row.addWidget(item)
        layout.addLayout(row)
        form=QFormLayout();form.setVerticalSpacing(15)
        self.choose(form,"Bảng màu","theme",[(key,value["name"])for key,value in THEMES.items()])
        families=set(QFontDatabase.families())
        fonts=[(key,label)for key,label in [("Segoe Print","Nét viết tay · Segoe Print"),("Comic Sans MS","Tròn vui · Comic Sans"),("Segoe UI","Gọn gàng · Segoe UI"),("Nunito","Tròn mềm · Nunito")]if key in families]
        self.choose(form,"Font chữ","font",fonts or [("Segoe UI","Segoe UI")])
        self.choose(form,"Font trò chuyện","chat_font",[("Segoe UI","Segoe UI"),("Segoe Print","Nét viết tay"),("Comic Sans MS","Tròn vui")])
        size=QSpinBox();size.setRange(96,250);size.setSuffix(" px");size.setValue(self.preferences["size"]);size.valueChanged.connect(lambda value:self.change("size",value));form.addRow("Kích thước Mo",size)
        layout.addLayout(form);self.check(layout,"cloud","Cho mây bay quanh Mo");self.check(layout,"reduced_motion","Chuyển động nhẹ hơn")
        hint=QLabel("Dâu sữa và Mây tím có 16 pose mới. Ba kiểu còn lại là bản sao độc lập từ Gam; không thay đổi Gam gốc.");hint.setWordWrap(True);hint.setObjectName("caption");layout.addWidget(hint);layout.addStretch()

    def behavior_page(self):
        layout=self.page("Thói quen")
        self.stationary_check=QCheckBox("Pet đứng yên")
        self.stationary_check.setChecked(not self.preferences["wander"])
        self.stationary_check.setToolTip("Dừng tự đi/leo; Mo vẫn làm trò tại chỗ. Nếu đang trên cao, Mo xuống đất trước.")
        self.stationary_check.toggled.connect(lambda checked:self.change("wander",not checked))
        self.controller.stationary_changed.connect(self.sync_stationary)
        layout.addWidget(self.stationary_check)
        self.check(layout,"random_actions","Thỉnh thoảng tự làm một trò nhỏ")
        self.check(layout,"respect_taskbar","Đi trong vùng làm việc, tránh thanh taskbar")
        pin=QLabel("Mo luôn nổi trên các cửa sổ và không tự ẩn khi ứng dụng khác toàn màn hình. Bạn vẫn có thể tự ẩn Mo hoặc thoát ở khay.")
        pin.setWordWrap(True);layout.addWidget(pin)
        self.check(layout,"startup","Thức dậy cùng Windows")
        form=QFormLayout();form.setVerticalSpacing(13)
        speed=QSpinBox();speed.setRange(15,180);speed.setSuffix(" px/giây");speed.setValue(self.preferences["speed"]);speed.valueChanged.connect(lambda value:self.change("speed",value));form.addRow("Tốc độ đi chơi",speed)
        screens=[("", "Màn hình hiện tại")]+[(s.name(),s.name())for s in QApplication.screens()]
        self.choose(form,"Màn hình của Mo","screen",screens)
        layout.addLayout(form)
        self.check(layout,"reminders","Mo nhắc chăm sóc bản thân và gửi lời thương")
        form=QFormLayout()
        for kind,label in [("water","Uống nước"),("eyes","Nghỉ mắt"),("love","Nói yêu và gửi tim")]:
            row=QWidget();line=QHBoxLayout(row);line.setContentsMargins(0,0,0,0)
            check=QCheckBox(label);check.setChecked(self.preferences[kind+"_enabled"])
            check.toggled.connect(lambda value,k=kind:self.change(k+"_enabled",value));line.addWidget(check,1)
            minutes=QSpinBox();minutes.setRange(1,1440);minutes.setSuffix(" phút");minutes.setValue(self.preferences[kind+"_minutes"])
            minutes.valueChanged.connect(lambda value,k=kind:self.change(k+"_minutes",value));line.addWidget(minutes)
            form.addRow(row)
        layout.addLayout(form)
        hint=QLabel("Ba lịch nhắc chạy riêng, không cần AI. Khi Mo đang ẩn hoặc bạn mở khung khác, Mo không làm phiền và không dồn các lượt đã lỡ.")
        hint.setWordWrap(True);hint.setObjectName("caption");layout.addWidget(hint)
        reset=QPushButton("Gọi Mo về góc màn hình");reset.clicked.connect(self.controller.reset_position);layout.addWidget(reset)
        caption=QLabel("Ctrl+Alt+M: ẩn/hiện Mo. Đóng khung chat/cài đặt vẫn giữ Mo ở khay hệ thống. Chọn Tạm biệt Mo để thoát.");caption.setWordWrap(True);caption.setObjectName("caption");layout.addWidget(caption);layout.addStretch()

    def sync_stationary(self,checked):
        blocked=self.stationary_check.blockSignals(True)
        self.stationary_check.setChecked(checked);self.stationary_check.blockSignals(blocked)

    def letters_page(self):
        layout=self.page("Đường thư")
        hint=QLabel("Tin nhắn hai chiều với người thương.")
        hint.setWordWrap(True);layout.addWidget(hint)
        self.telegram_enabled=QCheckBox("Nối đường thư hai chiều qua Telegram")
        self.telegram_enabled.setChecked(self.preferences["telegram_enabled"]);layout.addWidget(self.telegram_enabled)
        form=QFormLayout();form.setVerticalSpacing(12)
        self.token_edit=QLineEdit(self.controller.config.telegram_token);self.token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.token_edit.setPlaceholderText("Token bot từ @BotFather");form.addRow("Token bot",self.token_edit)
        self.chat_id_edit=QLineEdit(self.preferences["telegram_chat_id"]);self.chat_id_edit.setPlaceholderText("Chat ID cá nhân của người nhận thư")
        form.addRow("Chat ID của bạn",self.chat_id_edit);layout.addLayout(form)
        row=QHBoxLayout();probe=QPushButton("Kiểm tra bot");probe.clicked.connect(lambda:self.controller.telegram.probe(self.token_edit.text()));row.addWidget(probe)
        discover=QPushButton("Tìm Chat ID");discover.clicked.connect(lambda:self.controller.telegram.discover(self.token_edit.text()));row.addWidget(discover);layout.addLayout(row)
        self.chat_choices=QComboBox();self.chat_choices.hide();layout.addWidget(self.chat_choices)
        self.chat_choices.activated.connect(lambda:self.chat_id_edit.setText(self.chat_choices.currentData() or ""))
        self.controller.telegram.discovered.connect(self.discovered_chats)
        save=QPushButton("Lưu và nối đường thư");save.setObjectName("primary");save.clicked.connect(self.save_letters);layout.addWidget(save)
        self.telegram_status=QLabel(self.controller.telegram.status);self.telegram_status.setWordWrap(True);self.telegram_status.setObjectName("caption");layout.addWidget(self.telegram_status)
        self.controller.telegram.status_changed.connect(self.telegram_status.setText)
        self.check(layout,"notify_on_open","Báo qua Telegram khi mở Bầy Mo")
        self.check(layout,"telegram_actions","Cho người thương chọn trò của Mo qua lệnh Telegram")
        commands=QPushButton("Thêm menu lệnh vào bot Telegram của bạn");commands.clicked.connect(self.controller.telegram.register_commands);layout.addWidget(commands)
        form=QFormLayout();seconds=QSpinBox();seconds.setRange(3,60);seconds.setSuffix(" giây");seconds.setValue(self.preferences["telegram_seconds"])
        seconds.valueChanged.connect(lambda value:self.change("telegram_seconds",value));form.addRow("Hiện bong bóng thư",seconds);layout.addLayout(form)
        note=QLabel("Dùng một bot riêng cho Mo. Chỉ Chat ID đã chọn có thể đưa thư về.")
        note.setWordWrap(True);layout.addWidget(note)
        path=QLabel("Cấu hình ban đầu: "+str(self.controller.config.path));path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse);path.setWordWrap(True);path.setObjectName("caption");layout.addWidget(path)
        reload=QPushButton("Nạp lại cấu hình ban đầu từ config.json / .env")
        reload.clicked.connect(self.reload_initial);layout.addWidget(reload)
        privacy=QLabel("Token lưu trong file riêng cạnh app; .env/biến môi trường được ưu tiên. Chỉ lời nhắn bạn gửi đi được chuyển tới Telegram, không chuyển thông báo Windows. Lưu lịch sử chat là tùy chọn riêng.")
        privacy.setWordWrap(True);privacy.setObjectName("caption");layout.addWidget(privacy);layout.addStretch()

    def sharing_page(self):
        layout=self.page("Chia sẻ")
        title=QLabel("Quyền chia sẻ");title.setObjectName("heading");title.setWordWrap(True);layout.addWidget(title)
        hint=QLabel("Cho phép một lần trên máy này để Telegram mở nguồn đã chọn khi cần. Mo nhớ quyền cả sau khi khởi động lại. Chưa cho phép thì Mo vẫn hỏi tại máy.")
        hint.setWordWrap(True);layout.addWidget(hint)
        self.check(layout,"sharing_requests","Cho phép nhận yêu cầu chia sẻ từ Chat ID đã chọn")
        setup=QPushButton("Thiết lập camera và màn hình…");setup.setObjectName("primary")
        setup.clicked.connect(self.setup_sharing);layout.addWidget(setup)
        row=QHBoxLayout()
        for kind,label in[("screen","Cấp trước màn hình"),("camera","Cấp trước camera")]:
            button=QPushButton(label);button.clicked.connect(lambda _=False,k=kind:self.grant_sharing(k));row.addWidget(button)
        layout.addLayout(row)
        self.permission_status=QLabel();self.permission_status.setWordWrap(True);layout.addWidget(self.permission_status)
        self.controller.sharing.permissions_changed.connect(self.refresh_permissions);self.refresh_permissions()
        revoke=QPushButton("Dừng và thu hồi quyền đã cấp");revoke.clicked.connect(lambda:self.controller.sharing.revoke("Mây đã thu hồi quyền chia sẻ."));layout.addWidget(revoke)
        details=QLabel(f"Mỗi phiên tối đa {SHARING_SESSION_SECONDS//60} phút; ảnh cập nhật mỗi 5 giây. Thanh nhỏ kéo được có đếm ngược và Dừng. /stop dừng phiên hiện tại. Nút Dừng tại máy/ẩn thanh/đổi bot/tắt quyền sẽ thu hồi quyền. Thoát Mo dừng chia sẻ và giữ lựa chọn đã nhớ. Không thu âm.")
        details.setWordWrap(True);layout.addWidget(details)
        note=QLabel("Ảnh gửi tới Telegram có thể được lưu lại. Quyền được Windows bảo vệ riêng cho máy/tài khoản này, đúng bot, Chat ID và nguồn đã chọn. Không nằm trong config hay ZIP. Đổi máy hoặc nguồn cần cho phép lại. Đây là ảnh cập nhật, không phải video liên tục.")
        note.setWordWrap(True);note.setObjectName("caption");layout.addWidget(note);layout.addStretch()

    def refresh_permissions(self):self.permission_status.setText(self.controller.sharing.permission_summary())

    def setup_sharing(self):
        if not self.controller.sharing.open_setup():self.message.setText("Nối Telegram và dừng phiên chia sẻ hiện tại trước nhé.")

    def grant_sharing(self,kind):
        if not self.controller.sharing.ask(kind,grant_only=True):
            self.message.setText("Nối Telegram và dừng phiên chia sẻ hiện tại trước khi cấp quyền nhé.")

    def discovered_chats(self,choices):
        self.chat_choices.clear()
        for identity,name in choices.items():self.chat_choices.addItem(name+" · "+identity,identity)
        self.chat_choices.setVisible(bool(choices))
        if len(choices)==1:self.chat_id_edit.setText(next(iter(choices)))

    def save_letters(self):
        try:
            self.controller.save_connections(self.token_edit.text(),self.chat_id_edit.text(),self.telegram_enabled.isChecked())
            self.message.setText("Đã lưu đường thư. Đóng khung này rồi mở góc nhỏ để nhắn nhé.")
        except (OSError,ValueError) as error:self.message.setText(str(error))

    def reload_initial(self):
        try:
            self.controller.reload_config();self.message.setText(self.controller.config.status+" Đóng và mở lại cài đặt để thấy các giá trị vừa nạp.")
            self.token_edit.setText(self.controller.config.telegram_token);self.chat_id_edit.setText(self.preferences["telegram_chat_id"])
            self.telegram_enabled.setChecked(self.preferences["telegram_enabled"])
        except (OSError,ValueError) as error:self.message.setText(str(error))

    def notifications_page(self):
        layout=self.page("Thông báo")
        hint=QLabel("Khi bạn bật, Mo chỉ đọc thông báo Windows mới trên tài khoản này rồi hiện một bong bóng trên đầu. Nội dung không gửi qua mạng, không lưu vào lịch sử chat.")
        hint.setWordWrap(True);layout.addWidget(hint)
        self.check(layout,"notifications","Nhờ Mo báo tin từ Windows")
        self.check(layout,"notification_body","Hiện cả tiêu đề và nội dung")
        form=QFormLayout();seconds=QSpinBox();seconds.setRange(3,25);seconds.setSuffix(" giây");seconds.setValue(self.preferences["notification_seconds"]);seconds.valueChanged.connect(lambda value:self.change("notification_seconds",value));form.addRow("Thời gian bong bóng",seconds)
        exclude=QLineEdit(self.preferences["notification_exclude"]);exclude.setPlaceholderText("Ví dụ: Outlook, Teams");exclude.editingFinished.connect(lambda:self.change("notification_exclude",exclude.text()));form.addRow("Ứng dụng muốn bỏ qua",exclude);layout.addLayout(form)
        self.notification_status=QLabel(self.controller.notification_status);self.notification_status.setWordWrap(True);self.notification_status.setObjectName("caption");layout.addWidget(self.notification_status)
        self.controller.reader.status_changed.connect(self.notification_status.setText)
        demo=QPushButton("Xem thử bong bóng sau khi đóng cài đặt");demo.clicked.connect(self.controller.demo_notification);layout.addWidget(demo)
        note=QLabel("Bản portable dùng chế độ tương thích đọc kho thông báo Windows 10/11. Nếu Windows khóa kho hoặc đổi định dạng, mục trạng thái ở trên sẽ báo; Mo vẫn đi chơi bình thường.");note.setWordWrap(True);note.setObjectName("caption");layout.addWidget(note);layout.addStretch()

    def gift_page(self):
        layout=self.page("Lời gửi gắm")
        form=QFormLayout();form.setVerticalSpacing(14)
        for key,label in [("recipient","Mo gọi người nhận là"),("sender","Tên người tặng")]:
            edit=QLineEdit(self.preferences[key]);edit.setMaxLength(60);edit.editingFinished.connect(lambda k=key,w=edit:self.change(k,w.text()));form.addRow(label,edit)
        layout.addLayout(form)
        layout.addWidget(QLabel("Lời nhắn trong góc nhỏ"))
        message=QPlainTextEdit(self.preferences["gift_message"]);message.setMaximumHeight(130);message.setPlaceholderText("Viết một lời nhắn dịu dàng gửi kèm chú bò…")
        message.textChanged.connect(lambda:self.change("gift_message",message.toPlainText()[:1500]));layout.addWidget(message)
        self.check(layout,"save_chat","Giữ lại lời nhắn trong góc nhỏ trên máy này")
        export=QPushButton("Xuất tệp quà tặng để gửi kèm…");export.clicked.connect(self.controller.export_gift);layout.addWidget(export)
        clear=QPushButton("Xóa lời trò chuyện đã lưu");clear.clicked.connect(self.controller.clear_chat);layout.addWidget(clear)
        note=QLabel("Đặt tệp gift.json cạnh BayMo.exe trước khi gửi. Máy nhận chỉ nạp lời nhắn và ngoại hình quà tặng ở lần mở đầu tiên; cài đặt riêng của bạn không đi theo.")
        note.setWordWrap(True);note.setObjectName("caption");layout.addWidget(note);layout.addStretch()
