"""Gam behavior against a local HTTP fixture, plus native editor/Core integration."""
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
import uuid

from test_m2 import APP, CORE, SLOT_ERRORS, fixture, wait_for
from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from apps.desktop.agent.bridge import apply_source, build_context, generator_settings, proposal
from apps.desktop.agent.engine import AgentEngine
from apps.desktop.agent.network import Transport
from apps.desktop.agent.profiles import GROQ_ENDPOINT, GROQ_MODEL, ProfileStore, SecretStore
from apps.desktop.agent.settings_ui import GamSettingsDialog, ProfileDialog
from apps.desktop.agent.widgets import SKINS, clamp_position
from apps.desktop.main_window import MainWindow


class Handler(BaseHTTPRequestHandler):
    records = []
    active = peak = 0
    lock = threading.Lock()
    def log_message(self, *_): pass

    def do_GET(self):
        self.records.append((self.path,{"model":"__models__"},dict(self.headers)))
        payload=json.dumps({"data":[{"id":GROQ_MODEL},{"id":"openai/gpt-oss-20b"}]}).encode()
        self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(payload)));self.end_headers();self.wfile.write(payload)

    def do_POST(self):
        value = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        model = value["model"]
        with self.lock:
            self.records.append((self.path, value, dict(self.headers)))
            type(self).active += 1
            type(self).peak = max(type(self).peak, type(self).active)
        try:
            if model=="missingmodel":
                body=json.dumps({"error":{"code":"model_not_found","message":"echo secret-fixture-key"}}).encode()
                self.send_response(404);self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body);return
            if model == "error":
                self.send_response(429); self.end_headers(); self.wfile.write(b'error echo secret-fixture-key'); return
            if model == "slow": time.sleep(.5)
            if model == "timeout": time.sleep(1.5)
            text = "Phan hoi " + model + " \u2014 ti\u1ebfng Vi\u1ec7t"
            if model == "edit": text = 'Fix\n```magide-edit\n' + json.dumps({"source": "print(42)\n"}) + '\n```'
            if model == "file": text = '```magide-file\n' + json.dumps({"language": "python", "source": "print(1)\n"}) + '\n```'
            if value.get("stream"):
                if self.path.endswith("/api/chat"):
                    pieces = [dict(message=dict(content=t), done=False) for t in [text[:8], text[8:]]]
                    pieces.append(dict(message=dict(content=""), done=True, prompt_eval_count=7, eval_count=12))
                    body = b"".join((json.dumps(p, ensure_ascii=False) + "\n").encode("utf-8") for p in pieces)
                else:
                    pieces = [dict(choices=[dict(delta=dict(content=t), finish_reason=None)]) for t in [text[:8], text[8:]]]
                    if model != "incomplete": pieces.append(dict(choices=[dict(delta={}, finish_reason="stop")], usage=dict(total_tokens=19)))
                    if model == "truncated": pieces[-1]["choices"][0]["finish_reason"] = "length"
                    body = b"".join(("data: " + json.dumps(p, ensure_ascii=False) + "\r\n\r\n").encode("utf-8") for p in pieces)
                    if model not in ("incomplete",): body += b"data: [DONE]\n\n"
                if model == "malformed": body = b"data: {bad json}\n\n"
            elif self.path.endswith("/api/chat"):
                body = json.dumps(dict(message=dict(content=text), done=True, eval_count=12)).encode()
            else:
                body = json.dumps(dict(choices=[dict(message=dict(content=text), finish_reason="stop")], usage=dict(total_tokens=19))).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream" if value.get("stream") else "application/json")
            self.send_header("Content-Length", str(len(body))); self.end_headers()
            for offset in range(0, len(body), 7):
                self.wfile.write(body[offset:offset + 7]); self.wfile.flush(); time.sleep(.002)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        finally:
            with self.lock: type(self).active -= 1


class AgentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.server.daemon_threads = True
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.settings = QSettings(str(Path(self.temp.name) / "gam.ini"), QSettings.Format.IniFormat)
        self.secrets = SecretStore(memory=True)
        self.store = ProfileStore(self.settings, self.secrets)
        self.engines = []
        self.windows = []

    def tearDown(self):
        for engine in self.engines: engine.stop(); engine.deleteLater()
        for window in self.windows: window.close(); window.deleteLater()
        APP.processEvents(); QTest.qWait(30)
        self.temp.cleanup()

    def profile(self, name="first", **options):
        return self.store.save(dict(name=name, model=name, endpoint=self.base + "/v1", **options), "secret-fixture-key")

    def engine(self):
        engine = AgentEngine(self.store); self.engines.append(engine); return engine

    def window(self):
        window = MainWindow(CORE, test_mode=True); self.windows.append(window)
        window.show(); wait_for(lambda: window.core.ready); return window

    def finish(self, engine):
        wait_for(lambda: not engine.busy, seconds=6)
        return engine.run

    def test_profile_keys_never_persist_export_or_follow_changed_endpoint(self):
        profile = self.profile()
        self.assertEqual(self.secrets.get(profile["credential_ref"]), "secret-fixture-key")
        self.assertNotIn("secret-fixture-key", self.settings.value("gam/profiles"))
        exported = self.store.export_data()
        self.assertNotIn("credential_ref", json.dumps(exported))
        imported = self.store.import_data(exported)[0]
        self.assertFalse(imported["enabled"]); self.assertEqual(imported["credential_ref"], "")
        clone = self.store.save(dict(profile, id=uuid.uuid4().hex, endpoint=self.base + "/different"))
        self.assertEqual(clone["credential_ref"], "")
        self.assertEqual(self.secrets.get(profile["credential_ref"]), "secret-fixture-key")
        changed = self.store.save(dict(profile, endpoint=self.base + "/other"))
        self.assertEqual(changed["credential_ref"], "")
        self.assertEqual(self.secrets.get(profile["credential_ref"]), "")

    def test_protocol_url_validation(self):
        for url in ("http://remote.example/v1", "https://user:password@example.com", "https://example.com?key=secret"):
            with self.assertRaises(ValueError): self.store.save(dict(name="bad", model="x", endpoint=url))

    def test_openai_stream_split_utf8_and_provenance(self):
        profile = self.profile(); engine = self.engine()
        engine.start("Hello", {"document": {"source": "print(1)"}}, [(profile["id"], "answer")])
        run = self.finish(engine); branch = run["branches"][0]
        self.assertEqual(branch["status"], "done")
        self.assertIn("ti\u1ebfng Vi\u1ec7t", branch["text"])
        self.assertEqual(branch["usage"]["total_tokens"], 19)
        self.assertEqual(run["final"], branch["id"])

    def test_nonstream_openai_and_ollama(self):
        for adapter in ("openai", "ollama"):
            profile = self.profile(adapter, adapter=adapter, stream=False)
            engine = self.engine(); engine.start("Hi", {}, [(profile["id"], "answer")]); run = self.finish(engine)
            self.assertEqual(run["branches"][0]["status"], "done")

    def test_ollama_stream(self):
        profile = self.profile("local", adapter="ollama"); engine = self.engine()
        engine.start("Hi", {}, [(profile["id"], "answer")]); branch = self.finish(engine)["branches"][0]
        self.assertEqual(branch["status"], "done"); self.assertEqual(branch["usage"]["eval_count"], 12)

    def test_compare_and_synthesize_partial_failure(self):
        good = self.profile(); bad = self.profile("error"); engine = self.engine()
        engine.start("Check", {}, [(good["id"], "answer"), (bad["id"], "answer")], mode="compare", synthesizer=good["id"])
        run = self.finish(engine)
        self.assertEqual([b["status"] for b in run["branches"]], ["done", "error", "done"])
        self.assertEqual(run["final"], run["branches"][-1]["id"])
        self.assertNotIn("secret-fixture-key", run["branches"][1]["error"])

    def test_compare_only_has_no_extra_summary_request(self):
        profiles = [self.profile(name) for name in ("first", "second")]; engine = self.engine()
        before = len(Handler.records)
        engine.start("Check", {}, [(p["id"], "answer") for p in profiles], mode="compare", parallel=1)
        run = self.finish(engine)
        self.assertEqual(len(Handler.records) - before, 2); self.assertIsNone(run["final"])

    def test_roles_get_previous_result_and_stop_on_dependency_failure(self):
        first = self.profile(); second = self.profile("second"); bad = self.profile("error")
        engine = self.engine(); before = len(Handler.records)
        engine.start("Task", {}, [(first["id"], "write"), (second["id"], "review")], mode="roles")
        self.finish(engine)
        second_request = Handler.records[before + 1][1]
        self.assertIn("Phan hoi first", second_request["messages"][-1]["content"])
        before = len(Handler.records)
        engine.start("Task", {}, [(bad["id"], "write"), (second["id"], "review")], mode="roles")
        run = self.finish(engine)
        self.assertEqual(len(Handler.records) - before, 1)
        self.assertEqual(run["branches"][1]["status"], "skipped")

    def test_cancel_all_ignores_late_result(self):
        profile = self.profile("slow"); engine = self.engine()
        engine.start("Task", {}, [(profile["id"], "answer")]); QTest.qWait(30); engine.stop()
        QTest.qWait(700)
        self.assertEqual(engine.run["status"], "cancelled")
        self.assertEqual(engine.run["branches"][0]["status"], "cancelled")

    def test_malformed_incomplete_and_truncated_cannot_be_final(self):
        for name in ("malformed", "incomplete", "truncated"):
            profile = self.profile(name); engine = self.engine()
            engine.start("Task", {}, [(profile["id"], "answer")]); run = self.finish(engine)
            self.assertEqual(run["branches"][0]["status"], "error"); self.assertIsNone(run["final"])

    def test_context_public_only_and_one_undo_patch(self):
        window = self.window(); window.problem = fixture(); window.editor.setPlainText("print(1)\n")
        context, snapshot = build_context(window, dict(document=True, problem=True))
        payload = json.dumps(context)
        self.assertNotIn("12345", payload); self.assertEqual(context["problem"]["solutions"], [])
        original = window.editor.toPlainText()
        apply_source(window, snapshot, "print(42)\n")
        self.assertEqual(window.editor.toPlainText(), "print(42)\n")
        window.editor.undo(); self.assertEqual(window.editor.toPlainText(), original)
        with self.assertRaises(ValueError): apply_source(window, snapshot, "print(3)")

    def test_teacher_patch_targets_markdown_not_serialized_json(self):
        window = self.window(); owner = window.new_problem_editor()
        owner.draft.set_reference("python", "secret-reference")
        owner.draft.tests.append(dict(id="private", visibility="private", input="private-input", answer="private-answer"))
        context, snapshot = build_context(window, dict(document=True, problem=True))
        for secret in ("secret-reference", "private-input", "private-answer"):
            self.assertNotIn(secret, json.dumps(context))
        original = owner.statement_editor.toPlainText()
        apply_source(window, snapshot, "# New statement\n")
        self.assertEqual(owner.draft.document["statement_md"], "# New statement\n")
        owner.statement_editor.undo(); self.assertEqual(owner.statement_editor.toPlainText(), original)

    def test_closed_document_and_readonly_reject_patch(self):
        window = self.window(); window.editor.setPlainText("old")
        _, snapshot = build_context(window, dict(document=True))
        window.editor.setReadOnly(True)
        with self.assertRaises(ValueError): apply_source(window, snapshot, "new")
        window.editor.setReadOnly(False)
        old = window.editor; window.new_document(); window.tabs.removeTab(window.tabs.indexOf(old))
        with self.assertRaises(ValueError): apply_source(window, snapshot, "new")

    def test_three_animated_skins_cloud_orbit_and_hidden_timer(self):
        window = self.window(); gam = window.gam
        for skin in SKINS:
            gam.set_pref("skin", skin)
            self.assertEqual(len(gam.pet.frames), 12)
            gam.pet.phase = 0; gam.pet.render_frame(); old = gam.pet.cloud_rect.topLeft()
            gam.pet.phase = 80; gam.pet.render_frame(); self.assertNotEqual(old, gam.pet.cloud_rect.topLeft())
            self.assertFalse(gam.pet.rendered.isNull())
        area=gam.pet.screen().availableGeometry()
        from apps.desktop.agent.motion import Bounds
        gam.pet.motion.reset(Bounds(area.x(),area.y(),area.width(),area.height()),gam.pet.width(),gam.pet.x())
        gam.pet.move(round(gam.pet.motion.position[0]),round(gam.pet.motion.position[1]))
        gam.chat.show(); gam.pet.chat_open = True; old = gam.pet.pos()
        gam.pet.walk_enabled = True; gam.pet.tick(); self.assertEqual(gam.pet.pos(), old)
        window.panel_bar.set_expanded(False); self.assertTrue(gam.pet.isVisible())
        gam.set_pref("visible", False); self.assertFalse(gam.pet.timer.isActive())
        gam.show(); self.assertTrue(gam.pet.timer.isActive())

    def test_hide_chat_does_not_restart_or_cancel_request(self):
        window = self.window(); gam = window.gam
        profile = gam.store.save(dict(name="local fixture", model="slow", endpoint=self.base + "/v1"))
        gam.refresh_choices();gam.chat.choice.setCurrentIndex(gam.chat.choice.findData("ai:"+profile["id"]))
        gam.show_chat(); gam.chat.input.setPlainText("Hello")
        gam.send(); gam.chat.hide(); self.assertTrue(gam.engine.busy)
        self.finish(gam.engine)
        before = len(Handler.records); gam.show_chat(); QTest.qWait(80)
        self.assertEqual(before, len(Handler.records)); self.assertTrue(gam.session["entries"])

    def test_settings_and_empty_chat_construct_without_requests(self):
        window = self.window(); before = len(Handler.records)
        dialog = GamSettingsDialog(window.gam); dialog.show(); APP.processEvents()
        self.assertEqual(dialog.pages.count(), 3)
        profile = ProfileDialog(window.gam.store); profile.show(); APP.processEvents()
        self.assertEqual(before, len(Handler.records))
        profile.reject(); dialog.reject(); profile.deleteLater(); dialog.deleteLater()

    def test_core_run_is_real_and_stop_does_not_cancel_other_job(self):
        window = self.window(); gam = window.gam
        window.editor.set_language("python"); window.tools["python"] = sys.executable
        window.editor.setPlainText("print(42)\n"); gam.run_code()
        wait_for(lambda: gam.last_execution is not None)
        self.assertEqual(gam.last_execution["status"], "ok"); self.assertIn("42", gam.last_execution["output_preview"])
        window.editor.setPlainText("import time\ntime.sleep(1)\n"); window.run_code()
        job = window.core.active_job; gam.stop(); self.assertEqual(window.core.active_job, job)
        window.core.cancel(); wait_for(lambda: window.core.active_job is None)

    def test_proposal_requires_exactly_one_valid_block(self):
        kind, value = proposal('```magide-edit\n{"source":"hello"}\n```')
        self.assertEqual(kind, "magide-edit"); self.assertEqual(value["source"], "hello")
        for text in ('```magide-edit\n{bad}\n```', '```python\nprint(1)\n```', '```magide-file\n{"source":"x","language":"shell"}\n```'):
            with self.assertRaises(ValueError): proposal(text)

    def test_parallel_limit_and_cancel_one_branch(self):
        wait_for(lambda: Handler.active == 0)
        Handler.peak = 0
        profiles = [self.profile(name) for name in ("first", "second", "third")]
        engine = self.engine()
        engine.start("Hi", {}, [(p["id"], "answer") for p in profiles], mode="compare", parallel=1)
        run = self.finish(engine)
        self.assertEqual(Handler.peak, 1)
        engine.start("Hi", {}, [(p["id"], "answer") for p in profiles], mode="compare", parallel=1)
        engine.cancel_branch(engine.run["branches"][1]["id"])
        run = self.finish(engine)
        self.assertEqual([b["status"] for b in run["branches"]], ["done", "cancelled", "done"])

    def test_retry_only_selected_branch_then_regenerate_summary(self):
        first = self.profile(); second = self.profile("second"); engine = self.engine()
        engine.start("Check", {}, [(first["id"], "answer"), (second["id"], "answer")], mode="compare", synthesizer=first["id"])
        run = self.finish(engine); before = len(Handler.records)
        engine.retry(run["branches"][1]["id"]); run = self.finish(engine)
        self.assertEqual([v[1]["model"] for v in Handler.records[before:]], ["second", "first"])
        self.assertEqual(run["request_count"], 5)
        self.assertEqual(run["final"], run["branches"][-1]["id"])

    def test_request_budget_prevents_dispatch_and_retry(self):
        first = self.profile(); second = self.profile("second"); engine = self.engine()
        before = len(Handler.records)
        with self.assertRaises(ValueError):
            engine.start("Check", {}, [(first["id"], "answer"), (second["id"], "answer")], mode="compare", synthesizer=first["id"], max_requests=2)
        self.assertEqual(before, len(Handler.records))
        engine.start("Check", {}, [(first["id"], "answer")], max_requests=1)
        run = self.finish(engine)
        with self.assertRaises(ValueError): engine.retry(run["branches"][0]["id"])

    def test_models_get_is_authenticated_and_sends_no_chat_context(self):
        profile=self.profile();transport=Transport();result=[];errors=[]
        request=transport.models(profile,"secret-fixture-key")
        request.completed.connect(result.append);request.failed.connect(errors.append)
        wait_for(lambda:bool(result or errors));self.assertFalse(errors)
        self.assertIn(GROQ_MODEL,result[0]);path,body,headers=Handler.records[-1]
        self.assertEqual(path,"/v1/models");self.assertEqual(body,{"model":"__models__"})
        self.assertEqual(headers["Authorization"],"Bearer secret-fixture-key");transport.deleteLater()

    def test_404_model_error_is_specific_and_does_not_echo_server_secrets(self):
        profile=self.profile("missingmodel");engine=self.engine()
        engine.start("Check",{},[(profile["id"],"answer")]);run=self.finish(engine)
        error=run["branches"][0]["error"]
        self.assertIn("model_not_found",error);self.assertIn("404",error)
        self.assertNotIn("secret-fixture-key",error)

    def test_retry_revalidates_synthesizer_before_sending_any_dependency(self):
        first=self.profile("first");second=self.profile("second");summary=self.profile("summary")
        engine=self.engine();engine.start("Check",{},[(first["id"],"answer"),(second["id"],"answer")],mode="compare",synthesizer=summary["id"])
        run=self.finish(engine);before=len(Handler.records)
        self.store.save(dict(summary,endpoint=self.base+"/changed"))
        with self.assertRaises(ValueError):engine.retry(run["branches"][1]["id"])
        self.assertEqual(len(Handler.records),before);self.assertFalse(engine.busy)

    def test_failed_synthesis_is_not_reported_as_success(self):
        first=self.profile("first");summary=self.profile("error");engine=self.engine()
        engine.start("Check",{},[(first["id"],"answer")],mode="compare",synthesizer=summary["id"])
        run=self.finish(engine);self.assertEqual(run["status"],"error");self.assertIsNone(run["final"])
        self.assertEqual(run["branches"][0]["status"],"done")

    def test_cancelling_queued_branch_does_not_cancel_other_tools(self):
        from unittest.mock import Mock
        first=self.profile("first");second=self.profile("second");dispatcher=Mock();dispatcher.available.return_value=[]
        engine=AgentEngine(self.store,dispatcher=dispatcher);self.engines.append(engine)
        engine.start("Check",{},[(first["id"],"answer"),(second["id"],"answer")],mode="compare")
        engine.cancel_branch(engine.run["branches"][1]["id"])
        dispatcher.cancel.assert_not_called()
        self.assertEqual(engine.run["branches"][1]["status"],"cancelled")

    @unittest.skipUnless(sys.platform == "win32", "Windows credential vault")
    def test_windows_credential_store_roundtrip(self):
        store = SecretStore(vault_dir=Path(self.temp.name) / "vault"); reference = "test-" + uuid.uuid4().hex
        try:
            store.put(reference, "gam-credential-fixture")
            self.assertEqual(store.get(reference), "gam-credential-fixture")
            if store.storage_modes[reference] == "session":
                self.assertTrue(store.notice)
                self.assertFalse(store._path(reference).exists())
            elif store.storage_modes[reference] == "dpapi":
                self.assertNotIn(b"gam-credential-fixture", store._path(reference).read_bytes())
        finally:
            store.delete(reference)
        self.assertEqual(store.get(reference), "")

    def test_nocode_proposal_preserves_bigint_and_runs_reference_pipeline(self):
        window = self.window(); owner = window.new_problem_editor()
        value = dict(recipe="permutation", parameters=dict(n_min=1, n_max=5, start=0), seed="2^64-1", count=4)
        settings = generator_settings(value, owner.draft.payload["generator_settings"])
        self.assertEqual(settings["nocode"]["seed"], 2**64 - 1)
        owner.remember_settings(settings)
        owner.draft.set_reference("python", "import sys\na=list(map(int,sys.stdin.read().split()))\nprint(sum(a[1:]))\n")
        window.tools["python"] = sys.executable
        owner.begin_job(dict(mode="nocode", config=settings["nocode"]))
        wait_for(lambda: not owner.busy)
        self.assertEqual(len(owner.draft.tests), 4, owner.message.text())
        self.assertTrue(all(owner.draft.ready(t) for t in owner.draft.tests))
        for test in owner.draft.tests:
            values = list(map(int, test["input"].split()))
            self.assertEqual(sorted(values[1:]), list(range(values[0])))
        big = generator_settings(dict(recipe="scalar", parameters=dict(value_min="0", value_max="2^128")), settings)
        self.assertEqual(str(big["nocode"]["fields"][0]["max"]), str(2**128))
        with self.assertRaises(ValueError):
            generator_settings(dict(recipe="array", parameters=dict(n_min=100, n_max=1)), settings)

    def test_request_deadline_aborts_incomplete_response(self):
        profile = self.profile("timeout")
        profile["timeout"] = 1
        transport = Transport(); errors = []
        request = transport.start(profile, "", [dict(role="user", content="Hi")])
        request.failed.connect(errors.append)
        wait_for(lambda: bool(errors), seconds=3)
        self.assertIn("th\u1eddi gian", errors[0])
        transport.deleteLater()

    def test_close_while_gam_core_job_running(self):
        window = self.window(); gam = window.gam
        window.tools["python"] = sys.executable; window.editor.set_language("python")
        window.editor.setPlainText("import time\ntime.sleep(5)\n")
        gam.run_code(); self.assertIsNotNone(gam.owned_job)
        window.close(); APP.processEvents(); QTest.qWait(100)
        import shiboken6
        self.assertTrue(gam.closed)
        self.assertFalse(shiboken6.isValid(gam.pet)); self.assertFalse(shiboken6.isValid(gam.chat))

    def test_corrupt_history_entries_are_filtered(self):
        window = self.window(); gam = window.gam
        gam.history_path = Path(self.temp.name) / "sessions.json"
        gam.history_path.write_text(json.dumps(dict(version=1, sessions=[dict(id="fixture", title="Previous", entries=[None, 5, {"role": "assistant"}, {"role": "user", "text": "hello"}, {"role": "run", "data": {"branches": [None]}}])])), encoding="utf-8")
        gam.load_history()
        self.assertEqual(gam.sessions[-1]["entries"], [dict(role="user", text="hello")])


if __name__ == "__main__":
    result = unittest.main(verbosity=2, exit=False).result
    sys.exit(0 if result.wasSuccessful() and not SLOT_ERRORS else 1)
