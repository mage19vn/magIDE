"""Independent pet tests: geometry, real Qt artwork/UI and read-only notification fixtures."""
import ast
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import random
import sqlite3
import sys
import tempfile
import time
import traceback
import unittest
from contextlib import closing
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from PySide6.QtCore import QObject, QPoint, QSettings, QThread, Signal
from PySide6.QtNetwork import QHttpMultiPart, QNetworkReply, QNetworkRequest
from PySide6.QtGui import QImage, QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from apps.bay_mo.art import Art
from apps.bay_mo.controller import PetController
from apps.bay_mo.model import ACTIVITIES, DEFAULTS, SKINS, THEMES, SHARING_SESSION_SECONDS, Preferences, clean_preferences, respond
from apps.bay_mo.motion import Bounds, Motion, clamp, nearest_route, perimeter, pose_for, route_point
from apps.bay_mo.notifications import Notification, NotificationReader, NotificationStore, parse_payload
from apps.bay_mo.widgets import Gallery, SettingsDialog
from apps.bay_mo.configuration import PortableConfig, read_env
from apps.bay_mo.reminders import ReminderSchedule
from apps.bay_mo.telegram import TelegramRelay, allowed_reply
from apps.bay_mo.sharing import SharingSession, SharingSetup, jpeg_frame
from apps.bay_mo.consent import ConsentStore, connection_scope, source_identity, resolve_source
from apps.bay_mo.commands import parse_command

APP=QApplication.instance() or QApplication([]);APP.setQuitOnLastWindowClosed(False);APP.setStyle("Fusion")
ERRORS=[]
def exception_hook(kind,error,tb):ERRORS.append(error);traceback.print_exception(kind,error,tb)
sys.excepthook=exception_hook


def wait_for(predicate,seconds=3):
    end=time.monotonic()+seconds
    while not predicate() and time.monotonic()<end:APP.processEvents();QTest.qWait(10)
    if not predicate():raise AssertionError("Timed out waiting for Qt task")


class MotionTests(unittest.TestCase):
    def test_complete_four_edge_route_on_negative_monitor(self):
        area=Bounds(-1920,-200,1920,1080);size=166;w,h=area.travel(size)
        expected=[(-1920+w/2,-200+h,0),(-1920+w,-200+h/2,1),(-1920+w/2,-200,2),(-1920,-200+h/2,3)]
        for d,point in zip([w/2,w+h/2,w+h+w/2,2*w+h+h/2],expected):self.assertEqual(route_point(d,area,size),point)
        self.assertEqual(route_point(perimeter(area,size),area,size),route_point(0,area,size))

    def test_floor_wall_cycle_visits_both_sides_without_reaching_ceiling(self):
        motion=Motion(random.Random(7));area=Bounds(-600,20,600,420);seen=set();phases=[];heights=[]
        for _ in range(1400):
            x,y=motion.step(.05,area,100,120);seen.add(motion.edge)
            self.assertTrue(-600<=x<=-100 and 20<=y<=340)
            if not phases or phases[-1]!=motion.phase:
                phases.append(motion.phase)
                if motion.phase=="slip":heights.append(motion.climb_height/area.height)
        self.assertEqual(seen,{0,1,3});self.assertGreaterEqual(len(heights),2)
        for height in heights:self.assertTrue(.5<=height<=2/3)
        self.assertEqual(phases[:8],["walk","bump","climb","slip","fall","land","recover","walk"])

    def test_nearest_route_and_drag_walk_back_without_teleport(self):
        area=Bounds(0,0,1000,800);motion=Motion();motion.drag_to(450,350,area,166)
        old=motion.free;new=motion.step(.033,area,166,60)
        self.assertLess(math.hypot(new[0]-old[0],new[1]-old[1]),3)
        for _ in range(300):motion.step(.1,area,166,120)
        self.assertIsNone(motion.free)

    def test_hold_and_pause_stop_walking_but_not_action_clock(self):
        area=Bounds(0,0,800,600);motion=Motion();motion.step(.1,area,166,100,hold=True)
        self.assertEqual(motion.distance,0);self.assertGreater(motion.clock,0)
        motion.paused=True;motion.step(.1,area,166,100);self.assertEqual(motion.distance,0)

    def test_reduced_motion_keeps_real_action_duration(self):
        motion=Motion();motion.play("jump");area=Bounds(0,0,800,600)
        for _ in range(7):motion.step(.5,area,166,60,reduced=True)
        self.assertEqual(motion.action,"walk");self.assertEqual(motion.distance,0)

    def test_bounds_recover_offscreen_and_small_screen(self):
        for area in (Bounds(-1000,-500,1000,700),Bounds(0,0,90,90)):
            x,y=clamp(99999,-99999,area,166);self.assertTrue(math.isfinite(x+y))
            d=nearest_route(x,y,area,166);self.assertTrue(math.isfinite(d))

    def test_every_activity_has_pose(self):
        for skin in SKINS:
            for key in ACTIVITIES:
                plan=pose_for(skin,key,1.25,.4)
                self.assertLess(plan["frame"],16 if skin in ("moon","strawberry")else 12)

    def test_fall_accelerates_and_reaches_floor_even_when_hovered_or_paused(self):
        area=Bounds(-100,20,900,800);m=Motion();m.drag_to(300,100,area,166);m.paused=True
        y=m.position[1];m.step(.05,area,166,60,hold=True);first=m.position[1]-y
        y=m.position[1];m.step(.05,area,166,60,hold=True);self.assertGreater(m.position[1]-y,first)
        for _ in range(90):m.step(.05,area,166,60,hold=True)
        self.assertAlmostEqual(m.position[1],area.y+area.travel(166)[1]);self.assertEqual(m.phase,"walk")
        self.assertFalse(m.moving)

    def test_action_during_climb_detaches_safely_and_runs_on_ground(self):
        area=Bounds(0,0,600,600);m=Motion(random.Random(1));m.reset(area,100,500)
        for _ in range(100):
            m.step(.05,area,100,120)
            if m.phase=="climb"and m.position[1]<400:break
        self.assertEqual(m.phase,"climb");m.play("hearts");self.assertEqual(m.phase,"fall")
        for _ in range(40):m.step(.05,area,100,120)
        self.assertEqual(m.position[1],500);self.assertEqual(m.action,"hearts")

    def test_pause_during_climb_lands_then_stays_still(self):
        area=Bounds(0,0,600,600);m=Motion();m.reset(area,100,500)
        for _ in range(40):m.step(.05,area,100,120)
        self.assertEqual(m.phase,"climb");m.paused=True;m.play("idle")
        for _ in range(70):m.step(.05,area,100,120)
        position=m.position
        for _ in range(20):m.step(.05,area,100,120)
        self.assertEqual(m.position,position);self.assertEqual(m.position[1],500)

    def test_tiny_or_resized_monitor_keeps_every_phase_within_bounds(self):
        m=Motion();areas=[Bounds(-900,-300,900,700),Bounds(-500,30,400,260),Bounds(0,0,90,90)]
        for area in areas:
            for _ in range(250):
                x,y=m.step(.05,area,166,180);self.assertEqual((x,y),clamp(x,y,area,166))

    def test_reduced_motion_returns_to_floor_without_wall_spin(self):
        area=Bounds(0,0,800,700);m=Motion();m.drag_to(400,200,area,166)
        m.step(.5,area,166,100,reduced=True)
        self.assertEqual(m.position,(400,534));self.assertEqual(m.rotation,0);self.assertEqual(m.phase,"walk")

    def test_home_reset_does_not_jump_back_to_previous_wall_position(self):
        area=Bounds(0,0,900,700);m=Motion();m.drag_to(0,100,area,166)
        m.reset(area,166,650,direction=-1);x,y=m.step(.033,area,166,60)
        self.assertLess(x,650);self.assertGreater(x,645);self.assertEqual(y,534)

    def test_every_skin_renders_distinct_walk_bonk_climb_slip_fall_landing_turn(self):
        area=Bounds(0,0,600,600);m=Motion(random.Random(4));m.reset(area,100,470)
        snapshots={};art=Art()
        for _ in range(400):
            m.step(.05,area,100,120)
            if m.phase not in snapshots and (m.phase_progress>.30 or m.phase=="walk"):
                snapshots[m.phase]={}
                for skin in SKINS:
                    image=art.render(166,m,dict(DEFAULTS,skin=skin))
                    snapshots[m.phase][skin]=hashlib.sha256(bytes(image.constBits())).hexdigest()
            if len(snapshots)==7:break
        self.assertEqual(set(snapshots),{"walk","bump","climb","slip","fall","land","recover"})
        for skin in SKINS:self.assertEqual(len({value[skin]for value in snapshots.values()}),7)


class NotificationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/"wpndatabase.db"
        with closing(sqlite3.connect(self.path,isolation_level=None))as c:
            c.executescript('CREATE TABLE Notification ("Order" INTEGER PRIMARY KEY, HandlerId INTEGER, Type TEXT, Payload BLOB, ArrivalTime INT64);CREATE TABLE NotificationHandler (RecordId INTEGER PRIMARY KEY,PrimaryId TEXT);INSERT INTO NotificationHandler VALUES (1,"Test.Chat");INSERT INTO NotificationHandler VALUES (2,"BayMo.DesktopPet");')
        self.store=NotificationStore(self.path)

    def tearDown(self):self.temp.cleanup()

    def add(self,order=1,kind="toast",payload=None,handler=1,age=0):
        if payload is None:payload='<toast><visual><binding><text>Tin m\u1edbi</text><text>Ch\u00e0o b\u1ea1n nh\u1ecf</text></binding></visual></toast>'.encode()
        arrived=int((time.time()-age+11644473600)*10_000_000)
        with closing(sqlite3.connect(self.path,isolation_level=None))as c:c.execute('INSERT INTO Notification VALUES (?,?,?,?,?)',(order,handler,kind,payload,arrived))

    def test_baseline_ignores_old_and_reads_only_new_once(self):
        self.add(1);self.assertEqual(self.store.poll()[0],[])
        self.add(2);rows,status=self.store.poll();self.assertEqual(len(rows),1);self.assertEqual(rows[0].identity,2)
        self.assertEqual(rows[0].body,"Ch\u00e0o b\u1ea1n nh\u1ecf");self.assertEqual(self.store.poll()[0],[])

    def test_database_is_not_written_or_deleted(self):
        self.add(1);before=hashlib.sha256(self.path.read_bytes()).hexdigest();self.store.poll();self.store.poll()
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(),before)

    def test_non_toast_self_and_expired_notifications_filtered(self):
        self.store.poll();self.add(1,kind="tile");self.add(2,handler=2);self.add(3,age=3600)
        self.assertEqual(self.store.poll()[0],[])

    def test_utf16_namespaces_and_xml_escape(self):
        payload='<toast xmlns="urn:toast"><visual><text>Xin ch\u00e0o</text><text>&lt;b&gt;hello&lt;/b&gt;</text></visual></toast>'.encode("utf-16")
        self.assertEqual(parse_payload(payload),("Xin ch\u00e0o","<b>hello</b>"))

    def test_invalid_large_or_non_xml_payload_ignored(self):
        for value in (b"{bad}",b"x"*70000,None,'<tile><text>hello</text></tile>'):
            self.assertIsNone(parse_payload(value))

    def test_missing_database_is_not_created(self):
        path=Path(self.temp.name)/"missing"/"unknown.db";rows,status=NotificationStore(path).poll()
        self.assertEqual(rows,[]);self.assertFalse(path.exists());self.assertTrue(status)

    def test_locked_database_is_handled_and_retried(self):
        self.store.poll();connection=sqlite3.connect(self.path);connection.execute("BEGIN EXCLUSIVE")
        try:self.assertEqual(self.store.poll()[0],[])
        finally:connection.rollback();connection.close()
        self.add(1);self.assertEqual(len(self.store.poll()[0]),1)

    def test_worker_delivers_on_gui_thread_and_toggle_drops_old_epoch(self):
        reader=NotificationReader(path=self.path);threads=[];items=[]
        reader.received.connect(lambda item:(items.append(item),threads.append(QThread.currentThread())))
        reader.set_enabled(True);wait_for(lambda:not reader.busy)
        self.add(1);reader.poll();wait_for(lambda:bool(items))
        self.assertEqual(threads,[APP.thread()])
        epoch=reader.epoch;reader.set_enabled(False);reader.set_enabled(True)
        reader.complete(epoch,[Notification(99,"private","stale","stale")],"stale")
        self.assertEqual(len(items),1);reader.close();reader.deleteLater();APP.processEvents()


class PetTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.settings=QSettings(str(Path(self.temp.name)/"pet.ini"),QSettings.Format.IniFormat)
        self.controller=PetController(APP,settings=self.settings,test_mode=True)

    def tearDown(self):
        self.controller.shutdown();self.controller.deleteLater();APP.processEvents();QTest.qWait(10);self.temp.cleanup()

    def test_five_skins_and_all_24_distinct_animations(self):
        art=Art();motion=Motion()
        for skin in SKINS:
            preferences=dict(DEFAULTS,skin=skin);hashes=set()
            for activity in ACTIVITIES:
                motion.play(activity);motion.clock=1.25;motion.elapsed=motion.duration*.4
                image=art.render(166,motion,preferences)
                self.assertTrue(image.hasAlphaChannel());hashes.add(hashlib.sha256(bytes(image.constBits())).hexdigest())
            self.assertEqual(len(hashes),24,skin)

    def test_chat_is_local_escapes_markup_and_has_cute_font(self):
        c=self.controller;c.show_chat();c.on_message("xin chao ban <script>nope</script>")
        self.assertEqual(c.chat.entries[-1]["who"],"B\u1ea7y Mo")
        self.assertIn("<script>",c.chat.messages.toPlainText())
        self.assertIn(c.chat.messages.document().defaultFont().family(),("Segoe Print","Comic Sans MS","Segoe UI","Nunito"))

    def test_greeting_does_not_match_an_inside_ban(self):
        self.assertEqual(respond("xin ch\u00e0o b\u1ea1n",rng=random.Random(1))[0],"wave")
        self.assertEqual(respond("m\u00ecnh mu\u1ed1n \u0103n",rng=random.Random(1))[0],"graze")

    def test_hide_stops_rendering_and_tray_restore_preserves_chat(self):
        c=self.controller;c.show_chat();c.chat.add("B\u1ea7y Mo","hello");before=list(c.chat.entries)
        c.set_preference("visible",False);self.assertFalse(c.frame_timer.isActive());self.assertFalse(c.chat.isVisible())
        c.show_chat();self.assertTrue(c.frame_timer.isActive());self.assertEqual(c.chat.entries,before)

    def test_closing_chat_keeps_pet_running(self):
        c=self.controller;c.show_chat();c.chat.close();QTest.qWait(180);APP.processEvents()
        self.assertFalse(c.chat.isVisible());self.assertTrue(c.pet.isVisible());self.assertFalse(c.closed)
        c.set_preference("wander",False);self.assertEqual(c.motion.action,"idle")
        c.show_chat();c.play("walk");self.assertTrue(c.preferences["wander"]);self.assertFalse(c.chat.isVisible())

    def test_stationary_option_syncs_pet_menu_tray_settings_and_saved_preference(self):
        c=self.controller;c.configure();dialog=c.panel
        menu=c.pet.context_menu();action=next(a for a in menu.actions()if a.objectName()=="stationary")
        action.trigger()
        self.assertFalse(c.preferences["wander"]);self.assertTrue(c.stationary_action.isChecked());self.assertTrue(dialog.stationary_check.isChecked())
        self.assertFalse(Preferences(QSettings(self.settings.fileName(),QSettings.Format.IniFormat)).values["wander"])
        dialog.stationary_check.setChecked(False)
        self.assertTrue(c.preferences["wander"]);self.assertFalse(c.stationary_action.isChecked())
        c.stationary_action.trigger();self.assertTrue(dialog.stationary_check.isChecked())
        c.play("walk");self.assertFalse(dialog.stationary_check.isChecked());self.assertTrue(c.preferences["wander"])
        menu.deleteLater()

    def test_stationary_pet_stays_put_through_animations_and_incoming_messages(self):
        c=self.controller;c.stationary_action.trigger();area=c.bounds();position=c.motion.position
        c.receive_letter("Thuong May");self.assertFalse(c.preferences["wander"])
        for _ in range(70):c.motion.step(.1,area,c.pet.width(),c.preferences["speed"])
        self.assertEqual(c.motion.position,position);self.assertTrue(c.motion.paused);self.assertEqual(c.motion.action,"idle")
        c.play("jump")
        for _ in range(40):c.motion.step(.1,area,c.pet.width(),c.preferences["speed"])
        self.assertEqual(c.motion.position,position);self.assertFalse(c.preferences["wander"])

    def test_stationary_toggle_in_midair_lands_before_stopping(self):
        c=self.controller;area=c.bounds();c.motion.drag_to(area.x+50,area.y+50,area,c.pet.width())
        c.stationary_action.trigger()
        for _ in range(120):c.motion.step(.05,area,c.pet.width(),c.preferences["speed"])
        self.assertEqual(c.motion.position[1],area.y+area.travel(c.pet.width())[1])
        self.assertFalse(c.preferences["wander"]);self.assertTrue(c.motion.paused)
        position=c.motion.position
        for _ in range(10):c.motion.step(.05,area,c.pet.width(),c.preferences["speed"])
        self.assertEqual(c.motion.position,position)
        c.motion.direction=1;c.motion.transition("recover");c.motion.phase_elapsed=.20
        for _ in range(20):c.motion.step(.05,area,c.pet.width(),c.preferences["speed"])
        self.assertEqual(c.motion.phase,"walk");self.assertEqual(c.motion.facing,-1)
        self.assertEqual(c.motion.position,position)

    def test_settings_gallery_and_all_theme_pages_construct(self):
        c=self.controller
        for key in THEMES:
            c.set_preference("theme",key);dialog=SettingsDialog(c);self.assertEqual(dialog.tabs.count(),6);dialog.deleteLater()
            gallery=Gallery(c);self.assertEqual(len(gallery.findChildren(__import__('PySide6.QtWidgets',fromlist=['QPushButton']).QPushButton)),26);gallery.deleteLater()

    def test_preferences_are_independent_and_persist(self):
        c=self.controller;c.set_preference("skin","moon");c.set_preference("speed",100)
        loaded=Preferences(QSettings(self.settings.fileName(),QSettings.Format.IniFormat))
        self.assertEqual(loaded.values["skin"],"moon");self.assertEqual(loaded.values["speed"],100)
        self.assertNotIn("Mage",self.settings.fileName())

    def test_notifications_disabled_by_default_and_not_saved_in_chat(self):
        c=self.controller;before=list(c.chat.entries)
        c.receive_notification(Notification(1,"Chat","private-title","private-body"));self.assertFalse(c.notice.isVisible())
        with patch.object(c.reader,"set_enabled"):
            c.set_preference("notifications",True)
        c.receive_notification(Notification(2,"Chat","private-title","private-body"))
        self.assertTrue(c.notice.isVisible());self.assertEqual(c.chat.entries,before)
        self.assertFalse((Path(self.temp.name)/"chat.json").exists())

    def test_notification_filter_and_body_visibility(self):
        c=self.controller
        with patch.object(c.reader,"set_enabled"):c.set_preference("notifications",True)
        c.set_preference("notification_exclude","Teams")
        c.receive_notification(Notification(1,"Microsoft Teams","hidden","private"));self.assertFalse(c.notice.isVisible())
        c.set_preference("notification_body",False);c.receive_notification(Notification(2,"Chat","hidden","private"))
        self.assertNotIn("private",c.notice.body.text());self.assertNotIn("hidden",c.notice.title.text())

    def test_chat_saved_only_when_enabled_and_can_be_cleared(self):
        c=self.controller;c.on_message("hello");path=Path(self.temp.name)/"chat.json";self.assertFalse(path.exists())
        c.set_preference("save_chat",True);self.assertTrue(path.exists());c.clear_chat();self.assertFalse(path.exists())

    def test_startup_opt_in_is_not_written_by_test_instance(self):
        with patch("apps.bay_mo.controller.set_startup")as start:
            self.controller.set_preference("startup",True);start.assert_not_called()

    def test_drag_and_screen_recovery_stay_visible(self):
        c=self.controller;c.pet_dragged(QPoint(-99999,-99999),True);c.recover_placement()
        area=c.bounds();x,y=clamp(c.pet.x(),c.pet.y(),area,c.pet.width());self.assertEqual((c.pet.x(),c.pet.y()),(round(x),round(y)))

    def test_no_magide_import_or_original_file_changes(self):
        for path in (ROOT/"apps/bay_mo").glob("*.py"):
            self.assertNotIn("apps.desktop",path.read_text(encoding="utf-8"),str(path))
        baseline=json.loads((ROOT/"docs/bay-mo/original-baseline.json").read_text(encoding="utf-8"))
        for path,checksum in baseline.items():self.assertEqual(hashlib.sha256((ROOT/path).read_bytes()).hexdigest(),checksum,path)

    def test_panels_are_exclusive_and_do_not_reopen_old_chat(self):
        c=self.controller;c.show_chat();c.configure();APP.processEvents()
        settings=c.panel;self.assertIsInstance(settings,SettingsDialog)
        self.assertFalse(c.chat.isVisible());self.assertTrue(settings.isVisible())
        c.configure();self.assertIs(c.panel,settings)
        c.show_gallery();APP.processEvents();self.assertIsInstance(c.panel,Gallery)
        self.assertFalse(c.chat.isVisible());self.assertFalse(c.notice.isVisible())
        c.show_chat();APP.processEvents();self.assertIsNone(c.panel);self.assertTrue(c.chat.isVisible())

    def test_telegram_reply_shows_over_settings_but_does_not_unhide_pet(self):
        c=self.controller;c.configure();c.receive_letter("Yeu May nhieu <3")
        self.assertTrue(c.notice.isVisible());self.assertFalse(c.pending_bubbles)
        c.close_panel();c.flush_bubbles();self.assertTrue(c.notice.isVisible())
        c.end_notice();c.set_preference("visible",False);c.receive_letter("Nghi mat nhe")
        self.assertFalse(c.pet.isVisible());self.assertFalse(c.notice.isVisible())
        self.assertEqual(c.chat.entries[-1]["text"],"Nghi mat nhe")

    def test_telegram_chat_routes_only_user_message_and_delivery_is_visible(self):
        c=self.controller
        with patch.object(c.telegram,"send")as send:
            c.set_preference("telegram_enabled",True);c.on_message("Thu gui nguoi thuong")
            identity,text,name=send.call_args.args
        self.assertEqual(text,"Thu gui nguoi thuong");self.assertEqual(len(c.chat.entries),2)
        c.letter_delivered(identity,True,"Thu da toi")
        self.assertIn("Thu da toi",c.chat.messages.toPlainText())
        before=list(c.chat.entries);c.receive_notification(Notification(2,"Mail","Private","not sent"))
        self.assertEqual(c.chat.entries,before)

    def test_config_seeds_once_and_reload_is_explicit(self):
        c=self.controller;path=c.config.path
        path.write_text(json.dumps({"preferences":{"recipient":"May","water_minutes":7}}),encoding="utf-8")
        c.reload_config();self.assertEqual(c.preferences["recipient"],"May")
        self.assertEqual(c.preferences["water_minutes"],7)
        c.set_preference("water_minutes",9)
        c.config.reload();self.assertEqual(c.preferences["water_minutes"],9)

    def test_opening_chat_follows_new_letters_received_while_hidden(self):
        c=self.controller;c.chat.hide()
        for i in range(8):c.receive_letter("Thu moi "+str(i)+" "+"thuong May "*20)
        c.show_chat();QTest.qWait(380)
        bar=c.chat.messages.verticalScrollBar();self.assertGreater(bar.maximum(),0)
        self.assertLessEqual(bar.maximum()-bar.value(),2)

    def test_always_on_top_cannot_be_disabled_by_legacy_config_and_no_auto_hide(self):
        c=self.controller;c.set_preference("always_on_top",False);c.set_preference("quiet_fullscreen",True)
        self.assertTrue(c.preferences["always_on_top"]);self.assertFalse(c.preferences["quiet_fullscreen"])
        c.quiet=True;c.housekeep();self.assertFalse(c.quiet);self.assertTrue(c.pet.isVisible())
        c.set_preference("visible",False);c.housekeep();self.assertFalse(c.pet.isVisible())

    def test_telegram_bubble_highlights_message_and_treats_html_as_text(self):
        c=self.controller;c.chat.hide();c.receive_letter("<b>Thu gui May</b>")
        self.assertTrue(c.notice.property("highlight"));self.assertIn("<b>",c.notice.body.text())
        self.assertTrue(c.chat.entries[-1]["highlight"])

    def test_pet_commands_are_allowlisted_and_can_be_disabled(self):
        c=self.controller
        with patch.object(c.telegram,"notify")as notify:
            c.handle_command("jump");self.assertEqual(c.motion.action,"jump")
            c.last_command=-100;c.handle_command("action","eval(1)");self.assertEqual(c.motion.action,"jump")
            c.set_preference("telegram_actions",False);c.handle_command("grass");self.assertEqual(c.motion.action,"jump")
            self.assertTrue(notify.called)

    def test_command_ack_does_not_change_the_user_letter_delivery_status(self):
        c=self.controller;c.chat.caption.setText("Thu cua May dang gui")
        c.letter_delivered("system:command",True,"Done")
        self.assertEqual(c.chat.caption.text(),"Thu cua May dang gui")

    def test_open_alert_waits_for_connection_and_is_sent_once_per_process(self):
        c=self.controller;c.preferences.update(telegram_enabled=True,notify_on_open=True)
        c.telegram.active=True;c.telegram.connected=False
        with patch.object(c,"test_mode",False),patch.object(c.telegram,"send",return_value=True)as send:
            c.announce_opened();send.assert_not_called()
            c.telegram.mark_ready();self.assertEqual(send.call_count,1)
            c.announce_opened();c.show_chat();c.announce_opened()
            c.telegram.connected=False;c.telegram.mark_ready()
            self.assertEqual(send.call_count,1)
            identity,text,recipient=send.call_args.args
            self.assertEqual(identity,c.open_notice_id);self.assertTrue(send.call_args.kwargs["system"])
            self.assertIn("B\u1ea7y Mo",text);self.assertIn(c.opened_at.strftime("%d/%m/%Y %H:%M"),text)
        self.assertTrue(c.open_notice_attempted)

    def test_open_alert_can_be_disabled_and_test_mode_never_sends(self):
        c=self.controller;c.preferences.update(telegram_enabled=True,notify_on_open=False)
        c.telegram.active=True;c.telegram.connected=True
        with patch.object(c.telegram,"send",return_value=True)as send:
            with patch.object(c,"test_mode",False):c.announce_opened()
            send.assert_not_called();c.preferences["notify_on_open"]=True
            c.announce_opened();send.assert_not_called()
            with patch.object(c,"test_mode",False):c.announce_opened()
            self.assertEqual(send.call_count,1)

    def test_open_alert_not_dropped_if_local_send_queue_is_full(self):
        c=self.controller;c.preferences.update(telegram_enabled=True,notify_on_open=True)
        c.telegram.active=True;c.telegram.connected=True
        with patch.object(c,"test_mode",False),patch.object(c.telegram,"send",side_effect=[False,True])as send:
            c.announce_opened();self.assertFalse(c.open_notice_attempted)
            c.announce_opened();self.assertTrue(c.open_notice_attempted)
            c.announce_opened();self.assertEqual(send.call_count,2)

    def test_toast_stack_shows_new_messages_immediately_and_pushes_older_up(self):
        c=self.controller;c.receive_letter("first");QTest.qWait(310)
        first=c.notice.items[-1]["card"];old_y=first.y()
        c.receive_letter("second");self.assertEqual(c.notice.body.text(),"second")
        self.assertEqual(len(c.notice.items),2);QTest.qWait(320)
        self.assertLess(first.y(),old_y);self.assertLess(first.y(),c.notice.items[-1]["card"].y())
        c.receive_letter("third");c.receive_letter("fourth")
        self.assertLessEqual(len(c.notice.items),3);self.assertEqual(c.notice.body.text(),"fourth")

    def test_new_message_always_shows_with_chat_open_and_scrolls_to_latest(self):
        c=self.controller;c.show_chat()
        for i in range(12):c.receive_letter(str(i)+" long message "*10)
        QTest.qWait(340);bar=c.chat.messages.verticalScrollBar();bar.setValue(0)
        c.receive_letter("newest");self.assertTrue(c.notice.isVisible());self.assertTrue(c.chat.isVisible())
        QTest.qWait(360);self.assertLessEqual(bar.maximum()-bar.value(),2)

    def test_toasts_expire_individually_and_stop_animation_timer_when_empty(self):
        c=self.controller;c.receive_letter("first");c.receive_letter("second")
        c.notice.items[0]["expires"]=time.monotonic()-1;c.notice.expire()
        self.assertEqual(c.notice.body.text(),"second");self.assertEqual(len(c.notice.items),1)
        c.notice.items[0]["expires"]=time.monotonic()-1;c.notice.expire();QTest.qWait(240)
        self.assertFalse(c.notice.isVisible());self.assertFalse(c.notice.mask_timer.isActive())

    def test_guide_is_available_when_remote_actions_are_disabled(self):
        c=self.controller;c.set_preference("telegram_actions",False)
        with patch.object(c.telegram,"notify")as notify:c.handle_command("guide")
        guide=notify.call_args.args[0]
        for command in ("/guide","/screen","/camera","/stop","/heart"):self.assertIn(command,guide)

    def test_animation_toggle_hide_show_and_burst_remain_bounded(self):
        c=self.controller;c.show_chat();c.receive_letter("hello");QTest.qWait(40)
        c.set_preference("reduced_motion",True);c.chat.hide();APP.processEvents();QTest.qWait(20)
        c.show_chat();c.set_preference("reduced_motion",False)
        for i in range(80):c.receive_letter("message "+str(i))
        QTest.qWait(360)
        self.assertEqual(len(c.chat.entries),60);self.assertEqual(len(c.chat.messages.rows),60)
        self.assertLessEqual(len(c.notice.items),3);self.assertLessEqual(len(c.notice.exiting),3)
        c.notice.clear();self.assertFalse(c.notice.mask_timer.isActive())

    def test_clicking_toast_opens_conversation_without_losing_message(self):
        c=self.controller;c.receive_letter("click me");c.notice.clicked.emit();APP.processEvents()
        self.assertTrue(c.chat.isVisible());self.assertFalse(c.notice.isVisible())
        self.assertEqual(c.chat.entries[-1]["text"],"click me")

    def test_composer_grows_for_multiline_and_stays_compact_after_send(self):
        c=self.controller;c.show_chat();c.chat.input.setPlainText("first\nsecond\nthird");QTest.qWait(30)
        self.assertGreater(c.chat.input.height(),38);self.assertLessEqual(c.chat.input.height(),92)
        c.chat.send();self.assertEqual(c.chat.input.toPlainText(),"");self.assertEqual(c.chat.input.height(),38)


