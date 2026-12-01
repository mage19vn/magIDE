"""Small Messenger-style conversation and animated, bounded message toasts."""
import math
import time

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QParallelAnimationGroup, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QPixmap, QRegion, QTextDocument
from PySide6.QtWidgets import QApplication, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QMenu, QPlainTextEdit, QPushButton, QScrollArea, QSizeGrip, QToolButton, QVBoxLayout, QWidget

from .art import Art, glyph
from .model import THEMES


def motion(target, prop, start, end, duration=260):
    animation=QPropertyAnimation(target,prop)
    animation.setStartValue(start);animation.setEndValue(end);animation.setDuration(duration)
    animation.setEasingCurve(QEasingCurve.Type.OutCubic)
    return animation


def ui_font(preferences,size=10):
    return QFont(preferences.get("chat_font","Segoe UI"),size)


class Header(QFrame):
    moved=Signal()
    def __init__(self,host):super().__init__(host);self.host=host;self.offset=None
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:self.offset=event.globalPosition().toPoint()-self.host.pos()
    def mouseMoveEvent(self,event):
        if self.offset is not None and event.buttons()&Qt.MouseButton.LeftButton:
            point=event.globalPosition().toPoint()-self.offset
            screen=QApplication.screenAt(event.globalPosition().toPoint())or QApplication.primaryScreen();area=screen.availableGeometry()
            self.host.move(max(area.left(),min(point.x(),area.right()-self.host.width()+1)),max(area.top(),min(point.y(),area.bottom()-self.host.height()+1)))
            self.moved.emit()
    def mouseReleaseEvent(self,event):self.offset=None


class Composer(QPlainTextEdit):
    submitted=Signal()
    def keyPressEvent(self,event):
        if event.key()in(Qt.Key.Key_Return,Qt.Key.Key_Enter)and not event.modifiers()&Qt.KeyboardModifier.ShiftModifier:self.submitted.emit()
        else:super().keyPressEvent(event)


class MessageRow(QWidget):
    def __init__(self,entry,preferences,parent):
        super().__init__(parent);self.entry=entry;self.preferences=preferences;self.group=None
        self.bubble=QLabel(self);self.bubble.setWordWrap(True);self.bubble.setTextFormat(Qt.TextFormat.PlainText)
        self.bubble.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.bubble.setContentsMargins(13,9,13,9)
        self.receipt=QLabel(self);self.receipt.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.receipt.setTextFormat(Qt.TextFormat.PlainText)
        self.effect=QGraphicsOpacityEffect(self);self.setGraphicsEffect(self.effect)
        self.update_entry(entry,preferences)

    def update_entry(self,entry,preferences):
        self.entry=entry;self.preferences=preferences;theme=THEMES[preferences["theme"]]
        self.outgoing=entry["who"]=="Bạn"
        self.bubble.setText(entry["text"]);self.bubble.setFont(ui_font(preferences))
        self.bubble.setAccessibleName(entry["who"]+": "+entry["text"])
        self.bubble.setToolTip(entry["who"])
        background=QColor(theme["accent"]).darker(112).name()if self.outgoing else(theme["soft"]if preferences["theme"]=="night" else"#f1f0f2")
        foreground="#fffdfd"if self.outgoing else theme["text"]
        self.bubble.setStyleSheet(f"background:{background};color:{foreground};border-radius:17px;")
        status=entry.get("status","")
        label=("Đã gửi"if status.startswith("Đã gửi")else"Chưa gửi"if status.startswith("Chưa xác nhận")else"Đang gửi")if status else""
        self.receipt.setText(label);self.receipt.setToolTip(status);self.receipt.setFont(ui_font(preferences,8))
        self.receipt.setStyleSheet("color:"+theme["muted"]+";background:transparent;")
        self.receipt.setVisible(bool(label)and self.outgoing)

    def measure(self,width):
        maximum=max(80,min(276,round(width*.81)))
        metrics=QFontMetrics(self.bubble.font())
        rect=metrics.boundingRect(QRect(0,0,maximum-26,100000),Qt.TextFlag.TextWordWrap,self.entry["text"]or" ")
        bubble_width=max(38,min(maximum,rect.width()+26));bubble_height=rect.height()+18
        x=width-bubble_width-12 if self.outgoing else 12
        self.bubble.setGeometry(x,0,bubble_width,bubble_height)
        receipt_height=17 if self.receipt.isVisibleTo(self)else 0
        self.receipt.setGeometry(x,bubble_height+2,bubble_width,17)
        self.resize(width,bubble_height+receipt_height+8)
        return self.height()

    def animate_to(self,point,*,enter=False,reduced=False):
        if self.group:self.group.stop();self.group.deleteLater();self.group=None
        if reduced:self.move(point);self.effect.setOpacity(1);return
        if enter:self.move(point+QPoint(14 if self.outgoing else-14,12));self.effect.setOpacity(0)
        self.group=QParallelAnimationGroup(self)
        self.group.addAnimation(motion(self,b"pos",self.pos(),point))
        self.group.addAnimation(motion(self.effect,b"opacity",self.effect.opacity(),1,220))
        self.group.start()


