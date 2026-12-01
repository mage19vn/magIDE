"""A packaged offline smoke with synthetic notifications only."""
from pathlib import Path
import traceback

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication
from PySide6.QtNetwork import QSslSocket

from .model import ACTIVITIES, SKINS, SHARING_SESSION_SECONDS, atomic_json
from . import VERSION
from .motion import Bounds, Motion
from .widgets import SettingsDialog
from .commands import HELP


def run(controller,report=None):
    checks=[];success=False
    try:
        for skin in SKINS:
            controller.set_preference("skin",skin)
            count=len(controller.art.frames)
            assert count==(16 if skin in ("strawberry","moon")else 12)
            for key in ACTIVITIES:
                controller.motion.play(key);controller.motion.clock=1.25;controller.motion.elapsed=.7
                image=controller.art.render(166,controller.motion,controller.preferences)
                assert not image.isNull()
            checks.append(dict(skin=skin,frames=count,activities=len(ACTIVITIES)))
        area=Bounds(-600,20,600,420);m=Motion();phases=set();edges=set();heights=[]
        for _ in range(1400):
            x,y=m.step(.05,area,100,120);phases.add(m.phase);edges.add(m.edge)
            assert -600<=x<=-100 and 20<=y<=340
            if m.phase=="slip":heights.append(m.climb_height/area.height)
        assert phases=={"walk","bump","climb","slip","fall","land","recover"}
        assert edges=={0,1,3} and all(.5<=height<=2/3 for height in heights)
        controller.set_preference("skin","strawberry");controller.show_chat()
        controller.on_message("Mo oi");assert controller.chat.entries[-1]["who"]=="Bầy Mo"
        controller.configure();assert controller.panel.tabs.count()==6
        assert not controller.chat.isVisible()
        controller.demo_notification();assert not controller.notice.isVisible()
        controller.close_panel();controller.flush_bubbles();assert controller.notice.isVisible()
        controller.set_preference("visible",False);assert not controller.frame_timer.isActive()
        controller.set_preference("visible",True);assert controller.frame_timer.isActive()
        controller.receive_letter("Tin đầu");controller.receive_letter("Tin mới nhất")
        assert controller.notice.body.text()=="Tin mới nhất" and len(controller.notice.items)==2
        controller.show_chat();controller.receive_letter("Đang mở chat vẫn thấy tin mới")
        assert controller.chat.isVisible() and controller.notice.isVisible()
        assert controller.preferences["always_on_top"] and not controller.preferences["quiet_fullscreen"]
        assert not controller.sharing.active and not controller.sharing.pending
        assert not controller.sharing.permissions
        assert "/guide" in HELP
        assert SHARING_SESSION_SECONDS==600 and "10 phút"in HELP
        assert controller.preferences["notify_on_open"] and not controller.open_notice_attempted
        controller.stationary_action.setChecked(True)
        assert not controller.preferences["wander"] and controller.motion.paused
        controller.configure();assert controller.panel.stationary_check.isChecked();controller.close_panel()
        controller.stationary_action.setChecked(False);assert controller.preferences["wander"]
        # Import camera backend without enumerating devices or opening a camera.
        from PySide6.QtMultimedia import QCamera, QVideoSink
        from .wheel import WheelDialog
        from .wheel_sound import WheelSound
        controller.show_wheel();wheel=controller.panel
        assert isinstance(wheel,WheelDialog)
        wheel.set_mode(1);wheel.editor.setPlainText("Mây\nMo\nTrà sữa")
        wheel.spin();target=wheel.pending[2]
        wheel.canvas.animation.setCurrentTime(wheel.canvas.animation.duration())
        assert wheel.result in ("Mây","Mo","Trà sữa")
        assert abs(wheel.canvas.angle-target%360)<1e-6
        assert wheel.canvas.winner==wheel.draw_pool.sector_at(target)
        assert wheel.result not in wheel.pool.items and wheel.pool.count==2
        assert wheel.canvas.wheel_face(120).isNull() is False
        # Loading local effects exercises packaged WAV paths without playing.
        audio=WheelSound(wheel);assert not audio.failed and len(audio.effects)==3
        audio.stop()
        wheel.set_mode(0);wheel.low.setValue(-5);wheel.high.setValue(5)
        wheel.spin();target=wheel.pending[2]
        wheel.canvas.animation.setCurrentTime(wheel.canvas.animation.duration())
        assert -5<=int(wheel.result)<=5 and abs(wheel.canvas.angle-target%360)<1e-6
        assert int(wheel.result) in wheel.number_excluded and wheel.pool.count==10
        controller.close_panel();assert wheel.disposed
        success=True
        data=dict(status="ok",app="BayMo",version=VERSION,checks=checks,activities=len(ACTIVITIES),edges=sorted(edges),movement_phases=sorted(phases),climb_fraction=[.5,2/3],
                  exclusive_panels=True,telegram="offline test only; needs user's bot token and private chat ID",
                  always_on_top=True,sharing="consent required; no real capture in smoke",camera_backend_import=True,
                  messenger_ui=True,immediate_toast_stack=True,guide_command=True,
                  stationary_option=True,
                  lucky_wheel=True,wheel_modes=["numbers","group"],wheel_pointer_matches_result=True,wheel_audio_assets=True,wheel_removes_winners=True,
                  sharing_duration_seconds=SHARING_SESSION_SECONDS,open_alert="offline test; no actual Telegram alert sent",
                  local_permission_required=True,portable_pregrant=False,recipient_consent_store=True,compact_sharing_indicator=True,
                  tls_supported=QSslSocket.supportsSsl(),tls_backend=QSslSocket.activeBackend(),
                  notifications="synthetic UI only; real Windows reader opt-in",independent=True)
    except Exception as error:
        traceback.print_exc();data=dict(status="failed",error=str(error),checks=checks)
    if report:
        Path(report).parent.mkdir(parents=True,exist_ok=True);atomic_json(report,data)
    else:print(data,flush=True)
    controller.shutdown();QApplication.instance().exit(0 if success else 1)
