"""Portable entrypoint checks the packaged sprites and real HTTP orchestration."""
from urllib.parse import urlsplit

from .profiles import validate_profile
from .widgets import SKINS
from PySide6.QtCore import QTimer


def check_surfaces(gam):
    from .motion import Bounds, Motion
    from .profiles import is_groq
    import random
    assert any(is_groq(profile) for profile in gam.store.profiles)
    gam.set_pref("wander",False);assert gam.pet.motion.paused
    gam.set_pref("wander",True);assert not gam.pet.motion.paused
    assert gam.chat.messages.rows and not gam.chat.context_panel.isVisible()
    movement=Motion(random.Random(7));phases=set()
    for _ in range(2000):
        movement.step(.03,Bounds(-800,0,800,650),120,160);phases.add(movement.phase)
    assert phases=={"walk","bump","climb","slip","fall","land","recover"}
    return dict(messenger=True,stationary=True,movement_phases=sorted(phases),groq_default=True)


def start(window, finish, fixture_url=None):
    gam = window.gam
    try:
        for skin in SKINS:
            gam.set_pref("skin", skin)
            if len(gam.pet.frames) != 12:
                raise ValueError("Thiếu sprite " + skin)
            gam.pet.phase = 0; gam.pet.render_frame(); old = gam.pet.cloud_rect
            gam.pet.phase = 70; gam.pet.render_frame()
            if old == gam.pet.cloud_rect:
                raise ValueError("Mây chưa di chuyển")
        gam.show_chat()
        surfaces=check_surfaces(gam)
        if not gam.chat.isVisible() or not gam.pet.isVisible():
            raise ValueError("Gam/chat chưa hiển thị")
        window.panel_bar.set_expanded(False)
        if not gam.pet.isVisible():
            raise ValueError("Gam bị gom vào cụm Công cụ")
        if not fixture_url:
            finish(True, dict(gam="ok", skins=list(SKINS), frames=36, cloud="orbit", ai="not configured",**surfaces))
            return
        url = urlsplit(fixture_url)
        if url.scheme != "http" or url.hostname not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("Gam smoke chỉ chấp nhận HTTP fixture loopback")
        profiles = [gam.store.save(dict(name=name, model=name, endpoint=fixture_url.rstrip("/") + "/v1")) for name in ("first", "second")]
        gam.refresh_choices()
        def done(run):
            branches = run["branches"]
            success = len(branches) == 3 and all(b["status"] == "done" for b in branches) and run["final"] == branches[-1]["id"]
            finish(success, dict(gam="ok" if success else "failed", skins=list(SKINS), frames=36,
                                 cloud="orbit", ai="loopback fixture", statuses=[b["status"] for b in branches],
                                 core_ready=window.core.ready,model_discovery=True,**surfaces))
        gam.engine.finished.connect(done)
        discovery=gam.engine.transport.models(profiles[0],"fixture-key")
        def discovered(models):
            if not models:finish(False,dict(error="Empty model discovery"));return
            gam.engine.start("Portable fixture", {}, [(p["id"], "answer") for p in profiles],mode="compare",synthesizer=profiles[0]["id"])
        discovery.completed.connect(discovered);discovery.failed.connect(lambda message:finish(False,dict(error=message)))
    except Exception as error:
        finish(False, dict(error=str(error)))


def start_brain(window, finish, fixture_url):
    """Only test-mode loopback fixtures may auto-approve their isolated test documents."""
    from .bridge import build_context
    from pathlib import Path
    import json
    if not window.test_mode:
        finish(False, dict(error="Brain smoke requires isolated test mode")); return
    url = urlsplit(fixture_url or "")
    if url.scheme != "http" or url.hostname not in ("127.0.0.1", "localhost", "::1"):
        finish(False, dict(error="Brain smoke requires a loopback fixture")); return
    gam = window.gam
    checks = []
    cases = [("openai", "code"), ("responses", "code"), ("anthropic", "code"), ("ollama", "code"), ("openai", "teacher")]
    state = dict(index=0, owner=None, finished=False)
    gam.dispatcher.review_pending.connect(lambda item: QTimer.singleShot(0, gam, lambda: gam.dispatcher.resolve_review(item["id"], True)))
    for skin in SKINS:
        gam.set_pref("skin", skin)
        if len(gam.pet.frames) != 12:
            finish(False, dict(error="Missing sprite " + skin)); return
    gam.show_chat()
    def fail(message):
        if not state["finished"]:
            state["finished"] = True; finish(False, dict(error=message, checks=checks))
    def next_case():
        if state["finished"]: return
        if state["index"] >= len(cases):
            export("student"); return
        adapter, model = cases[state["index"]]
        try:
            if model == "teacher":
                owner = window.new_problem_editor(); state["owner"] = owner
                owner.draft.set_reference("python", "import sys\na=list(map(int,sys.stdin.read().split()))\nprint(sum(a[1:]))\n")
                for n in range(1, 4): owner.draft.tests.append(dict(id="manual"+str(n), visibility="sample", input=str(n)+"\n0\n", answer="0\n"))
            else:
                window.new_document(); window.editor.set_language("python"); window.editor.setPlainText("print(1)\n")
            profile = gam.store.save(dict(name=adapter+model, adapter=adapter, model=model, endpoint=fixture_url.rstrip("/")+"/v1", tools=True))
            context, snapshot = build_context(window, dict(document=True, problem=True))
            run = gam.engine.start("Isolated native brain fixture", context, [(profile["id"], "write")], allow_tools=True)
            gam.dispatcher.bind(run["id"], snapshot); gam.run_snapshots[run["id"]] = snapshot
        except Exception as error: fail(str(error))
    def completed(run):
        if state["finished"]: return
        branch = run["branches"][0]
        adapter, model = cases[state["index"]]
        if branch["status"] != "done": fail(adapter+": "+branch["error"]); return
        if model == "teacher":
            owner = state["owner"]
            if len(owner.draft.tests) != 23 or not all(owner.draft.ready(t) for t in owner.draft.tests):
                fail("Teacher staging/commit failed: "+branch["text"]); return
            checks.append(dict(adapter=adapter, task="teacher", total=23, samples=3, verified=True))
        else:
            if "stdout=42" not in branch["text"] or window.editor.toPlainText() != "print(42)\n":
                fail(adapter+" code tool result mismatch"); return
            checks.append(dict(adapter=adapter, task="code", core="ok", tools=[t["name"] for t in branch["tool_log"]]))
        state["index"] += 1
        QTimer.singleShot(0, gam, next_case)
    def export(audience):
        owner = state["owner"]; destination = Path(window.session_outputs.name) / ("gam-smoke-"+audience+".json")
        if not owner.request_export(audience, destination): fail("Export refused"); return
        def wait():
            if state["finished"]: return
            if owner.busy: QTimer.singleShot(25, gam, wait); return
            try:
                document = json.loads(destination.read_text(encoding="utf-8"))
                expected = 3 if audience == "student" else 23
                if len(document["tests"]) != expected: raise ValueError("Export count mismatch")
                checks.append(dict(export=audience, tests=expected))
                if audience == "student": export("teacher")
                else:
                    state["finished"] = True
                    finish(True, dict(brain="ok", provider="loopback fixtures", skins=list(SKINS), frames=36, checks=checks))
            except Exception as error: fail(str(error))
        wait()
    gam.engine.finished.connect(completed)
    next_case()