class Conversation(QScrollArea):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame);self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.canvas=QWidget();self.setWidget(self.canvas);self.rows=[];self.entries=[];self.preferences={}
        self.doc=QTextDocument(self);self.follow_tail=True;self.scroll_animation=None
        self.setStyleSheet("QScrollArea,QWidget{background:transparent;} QScrollBar:vertical{width:4px;background:transparent;} QScrollBar::handle:vertical{background:#ddd4d8;border-radius:2px;min-height:25px;} QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;} QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent;}")

    def document(self):return self.doc
    def toPlainText(self):return"\n".join(e["who"]+"\n"+e["text"]+("\n"+e["status"]if e.get("status")else"")for e in self.entries)

    def sync(self,entries,preferences,*,new_message=False):
        self.preferences=preferences;self.entries=list(entries[-60:]);self.doc.setDefaultFont(ui_font(preferences))
        while len(self.rows)>len(self.entries):self.rows.pop().deleteLater()
        # Entries are bounded. Preserve row widgets for delivery updates; rebuild after pruning.
        if self.rows and self.entries and self.rows[0].entry.get("identity",self.rows[0].entry["text"])!=self.entries[0].get("identity",self.entries[0]["text"]):
            for row in self.rows:row.deleteLater()
            self.rows=[]
        existing=len(self.rows)
        for index,entry in enumerate(self.entries):
            if index<existing:self.rows[index].update_entry(entry,preferences)
            else:self.rows.append(MessageRow(entry,preferences,self.canvas))
        self.follow_tail=new_message or not self.isVisible()or self.verticalScrollBar().maximum()-self.verticalScrollBar().value()<30
        self.reflow(enter_from=existing if new_message else len(self.rows),animate=new_message and self.isVisible())
        if self.follow_tail:QTimer.singleShot(0,self,self.scroll_tail)

    def reflow(self,*,enter_from=100000,animate=False):
        if not self.preferences:return
        width=max(180,self.viewport().width());heights=[row.measure(width)for row in self.rows]
        height=max(self.viewport().height(),sum(heights)+18)
        self.canvas.resize(width,height);y=max(8,height-sum(heights)-8)
        for index,(row,row_height)in enumerate(zip(self.rows,heights)):
            point=QPoint(0,y)
            if animate:row.animate_to(point,enter=index>=enter_from,reduced=self.preferences["reduced_motion"])
            else:
                if row.group:row.group.stop()
                row.move(point);row.effect.setOpacity(1)
            row.show();y+=row_height

    def scroll_tail(self):
        if not self.follow_tail:return
        bar=self.verticalScrollBar()
        if self.scroll_animation:self.scroll_animation.stop();self.scroll_animation.deleteLater();self.scroll_animation=None
        if self.preferences.get("reduced_motion")or not self.isVisible():bar.setValue(bar.maximum());return
        self.scroll_animation=motion(bar,b"value",bar.value(),bar.maximum(),280);self.scroll_animation.setParent(self);self.scroll_animation.start()

    def resizeEvent(self,event):
        super().resizeEvent(event);self.reflow()
        if self.follow_tail:QTimer.singleShot(0,self,self.scroll_tail)


