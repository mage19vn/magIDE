"""Capture actual standalone pet UI, without reading private notifications or settings."""
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM","windows")
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from PySide6.QtCore import QObject, QSettings, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from apps.bay_mo.controller import PetController
from apps.bay_mo.widgets import Gallery, SettingsDialog
from apps.bay_mo.consent import ConsentStore
import base64

app=QApplication([]);app.setOrganizationName("BayMoTests");app.setApplicationName("BayMoCapture");app.setStyle("Fusion");app.setQuitOnLastWindowClosed(False)
temporary=tempfile.TemporaryDirectory();settings=QSettings(str(Path(temporary.name)/"capture.ini"),QSettings.Format.IniFormat)
controller=PetController(app,settings=settings,test_mode=True)
out=ROOT/"docs/bay-mo";out.mkdir(parents=True,exist_ok=True)
controller.set_preference("telegram_enabled",True)
controller.chat.add("Bạn","Hôm nay Mây hơi mệt, cho Mây xin một cái ôm nha.",identity="preview",status="Đã gửi · Thư đã tới người thương.")
controller.receive_letter("Lại đây anh ôm Mây nè. Nhớ uống nước và nghỉ mắt một chút nhé, thương Mây.")
controller.show_chat();QTest.qWait(400);controller.chat.grab().save(str(out/"chat.png"))
controller.configure();dialog=controller.panel;QTest.qWait(120);dialog.grab().save(str(out/"settings.png"))
dialog.tabs.setCurrentIndex(2);QTest.qWait(100);dialog.grab().save(str(out/"telegram-settings.png"));controller.close_panel()
controller.configure();controller.panel.tabs.setCurrentIndex(1);QTest.qWait(100);controller.panel.grab().save(str(out/"reminders-settings.png"));controller.close_panel()
controller.configure();controller.panel.tabs.setCurrentIndex(3);QTest.qWait(100);controller.panel.grab().save(str(out/"sharing-settings.png"));controller.close_panel()
controller.show_gallery();QTest.qWait(100);controller.panel.grab().save(str(out/"activities.png"));controller.close_panel()
controller.frame_timer.stop()
for skin in ("strawberry","moon","round","pixel","ink"):
 controller.set_preference("skin",skin);controller.frame_timer.stop();controller.motion.play("hearts");controller.motion.clock=2;controller.motion.elapsed=1
 controller.pet.update_art(controller.motion);controller.pet.grab().save(str(out/(skin+".png")))
controller.notice.clear();controller.demo_notification();QTest.qWait(320);controller.notice.grab(controller.notice.occupied_rect()).save(str(out/"notification.png"))
controller.end_notice();controller.pending_bubbles.clear()
controller.say("Có thư từ người thương","Mây nhớ uống nước nhé. Hôm nay anh thương Mây nhiều lắm!",seconds=12,source="Telegram · Mo đưa thư",highlight=True)
QTest.qWait(320);controller.notice.grab(controller.notice.occupied_rect()).save(str(out/"letter-highlight.png"));controller.end_notice()
for text in ("Mây uống nước chưa nè?","Cho Mây một cái ôm.","Hôm nay cũng thương Mây nhiều."):
 controller.receive_letter(text);QTest.qWait(320)
controller.notice.grab(controller.notice.occupied_rect()).save(str(out/"message-stack.png"));controller.end_notice()

# Visible synthetic demonstration only. No desktop or camera is captured here.
class PreviewSource(QObject):
 failed=Signal(str)
 def start(self,*_):pass
 def image(self):
  image=QImage(640,360,QImage.Format.Format_RGB32);image.fill(QColor("#fff8f6"))
  painter=QPainter(image);painter.drawPixmap(245,60,controller.art.thumbnail("strawberry",150))
  painter.setPen(QColor("#59464c"));painter.setFont(QFont("Segoe Print",16))
  painter.drawText(image.rect().adjusted(0,210,0,0),Qt.AlignmentFlag.AlignCenter,"Ảnh minh họa · không mở camera")
  painter.end();return image
 def stop(self):pass
controller.set_preference("sharing_requests",True);controller.preferences["telegram_chat_id"]="123456789";controller.telegram.chat_id="123456789";controller.telegram.active=True
controller.telegram.notify=lambda *_:None
controller.telegram.send_frame=lambda *args,**kwargs:None
controller.sharing.source_factory=PreviewSource
# Screenshot fixture only; production always uses Windows account protection.
controller.sharing.consent_store=ConsentStore(temporary.name,crypt=lambda value,decrypt=False:base64.b64decode(value)if decrypt else base64.b64encode(value))
with patch.object(controller.sharing,"available_cameras",return_value=[(b"preview-camera","Camera trên máy (minh họa)")]):
 controller.sharing.open_setup();QTest.qWait(100);controller.panel.grab().save(str(out/"sharing-first-open.png"));controller.close_panel()
controller.sharing.ask("screen");QTest.qWait(100);controller.panel.grab().save(str(out/"sharing-consent.png"))
controller.sharing.approve(app.primaryScreen());QTest.qWait(100);controller.sharing.dialog.grab().save(str(out/"sharing-active.png"))
controller.sharing.stop(notify=False)
controller.sharing.ask("screen",grant_only=True);QTest.qWait(100);controller.panel.grab().save(str(out/"sharing-pregrant.png"))
controller.sharing.approve(app.primaryScreen());controller.configure();controller.panel.tabs.setCurrentIndex(3)
QTest.qWait(100);controller.panel.grab().save(str(out/"sharing-settings-granted.png"));controller.close_panel()
controller.shutdown();app.processEvents();temporary.cleanup()
print("Standalone Bay Mo screenshots captured.")
