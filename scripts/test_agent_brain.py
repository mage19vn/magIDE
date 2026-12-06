"""Full native-tool loops against deterministic HTTP providers and the real Rust Core."""
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

from test_m2 import APP, CORE, SLOT_ERRORS, wait_for
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from apps.desktop.main_window import MainWindow
from apps.desktop.agent.protocol import Decoder, encode
from apps.desktop.agent.bridge import build_context, apply_source


def tool_results(body, path):
    result = []
    if path.endswith("/responses"):
        return [json.loads(i["output"]) for i in body["input"] if i.get("type") == "function_call_output"]
    for message in body.get("messages", []):
        if message["role"] == "tool": result.append(json.loads(message["content"]))
        elif isinstance(message.get("content"), list):
            result += [json.loads(b["content"]) for b in message["content"] if b.get("type") == "tool_result"]
    return result


class BrainHandler(BaseHTTPRequestHandler):
    records = []
    def log_message(self, *_): pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.records.append(dict(path=self.path, body=body, headers=dict(self.headers)))
        results = tool_results(body, self.path)
        model = body["model"]
        call = None
        text = ""
        step = len(results)
        if not results:
            call = dict(id="context", name="read_context", arguments={"path": ".env"} if model == "inject" else {})
        elif model == "inject": text = "Rejected injection: " + str(results[-1].get("ok"))
        elif not results[-1].get("ok"):
            text = "Tool failed or declined: " + str(results[-1])
        elif model.startswith("teacher"):
            if step == 1:
                config = dict(recipe="permutation", parameters=dict(n_min=1, n_max=5, start=0), seed="2^64-1", count=20, strategy="balanced")
                kind = "nocode"
                if model == "teacher-file":
                    kind = "file"; config = dict(language="python", source="import random,sys\nr=random.Random(int(sys.argv[1])+int(sys.argv[2]))\nprint(r.randint(0,100))\n", count=4, seed=42)
                elif model == "teacher-blockly":
                    from apps.desktop.blockly.model import example
                    kind = "blockly"; config = dict(workspace=example("bitmask"), count=4, seed=42)
                elif model == "teacher-blockly-recipe":
                    kind = "blockly"; config["count"] = 4
                call = dict(id="generator", name="propose_generator", arguments=dict(kind=kind, config=config))
            elif step == 2: call = dict(id="stage", name="preview_tests", arguments=dict(proposal_id=results[-1]["proposal_id"]))
            elif step == 3: call = dict(id="commit", name="commit_tests", arguments=dict(batch_id=results[-1]["batch_id"]))
            else: text = "Verified and committed " + str(results[-1].get("count"))
        elif model == "duplicate" and step == 1:
            call = dict(id="context", name="run_code", arguments={})
        elif model == "duplicate": text = "Duplicate was handled"
        elif step == 1:
            document = results[-1]["context"]["document"]
            call = dict(id="patch", name="propose_patch", arguments=dict(base_hash=document["hash"], source="print(42)\n"))
        elif step == 2: call = dict(id="run", name="run_code", arguments=dict(input=""))
        else:
            text = "Core result: " + results[-1]["status"] + "; stdout=" + results[-1]["stdout"].strip()
        if body.get("tools") and body.get("messages", [{}])[-1].get("content") == "Call magide_probe with no arguments.":
            call = dict(id="probe", name="magide_probe", arguments={})
        try:
            if self.path.endswith("/responses"):
                items = [dict(type="function_call", id="item_" + call["id"], call_id=call["id"], name=call["name"], arguments=json.dumps(call["arguments"]))] if call else [dict(type="message", role="assistant", id="msg", content=[dict(type="output_text", text=text, annotations=[])])]
                response = dict(id="response", status="completed", output=items, usage=dict(input_tokens=7, output_tokens=10))
                events = [dict(type="response.completed", response=response)]
                raw = response
            elif self.path.endswith("/messages"):
                block = dict(type="tool_use", id=call["id"], name=call["name"], input=call["arguments"]) if call else dict(type="text", text=text)
                raw = dict(type="message", role="assistant", content=[block], stop_reason="tool_use" if call else "end_turn", usage=dict(input_tokens=7, output_tokens=10))
                events = [dict(type="message_start", message=dict(usage=dict(input_tokens=7))),
                          dict(type="content_block_start", index=0, content_block=dict(block, input={}) if call else dict(type="text", text=""))]
                if call:
                    args = json.dumps(call["arguments"], ensure_ascii=False)
                    events += [dict(type="content_block_delta", index=0, delta=dict(type="input_json_delta", partial_json=args[:len(args)//2])), dict(type="content_block_delta", index=0, delta=dict(type="input_json_delta", partial_json=args[len(args)//2:]))]
                else: events.append(dict(type="content_block_delta", index=0, delta=dict(type="text_delta", text=text)))
                events += [dict(type="message_delta", delta=dict(stop_reason=raw["stop_reason"]), usage=dict(output_tokens=10)), dict(type="message_stop")]
            elif self.path.endswith("/api/chat"):
                message = dict(role="assistant", content=text)
                if call: message["tool_calls"] = [dict(function=dict(name=call["name"], arguments=call["arguments"]))]
                raw = dict(message=message, done=True, prompt_eval_count=7, eval_count=10)
                events = [raw]
            else:
                message = dict(role="assistant", content=text)
                if call: message["tool_calls"] = [dict(id=call["id"], type="function", function=dict(name=call["name"], arguments=json.dumps(call["arguments"]))) ]
                raw = dict(choices=[dict(message=message, finish_reason="tool_calls" if call else "stop")], usage=dict(total_tokens=17))
                if call:
                    args = json.dumps(call["arguments"], ensure_ascii=False)
                    events = [dict(choices=[dict(delta=dict(tool_calls=[dict(index=0, id=call["id"], function=dict(name=call["name"], arguments=args[:len(args)//2]))]), finish_reason=None)]),
                              dict(choices=[dict(delta=dict(tool_calls=[dict(index=0, function=dict(arguments=args[len(args)//2:]))]), finish_reason="tool_calls")], usage=dict(total_tokens=17))]
                else: events = [dict(choices=[dict(delta=dict(content=text), finish_reason="stop")], usage=dict(total_tokens=17))]
            if not body.get("stream"):
                data = json.dumps(raw, ensure_ascii=False).encode("utf-8")
            else:
                data = b"".join((("" if self.path.endswith("/api/chat") else "data: ") + json.dumps(e, ensure_ascii=False) + ("\n" if self.path.endswith("/api/chat") else "\n\n")).encode("utf-8") for e in events)
            self.send_response(200); self.send_header("Content-Type", "application/json" if not body.get("stream") else "text/event-stream")
            self.send_header("Content-Length", str(len(data))); self.end_headers()
            for index in range(0, len(data), 19): self.wfile.write(data[index:index+19]); self.wfile.flush(); time.sleep(.0005)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError): pass


class BrainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), BrainHandler); cls.server.daemon_threads = True
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.endpoint = f"http://127.0.0.1:{cls.server.server_port}/v1"

    @classmethod
    def tearDownClass(cls): cls.server.shutdown(); cls.server.server_close()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.window = MainWindow(CORE, test_mode=True); self.window.show(); wait_for(lambda: self.window.core.ready)
        self.window.tools["python"] = sys.executable
        self.gam = self.window.gam
        self.window.editor.set_language("python"); self.window.editor.setPlainText("print(1)\n")

    def tearDown(self):
        self.window.close(); self.window.deleteLater(); APP.processEvents(); QTest.qWait(20); self.temp.cleanup()

    def start(self, model="code", adapter="openai", *, stream=True, approve=True, max_tools=8):
        profile = self.gam.store.save(dict(name=adapter, model=model, endpoint=self.endpoint, adapter=adapter, tools=True, stream=stream))
        if approve:
            self.gam.dispatcher.review_pending.connect(lambda item: QTimer.singleShot(0, self.gam, lambda: self.gam.dispatcher.resolve_review(item["id"], True)))
        context, snapshot = build_context(self.window, dict(document=True, problem=True))
        run = self.gam.engine.start("Fix and verify / generate tests", context, [(profile["id"], "write")], allow_tools=True, max_tool_turns=max_tools)
        self.gam.run_snapshots[run["id"]] = snapshot; self.gam.dispatcher.bind(run["id"], snapshot)
        return run

    def finish(self):
        wait_for(lambda: not self.gam.engine.busy, seconds=30)
        return self.gam.engine.run

    def teacher(self, failing=False):
        owner = self.window.new_problem_editor()
        owner.draft.set_reference("python", "# PRIVATE_REFERENCE_MARKER\nimport sys\na=list(map(int,sys.stdin.read().split()))\nprint(sum(a[1:]))\n" if not failing else "# PRIVATE_REFERENCE_MARKER\nraise SystemExit(1)\n")
        for n in range(1,4): owner.draft.tests.append(dict(id="manual"+str(n), visibility="sample", input=str(n)+"\n0\n", answer="0\n"))
        return owner

    def test_openai_native_loop_applies_one_patch_and_runs_real_core(self):
        original = self.window.editor.toPlainText(); self.start(); run = self.finish()
        branch = run["branches"][0]
        self.assertEqual(branch["status"], "done", branch["error"])
        self.assertEqual(self.window.editor.toPlainText(), "print(42)\n")
        self.assertIn("stdout=42", branch["text"])
        self.assertEqual([t["name"] for t in branch["tool_log"]], ["read_context", "propose_patch", "run_code"])
        self.window.editor.undo(); self.assertEqual(self.window.editor.toPlainText(), original)

    def test_responses_native_loop(self):
        self.start(adapter="responses"); branch = self.finish()["branches"][0]
        self.assertEqual(branch["status"], "done", branch["error"]); self.assertIn("stdout=42", branch["text"])
        request = next(r for r in reversed(BrainHandler.records) if r["path"].endswith("/responses"))
        self.assertFalse(request["body"]["store"])
        self.assertTrue(any(i.get("type") == "function_call_output" for i in request["body"]["input"]))

    def test_claude_messages_native_loop(self):
        self.start(adapter="anthropic"); branch = self.finish()["branches"][0]
        self.assertEqual(branch["status"], "done", branch["error"]); self.assertIn("stdout=42", branch["text"])
        request = next(r for r in reversed(BrainHandler.records) if r["path"].endswith("/messages"))
        self.assertEqual({k.lower(): v for k, v in request["headers"].items()}.get("anthropic-version"), "2023-06-01")
        self.assertNotIn("system", [m["role"] for m in request["body"]["messages"]])

    def test_ollama_native_loop(self):
        self.start(adapter="ollama"); branch = self.finish()["branches"][0]
        self.assertEqual(branch["status"], "done", branch["error"]); self.assertIn("stdout=42", branch["text"])

    def test_nonstream_responses_and_messages(self):
        for adapter in ("responses", "anthropic"):
            self.window.editor.setPlainText("print(1)\n")
            self.start(adapter=adapter, stream=False)
            branch = self.finish()["branches"][0]
            self.assertEqual(branch["status"], "done", branch["error"])
            self.assertIn("stdout=42", branch["text"])

    def test_teacher_twenty_tests_reference_and_two_exports(self):
        owner = self.teacher(); before = len(BrainHandler.records)
        self.start(model="teacher"); run = self.finish(); self.assertEqual(run["branches"][0]["status"], "done")
        self.assertEqual(len(owner.draft.tests), 23, run["branches"][0]["text"])
        self.assertEqual(sum(t["visibility"] == "sample" for t in owner.draft.tests), 3)
        self.assertTrue(all(owner.draft.ready(t) for t in owner.draft.tests))
        self.assertNotIn("PRIVATE_REFERENCE_MARKER", json.dumps(BrainHandler.records[before:]))
        for audience, count in (("student", 3), ("teacher", 23)):
            path = Path(self.temp.name) / (audience + ".json")
            self.assertTrue(owner.request_export(audience, path), owner.message.text())
            wait_for(lambda: not owner.busy)
            self.assertEqual(len(json.loads(path.read_text(encoding="utf-8"))["tests"]), count)

    def test_generator_file_and_blockly_use_real_reference(self):
        owner = self.teacher()
        for model in ("teacher-file", "teacher-blockly"):
            before = len(owner.draft.tests)
            self.start(model=model)
            run = self.finish()
            self.assertEqual(len(owner.draft.tests), before + 4, run["branches"][0]["text"])
            self.assertTrue(all(owner.draft.ready(t) for t in owner.draft.tests))

    def test_reference_failure_cannot_commit_partial_batch(self):
        owner = self.teacher(failing=True); self.start(model="teacher")
        branch = self.finish()["branches"][0]
        self.assertEqual(len(owner.draft.tests), 3)
        self.assertFalse(self.gam.dispatcher.batches)
        self.assertIn("Tool failed", branch["text"])

    def test_cancel_pending_review_never_applies(self):
        self.start(approve=False)
        wait_for(lambda: bool(self.gam.dispatcher.pending))
        identity = next(iter(self.gam.dispatcher.pending))
        self.assertEqual(self.window.editor.toPlainText(), "print(1)\n")
        self.gam.engine.stop(); self.gam.dispatcher.resolve_review(identity, True)
        self.assertEqual(self.window.editor.toPlainText(), "print(1)\n")

    def test_markdown_highlight_keeps_snapshot_valid_but_edit_undo_invalidates_it(self):
        owner = self.teacher()
        _, snapshot = build_context(self.window, dict(document=True, problem=True))
        original = owner.statement_editor.toPlainText()
        owner.markdown_highlighter.rehighlight()
        APP.processEvents()
        apply_source(self.window, snapshot, original + "\nAgent proposal\n")
        self.assertTrue(owner.statement_editor.toPlainText().endswith("Agent proposal\n"))
        owner.statement_editor.undo()
        self.assertEqual(owner.statement_editor.toPlainText(), original)
        with self.assertRaises(ValueError):
            apply_source(self.window, snapshot, original + "\nStale proposal\n")

    def test_stale_draft_rejects_commit(self):
        owner = self.teacher()
        def review(item):
            if item["kind"] == "commit": owner.mark_modified()
            self.gam.dispatcher.resolve_review(item["id"], True)
        self.gam.dispatcher.review_pending.connect(review)
        self.start(model="teacher", approve=False); self.finish()
        self.assertEqual(len(owner.draft.tests), 3)

    def test_tool_limit_and_untrusted_extra_arguments(self):
        self.start(max_tools=1); branch = self.finish()["branches"][0]
        self.assertEqual(branch["status"], "error")
        self.assertEqual(self.window.editor.toPlainText(), "print(1)\n")
        self.start(model="inject"); branch = self.finish()["branches"][0]
        self.assertEqual(branch["tool_log"][0]["result"]["ok"], False)

    def test_reused_call_id_different_action_is_rejected(self):
        self.start(model="duplicate"); branch = self.finish()["branches"][0]
        self.assertFalse(branch["tool_log"][-1]["result"]["ok"])
        self.assertFalse(self.gam.dispatcher.results)

    def test_responses_reasoning_replay_is_opaque_and_not_displayed(self):
        decoder = Decoder("responses")
        native = [dict(type="reasoning", id="opaque", encrypted_content="encrypted-only", summary=[]),
                  dict(type="function_call", id="item", call_id="c1", name="read_context", arguments="{}")]
        decoder.consume(dict(type="response.completed", response=dict(status="completed", output=native)))
        calls = decoder.finalized_calls(); self.assertEqual(decoder.text, "")
        _, _, body = encode(dict(adapter="responses", endpoint="https://example.com/v1", model="x", stream=True, max_tokens=100),
                            [dict(role="assistant", content="", calls=calls, native=decoder.native), dict(role="tool", name="read_context", call_id="c1", content="{}")])
        self.assertEqual(body["input"][0]["encrypted_content"], "encrypted-only")
        self.assertEqual(body["input"][-1]["type"], "function_call_output")

    def test_retry_after_native_commit_only_retries_final_response(self):
        owner = self.teacher(); self.start(model="teacher"); run = self.finish()
        self.assertEqual(len(owner.draft.tests), 23)
        before = len(BrainHandler.records)
        self.gam.engine.retry(run["branches"][0]["id"]); branch = self.finish()["branches"][0]
        self.assertEqual(len(BrainHandler.records) - before, 1)
        self.assertEqual(len(owner.draft.tests), 23)
        self.assertIn("committed 20", branch["text"])

    def test_cancelled_review_retry_has_no_unanswered_tool_calls(self):
        self.start(approve=False); wait_for(lambda: bool(self.gam.dispatcher.pending))
        self.gam.engine.stop(); run = self.gam.engine.run
        messages = run["branches"][0]["messages"]
        self.assertEqual(messages[-1]["role"], "tool")
        self.assertTrue(json.loads(messages[-1]["content"])["cancelled"])
        self.gam.engine.retry(run["branches"][0]["id"])
        self.finish(); self.assertEqual(self.window.editor.toPlainText(), "print(1)\n")

    def test_blockly_can_be_created_from_nocode_recipe(self):
        owner = self.teacher(); self.start(model="teacher-blockly-recipe"); run = self.finish()
        self.assertEqual(len(owner.draft.tests), 7, run["branches"][0]["text"])
        self.assertEqual(owner.draft.payload["generator_settings"]["active_mode"], "blockly")


if __name__ == "__main__":
    result = unittest.main(verbosity=2, exit=False).result
    sys.exit(0 if result.wasSuccessful() and not SLOT_ERRORS else 1)