class ChatWindow(QWidget):
    sent=Signal(str);action_requested=Signal(str);gallery_requested=Signal();wheel_requested=Signal();settings_requested=Signal();hidden=Signal()

    def __init__(self):
        super().__init__(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("Góc nhỏ của Bầy Mo");self.resize(350,470);self.setMinimumSize(300,320)
        self.entries=[];self.preferences=None;self.open_animation=None;self.closing=False;self.caption=QLabel(self);self.caption.hide()
        root=QVBoxLayout(self);root.setContentsMargins(9,9,9,9);root.setSpacing(0)
        self.paper=QFrame();self.paper.setObjectName("chatPaper");root.addWidget(self.paper)
        layout=QVBoxLayout(self.paper);layout.setContentsMargins(0,0,0,0);layout.setSpacing(0)
        self.header=Header(self);row=QHBoxLayout(self.header);row.setContentsMargins(14,12,10,10);row.setSpacing(9)
        self.avatar=QLabel();self.avatar.setFixedSize(30,30);self.avatar.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents);row.addWidget(self.avatar)
        self.name=QLabel("Bầy Mo");self.name.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents);row.addWidget(self.name,1)
        self.more=QToolButton();self.more.setText("···");self.more.setToolTip("Tùy chọn");self.more.clicked.connect(self.options);row.addWidget(self.more)
        self.hide_button=QToolButton();self.hide_button.setToolTip("Thu cuộc trò chuyện");self.hide_button.clicked.connect(self.dismiss);row.addWidget(self.hide_button)
        layout.addWidget(self.header)
        self.messages=Conversation();layout.addWidget(self.messages,1)
        compose=QWidget();line=QHBoxLayout(compose);line.setContentsMargins(11,10,11,12);line.setSpacing(7)
        self.input=Composer();self.input.setFixedHeight(38);self.input.setPlaceholderText("Nhắn tin…");self.input.submitted.connect(self.send)
        self.input.document().setDocumentMargin(0);self.input.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.input.textChanged.connect(self.resize_input);line.addWidget(self.input,1)
        self.send_button=QPushButton();self.send_button.setFixedSize(34,34);self.send_button.setToolTip("Gửi tin nhắn");self.send_button.setAccessibleName("Gửi tin nhắn");self.send_button.clicked.connect(self.send);line.addWidget(self.send_button)
        layout.addWidget(compose)
        self.grip=QSizeGrip(self);self.grip.setFixedSize(10,10)

    def apply(self,preferences):
        self.preferences=preferences;theme=THEMES[preferences["theme"]]
        self.setFont(ui_font(preferences));self.input.setFont(ui_font(preferences));self.input.document().setDefaultFont(ui_font(preferences))
        self.name.setFont(ui_font(preferences,10));self.name.setStyleSheet("font-weight:600;")
        self.name.setText(preferences["sender"]or"Người thương"if preferences["telegram_enabled"]else"Bầy Mo")
        self.paper.setStyleSheet(f"QFrame#chatPaper{{background:{theme['surface']};border:1px solid {theme['line']};border-radius:18px;}} QLabel{{color:{theme['text']};background:transparent;border:0;}} QToolButton{{background:transparent;border:0;padding:3px;color:{theme['muted']};border-radius:10px;}} QToolButton:hover{{background:{theme['soft']};}}")
        self.input.setStyleSheet(f"QPlainTextEdit{{background:{theme['soft']};color:{theme['text']};border:0;border-radius:18px;padding:8px 12px;selection-background-color:{theme['selection']};}}")
        self.send_button.setStyleSheet(f"QPushButton{{background:{theme['accent']};border:0;border-radius:17px;}} QPushButton:hover{{background:{theme['text']};}} QPushButton:pressed{{background:{theme['muted']};}}")
        self.send_button.setIcon(glyph("send","#ffffff",36));self.send_button.setIconSize(QSize(18,18));self.hide_button.setIcon(glyph("minus",theme["muted"],36));self.hide_button.setIconSize(QSize(18,18))
        ratio=self.devicePixelRatioF();image=Art().thumbnail(preferences["skin"],round(30*ratio));image.setDevicePixelRatio(ratio);self.avatar.setPixmap(image)
        self.render_messages()

    def options(self):
        menu=QMenu(self);menu.addAction("Vòng quay của Mo",self.wheel_requested.emit);menu.addAction("Cài đặt",self.settings_requested.emit);menu.addAction("Trò chơi của Mo",self.gallery_requested.emit)
        menu.exec(self.more.mapToGlobal(QPoint(0,self.more.height())))

    def add(self,who,text,*,identity="",status="",highlight=False):
        entry=dict(who=who,text=str(text)[:3000])
        if identity:entry.update(identity=identity,status=status)
        if highlight:entry["highlight"]=True
        self.entries.append(entry);self.entries=self.entries[-60:]
        self.render_messages(new_message=True)

    def mark_delivery(self,identity,success,note):
        for entry in self.entries:
            if entry.get("identity")==identity:entry["status"]=("Đã gửi · "if success else"Chưa xác nhận · ")+note;break
        self.caption.setText(note);self.render_messages()

    def render_messages(self,*,new_message=False):
        if self.preferences:self.messages.sync(self.entries,self.preferences,new_message=new_message)

    def scroll_tail(self):self.messages.follow_tail=True;self.messages.scroll_tail()
    def resize_input(self):
        block=self.input.document().begin();lines=0
        while block.isValid():
            lines+=max(1,block.layout().lineCount());block=block.next()
        height=min(92,max(38,lines*self.input.fontMetrics().lineSpacing()+18))
        self.input.setFixedHeight(height)
        self.input.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded if height>=92 else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    def send(self):
        text=self.input.toPlainText().strip()
        if text:self.input.clear();self.sent.emit(text[:1500])
    def showEvent(self,event):
        self.closing=False
        super().showEvent(event);self.messages.follow_tail=True;QTimer.singleShot(0,self,self.scroll_tail)
        if self.preferences and not self.preferences["reduced_motion"]:
            if self.open_animation:self.open_animation.stop();self.open_animation.deleteLater()
            self.open_animation=motion(self,b"windowOpacity",.3,1,170);self.open_animation.setParent(self);self.open_animation.start()
        else:self.setWindowOpacity(1)
    def dismiss(self):
        if self.closing:return
        if not self.preferences or self.preferences["reduced_motion"]:self.hide();return
        self.closing=True
        if self.open_animation:self.open_animation.stop();self.open_animation.deleteLater()
        self.open_animation=motion(self,b"windowOpacity",self.windowOpacity(),0,140);self.open_animation.setParent(self)
        self.open_animation.finished.connect(self.hide);self.open_animation.start()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"grip"):self.grip.move(self.width()-15,self.height()-15)
        if hasattr(self,"input"):QTimer.singleShot(0,self,self.resize_input)
    def hideEvent(self,event):
        if self.open_animation:self.open_animation.stop()
        self.hidden.emit();super().hideEvent(event)
    def closeEvent(self,event):event.ignore();self.dismiss()