class ConfigurationTests(unittest.TestCase):
    def setUp(self):self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)
    def tearDown(self):self.temp.cleanup()

    def test_json_initial_defaults_and_safe_environment_precedence(self):
        (self.path/"config.json").write_text(json.dumps({"preferences":{"recipient":"May","speed":80},"telegram":{"enabled":True,"bot_token":"file-key","chat_id":123}}),encoding="utf-8")
        (self.path/".env").write_text('TELEGRAM_BOT_TOKEN="dotenv-key"\nTELEGRAM_CHAT_ID=456\n',encoding="utf-8")
        config=PortableConfig(self.path,environ={"TELEGRAM_BOT_TOKEN":"process-key"})
        self.assertEqual(config.telegram_token,"process-key");self.assertEqual(config.chat_id,"456")
        self.assertEqual(config.initial_preferences()["recipient"],"May")
        self.assertTrue(config.initial_preferences()["telegram_enabled"])

    def test_env_is_literal_and_invalid_json_does_not_crash(self):
        (self.path/".env").write_text('export TELEGRAM_BOT_TOKEN="$(touch nope)`secret`"\n#comment\nnot an assignment\n',encoding="utf-8")
        self.assertEqual(read_env(self.path/".env")["TELEGRAM_BOT_TOKEN"],'$(touch nope)`secret`')
        (self.path/"config.json").write_text('{broken',encoding="utf-8")
        config=PortableConfig(self.path,environ={});self.assertIn("kh\u00f4ng h\u1ee3p l\u1ec7",config.status)
        self.assertFalse((self.path/"nope").exists())

    def test_credential_save_keeps_existing_defaults_and_profile_has_no_tokens(self):
        config=PortableConfig(self.path,environ={})
        config.save_connections(bot_token="secret",preferences=dict(DEFAULTS,telegram_enabled=False,telegram_chat_id="123"))
        self.assertEqual(config.telegram_token,"secret")
        raw=json.loads(config.path.read_text(encoding="utf-8"))
        self.assertEqual(raw["preferences"]["recipient"],"M\u00e2y")
        self.assertNotIn("bot_token",DEFAULTS)


