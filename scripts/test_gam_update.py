"""Gam upgrade: real Qt conversation/physics and offline Groq setup boundaries."""
import json
import hashlib
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import Mock, patch

from test_m2 import APP, CORE, SLOT_ERRORS, wait_for
from PySide6.QtCore import QSettings, QUrl
from PySide6.QtGui import QTextDocument
from PySide6.QtTest import QTest
from apps.desktop.agent.conversation import Conversation, LocalDocument
from apps.desktop.agent.engine import AgentEngine
from apps.desktop.agent.motion import Bounds, Motion
from apps.desktop.agent.profiles import GROQ_ENDPOINT, GROQ_MODEL, ProfileStore, SecretStore
from apps.desktop.agent.profiles import validate_profile
from apps.desktop.agent.protocol import encode
from apps.desktop.agent.settings_ui import GamSettingsDialog, ProfileDialog
from apps.desktop.agent.widgets import PetWindow, SKINS
from apps.desktop.main_window import MainWindow


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.widgets=[]
        self.settings=QSettings(str(Path(self.temp.name)/"profile.ini"),QSettings.Format.IniFormat)
        self.store=ProfileStore(self.settings,SecretStore(memory=True),environ={})

    def tearDown(self):
        for widget in reversed(self.widgets):widget.close();widget.deleteLater()
        APP.processEvents();QTest.qWait(20);self.temp.cleanup()

    def test_default_groq_is_idempotent_without_a_key_and_keeps_existing_ai(self):
        profile=self.store.ensure_default();self.assertEqual(profile["model"],GROQ_MODEL)
        self.assertEqual(profile["endpoint"],GROQ_ENDPOINT);self.assertTrue(profile["tools"])
        self.assertFalse(self.store.key_for(profile));self.assertIsNone(self.store.ensure_default())
        self.assertEqual(len(self.store.profiles),1)
        engine=AgentEngine(self.store)
        with patch.object(engine.transport,"start") as start:
            with self.assertRaises(ValueError):engine.start("Hello",{},[(profile["id"],"answer")])
            start.assert_not_called();self.assertFalse(engine.busy)
        engine.deleteLater()
        self.store.remove(profile["id"])
        custom=self.store.save(dict(name="My AI",endpoint="http://localhost:11434",model="local"))
        self.assertIsNone(self.store.ensure_default());self.assertEqual(self.store.profiles,[custom])

    def test_groq_environment_key_is_scoped_and_never_exported(self):
        profile=self.store.ensure_default();self.store.environ={"GROQ_API_KEY":"fixture-key"}
        self.assertEqual(self.store.key_for(profile),"fixture-key")
        changed=dict(profile,endpoint="https://example.com/v1")
        self.assertFalse(self.store.key_for(changed))
        self.assertNotIn("fixture-key",self.settings.value("gam/profiles"))
        self.assertNotIn("fixture-key",json.dumps(self.store.export_data()))
        dialog=ProfileDialog(self.store,profile);self.widgets.append(dialog)
        self.assertEqual(dialog.preset.currentData(),"groq")
        self.assertEqual(dialog.values()["token_parameter"],"max_completion_tokens")
        self.assertEqual(dialog.secret(dialog.values()),"fixture-key")

    def test_groq_roots_and_full_chat_url_produce_the_exact_api_route(self):
        for endpoint in ("https://api.groq.com","https://api.groq.com/","https://api.groq.com/openai","https://api.groq.com:443/openai/v1",GROQ_ENDPOINT,GROQ_ENDPOINT+"/chat/completions/"):
            profile=validate_profile(dict(name="Groq",endpoint=endpoint,model=GROQ_MODEL))
            url,_,_=encode(profile,[])
            self.assertEqual(url,GROQ_ENDPOINT+"/chat/completions")
        for endpoint in ("https://console.groq.com/docs/overview",GROQ_ENDPOINT+"/responses",GROQ_ENDPOINT+"/chat/completions/chat/completions"):
            with self.assertRaises(ValueError):validate_profile(dict(name="Groq",endpoint=endpoint,model=GROQ_MODEL))

    def test_switching_to_groq_replaces_an_old_provider_model(self):
        old=self.store.save(dict(name="My AI",model="gpt-4o",endpoint="https://api.openai.com/v1"),"old-key")
        dialog=ProfileDialog(self.store,old);self.widgets.append(dialog)
        dialog.preset.setCurrentIndex(dialog.preset.findData("groq"))
        self.assertEqual(dialog.model.text(),GROQ_MODEL)
        self.assertEqual(dialog.values()["endpoint"],GROQ_ENDPOINT)
        self.assertFalse(dialog.secret(dialog.values()))
        self.assertIn("/openai/v1/chat/completions",dialog.target_hint.text())
        dialog.model.clear();self.assertTrue(dialog.models_button.isEnabled())

    def test_old_bad_endpoint_is_kept_editable_instead_of_dropping_the_profile(self):
        old=dict(id="existing",name="Groq",model="old-model",adapter="openai",endpoint="https://console.groq.com/docs/overview",credential_ref="old-key-reference")
        self.settings.setValue("gam/profiles",json.dumps([old]))
        store=ProfileStore(self.settings,self.store.secrets,environ={})
        self.assertEqual(store.profiles[0]["credential_ref"],"old-key-reference")
        self.assertIsNone(store.ensure_default())
        dialog=ProfileDialog(store,store.profiles[0]);self.widgets.append(dialog)
        with self.assertRaises(ValueError):dialog.values()

    def test_normalizing_the_same_groq_origin_keeps_the_saved_key(self):
        old=dict(id="existing",name="Groq",model=GROQ_MODEL,adapter="openai",endpoint="https://api.groq.com",credential_ref="existing-key")
        self.settings.setValue("gam/profiles",json.dumps([old]));self.store.secrets.put("existing-key","fixture-key")
        store=ProfileStore(self.settings,self.store.secrets,environ={})
        updated=store.save(store.profiles[0])
        self.assertEqual(updated["endpoint"],GROQ_ENDPOINT)
        self.assertEqual(store.key_for(updated),"fixture-key")

    def test_editing_groq_responses_does_not_silently_switch_protocol(self):
        profile=self.store.save(dict(name="Groq Responses",model=GROQ_MODEL,endpoint=GROQ_ENDPOINT,adapter="responses"))
        dialog=ProfileDialog(self.store,profile);self.widgets.append(dialog)
        self.assertEqual(dialog.preset.currentData(),"responses")
        self.assertEqual(dialog.values()["adapter"],"responses")

    def test_messenger_updates_only_changed_bubbles_and_preserves_scroll(self):
        view=Conversation();self.widgets.append(view);view.resize(400,400);view.show()
        entries=[dict(id=str(i),who="Bạn" if i%2 else "Gam",text=("Message "+str(i)+"\n")*10,user=bool(i%2)) for i in range(20)]
        view.sync(entries);APP.processEvents();QTest.qWait(30)
        first=view.rows["0"];view.verticalScrollBar().setValue(0);self.assertFalse(view.follow_tail)
        entries[-1]=dict(entries[-1],text="Đang nhận thêm code\n```python\nprint(42)\n```")
        view.sync(entries);APP.processEvents();self.assertIs(view.rows["0"],first)
        self.assertEqual(view.verticalScrollBar().value(),0)
        self.assertIn("print(42)",view.toPlainText())
        view.rows["19"].copy_text();self.assertEqual(APP.clipboard().text(),entries[-1]["text"])
        view.sync([dict(id=str(i),who="Gam",text="Hi") for i in range(100)])
        self.assertEqual(len(view.rows),80)

    def test_long_code_and_wrapped_user_message_are_fully_visible(self):
        view=Conversation();self.widgets.append(view);view.resize(340,400);view.show()
        view.sync([dict(id="user",who="Bạn",text="A long message that must wrap over several lines. "*6,user=True),
                   dict(id="code",who="Gam",text="```cpp\n"+"long long value = "+"123456789 + "*25+"0;\n```",user=False)])
        APP.processEvents();QTest.qWait(60)
        for row in view.rows.values():
            self.assertEqual(row.text.verticalScrollBar().maximum(),0)
            self.assertEqual(row.text.horizontalScrollBar().maximum(),0)

    def test_markdown_does_not_load_remote_or_local_resources(self):
        doc=LocalDocument()
        for url in ("https://example.com/track.png","file:///C:/private.png"):
            self.assertIsNone(doc.loadResource(QTextDocument.ResourceType.ImageResource,QUrl(url)))
        doc.deleteLater()

    def test_motion_visits_both_walls_partial_climbs_and_safe_stationary_landing(self):
        motion=Motion(random.Random(7));area=Bounds(-900,-100,800,700);phases=set();directions=set()
        for _ in range(3500):
            x,y=motion.step(.03,area,100,160)
            phases.add(motion.phase)
            self.assertTrue(-900<=x<=-200 and -100<=y<=500)
            if motion.phase=="climb":
                directions.add(motion.direction);self.assertTrue(.5<=motion.climb_fraction<=2/3)
                self.assertLessEqual(motion.climb_height,area.height*2/3)
        self.assertEqual(phases,{"walk","bump","climb","slip","fall","land","recover"})
        self.assertEqual(directions,{-1,1})
        motion.drag_to(-500,0,area,100);motion.paused=True;motion.play("idle")
        for _ in range(150):motion.step(.03,area,100,62)
        self.assertTrue(motion.on_floor);previous=motion.position
        for _ in range(100):motion.step(.03,area,100,62)
        self.assertEqual(motion.position,previous)

    def test_three_gam_skins_render_different_movement_poses(self):
        pet=PetWindow();self.widgets.append(pet);pet.resize(140,140)
        for skin in SKINS:
            pet.load_skin(skin);images=set()
            for phase in ("walk","bump","climb","slip","fall","land","recover"):
                pet.motion.phase=phase;pet.motion.phase_elapsed=.2;pet.motion.clock=1;pet.phase=30
                pet.motion.rotation=-70 if phase=="climb" else 0
                pet.render_frame();images.add(hashlib.sha256(bytes(pet.rendered.toImage().constBits())).hexdigest())
                self.assertFalse(pet.rendered.isNull())
            self.assertEqual(len(images),7)

    def test_stationary_settings_and_menu_sync_and_history_has_four_full_turns(self):
        window=MainWindow(CORE,test_mode=True);self.widgets.append(window);window.show();wait_for(lambda:window.core.ready)
        gam=window.gam;dialog=GamSettingsDialog(gam);self.widgets.append(dialog)
        gam.set_pref("wander",False)
        self.assertTrue(dialog.stationary_check.isChecked());self.assertTrue(window.gam_stationary_action.isChecked())
        window.gam_stationary_action.trigger()
        self.assertTrue(gam.pref("wander",False));self.assertFalse(dialog.stationary_check.isChecked())
        profile=gam.store.save(dict(name="fixture",endpoint="http://localhost:12345/v1",model="fixture"))
        gam.refresh_choices();gam.chat.choice.setCurrentIndex(gam.chat.choice.findData("ai:"+profile["id"]))
        gam.session["entries"]=[dict(role=role,text=f"{i}-{role}") for i in range(4) for role in ("user","assistant")]
        gam.session["entries"].insert(2,dict(role="run",data=dict(branches=[])))
        gam.chat.input.setPlainText("Continue")
        with patch.object(gam.engine,"start",return_value=dict(id="fixture-run")) as start:
            gam.send();self.assertEqual(len(start.call_args.kwargs["history"]),8)
        self.assertFalse(gam.chat.context_panel.isVisible())
        gam.chat.context_toggle.setChecked(True);gam.show_chat()
        self.assertTrue(gam.chat.context_panel.isVisible())


if __name__=="__main__":
    result=unittest.main(verbosity=2,exit=False).result
    raise SystemExit(0 if result.wasSuccessful() and not SLOT_ERRORS else 1)