class ToastCard(QWidget):
    clicked=Signal();dismissed=Signal()
    def __init__(self,title,body,preferences,*,source="",highlight=False,parent=None):
        super().__init__(parent);self.group=None;self.setFixedWidth(300);self.preferences=preferences
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        theme=THEMES[preferences["theme"]]
        self.effect=QGraphicsOpacityEffect(self);self.setGraphicsEffect(self.effect)
        layout=QVBoxLayout(self);layout.setContentsMargins(19,14,19,17);layout.setSpacing(5)
        top=QHBoxLayout();top.setSpacing(8)
        sender=title.removeprefix("Có thư từ ")if highlight else title
        self.title=QLabel(sender[:100]);self.title.setFont(ui_font(preferences,9));self.title.setStyleSheet("font-weight:600;color:"+theme["muted"]+";")
        self.title.setTextFormat(Qt.TextFormat.PlainText);self.title.setWordWrap(True);top.addWidget(self.title,1)
        self.close_button=QToolButton();self.close_button.setIcon(glyph("close",theme["muted"],28));self.close_button.setIconSize(QSize(14,14));self.close_button.setFixedSize(18,18);self.close_button.setToolTip("Đóng thông báo")
        self.close_button.setStyleSheet("QToolButton{border:0;background:transparent;}");self.close_button.clicked.connect(self.dismissed.emit);top.addWidget(self.close_button)
        layout.addLayout(top)
        self.body=QLabel(body[:500]);self.body.setWordWrap(True);self.body.setTextFormat(Qt.TextFormat.PlainText)
        self.body.setFont(ui_font(preferences,11));self.body.setStyleSheet("color:"+theme["text"]+";background:transparent;")
        self.body.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents);self.title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(self.body);self.caption=self.title
        self.setToolTip(body);self.setAccessibleName(sender+": "+body)
        self.adjustSize();self.setFixedHeight(min(226,max(76,self.sizeHint().height())))

    def paintEvent(self,event):
        painter=QPainter(self);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect=self.rect().adjusted(5,3,-5,-7)
        for spread,alpha in [(3,5),(2,8),(1,12)]:
            painter.setPen(Qt.PenStyle.NoPen);painter.setBrush(QColor(65,39,51,alpha));painter.drawRoundedRect(rect.adjusted(-spread,spread,spread,spread*2),19,19)
        theme=THEMES[self.preferences["theme"]]
        painter.setPen(QPen(QColor(theme["line"]),.6));painter.setBrush(QColor(theme["surface"]));painter.drawRoundedRect(rect,18,18)
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:self.clicked.emit()
        event.accept()


