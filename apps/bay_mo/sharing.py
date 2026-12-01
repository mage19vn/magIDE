"""Local source consent and visible, time-limited Telegram sharing sessions."""
import os
import sys
import time

from PySide6.QtCore import QBuffer, QEvent, QIODevice, QObject, QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .model import THEMES, SHARING_SESSION_SECONDS
from .consent import ConsentStore, connection_scope, resolve_source, source_identity
from .widgets import clamp_window, stylesheet


def jpeg_frame(image):
    if image.isNull():return b""
    image=image.scaled(1280,800,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
    output=QBuffer();output.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(output,"JPEG",65):return b""
    return bytes(output.data())


class CaptureSource(QObject):
    failed=Signal(str)

    def __init__(self,parent=None):
        super().__init__(parent)
        self.kind="";self.screen=None;self.camera=None;self.session=None;self.sink=None
        self.latest=QImage();self.last_frame=0

    @staticmethod
    def cameras():
        if sys.platform=="win32":os.environ.setdefault("QT_MEDIA_BACKEND","windows")
        from PySide6.QtMultimedia import QMediaDevices
        return [(bytes(device.id()),device.description())for device in QMediaDevices.videoInputs()]

    def start(self,kind,selection):
        self.kind=kind
        if kind=="screen":
            screens=QApplication.screens()
            if selection not in screens:raise ValueError("Màn hình đã được tháo; chọn lại màn hình nhé.")
            self.screen=selection
            return
        if sys.platform=="win32":os.environ.setdefault("QT_MEDIA_BACKEND","windows")
        from PySide6.QtMultimedia import QCamera, QMediaCaptureSession, QMediaDevices, QVideoSink
        device=next((device for device in QMediaDevices.videoInputs()if bytes(device.id())==selection),None)
        if device is None:raise ValueError("Không tìm thấy camera đã chọn trên máy này.")
        self.camera=QCamera(device,self);self.session=QMediaCaptureSession(self);self.sink=QVideoSink(self)
        self.session.setCamera(self.camera);self.session.setVideoSink(self.sink)
        # No audio input is created. Camera is opened only after local approval.
        self.camera.errorOccurred.connect(lambda *_:self.failed.emit("Camera chưa mở được. Kiểm tra quyền Camera trong Windows hoặc ứng dụng đang dùng camera."))
        self.sink.videoFrameChanged.connect(self.camera_frame)
        self.camera.start()

    def camera_frame(self,frame):
        now=time.monotonic()
        if now-self.last_frame<.9:return
        self.last_frame=now
        image=frame.toImage()
        if not image.isNull():self.latest=image.copy()

    def image(self):
        if self.kind=="screen":
            if self.screen not in QApplication.screens():
                self.failed.emit("Màn hình chia sẻ đã ngắt kết nối.");return QImage()
            return self.screen.grabWindow(0).toImage()
        return self.latest

    def stop(self):
        if self.camera:self.camera.stop()
        if self.session:self.session.setCamera(None);self.session.setVideoSink(None)
        for item in (self.camera,self.session,self.sink):
            if item:item.deleteLater()
        self.camera=self.session=self.sink=None;self.screen=None;self.latest=QImage();self.kind=""


class SharingSetup(QDialog):
    """An explicit local decision for both sources; never opens a capture device."""
    def __init__(self, sharing):
        super().__init__(None, Qt.WindowType.Dialog | Qt.WindowType.WindowStaysOnTopHint)
        self.sharing=sharing;self.scope=sharing.scope;self.setWindowTitle("Bầy Mo · thiết lập chia sẻ")
        self.resize(500,430);self.setStyleSheet(stylesheet(THEMES[sharing.controller.preferences["theme"]]))
        self.setFont(QFont("Segoe UI",10))
        layout=QVBoxLayout(self);layout.setContentsMargins(24,22,24,20);layout.setSpacing(12)
        title=QLabel("Cho người thương ở gần hơn");title.setObjectName("heading");layout.addWidget(title)
        note=QLabel("Cho phép tài khoản Telegram có Chat ID "+sharing.relay.chat_id+
                    " dùng /screen và /camera để mở nguồn bạn chọn, kể cả sau khi mở lại Mo. Quyền chỉ nhớ trên máy và tài khoản Windows này.")
        note.setTextFormat(Qt.TextFormat.PlainText);note.setWordWrap(True);layout.addWidget(note)
        self.checks={};self.choices={}
        for kind,label in [("screen","Màn hình"),("camera","Camera")]:
            check=QCheckBox(label);choice=QComboBox();self.checks[kind]=check;self.choices[kind]=choice
            if kind=="screen":
                for index,screen in enumerate(QApplication.screens()):choice.addItem(f"Màn hình {index+1} · {screen.name()}",screen)
            else:
                for identity,name in sharing.available_cameras():choice.addItem(name,identity)
            available=bool(choice.count());check.setChecked(available);check.setEnabled(available);choice.setEnabled(available)
            if not available:choice.addItem("Không tìm thấy nguồn — có thể chọn sau trong Cài đặt",None)
            check.toggled.connect(choice.setEnabled);check.toggled.connect(self.update_button)
            layout.addWidget(check);layout.addWidget(choice)
        self.status=QLabel("Chưa chụp ảnh hay mở camera. Mỗi phiên tối đa 10 phút, luôn có thanh báo và nút Dừng. Không thu âm. Ảnh gửi tới Telegram có thể được lưu lại.")
        self.status.setWordWrap(True);layout.addWidget(self.status)
        self.allow=QPushButton();self.allow.setObjectName("primary");self.allow.clicked.connect(self.accept_sources);layout.addWidget(self.allow)
        later=QPushButton("Để sau");later.clicked.connect(self.reject);layout.addWidget(later)
        self.update_button()

    def update_button(self,*_):
        selected=[kind for kind,check in self.checks.items() if check.isChecked()]
        if not hasattr(self,"allow"):return
        self.allow.setEnabled(bool(selected))
        self.allow.setText("Cho phép camera và màn hình" if len(selected)==2 else "Cho phép "+("màn hình" if selected==["screen"] else "camera") if selected else "Chọn nguồn để cho phép")

    def accept_sources(self):
        selections={kind:self.choices[kind].currentData() for kind,check in self.checks.items() if check.isChecked()}
        if self.sharing.complete_setup(selections,self.scope):self.accept()
        else:self.status.setText("Chưa lưu được quyền hoặc nguồn/kết nối đã đổi. Kiểm tra lại và thử lại nhé.")

    def reject(self):
        self.sharing.decline_setup(self.scope)
        super().reject()


class ShareDialog(QDialog):
    def __init__(self,sharing,controller):
        super().__init__(None,Qt.WindowType.Dialog|Qt.WindowType.WindowStaysOnTopHint)
        self.sharing=sharing;self.setWindowTitle("Bầy Mo · quyền chia sẻ tại máy");self.resize(460,310)
        self.setStyleSheet(stylesheet(THEMES[controller.preferences["theme"]]))
        layout=QVBoxLayout(self);layout.setContentsMargins(22,20,22,18);layout.setSpacing(14)
        label="màn hình" if sharing.kind=="screen" else "camera"
        self.title=QLabel(("Cấp quyền trước cho "if sharing.grant_only else"Cho người thương xem ")+label+"?");self.title.setObjectName("heading");self.title.setWordWrap(True);layout.addWidget(self.title)
        note=QLabel("Ảnh sẽ gửi tới Telegram cá nhân có Chat ID "+controller.preferences["telegram_chat_id"]+
                    (". Người này có thể mở nguồn đã chọn mà không hỏi lại, kể cả sau khi mở lại Mo, đến khi bạn thu hồi quyền trên máy này."if sharing.grant_only else". Chỉ bắt đầu khi bạn bấm đồng ý tại đây.")+
                    " Ảnh có thể được lưu trong Telegram. Không thu âm.")
        note.setWordWrap(True);note.setTextFormat(Qt.TextFormat.PlainText);layout.addWidget(note)
        self.choice=QComboBox();layout.addWidget(self.choice)
        if sharing.kind=="screen":
            for index,screen in enumerate(QApplication.screens()):self.choice.addItem(f"Màn hình {index+1} · {screen.name()}",screen)
        elif not sharing.controller.test_mode:
            try:
                for identity,name in CaptureSource.cameras():self.choice.addItem(name,identity)
            except (ImportError,RuntimeError):pass
        if sharing.kind=="camera" and not self.choice.count():self.choice.addItem("Không tìm thấy camera",None)
        self.remember=QCheckBox("Nhớ quyền nguồn này trên máy, kể cả khi mở lại Mo")
        self.remember.setChecked(False);self.remember.setVisible(not sharing.grant_only);layout.addWidget(self.remember)
        self.status=QLabel("Chưa chụp màn hình hoặc mở camera. Mỗi lần chia sẻ tối đa 10 phút.");self.status.setWordWrap(True);layout.addWidget(self.status)
        row=QHBoxLayout();self.allow=QPushButton("Cho phép và nhớ trên máy"if sharing.grant_only else f"Đồng ý chia sẻ {SHARING_SESSION_SECONDS//60} phút");self.allow.setObjectName("primary")
        self.allow.clicked.connect(lambda:sharing.approve(self.choice.currentData()));row.addWidget(self.allow)
        self.stop_button=QPushButton("Từ chối");self.stop_button.clicked.connect(lambda:sharing.stop("Mây đã từ chối hoặc dừng chia sẻ."));row.addWidget(self.stop_button);layout.addLayout(row)
        self.rejected.connect(lambda:sharing.stop("Mây đã từ chối yêu cầu.")if sharing.dialog is self else None)


class ShareIndicator(QFrame):
    """A small draggable non-activating indicator; hiding it revokes sharing permission."""
    def __init__(self,sharing):
        super().__init__(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowDoesNotAcceptFocus)
        self.sharing=sharing;self.drag_offset=None
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Bầy Mo · đang chia sẻ");self.setFixedSize(302,44);self.setFont(QFont("Segoe UI",9))
        self.setStyleSheet("ShareIndicator{background:#fff8f6;border:1px solid #dfbcc8;border-radius:12px;} QLabel{color:#62444f;background:transparent;} QPushButton{background:#b54c70;color:white;border:0;border-radius:8px;padding:5px 9px;} QPushButton:hover{background:#913750;}")
        layout=QHBoxLayout(self);layout.setContentsMargins(11,5,7,5);layout.setSpacing(8)
        dot=QLabel();dot.setFixedSize(7,7);dot.setStyleSheet("background:#c34768;border-radius:3px;")
        dot.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents);layout.addWidget(dot)
        self.status=QLabel();self.status.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents);layout.addWidget(self.status,1)
        self.status.setFont(QFont("Segoe UI",9))
        self.stop_button=QPushButton("Dừng");self.stop_button.setToolTip("Dừng và thu hồi quyền đã cấp trước")
        self.stop_button.setFont(QFont("Segoe UI",9))
        self.stop_button.clicked.connect(lambda:sharing.revoke("Mây đã dừng và thu hồi quyền chia sẻ."));layout.addWidget(self.stop_button)
        area=sharing.controller.screen().availableGeometry();self.move(area.right()-self.width()-12,area.top()+12)
        self.set_remaining(SHARING_SESSION_SECONDS);self.show()

    def paintEvent(self,event):
        painter=QPainter(self);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#dfbcc8"),1));painter.setBrush(QColor("#fff8f6"))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5,.5,-.5,-.5),12,12)

    def set_remaining(self,remaining):
        minutes,seconds=divmod(max(0,int(remaining)),60)
        self.status.setText(("Màn hình"if self.sharing.kind=="screen"else"Camera")+f" · {minutes:02}:{seconds:02}")
        self.setToolTip("Đang chia sẻ tới Chat ID "+self.sharing.controller.preferences["telegram_chat_id"]+" · kéo để đổi chỗ · /stop để dừng")

    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:self.drag_offset=event.globalPosition().toPoint()-self.pos()
    def mouseMoveEvent(self,event):
        if self.drag_offset is not None and event.buttons()&Qt.MouseButton.LeftButton:
            point=event.globalPosition().toPoint()-self.drag_offset;self.move(clamp_window(point,self.size()))
    def mouseReleaseEvent(self,event):self.drag_offset=None

    def closeEvent(self,event):
        if self.sharing.active:self.sharing.revoke("Mây đã đóng thanh chia sẻ.")
        event.accept()

    def hideEvent(self,event):
        if self.sharing.active and self.sharing.dialog is self:self.sharing.revoke("Thanh chỉ báo đã ẩn; quyền chia sẻ được thu hồi.")
        super().hideEvent(event)

    def changeEvent(self,event):
        if event.type()==QEvent.Type.WindowStateChange and self.isMinimized() and self.sharing.active:
            self.sharing.revoke("Thanh chỉ báo đã thu nhỏ; quyền chia sẻ được thu hồi.")
        super().changeEvent(event)