class ReminderTests(unittest.TestCase):
    def test_independent_intervals_coalesce_and_resume_without_burst(self):
        now=[0];schedule=ReminderSchedule(lambda:now[0])
        prefs=dict(DEFAULTS,reminders=True,water_minutes=1,eyes_minutes=2,love_minutes=3)
        self.assertIsNone(schedule.take(prefs));now[0]=60;self.assertEqual(schedule.take(prefs),"water")
        now[0]=120;self.assertEqual(schedule.take(prefs),"water");self.assertIsNone(schedule.take(prefs))
        now[0]=155;self.assertEqual(schedule.take(prefs),"eyes")
        now[0]=99999;self.assertIsNone(schedule.take(prefs,available=False));self.assertIsNone(schedule.take(prefs))

    def test_disabled_kind_and_changed_settings_reset_timer(self):
        now=[0];schedule=ReminderSchedule(lambda:now[0]);prefs=dict(DEFAULTS,reminders=True,water_enabled=False,eyes_minutes=1)
        schedule.take(prefs);now[0]=60;self.assertEqual(schedule.take(prefs),"eyes")
        prefs["eyes_minutes"]=3;self.assertIsNone(schedule.take(prefs));now[0]=180;self.assertIsNone(schedule.take(prefs))


class FakeReply(QObject):
    readyRead=Signal();finished=Signal()
    def __init__(self):super().__init__();self.data=b"";self.code=200;self.network_error=QNetworkReply.NetworkError.NoError
    def readAll(self):value=self.data;self.data=b"";return value
    def attribute(self,_):return self.code
    def error(self):return self.network_error
    def abort(self):self.network_error=QNetworkReply.NetworkError.OperationCanceledError;self.finished.emit()
    def respond(self,value,code=200):
        self.code=code;self.data=json.dumps(value).encode();self.readyRead.emit();self.finished.emit()


class FakeManager:
    def __init__(self):self.calls=[]
    def post(self,request,payload):
        reply=FakeReply();self.calls.append((request,{"multipart":True} if isinstance(payload,QHttpMultiPart)else json.loads(bytes(payload)),reply));return reply