class NoticeBubble(QWidget):
    clicked=Signal();emptied=Signal()
    def __init__(self):
        super().__init__(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground);self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Bầy Mo · lời nhắn");self.setFixedSize(300,430)
        self.items=[];self.exiting=[];self.placeholder=QLabel(self);self.placeholder.hide();self.clearing=False
        self.expiry=QTimer(self);self.expiry.setSingleShot(True);self.expiry.timeout.connect(self.expire)
        self.mask_timer=QTimer(self);self.mask_timer.setInterval(16);self.mask_timer.timeout.connect(self.update_mask)

    @property
    def body(self):return self.items[-1]["card"].body if self.items else self.placeholder
    @property
    def title(self):return self.items[-1]["card"].title if self.items else self.placeholder
    @property
    def caption(self):return self.title

    def occupied_rect(self):
        height=sum(e["card"].height()+6 for e in self.items)
        return QRect(0,max(0,self.height()-height),self.width(),min(self.height(),height))

    def show_message(self,title,body,preferences,*,source="",highlight=False,seconds=8):
        self.setProperty("highlight",highlight)
        card=ToastCard(title,body,preferences,source=source,highlight=highlight,parent=self)
        entry={"card":card,"expires":time.monotonic()+max(1,seconds),"reduced":preferences["reduced_motion"]}
        card.clicked.connect(self.clicked.emit);card.dismissed.connect(lambda:self.remove(entry))
        self.items.append(entry)
        while len(self.items)>3 or (sum(e["card"].height()+6 for e in self.items)>self.height()and len(self.items)>1):self.remove(self.items[0],reflow=False)
        self.show();self.raise_();card.show();self.reflow(enter=entry);self.schedule_expiry()

    def reflow(self,*,enter=None):
        bottom=self.height()
        for entry in reversed(self.items):
            card=entry["card"];bottom-=card.height();point=QPoint(0,bottom);bottom-=6
            if card.group:card.group.stop();card.group.deleteLater();card.group=None
            if entry["reduced"]:card.move(point);card.effect.setOpacity(1);continue
            if entry is enter:card.move(point+QPoint(18,16));card.effect.setOpacity(0)
            card.group=QParallelAnimationGroup(card);card.group.addAnimation(motion(card,b"pos",card.pos(),point,280))
            card.group.addAnimation(motion(card.effect,b"opacity",card.effect.opacity(),1,220));card.group.finished.connect(self.update_mask);card.group.start()
        self.update_mask()

    def remove(self,entry,*,reflow=True):
        if entry not in self.items:return
        self.items.remove(entry);card=entry["card"]
        if card.group:card.group.stop();card.group.deleteLater()
        if entry["reduced"]or not self.isVisible():card.deleteLater()
        else:
            self.exiting.append(entry)
            while len(self.exiting)>3:
                old=self.exiting.pop(0);old["card"].group.stop();old["card"].deleteLater()
            card.group=QParallelAnimationGroup(card);card.group.addAnimation(motion(card,b"pos",card.pos(),card.pos()+QPoint(0,-12),190))
            card.group.addAnimation(motion(card.effect,b"opacity",card.effect.opacity(),0,180))
            def finished():
                if entry in self.exiting:self.exiting.remove(entry);card.deleteLater()
                self.update_mask()
            card.group.finished.connect(finished);card.group.start()
        if reflow:self.reflow()
        self.schedule_expiry()

    def schedule_expiry(self):
        self.expiry.stop()
        if self.items:self.expiry.start(max(1,math.ceil((min(e["expires"]for e in self.items)-time.monotonic())*1000)))
        elif not self.exiting:self.finish_empty()
    def expire(self):
        now=time.monotonic()
        for entry in list(self.items):
            if entry["expires"]<=now:self.remove(entry)
        self.schedule_expiry()
    def update_mask(self):
        region=QRegion();running=False
        for entry in self.items+self.exiting:
            card=entry["card"];region=region.united(QRegion(card.geometry()))
            running=running or bool(card.group and card.group.state()==QParallelAnimationGroup.State.Running)
        if QApplication.platformName()!="offscreen"and not region.isEmpty():self.setMask(region)
        if running:self.mask_timer.start()
        else:self.mask_timer.stop()
        if not self.items and not self.exiting:self.finish_empty()
    def finish_empty(self):
        if self.isVisible():super().hide();self.emptied.emit()
    def clear(self):
        self.expiry.stop();self.mask_timer.stop()
        for entry in self.items+self.exiting:
            if entry["card"].group:entry["card"].group.stop()
            entry["card"].deleteLater()
        self.items=[];self.exiting=[];super().hide()
    def hideEvent(self,event):
        super().hideEvent(event)
        if self.items or self.exiting:self.clear()