class SharingSession(QObject):
    permissions_changed=Signal()
    def __init__(self,controller,*,source_factory=CaptureSource,clock=time.monotonic,consent_store=None):
        super().__init__(controller)
        self.controller=controller;self.relay=controller.telegram;self.source_factory=source_factory;self.clock=clock
        self.active=False;self.pending=False;self.kind="";self.dialog=None;self.source=None
        self.generation=0;self.deadline=0;self.next_upload=0;self.busy=False;self.message_id=None;self.frames=0
        self.tag=None;self.started_at=0;self.timer=QTimer(self);self.timer.setInterval(1000);self.timer.timeout.connect(self.tick)
        self.permissions={};self.grant_only=False
        self.consent_store=consent_store or ConsentStore(controller.data_dir)
        self.record=self.consent_store.load();self.restored=False

    @property
    def scope(self):return connection_scope(self.relay.token,self.relay.chat_id)

    def available_cameras(self):
        if self.controller.test_mode:return []
        try:return CaptureSource.cameras()
        except (OSError,RuntimeError,ImportError):return []

    def restore_permissions(self):
        if self.restored:return
        self.restored=True
        if self.record.get("scope")!=self.scope:self.record={}
        if not self.controller.preferences["sharing_requests"] or not self.relay.active:return
        valid={}
        for kind,identity in self.record.get("sources",{}).items():
            selection=resolve_source(kind,identity,self.available_cameras)
            if selection is not None:
                valid[kind]=identity
                self.permissions[kind]={"selection":selection,"connection":(self.relay.token,self.relay.chat_id)}
        if valid!=self.record.get("sources",{}):
            if not self.save_decision(valid):self.revoke("Không lưu được thay đổi nguồn.",notify=False)
        self.permissions_changed.emit()

    def connection_reset(self):
        if self.controller.closed:
            self.stop(notify=False);return
        signature=self.relay.signature
        if not signature or not signature[0] or connection_scope(signature[1],signature[2])!=self.record.get("scope"):
            self.revoke("Đường thư đã đổi.",notify=False)
        else:self.stop("Đường thư đang nối lại.",notify=False)
        self.permissions.clear();self.restored=False;self.permissions_changed.emit()

    def save_decision(self,sources,*,decided=True):
        try:self.consent_store.save(self.scope,sources,decided=decided)
        except OSError:return False
        self.record={"version":1,"scope":self.scope,"decided":decided,"sources":dict(sources)}
        return True

    def needs_setup(self):
        return self.relay.active and (self.record.get("scope")!=self.scope or not self.record.get("decided"))

    def open_setup(self):
        if self.controller.closed or not self.relay.active or self.active or self.pending:return False
        self.controller.open_panel(lambda _:SharingSetup(self));return True

    def complete_setup(self,selections,scope):
        if scope!=self.scope or not self.relay.active or not selections:return False
        sources={}
        for kind,selection in selections.items():
            identity=source_identity(kind,selection)
            if identity is None or resolve_source(kind,identity,self.available_cameras)!=selection:return False
            sources[kind]=identity
        if not self.save_decision(sources):return False
        self.permissions={kind:{"selection":selection,"connection":(self.relay.token,self.relay.chat_id)} for kind,selection in selections.items()}
        self.restored=True
        self.controller.set_preference("sharing_requests",True)
        self.permissions_changed.emit();return True

    def decline_setup(self,scope):
        if scope==self.scope and not self.record.get("sources"):self.save_decision({})

    def permission_summary(self):
        kinds=["màn hình"if kind=="screen"else"camera"for kind in self.permissions]
        return "Đã cho phép: "+", ".join(kinds)+" · nhớ trên máy này."if kinds else"Chưa cấp quyền trước."

    def remember_source(self,selection):
        identity=source_identity(self.kind,selection)
        sources=dict(self.record.get("sources",{})) if self.record.get("scope")==self.scope else {}
        if identity is None:return False
        sources[self.kind]=identity
        if not self.save_decision(sources):return False
        self.permissions[self.kind]={"selection":selection,"connection":(self.relay.token,self.relay.chat_id)}
        self.permissions_changed.emit();return True

    def revoke(self,reason="Đã thu hồi quyền chia sẻ.",*,notify=True):
        if self.permissions or self.record.get("sources"):
            if not self.save_decision({}):
                try:self.consent_store.path.unlink(missing_ok=True)
                except OSError:pass
                self.record={}
                # A locked consent file must never restore access after local revocation.
                self.controller.store.set("sharing_requests",False)
                self.controller.preferences["sharing_requests"]=False
        if self.permissions:self.permissions.clear();self.permissions_changed.emit()
        self.stop(reason,notify=notify)

    def ask(self,kind,*,grant_only=False):
        if kind not in ("screen","camera")or self.controller.closed:return False
        if isinstance(self.controller.panel,SharingSetup):
            if not grant_only:self.relay.notify("Mây đang chọn quyền chia sẻ tại máy. Chờ Mây hoàn tất rồi thử lại nhé.")
            return False
        if self.active or self.pending:
            if not grant_only:self.relay.notify("Mo đã có một phiên/yêu cầu chia sẻ. Dùng /stop để dừng trước.")
            return False
        if not self.controller.preferences["sharing_requests"]and not grant_only:
            self.relay.notify("Mây chưa bật nhận yêu cầu chia sẻ. Bật tại Cài đặt → Chia sẻ trên máy trước nhé.");return False
        if not self.relay.active:
            if not grant_only:self.relay.notify("Đường thư chưa nối.")
            return False
        self.generation+=1;self.kind=kind;self.pending=True;self.deadline=self.clock()+45;self.grant_only=grant_only
        permission=self.permissions.get(kind)
        if permission and permission["connection"]!=(self.relay.token,self.relay.chat_id):
            self.revoke("Đường thư đã đổi.",notify=False)
            self.pending=True;permission=None
        if not grant_only and permission and permission["connection"]==(self.relay.token,self.relay.chat_id):
            self.approve(permission["selection"],preapproved=True);return True
        self.dialog=ShareDialog(self,self.controller)
        self.controller.open_panel(lambda _:self.dialog)
        self.timer.start()
        if not grant_only:self.relay.notify("Mo đã hỏi Mây trên máy. Chưa chụp ảnh hay mở camera; chờ Mây đồng ý (45 giây).")
        return True

    def approve(self,selection,*,preapproved=False):
        if not self.pending or self.clock()>=self.deadline or not self.relay.active:
            self.stop("Yêu cầu đã hết hạn hoặc đường thư đã ngắt.");return
        if selection is None:
            if self.dialog:self.dialog.status.setText("Chọn một nguồn có sẵn trước khi cấp quyền nhé.")
            return
        permission=self.permissions.get(self.kind)
        if preapproved and(not permission or permission["selection"]!=selection or permission["connection"]!=(self.relay.token,self.relay.chat_id)):
            self.stop("Quyền chia sẻ trước không còn hợp lệ.");return
        if self.grant_only:
            if self.kind=="screen"and selection not in QApplication.screens():return
            if not self.remember_source(selection):
                if self.dialog:self.dialog.status.setText("Chưa lưu được quyền trên máy. Kiểm tra quyền ghi hồ sơ Windows rồi thử lại nhé.")
                return
            self.controller.set_preference("sharing_requests",True)
            self.stop("Mây đã cho phép và nhớ quyền "+("màn hình"if self.kind=="screen"else"camera")+" trên máy này. Có thể dùng /"+self.kind+" để mở.")
            return
        if self.controller.test_mode and self.source_factory is CaptureSource:
            self.stop("Chế độ kiểm thử không mở camera hoặc chụp desktop.");return
        self.timer.stop()
        remember=bool(not preapproved and self.dialog and self.dialog.remember.isChecked())
        if remember and not self.remember_source(selection):
            self.dialog.status.setText("Chưa lưu được quyền trên máy. Bỏ chọn nhớ quyền để chia sẻ một lần hoặc thử lại nhé.")
            self.timer.start();return
        consent=self.dialog;self.dialog=None;self.pending=False
        if consent:
            if self.controller.panel is consent:self.controller.panel=None
            consent.accept()
        self.active=True;self.started_at=self.clock();self.deadline=self.started_at+SHARING_SESSION_SECONDS
        self.next_upload=self.started_at;self.message_id=None;self.frames=0;self.busy=False
        self.tag="sharing:"+str(self.generation)
        self.dialog=ShareIndicator(self)
        self.timer.start()
        self.source=self.source_factory(self);self.source.failed.connect(self.source_failed)
        try:self.source.start(self.kind,selection)
        except (OSError,ValueError,RuntimeError,ImportError):
            self.revoke("Không mở được nguồn chia sẻ đã chọn. Kiểm tra thiết bị và quyền Windows.");return
        if self.active:self.tick()

    def source_failed(self,error):self.revoke(error)

    def tick(self):
        now=self.clock()
        if not self.active and not self.pending:return
        if now>=self.deadline:self.stop("Phiên/yêu cầu đã hết thời gian và được dừng tự động.");return
        if not self.relay.active or(not self.controller.preferences["sharing_requests"]and not self.grant_only):
            self.revoke("Quyền chia sẻ hoặc đường thư đã tắt.");return
        if self.pending:
            self.dialog.status.setText(f"Chờ bạn đồng ý · còn {max(0,int(self.deadline-now))} giây. Chưa chụp hay mở camera.");return
        if not self.dialog or not self.dialog.isVisible() or self.dialog.isMinimized():self.stop("Cửa sổ chỉ báo không còn hiển thị.");return
        self.dialog.move(clamp_window(self.dialog.pos(),self.dialog.size()))
        self.dialog.set_remaining(self.deadline-now)
        if self.busy or now<self.next_upload:return
        image=self.source.image()
        if not self.active:return
        if image.isNull():
            if now-self.started_at>12:self.stop("Chưa lấy được ảnh. Camera có thể bị chặn, đang được app khác dùng hoặc màn hình không chụp được.")
            return
        jpeg=jpeg_frame(image)
        if not jpeg:self.stop("Mo chưa chuyển được ảnh chia sẻ.");return
        self.busy=True;self.next_upload=now+5;generation=self.generation
        caption=("Màn hình" if self.kind=="screen" else "Camera")+" · ảnh lúc "+time.strftime("%H:%M:%S")+f" · Mây đã cho phép tại máy · cập nhật mỗi 5 giây, phiên tối đa {SHARING_SESSION_SECONDS//60} phút · /stop để dừng"
        def sent(result,error,code,retry):
            if generation!=self.generation or not self.active:return
            self.busy=False
            if error:
                if code==429:self.next_upload=self.clock()+max(5,retry);return
                self.stop("Không gửi được ảnh chia sẻ. "+error);return
            identity=result.get("message_id") if isinstance(result,dict) else None
            if type(identity)is not int:self.stop("Telegram chưa xác nhận ảnh chia sẻ.");return
            self.message_id=identity;self.frames+=1
        self.relay.send_frame(jpeg,caption,sent,message_id=self.message_id,tag=self.tag)

    def stop(self,reason="Đã dừng chia sẻ.",*,notify=True):
        if not self.active and not self.pending:return
        self.generation+=1;self.active=False;self.pending=False;self.timer.stop();self.busy=False
        if self.source:self.source.stop();self.source.deleteLater();self.source=None
        if self.tag:self.relay.cancel_tag(self.tag)
        self.tag=None
        dialog=self.dialog;self.dialog=None
        if isinstance(dialog,ShareDialog):dialog.reject()
        elif dialog:dialog.hide();dialog.deleteLater()
        if notify and self.relay.active:self.relay.notify(reason)