class TelegramTests(unittest.TestCase):
    token="123456789:abcdefghijklmnopqrstuvwxyz_1234567890"
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.manager=FakeManager()
        self.relay=TelegramRelay(state_dir=self.temp.name,test_mode=True,manager=self.manager,clock=lambda:1000)
        self.relay.configure(True,self.token,"123")
    def tearDown(self):self.relay.close();self.relay.deleteLater();APP.processEvents();self.temp.cleanup()
    def update(self,identity=1,text="Thu ve",chat=123,sender=123,date=1001):
        return {"update_id":identity,"message":{"date":date,"chat":{"id":chat,"type":"private"},"from":{"id":sender,"is_bot":False},"text":text}}

    def test_two_way_send_receive_and_private_allowlist(self):
        receipts=[];letters=[];self.relay.delivery.connect(lambda *args:receipts.append(args));self.relay.received.connect(letters.append)
        self.assertTrue(self.relay.send("one","Xin chao <3","May"))
        request,payload,reply=self.manager.calls[-1]
        self.assertTrue(request.url().toString().startswith("https://api.telegram.org/bot"))
        self.assertEqual(payload["chat_id"],"123");self.assertIn("Xin chao <3",payload["text"])
        self.assertNotIn("parse_mode",payload)
        reply.respond({"ok":True,"result":{"message_id":9}});self.assertTrue(receipts[0][1])
        self.relay.accept_updates([self.update(),self.update(2,chat=999,sender=999),self.update(3,sender=999)])
        self.assertEqual(letters,["Thu ve"]);self.assertEqual(self.relay.offset,4)

    def test_offsets_survive_restart_and_duplicates_old_commands_filtered(self):
        letters=[];self.relay.received.connect(letters.append)
        self.relay.accept_updates([self.update(1,date=999),self.update(2,text="/start"),self.update(3,text="Moi")])
        self.relay.accept_updates([self.update(3,text="Trung")]);self.assertEqual(letters,["Moi"])
        other=TelegramRelay(state_dir=self.temp.name,test_mode=True,manager=FakeManager())
        other.configure(True,self.token,"123");self.assertEqual(other.offset,4);self.assertEqual(other.accept_after,1000)
        other.close();other.deleteLater()

    def test_changed_connection_drops_stale_callbacks_and_queued_sends(self):
        receipts=[];self.relay.delivery.connect(lambda *args:receipts.append(args))
        self.relay.send("one","hello","May");reply=self.manager.calls[-1][2]
        self.relay.configure(False,self.token,"123");reply.respond({"ok":True,"result":{}})
        self.assertEqual(len(receipts),1);self.assertFalse(receipts[0][1]);self.assertFalse(self.relay.queue)

    def test_network_failure_does_not_auto_resend_and_error_is_redacted(self):
        receipts=[];self.relay.delivery.connect(lambda *args:receipts.append(args))
        self.relay.send("one","hello","May");reply=self.manager.calls[-1][2]
        reply.network_error=QNetworkReply.NetworkError.ConnectionRefusedError
        reply.respond({"ok":False,"description":self.token},502)
        self.assertEqual(len(self.manager.calls),1);self.assertFalse(receipts[0][1]);self.assertNotIn(self.token,receipts[0][2])

    def test_webhook_conflict_is_reported_without_deleting_webhook(self):
        self.relay.webhook_ready({"url":"https://example.test/webhook"},"",200,0)
        self.assertFalse(self.relay.active);self.assertIn("webhook",self.relay.status)
        self.assertFalse(self.manager.calls)

    def test_ready_signal_handles_success_and_network_recovery_without_spam(self):
        states=[];self.relay.ready.connect(lambda:states.append("ready"))
        self.relay.webhook_ready({"url":""},"",200,0)
        self.relay.accept_updates([]);self.relay.accept_updates([])
        self.assertEqual(states,["ready"])
        self.relay.accept_updates(None,"offline",503,0);self.assertFalse(self.relay.connected)
        self.relay.accept_updates([]);self.assertEqual(states,["ready","ready"])
        self.relay.cancel();self.assertFalse(self.relay.connected)

    def test_private_human_only_and_captions_supported(self):
        item=self.update();item["message"]["from"]["is_bot"]=True;self.assertIsNone(allowed_reply(item,"123"))
        item=self.update();item["message"]["chat"]["type"]="group";self.assertIsNone(allowed_reply(item,"123"))
        item=self.update();item["message"]["caption"]=item["message"].pop("text");self.assertEqual(allowed_reply(item,"123"),"Thu ve")

    def test_missing_or_invalid_settings_never_connect(self):
        self.relay.configure(True,"bad-token","123");self.assertFalse(self.relay.active)
        self.relay.configure(True,self.token,"-100123");self.assertFalse(self.relay.active)
        self.assertFalse(self.manager.calls)

    def test_commands_only_from_allowed_chat_and_recent_updates(self):
        commands=[];letters=[];self.relay.command_received.connect(lambda *args:commands.append(args));self.relay.received.connect(letters.append)
        self.relay.clock=lambda:1010
        self.relay.accept_updates([self.update(1,text="/jump",date=1005),self.update(2,text="/camera",chat=999,sender=999,date=1005),
                                  self.update(3,text="/heart",date=900),self.update(4,text="/say <3",date=1008)])
        self.assertEqual(commands,[("jump",""),("say","<3")]);self.assertFalse(letters)

    def test_media_upload_is_multipart_and_stop_cancels_only_its_tag(self):
        replies=[];image=QImage(32,24,QImage.Format.Format_RGB32);image.fill(QColor("pink"))
        self.relay.send_frame(jpeg_frame(image),"preview",lambda *args:replies.append(args),tag="share")
        request,payload,reply=self.manager.calls[-1]
        self.assertTrue(request.url().path().endswith("sendPhoto"));self.assertTrue(payload["multipart"])
        reply.respond({"ok":True,"result":{"message_id":42}});self.assertEqual(replies[0][0]["message_id"],42)
        self.relay.send_frame(jpeg_frame(image),"preview",lambda *args:None,message_id=42,tag="share")
        self.assertTrue(self.manager.calls[-1][0].url().path().endswith("editMessageMedia"))
        self.relay.send("one","text","May");self.relay.cancel_tag("share")
        self.assertEqual(len(self.relay.requests),1)

    def test_bot_command_parser_does_not_accept_shell_or_invalid_syntax(self):
        self.assertEqual(parse_command("/action@BayMoBot jump"),("action","jump"))
        self.assertIsNone(parse_command("jump; rm -r"));self.assertIsNone(parse_command("/jump;eval"))


class SyntheticSource(QObject):
    failed=Signal(str)
    def __init__(self,parent=None):
        super().__init__(parent);self.started=False;self.stopped=False;self.reads=0
    def start(self,kind,selection):self.started=True;self.selection=selection;self.kind=kind
    def image(self):
        self.reads+=1;image=QImage(400,240,QImage.Format.Format_RGB32);image.fill(QColor("pink"));return image
    def stop(self):self.stopped=True


def fake_account_protection(account=b"test-recipient"):
    # An injectable account boundary for offline tests, never used by the app.
    def crypt(data,*,decrypt=False):
        if not decrypt:return base64.b64encode(account+b"\x00"+data)
        decoded=base64.b64decode(data,validate=True)
        prefix=account+b"\x00"
        if not decoded.startswith(prefix):raise OSError("Different local account/computer")
        return decoded[len(prefix):]
    return crypt


class ConsentStoreTests(unittest.TestCase):
    def test_file_is_sealed_account_bound_and_rejects_plain_json_or_corruption(self):
        with tempfile.TemporaryDirectory() as directory:
            store=ConsentStore(directory,crypt=fake_account_protection())
            self.assertFalse(store.load())
            store.save("owner-scope",{"screen":source_identity("screen",APP.primaryScreen())})
            self.assertNotIn(b'"sources"',store.path.read_bytes())
            self.assertTrue(store.load()["decided"])
            copied=ConsentStore(directory,crypt=fake_account_protection(b"other-device"))
            self.assertFalse(copied.load())
            store.path.write_text('{"version":1,"decided":true,"sources":{"camera":{}}}',encoding="utf-8")
            self.assertFalse(store.load())
            store.path.write_bytes(store.MAGIC+b"corrupt");self.assertFalse(store.load())
            store.path.write_bytes(b"x"*65537);self.assertFalse(store.load())

    def test_missing_or_changed_sources_have_no_automatic_fallback(self):
        identity=source_identity("screen",APP.primaryScreen())
        self.assertIs(resolve_source("screen",identity,lambda:[]),APP.primaryScreen())
        self.assertIsNone(resolve_source("screen",{**identity,"serial":"missing-monitor"},lambda:[]))
        camera=source_identity("camera",b"camera-a")
        self.assertIsNone(resolve_source("camera",camera,lambda:[(b"camera-b","Other")]))
        self.assertEqual(resolve_source("camera",camera,lambda:[(b"camera-a","Chosen")]),b"camera-a")


class SharingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.now=[0]
        settings=QSettings(str(Path(self.temp.name)/"pet.ini"),QSettings.Format.IniFormat)
        self.controller=PetController(APP,settings=settings,test_mode=True)
        self.c=self.controller;self.c.set_preference("sharing_requests",True)
        self.c.telegram.active=True
        self.c.sharing.consent_store=ConsentStore(self.temp.name,crypt=fake_account_protection())
        self.c.sharing.source_factory=SyntheticSource;self.c.sharing.clock=lambda:self.now[0]
        self.notices=[];self.uploads=[]
        self.notify_patch=patch.object(self.c.telegram,"notify",side_effect=self.notices.append);self.notify_patch.start()
        self.upload_patch=patch.object(self.c.telegram,"send_frame",side_effect=lambda *args,**kwargs:self.uploads.append((args,kwargs)));self.upload_patch.start()
    def tearDown(self):
        self.c.shutdown();self.c.deleteLater();APP.processEvents();QTest.qWait(10)
        self.upload_patch.stop();self.notify_patch.stop();self.temp.cleanup()

    def approve(self,kind="screen"):
        self.c.sharing.ask(kind);APP.processEvents();self.c.sharing.approve(APP.primaryScreen());APP.processEvents()

    def test_remote_request_never_captures_before_local_consent(self):
        self.c.sharing.ask("screen");self.assertTrue(self.c.sharing.pending)
        self.assertIsNone(self.c.sharing.source);self.assertFalse(self.uploads)
        self.c.sharing.stop("deny");self.assertFalse(self.c.sharing.active);self.assertFalse(self.uploads)

    def test_consent_stream_edits_one_message_and_stops_at_deadline(self):
        self.approve();s=self.c.sharing;self.assertTrue(s.active);self.assertTrue(s.dialog.isVisible())
        self.assertEqual(len(self.uploads),1);callback=self.uploads[0][0][2];callback({"message_id":42},"",200,0)
        self.now[0]=4;s.tick();self.assertEqual(len(self.uploads),1)
        self.now[0]=5;s.tick();self.assertEqual(self.uploads[-1][1]["message_id"],42)
        source=s.source;self.assertEqual(s.deadline,600)
        self.now[0]=599;s.tick();self.assertTrue(s.active)
        self.now[0]=601;s.tick();self.assertFalse(s.active);self.assertTrue(source.stopped)

    def test_camera_and_screen_both_require_consent_for_ten_minute_sessions(self):
        self.assertEqual(SHARING_SESSION_SECONDS,600)
        for kind in("screen","camera"):
            self.c.sharing.ask(kind);self.assertTrue(self.c.sharing.pending);self.assertIsNone(self.c.sharing.source)
            self.assertIn("10",self.c.sharing.dialog.allow.text());self.assertFalse(self.c.sharing.active)
            self.now[0]+=20;approved_at=self.now[0];self.c.sharing.approve(APP.primaryScreen())
            self.assertEqual(self.c.sharing.deadline,approved_at+600)
            self.now[0]=approved_at+599;self.c.sharing.tick();self.assertTrue(self.c.sharing.active)
            self.now[0]=approved_at+600;self.c.sharing.tick();self.assertFalse(self.c.sharing.active)

    def test_local_close_or_permission_revocation_stops_camera_and_late_callback(self):
        self.approve("camera");s=self.c.sharing;source=s.source;callback=self.uploads[0][0][2]
        self.c.configure();APP.processEvents();self.assertTrue(s.active)
        self.assertTrue(s.dialog.isVisible());self.assertLessEqual(s.dialog.height(),50)
        s.dialog.close();APP.processEvents();self.assertFalse(s.active);self.assertTrue(source.stopped)
        callback({"message_id":42},"",200,0);self.assertFalse(s.active)
        self.c.close_panel();self.approve();source=s.source
        self.c.set_preference("sharing_requests",False);self.assertFalse(s.active);self.assertTrue(source.stopped)

    def test_session_never_restarts_from_config_or_remote_without_permission(self):
        self.c.set_preference("sharing_requests",False);self.c.sharing.ask("camera")
        self.assertFalse(self.c.sharing.pending);self.assertIsNone(self.c.sharing.source)
        self.c.set_preference("sharing_requests",True);self.c.sharing.ask("camera")
        self.now[0]=46;self.c.sharing.tick();self.assertFalse(self.c.sharing.pending);self.assertFalse(self.uploads)

    def test_remote_stop_works_even_when_pet_commands_disabled(self):
        self.approve();source=self.c.sharing.source;self.c.set_preference("telegram_actions",False)
        self.c.handle_command("stop");self.assertFalse(self.c.sharing.active);self.assertTrue(source.stopped)

    def test_relay_change_ends_approved_session(self):
        self.approve();source=self.c.sharing.source
        self.c.telegram.cancel();self.assertFalse(self.c.sharing.active);self.assertTrue(source.stopped)

    def grant_source(self,kind="screen",selection=None):
        self.c.sharing.ask(kind,grant_only=True);APP.processEvents()
        self.assertTrue(self.c.sharing.pending);self.assertFalse(self.c.sharing.active)
        self.c.sharing.approve(selection if selection is not None else APP.primaryScreen());APP.processEvents()

    def test_local_pregrant_does_not_capture_and_remote_request_needs_no_new_dialog(self):
        self.grant_source();s=self.c.sharing
        self.assertIn("screen",s.permissions);self.assertIsNone(s.source);self.assertFalse(self.uploads)
        self.assertFalse(s.pending);self.assertIsNone(self.c.panel)
        self.c.configure();settings=self.c.panel
        s.ask("screen");APP.processEvents()
        self.assertTrue(s.active);self.assertFalse(s.pending);self.assertIs(self.c.panel,settings)
        self.assertLessEqual(s.dialog.height(),50);self.assertEqual(len(self.uploads),1)

    def test_pregrant_is_source_scoped_and_never_in_portable_preferences(self):
        self.grant_source("camera",b"synthetic-camera")
        s=self.c.sharing;self.assertIn("camera",s.permissions);s.ask("screen")
        self.assertTrue(s.pending);self.assertFalse(s.active);self.assertFalse(self.uploads)
        self.assertNotIn("permissions",self.c.store.values)
        fresh=SharingSession(self.c,source_factory=SyntheticSource)
        self.assertFalse(fresh.permissions);fresh.deleteLater()
        s.stop();s.ask("camera");self.assertTrue(s.active)
        self.assertEqual(s.source.selection,b"synthetic-camera")

    def test_combined_setup_is_local_and_grants_both_without_capturing(self):
        s=self.c.sharing
        with patch.object(s,"available_cameras",return_value=[(b"local-camera","Camera thử nghiệm")]):
            self.assertTrue(s.open_setup());dialog=self.c.panel
            self.assertIsInstance(dialog,SharingSetup)
            self.assertEqual(dialog.allow.text(),"Cho phép camera và màn hình")
            self.assertIsNone(s.source);self.assertFalse(s.permissions);self.assertFalse(self.uploads)
            self.assertFalse(s.ask("screen"));self.assertIs(self.c.panel,dialog)
            dialog.allow.click();APP.processEvents()
        self.assertEqual(set(s.permissions),{"screen","camera"})
        self.assertEqual(set(s.consent_store.load()["sources"]),{"screen","camera"})
        self.assertIsNone(s.source);self.assertFalse(self.uploads);self.assertFalse(s.needs_setup())

    def test_setup_decline_is_remembered_without_granting_any_source(self):
        s=self.c.sharing;self.assertTrue(s.needs_setup());s.open_setup()
        self.c.panel.reject();APP.processEvents()
        self.assertFalse(s.needs_setup());self.assertFalse(s.permissions)
        self.assertFalse(s.consent_store.load()["sources"]);self.assertFalse(self.uploads)

    def test_permission_restores_after_restart_without_starting_capture(self):
        self.grant_source();old=self.c.sharing
        old.stop(notify=False)
        fresh=SharingSession(self.c,source_factory=SyntheticSource,consent_store=old.consent_store)
        fresh.restore_permissions()
        self.assertIn("screen",fresh.permissions);self.assertIsNone(fresh.source)
        self.assertFalse(fresh.active);self.assertFalse(fresh.needs_setup());self.assertFalse(self.uploads)
        fresh.revoke(notify=False);fresh.deleteLater()
        again=SharingSession(self.c,consent_store=old.consent_store);again.restore_permissions()
        self.assertFalse(again.permissions);again.deleteLater()

    def test_full_controller_restart_restores_grant_and_exit_preserves_it(self):
        self.c.config.values["telegram"]["bot_token"]="123456:"+"T"*30
        self.c.set_preference("telegram_chat_id","123456789")
        self.c.set_preference("telegram_enabled",True)
        self.grant_source();store=self.c.sharing.consent_store
        (Path(self.temp.name)/"config.json").write_text(json.dumps({"telegram":{"enabled":True,"bot_token":"123456:"+"T"*30,"chat_id":"123456789"}}),encoding="utf-8")
        self.c.shutdown();self.assertTrue(store.load()["sources"])
        settings=QSettings(str(Path(self.temp.name)/"pet.ini"),QSettings.Format.IniFormat)
        with patch("apps.bay_mo.sharing.ConsentStore",return_value=store):
            self.c=PetController(APP,settings=settings,test_mode=True)
        self.assertIn("screen",self.c.sharing.permissions)
        self.assertIsNone(self.c.sharing.source);self.assertFalse(self.c.sharing.active)
        self.controller.deleteLater();APP.processEvents()

    def test_restored_permission_rejects_changed_owner_or_missing_monitor(self):
        self.grant_source();s=self.c.sharing
        self.c.telegram.chat_id="changed-owner"
        other=SharingSession(self.c,consent_store=s.consent_store);other.restore_permissions()
        self.assertFalse(other.permissions);self.assertTrue(other.needs_setup());other.deleteLater()
        self.c.telegram.chat_id=""
        with patch("apps.bay_mo.sharing.resolve_source",return_value=None):
            missing=SharingSession(self.c,consent_store=s.consent_store);missing.restore_permissions()
        self.assertFalse(missing.permissions);self.assertFalse(s.consent_store.load()["sources"]);missing.deleteLater()

    def test_setup_scope_change_or_save_failure_cannot_grant_permission(self):
        s=self.c.sharing;scope=s.scope
        self.c.telegram.chat_id="other-owner"
        self.assertFalse(s.complete_setup({"screen":APP.primaryScreen()},scope));self.assertFalse(s.permissions)
        with patch.object(s.consent_store,"save",side_effect=OSError("locked")):
            self.assertFalse(s.complete_setup({"screen":APP.primaryScreen()},s.scope))
        self.assertFalse(s.permissions);self.assertFalse(self.uploads)

    def test_failed_revocation_write_disables_requests_for_next_launch(self):
        self.grant_source();s=self.c.sharing
        with patch.object(s.consent_store,"save",side_effect=OSError("locked")):
            s.revoke(notify=False)
        self.assertFalse(s.permissions);self.assertFalse(self.c.preferences["sharing_requests"])
        settings=QSettings(str(Path(self.temp.name)/"pet.ini"),QSettings.Format.IniFormat)
        self.assertFalse(Preferences(settings).values["sharing_requests"])

    def test_pregrant_remote_stop_and_timeout_allow_next_explicit_request(self):
        self.grant_source();s=self.c.sharing;s.ask("screen");self.assertTrue(s.active)
        self.c.handle_command("stop");self.assertFalse(s.active);self.assertIn("screen",s.permissions)
        s.ask("screen");self.assertTrue(s.active)
        self.now[0]=s.deadline;s.tick();self.assertFalse(s.active);self.assertIn("screen",s.permissions)
        s.ask("screen");self.assertTrue(s.active)

    def test_local_stop_or_hiding_indicator_revokes_future_auto_start(self):
        self.grant_source();s=self.c.sharing;s.ask("screen");source=s.source
        s.dialog.stop_button.click();APP.processEvents()
        self.assertFalse(s.active);self.assertFalse(s.permissions);self.assertTrue(source.stopped)
        s.ask("screen");self.assertTrue(s.pending);self.assertFalse(s.active);s.stop()
        self.grant_source();s.ask("screen");s.dialog.hide();APP.processEvents()
        self.assertFalse(s.active);self.assertFalse(s.permissions)

    def test_disabling_requests_or_changing_connection_revokes_pregrant(self):
        self.grant_source();s=self.c.sharing
        self.c.set_preference("sharing_requests",False);self.assertFalse(s.permissions)
        self.grant_source();self.assertTrue(self.c.preferences["sharing_requests"])
        self.c.telegram.cancel();self.assertFalse(s.permissions)

    def test_pregrant_cannot_be_reused_for_another_recipient(self):
        self.grant_source();s=self.c.sharing
        self.c.telegram.chat_id="999";s.ask("screen")
        self.assertFalse(s.permissions);self.assertTrue(s.pending);self.assertFalse(s.active)

    def test_single_request_can_remember_source_only_after_local_approval(self):
        s=self.c.sharing;s.ask("screen");s.dialog.remember.setChecked(True)
        self.assertFalse(s.permissions);self.assertFalse(self.uploads)
        s.approve(APP.primaryScreen());self.assertTrue(s.active);self.assertIn("screen",s.permissions)
        s.stop();s.ask("screen");self.assertTrue(s.active);self.assertFalse(s.pending)

    def test_emergency_tray_control_disables_requests_and_clears_grants(self):
        self.grant_source();s=self.c.sharing;s.ask("screen");source=s.source
        self.c.disable_sharing();self.assertFalse(s.active);self.assertFalse(s.permissions)
        self.assertFalse(self.c.preferences["sharing_requests"]);self.assertTrue(source.stopped)

    def test_remote_argument_cannot_grant_local_permission(self):
        self.c.handle_command("screen","grant_only=true remember=true")
        self.assertTrue(self.c.sharing.pending);self.assertFalse(self.c.sharing.permissions)
        self.assertFalse(self.c.sharing.active);self.assertFalse(self.uploads)


if __name__=="__main__":
    result=unittest.main(verbosity=2,exit=False).result
    raise SystemExit(0 if result.wasSuccessful()and not ERRORS else 1)
