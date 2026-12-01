"""Standalone pet lifetime, tray, soft interactions and local notification bubbles."""
from collections import deque
import json
import os
from pathlib import Path
import random
import sys
import time
import uuid
from datetime import datetime

from PySide6.QtCore import QObject, QPoint, QStandardPaths, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QSystemTrayIcon

from .art import Art, app_icon, glyph
from .model import ACTIVITIES, DEFAULTS, ROOT, SKINS, Preferences, atomic_json, respond, clean_preferences
from .configuration import PortableConfig
from .motion import Bounds, Motion, clamp, nearest_route, perimeter, route_point
from .notifications import Notification, NotificationReader
from .platform import Hotkey, keep_above, set_startup
from .reminders import ReminderSchedule, fallback
from .telegram import TelegramRelay
from .commands import ALIASES, HELP
from .sharing import SharingSession
from .widgets import ChatWindow, Gallery, NoticeBubble, PetWindow, SettingsDialog, clamp_window
from .wheel import WheelDialog


class PetController(QObject):
    stationary_changed=Signal(bool)

    def __init__(self, app, *, settings=None, test_mode=False, notification_db=None, background=False, profile_dir=None, config_dir=None):
        super().__init__(app)
        self.app=app;self.test_mode=test_mode;self.background=background;self.closed=False
        self.opened_at=datetime.now().astimezone()
        self.open_notice_id="system:opened:"+uuid.uuid4().hex;self.open_notice_attempted=False
        self.profile_dir=Path(profile_dir).resolve() if profile_dir is not None else None
        self.store=Preferences(settings);self.first_run=not self.store.settings.value("configured",False,type=bool)
        self.load_gift()
        isolated=Path(self.store.settings.fileName()).parent if test_mode or self.profile_dir is not None else None
        self.config=PortableConfig(config_dir if config_dir is not None else isolated, environ={} if test_mode else None)
        if self.first_run:self.store.values=clean_preferences({**self.store.values,**self.config.initial_preferences()})
        self.store.values["visible"]=True
        self.preferences=dict(self.store.values)
        self.motion=Motion();self.motion.paused=not self.preferences["wander"]
        self.art=Art();self.pet=PetWindow(self.art,self.preferences);self.chat=ChatWindow();self.notice=NoticeBubble()
        self.chat_offset=None;self.badge=False;self.quiet=False;self.notice_queue=deque(maxlen=6)
        self.panel=None;self.pending_bubbles=deque(maxlen=30);self.reminder_schedule=ReminderSchedule()
        self.telegram=TelegramRelay(self,state_dir=self.data_dir,test_mode=test_mode)
        self.telegram.received.connect(self.receive_letter);self.telegram.delivery.connect(self.letter_delivered)
        self.telegram.ready.connect(self.announce_opened)
        self.sharing=SharingSession(self);self.last_command=-100.0
        self.telegram.command_received.connect(self.handle_command)
        self.telegram.connection_changed.connect(self.sharing.connection_reset)
        self.notice.clicked.connect(lambda:(self.notice.clear(),self.show_chat()))
        self.notice.emptied.connect(lambda:QTimer.singleShot(0,self,self.flush_bubbles))
        self.notification_status="Đang tắt đọc thông báo Windows."
        self.reader=NotificationReader(self,path=notification_db)
        self.reader.received.connect(self.receive_notification);self.reader.status_changed.connect(self.notification_state)
        self.tray=QSystemTrayIcon(app_icon(),self);self.tray.setToolTip("Bầy Mo · đang ở đây cùng bạn")
        self.menu=QMenu();self.menu.addAction("Mở góc nhỏ",self.show_chat)
        self.menu.addAction("Vòng quay của Mo…",self.show_wheel)
        self.visible_action=self.menu.addAction("Ẩn / hiện Mo",self.toggle_visibility)
        self.menu.addAction("Mo chơi gì hôm nay?",self.show_gallery)
        self.menu.addSeparator();self.stationary_action=self.menu.addAction("Pet đứng yên")
        self.stationary_action.setCheckable(True);self.stationary_action.setChecked(not self.preferences["wander"])
        self.stationary_action.toggled.connect(lambda checked:self.set_preference("wander",not checked))
        self.menu.addAction("Gọi Mo về",self.reset_position)
        self.menu.addAction("Góc chăm Mo…",self.configure)
        self.menu.addAction("Dừng và tắt chia sẻ",self.disable_sharing)
        self.menu.addSeparator();self.menu.addAction("Tạm biệt Mo",self.quit)
        self.tray.setContextMenu(self.menu);self.tray.activated.connect(self.tray_activated)
        if not test_mode:self.tray.show()
        self.hotkey=Hotkey(self.toggle_visibility) if not test_mode else None
        if self.hotkey and self.hotkey.registered:app.installNativeEventFilter(self.hotkey)
        self.pet.clicked.connect(self.toggle_chat);self.pet.action_requested.connect(lambda key:self.play(key,reply=True))
        self.pet.stationary_changed.connect(lambda checked:self.set_preference("wander",not checked))
        self.pet.settings_requested.connect(self.configure);self.pet.gallery_requested.connect(self.show_gallery)
        self.pet.wheel_requested.connect(self.show_wheel)
        self.pet.hide_requested.connect(lambda:self.set_preference("visible",False));self.pet.quit_requested.connect(self.quit);self.pet.moved.connect(self.pet_dragged)
        self.chat.sent.connect(self.on_message);self.chat.action_requested.connect(lambda key:self.play(key,reply=True))
        self.chat.gallery_requested.connect(self.show_gallery);self.chat.settings_requested.connect(self.configure)
        self.chat.wheel_requested.connect(self.show_wheel)
        self.chat.header.moved.connect(self.chat_dragged)
        self.chat.hidden.connect(lambda:QTimer.singleShot(250,self,self.flush_bubbles))
        self.frame_timer=QTimer(self);self.frame_timer.timeout.connect(self.frame)
        self.housekeeping=QTimer(self);self.housekeeping.setInterval(1000);self.housekeeping.timeout.connect(self.housekeep)
        self.next_action=time.monotonic()+random.uniform(14,26);self.last_frame=time.monotonic()
        self.current_screen=None
        app.screenAdded.connect(self.recover_placement);app.screenRemoved.connect(self.recover_placement)
        for screen in app.screens():
            screen.availableGeometryChanged.connect(self.recover_placement);screen.logicalDotsPerInchChanged.connect(self.recover_placement)
        self.apply_preferences();self.restore_position();self.load_chat()
        if not self.chat.entries:self.chat.add("Bầy Mo",self.preferences["gift_message"].strip()or f"Mo ở đây cùng {self.preferences['recipient']} nè.")
        self.housekeeping.start();self.store.settings.setValue("configured",True);self.store.save()
        if not background and not test_mode:QTimer.singleShot(600,self,self.first_open)
        if self.preferences["startup"] and not test_mode:
            try:set_startup(True)
            except OSError:pass

    @property
    def data_dir(self):
        if self.profile_dir is not None:return self.profile_dir
        if self.test_mode:return Path(self.store.settings.fileName()).parent
        return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))

    def first_open(self):
        if self.closed or self.panel:return
        if self.sharing.needs_setup():self.sharing.open_setup()
        elif self.first_run:self.show_chat()

    def load_gift(self):
        if not self.first_run:return
        candidates=[Path(sys.executable).resolve().parent/"gift.json"] if getattr(sys,"frozen",False) else []
        candidates.append(ROOT/"gift.json")
        for path in candidates:
            try:
                if path.stat().st_size>8192:continue
                value=json.loads(path.read_text(encoding="utf-8-sig"))
                if not isinstance(value,dict):continue
                for key in ("recipient","sender","gift_message","skin","theme","font"):
                    if isinstance(value.get(key),str):self.store.set(key,value[key])
                return
            except (OSError,ValueError,TypeError):continue

    def screen(self):
        selected=self.preferences["screen"]
        screens=self.app.screens()
        found=next((screen for screen in screens if selected and screen.name()==selected),None)
        if not found and self.current_screen in screens:found=self.current_screen
        if not found:found=self.app.screenAt(self.pet.geometry().center()) or self.app.primaryScreen()
        self.current_screen=found;return found

    def bounds(self):
        screen=self.screen()
        area=screen.availableGeometry() if self.preferences["respect_taskbar"] else screen.geometry()
        return Bounds(area.x(),area.y(),area.width(),area.height())

    def apply_preferences(self):
        if self.closed:return
        self.quiet=False
        if not self.preferences["sharing_requests"]:self.sharing.revoke("Mây đã tắt quyền nhận yêu cầu chia sẻ.")
        font=QFont(self.preferences["font"],10)
        font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        self.app.setFont(font)
        side=self.preferences["size"];self.pet.resize(side,side)
        self.motion.paused=not self.preferences["wander"]
        if self.motion.paused and self.motion.action=="walk":self.motion.play("idle")
        elif not self.motion.paused and self.motion.action=="idle":self.motion.play("walk")
        blocked=self.stationary_action.blockSignals(True)
        self.stationary_action.setChecked(self.motion.paused);self.stationary_action.blockSignals(blocked)
        self.stationary_changed.emit(self.motion.paused)
        for widget in (self.pet,self.chat,self.notice):
            shown=widget.isVisible()
            if bool(widget.windowFlags()&Qt.WindowType.WindowStaysOnTopHint)!=self.preferences["always_on_top"]:
                widget.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint,self.preferences["always_on_top"])
                if shown:widget.show()
        self.chat.apply(self.preferences)
        self.frame_timer.setInterval(500 if self.preferences["reduced_motion"] else 33)
        visible=self.preferences["visible"] and not self.quiet
        self.pet.setVisible(visible)
        if visible:
            if not self.frame_timer.isActive():self.last_frame=time.monotonic();self.frame_timer.start()
        else:
            self.sharing.revoke("Mo đã ẩn; quyền chia sẻ được thu hồi.")
            self.frame_timer.stop();self.chat.hide();self.notice.hide();self.close_panel()
        self.reader.set_enabled(self.preferences["notifications"])
        self.telegram.configure(self.preferences["telegram_enabled"],self.config.telegram_token,self.preferences["telegram_chat_id"])
        self.sharing.restore_permissions()
        self.announce_opened()
        self.reminder_schedule.configure(self.preferences)
        self.pet.update_art(self.motion,badge=self.badge)
        self.place_bubbles()
        if visible:QTimer.singleShot(250,self,self.flush_bubbles)

    def set_preference(self,key,value):
        if key=="startup" and not self.test_mode:set_startup(bool(value))
        if key=="screen":self.current_screen=None
        self.store.set(key,value);self.preferences.clear();self.preferences.update(self.store.values)
        if key=="save_chat":
            if value:self.save_chat()
            else:
                try:(self.data_dir/"chat.json").unlink(missing_ok=True)
                except OSError:pass
        if key in ("size","screen","respect_taskbar"):
            self.recover_placement()
        self.apply_preferences()

    def announce_opened(self):
        if self.closed or self.test_mode or self.open_notice_attempted:return
        if not self.preferences["notify_on_open"]or not self.preferences["telegram_enabled"]:return
        if not self.telegram.active or not self.telegram.connected:return
        self.open_notice_attempted=True
        text=("Bầy Mo đã được mở trên máy tính.\n"
              +"Mo đang ở bên "+self.preferences["recipient"]+".\n"
              +"Thời điểm mở: "+self.opened_at.strftime("%d/%m/%Y %H:%M"))
        # A failed/ambiguous delivery is not automatically repeated to avoid duplicate alerts.
        if self.telegram.send(self.open_notice_id,text,"",system=True)is False:self.open_notice_attempted=False

    def restore_position(self):
        area=self.bounds();self.motion.distance=self.preferences["route"]*perimeter(area,self.pet.width())
        if self.preferences["x"] is not None and self.preferences["y"] is not None:
            self.motion.drag_to(self.preferences["x"],self.preferences["y"],area,self.pet.width())
            self.pet.move(round(self.motion.position[0]),round(self.motion.position[1]))
            self.motion.direction=-1 if self.motion.position[0]>area.x+area.width/2 else 1
        else:
            width,_=area.travel(self.pet.width());self.motion.reset(area,self.pet.width(),area.x+max(0,width-24),direction=-1)
            self.frame()

    def recover_placement(self,*_):
        if self.closed:return
        self.current_screen=self.screen()
        area=self.bounds();x,y=clamp(self.pet.x(),self.pet.y(),area,self.pet.width())
        self.motion.drag_to(x,y,area,self.pet.width());self.pet.move(round(x),round(y));self.place_bubbles()

    def reset_position(self):
        if self.closed:return
        self.current_screen=self.app.primaryScreen()
        self.store.set("screen",self.current_screen.name());self.preferences["screen"]=self.current_screen.name()
        area=self.bounds();width,_=area.travel(self.pet.width());self.motion.reset(area,self.pet.width(),area.x+max(0,width-24),direction=-1)
        self.chat_offset=None
        x,y=self.motion.position;self.pet.move(round(x),round(y));self.place_bubbles()

    def frame(self):
        if self.closed:return
        now=time.monotonic();dt=now-self.last_frame;self.last_frame=now
        area=self.bounds()
        hold=self.chat.isVisible() or self.pet.hovered or self.pet.dragging
        if not self.pet.dragging:
            x,y=self.motion.step(dt,area,self.pet.width(),self.preferences["speed"],hold=hold,reduced=self.preferences["reduced_motion"])
            self.pet.move(round(x),round(y))
        else:self.motion.clock+=min(.1,dt)
        self.pet.update_art(self.motion,badge=self.badge);self.place_bubbles()

    def housekeep(self):
        if self.closed:return
        self.announce_opened()
        if self.quiet:self.quiet=False;self.apply_preferences()
        if not self.test_mode:
            for widget in (self.pet,self.chat,self.notice,self.panel,self.sharing.dialog if self.sharing.active else None):
                if widget and widget.isVisible():keep_above(widget)
        now=time.monotonic()
        if now>=self.next_action:
            self.next_action=now+random.uniform(18,34)
            if self.preferences["random_actions"] and self.preferences["visible"] and not self.quiet and not self.chat.isVisible() and not self.pet.hovered and not self.pet.dragging and self.motion.on_floor and self.motion.action in ("walk","idle"):
                choices=["wave","hearts","blush","jump","dance","bubbles","stars"]
                if self.motion.edge==0:choices += ["graze","sleep","flower","read","stretch","sit"]
                self.play(random.choice(choices))
        kind=self.reminder_schedule.take(self.preferences,available=self.preferences["visible"] and not self.quiet and not self.panel and not self.chat.isVisible())
        if kind:self.remind(kind)

    def remind(self,kind):
        title,text,action=fallback(kind,self.preferences["recipient"])
        self.play(action);self.say(title,text,seconds=12,queue=True)

    def pet_dragged(self,position,finished):
        screen=self.app.screenAt(position+self.pet.rect().center())
        if screen and screen!=self.current_screen:
            self.current_screen=screen;self.store.set("screen",screen.name());self.preferences["screen"]=screen.name()
        self.motion.drag_to(position.x(),position.y(),self.bounds(),self.pet.width())
        if finished:self.persist_position()
        self.place_bubbles()

    def persist_position(self):
        self.store.values.update(self.preferences)
        self.store.values.update(x=self.pet.x(),y=self.pet.y(),route=self.motion.distance/perimeter(self.bounds(),self.pet.width()))
        self.store.save()

    def place_bubbles(self):
        screen=self.screen();area=screen.availableGeometry()
        if self.chat.isVisible():
            self.chat.setMinimumSize(min(300,area.width()),min(320,area.height()))
            self.chat.resize(min(self.chat.width(),area.width()),min(self.chat.height(),area.height()))
            if self.chat_offset is not None:point=self.pet.pos()+self.chat_offset
            else:
                x=self.pet.x()-self.chat.width()+35;y=self.pet.y()-self.chat.height()+35
                if y<area.top():y=self.pet.y()+self.pet.height()-35
                point=QPoint(x,y)
            self.chat.move(clamp_window(point,self.chat.size(),screen))
        if self.notice.isVisible():
            x=self.pet.x()+self.pet.width()//2-self.notice.width()//2;y=self.pet.y()-self.notice.height()+20
            if y<area.top():y=self.pet.y()+self.pet.height()-20
            point=clamp_window(QPoint(x,y),self.notice.size(),screen)
            panels=[widget for widget in(self.chat,self.panel,self.sharing.dialog if self.sharing.active else None)if widget and widget.isVisible()]
            if panels:
                candidates=[point]+[QPoint(px,py)for px in (area.left(),area.right()-self.notice.width()+1)for py in (area.top(),area.bottom()-self.notice.height()+1)]
                occupied=self.notice.occupied_rect()
                def score(candidate):
                    actual=occupied.translated(candidate)
                    value=(candidate-point).manhattanLength()
                    for panel in panels:
                        protected=panel.geometry().adjusted(0,max(0,panel.height()-95),0,0)
                        covered=actual.intersected(panel.geometry());critical=actual.intersected(protected)
                        value+=covered.width()*covered.height()+critical.width()*critical.height()*1000
                    return value
                point=min(candidates,key=score)
            self.notice.move(point)

    def chat_dragged(self):self.chat_offset=self.chat.pos()-self.pet.pos()

    def show_chat(self):
        if self.closed:return
        if not self.preferences["visible"]:self.set_preference("visible",True)
        self.close_panel()
        self.badge=False;self.chat.show();self.place_bubbles();self.chat.raise_();self.chat.activateWindow();self.chat.input.setFocus()

    def toggle_chat(self):
        if self.chat.isVisible():self.chat.hide()
        else:self.show_chat()

    def toggle_visibility(self):self.set_preference("visible",not self.preferences["visible"])
    def toggle_walk(self):self.set_preference("wander",not self.preferences["wander"])

    def disable_sharing(self):
        self.sharing.revoke("Mây đã dừng và tắt chia sẻ.")
        self.set_preference("sharing_requests",False)

    def tray_activated(self,reason):
        if reason==QSystemTrayIcon.ActivationReason.Trigger:self.show_chat()
        elif reason==QSystemTrayIcon.ActivationReason.DoubleClick:self.toggle_visibility()

    def play(self,action,*,reply=False):
        if self.closed:return
        if action=="walk":
            self.set_preference("wander",True);self.chat.hide()
        self.motion.play(action);self.next_action=time.monotonic()+random.uniform(18,34)
        if not self.preferences["visible"]:self.set_preference("visible",True)
        if reply:
            answers={"hearts":"Mo thả một chút thương thương lên màn hình nè.","hug":"Cho Mo ôm bạn một cái thật mềm nhé.","graze":"Mo ăn cỏ ngoan rồi. Bạn cũng nhớ ăn đúng bữa nha.",
                     "lick":"Mo lau một góc nhỏ bằng cái lưỡi bé xíu nè.","jump":"Một, hai, ba… Mo nhảy lên!","sleep":"Mo cuộn tròn nghỉ cạnh bạn một chút nhé."}
            text=answers.get(action,"Mo đang "+ACTIVITIES[action][0].lower()+" cùng bạn nè.")
            self.chat.add("Bầy Mo",text);self.say("Mo đây nè",text,seconds=5);self.save_chat()
        self.pet.update_art(self.motion,badge=self.badge)

    def on_message(self,text):
        if self.preferences["telegram_enabled"]:
            identity=uuid.uuid4().hex
            self.chat.add("Bạn",text,identity=identity,status="Đang mang thư tới người thương…")
            self.telegram.send(identity,text,self.preferences["recipient"]);self.save_chat()
            return
        self.chat.add("Bạn",text)
        action,answer=respond(text,self.preferences["recipient"])
        self.play(action);self.chat.add("Bầy Mo",answer);self.say("Mo nhắn nhỏ",answer,seconds=6);self.save_chat()

    def say(self,title,body,*,seconds=8,source="Mo nhắn nhỏ nè",queue=False,highlight=False):
        if self.closed:return
        if self.quiet or not self.preferences["visible"] or ((self.panel or self.chat.isVisible())and not highlight):
            if queue:self.pending_bubbles.append((title,body,seconds,source,highlight))
            return
        self.notice.show_message(title,body,self.preferences,source=source,highlight=highlight,seconds=seconds);self.place_bubbles()

    def flush_bubbles(self):
        if self.closed or self.quiet or not self.preferences["visible"]:return
        pending=list(self.pending_bubbles);self.pending_bubbles.clear()
        for title,body,seconds,source,highlight in pending:
            self.say(title,body,seconds=seconds,source=source,highlight=highlight)
        if self.notice_queue:self.next_notice()

    def receive_letter(self,text):
        name=self.preferences["sender"].strip() or "Người thương"
        self.chat.add(name,text,highlight=True);self.badge=not self.chat.isVisible();self.save_chat();self.motion.play("hearts")
        self.say("Có thư từ "+name,text,seconds=self.preferences["telegram_seconds"],source="Telegram · Mo đưa thư",queue=True,highlight=True)
        self.pet.update_art(self.motion,badge=self.badge)

    def letter_delivered(self,identity,success,note):
        if self.closed or identity.startswith("system:"):return
        self.chat.mark_delivery(identity,success,note);self.save_chat()
        if success:
            entry=next((e for e in self.chat.entries if e.get("identity")==identity),None)
            if entry:self.say("Đã gửi tới người thương",entry["text"],source="Telegram · thư đã gửi",queue=True,highlight=True)

    def handle_command(self,command,argument=""):
        if self.closed:return
        if command in ("stop","screen_stop","camera_stop"):
            if self.sharing.active or self.sharing.pending:self.sharing.stop("Đã dừng chia sẻ theo lệnh Telegram.")
            else:self.telegram.notify("Hiện không có phiên chia sẻ nào đang mở.")
            return
        if command in ("screen","camera"):
            self.sharing.ask(command);return
        if command in ("guide","help","start"):
            self.telegram.notify(HELP);return
        if command=="status":
            sharing="đang chia sẻ "+self.sharing.kind if self.sharing.active else "chờ đồng ý tại máy" if self.sharing.pending else "không chia sẻ"
            self.telegram.notify("Bầy Mo · "+ACTIVITIES[self.motion.action][0]+" · "+sharing+". Mo không tự ẩn khi toàn màn hình.");return
        if not self.preferences["telegram_actions"]:
            self.telegram.notify("Mây đã tắt điều khiển trò chơi từ Telegram.");return
        now=time.monotonic()
        if now-self.last_command<.5:return
        self.last_command=now
        if command=="say":
            if argument:self.receive_letter(argument);self.telegram.notify("Mo đã đưa lời nhắn tới Mây.")
            else:self.telegram.notify("Dùng /say nội dung muốn gửi.")
            return
        if command=="home":self.reset_position();self.telegram.notify("Mo đã về góc màn hình.");return
        if command=="remind":
            if argument in ("water","eyes","love"):self.remind(argument);self.telegram.notify("Mo đã mang lời nhắc tới Mây.")
            else:self.telegram.notify("Dùng /remind water, /remind eyes hoặc /remind love.")
            return
        action=argument.lower() if command=="action" else ALIASES.get(command,command)
        if action in ACTIVITIES:
            if action=="idle":self.set_preference("wander",False)
            self.play(action);self.telegram.notify("Mo đang "+ACTIVITIES[action][0].lower()+" cùng Mây.")
        else:self.telegram.notify("Mo chưa biết lệnh này. Dùng /guide để xem các trò nhé.")

    def save_connections(self,token,chat_id=None,enabled=None):
        import re
        from .telegram import TOKEN_PATTERN
        values=clean_preferences({**self.preferences,
            "telegram_chat_id":self.preferences["telegram_chat_id"] if chat_id is None else chat_id.strip(),
            "telegram_enabled":self.preferences["telegram_enabled"] if enabled is None else enabled})
        if values["telegram_enabled"]:
            if not TOKEN_PATTERN.fullmatch(token.strip()):raise ValueError("Token bot chưa hợp lệ.")
            if not re.fullmatch(r"[1-9]\d{0,19}",values["telegram_chat_id"]):raise ValueError("Chat ID cần là số dương của tài khoản Telegram cá nhân.")
        self.config.save_connections(bot_token=token,preferences=values)
        self.store.values=values;self.store.save();self.preferences.clear();self.preferences.update(values)
        self.apply_preferences()

    def reload_config(self):
        self.config.reload()
        values=clean_preferences({**self.preferences,**self.config.initial_preferences()})
        if values["startup"]!=self.preferences["startup"] and not self.test_mode:set_startup(values["startup"])
        self.store.values=values;self.store.save();self.preferences.clear();self.preferences.update(values)
        self.apply_preferences()

    def notification_state(self,status):self.notification_status=status

    def receive_notification(self,item):
        if not self.preferences["notifications"] or self.closed or self.quiet:return
        excluded=[part.strip().lower()for part in self.preferences["notification_exclude"].split(",")if part.strip()]
        if any(name in item.app.lower()for name in excluded):return
        self.notice_queue.append(item)
        self.next_notice()

    def next_notice(self):
        if not self.notice_queue:return
        item=self.notice_queue.popleft()
        title=item.title if self.preferences["notification_body"] else "Bạn có một thông báo mới"
        body=item.body if self.preferences["notification_body"] else "Mo báo nhỏ để bạn biết nè."
        self.say(title,body,seconds=self.preferences["notification_seconds"],source=item.app+" · Mo báo tin",queue=True)

    def end_notice(self):
        self.notice.clear()
        QTimer.singleShot(250,self,self.flush_bubbles)

    def demo_notification(self):
        self.say("Có một chút dễ thương gửi đến bạn","Đây là bong bóng thử của Bầy Mo. Thông báo Windows sẽ hiện nhẹ nhàng như thế này.",seconds=self.preferences["notification_seconds"],source="Bầy Mo · thông báo thử",queue=True)
        self.play("wave")

    def configure(self):
        if self.closed:return
        if isinstance(self.panel,SettingsDialog):self.panel.raise_();self.panel.activateWindow();return
        self.open_panel(SettingsDialog)

    def show_gallery(self):
        if self.closed:return
        if isinstance(self.panel,Gallery):self.panel.raise_();self.panel.activateWindow();return
        self.open_panel(Gallery)

    def show_wheel(self):
        if self.closed:return
        if isinstance(self.panel,WheelDialog):self.panel.raise_();self.panel.activateWindow();return
        self.open_panel(WheelDialog)

    def close_panel(self):
        panel=self.panel;self.panel=None
        if panel:panel.close()

    def open_panel(self,factory):
        self.chat.hide();self.close_panel()
        dialog=factory(self);self.panel=dialog
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        def finished(*_):
            if self.panel is dialog:self.panel=None
            QTimer.singleShot(250,self,self.flush_bubbles)
        dialog.finished.connect(finished)
        dialog.show();dialog.raise_();dialog.activateWindow()

    def export_gift(self):
        path,_=QFileDialog.getSaveFileName(self.chat,"Lưu lời gửi gắm","gift.json","JSON (*.json)")
        if path:
            data={key:self.preferences[key]for key in ("recipient","sender","gift_message","skin","theme","font")}
            try:atomic_json(path,data);self.say("Đã giữ lời nhắn","Đặt gift.json cạnh BayMo.exe trước khi gửi cả thư mục nhé.")
            except OSError:self.say("Mo chưa lưu được","Bạn thử chọn một thư mục khác nhé.")

    def load_chat(self):
        if not self.preferences["save_chat"]:return
        path=self.data_dir/"chat.json"
        try:
            if path.stat().st_size>256*1024:return
            data=json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data,list):self.chat.entries=[dict(who=e["who"],text=e["text"][:3000])for e in data[-60:]if isinstance(e,dict)and isinstance(e.get("who"),str)and isinstance(e.get("text"),str)]
            self.chat.render_messages()
        except (OSError,ValueError):pass

    def save_chat(self):
        if not self.preferences["save_chat"]:return
        try:self.data_dir.mkdir(parents=True,exist_ok=True);atomic_json(self.data_dir/"chat.json",self.chat.entries[-60:])
        except OSError:pass

    def clear_chat(self):
        self.chat.entries.clear();self.chat.render_messages()
        try:(self.data_dir/"chat.json").unlink(missing_ok=True)
        except OSError:pass

    def quit(self):
        self.shutdown();self.app.quit()

    def shutdown(self):
        if self.closed:return
        self.persist_position();self.save_chat();self.closed=True
        self.frame_timer.stop();self.housekeeping.stop();self.reader.close()
        self.sharing.stop("Mo đã thoát.",notify=False)
        self.telegram.close();self.close_panel()
        if self.hotkey:self.app.removeNativeEventFilter(self.hotkey);self.hotkey.close()
        self.tray.hide()
        for widget in (self.pet,self.chat,self.notice):widget.hide();widget.deleteLater()
