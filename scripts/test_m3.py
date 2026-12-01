"""Real M3 generation/export and mixed-tab UI regression checks. Requires built core."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid
from unittest.mock import patch

from test_m2 import APP, CORE, TOOLS, SLOT_ERRORS, wait_for
from test_m1 import Peer
from apps.desktop.author_model import ProblemDraft, digest, import_pairs, preset_fields
from apps.desktop.author_dialogs import FieldDialog, GenerationDialog, SamplesDialog, TestDialog
from apps.desktop.author_tests import TestManager
from apps.desktop.problem_editor import ProblemEditor
from apps.desktop.main_window import MainWindow
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = (ROOT / "examples/author/sum_array.py").read_text(encoding="utf-8")
CPP_REFERENCE = (ROOT / "examples/author/sum_array.cpp").read_text(encoding="utf-8")


def config():
    value = deepcopy(ProblemDraft().payload["generator_settings"]["nocode"])
    value["groups"][2]["count"] = 1
    return value


def sample_tests():
    return [dict(id=f"t{i}", input=f"{i}\n", answer=f"{i}\n", visibility="sample" if i < 3 else "private",
                 answer_origin=dict(kind="manual", input_hash=digest(f"{i}\n"))) for i in range(5)]


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="magide-M3-tests-")
        self.root = Path(self.temp.name)
        self.peer = Peer([str(CORE)])

    def tearDown(self):
        self.peer.request("shutdown")
        self.peer.process.wait(timeout=5)
        self.peer.close()
        for stream in (self.peer.process.stdin, self.peer.process.stdout, self.peer.process.stderr):
            stream.close()
        self.temp.cleanup()

    def request(self, **params):
        path = self.root / (uuid.uuid4().hex + ".json")
        params.setdefault("tools", TOOLS)
        params.setdefault("batch_id", "b0001")
        params.setdefault("io", dict(mode="stdio"))
        params.setdefault("reference", dict(language="python", source=REFERENCE))
        params.setdefault("wall_ms", 1000)
        params["artifact_file"] = str(path)
        identifier = self.peer.request("author", params)
        event, events = self.peer.until(lambda e: e.get("request_id") == identifier and e.get("event") in ("finished", "failed"), seconds=45)
        self.assertEqual(event["event"], "finished", event)
        return event["result"], json.loads(path.read_text(encoding="utf-8")) if path.exists() else None, events

    def test_nocode_preview_and_real_reference_both_languages(self):
        preview, data, _ = self.request(mode="preview", config=config())
        self.assertEqual(preview["status"], "ok", preview)
        self.assertEqual(len(data["tests"]), 3)
        self.assertEqual(len(preview["previews"]), 3)
        for language, source in [("python", REFERENCE), ("cpp", CPP_REFERENCE)]:
            result, data, events = self.request(mode="nocode", config=config(), reference=dict(language=language, source=source))
            self.assertEqual(result["status"], "ok", result)
            self.assertEqual(result["count"], 3)
            self.assertEqual(sum(e.get("event") == "author_progress" and e["result"].get("phase") == "compile" for e in events), 1)
            for test in data["tests"]:
                tokens = list(map(int, test["input"].split()))
                self.assertEqual(tokens[0], len(tokens) - 1)
                self.assertEqual(int(test["answer"]), sum(tokens[1:]))
                self.assertEqual(test["answer_origin"]["source_hash"], digest(source))
                self.assertEqual(test["answer_origin"]["input_hash"], digest(test["input"]))

    def test_bignum_scalar_preserves_digits_through_export_and_judging(self):
        value = config()
        value["fields"] = [dict(name="n", type="int", min="-" + "1" + "0"*100, max="1" + "0"*100)]
        source = (ROOT / "examples/author/double_bigint.py").read_text(encoding="utf-8")
        cpp_source = (ROOT / "examples/author/double_bigint.cpp").read_text(encoding="utf-8")
        result, data, _ = self.request(mode="nocode", config=value, reference=dict(language="python", source=source))
        self.assertEqual(result["status"], "ok", result)
        for test in data["tests"]:
            self.assertEqual(int(test["answer"]), 2 * int(test["input"]))
        draft = ProblemDraft(); draft.set_reference("cpp", cpp_source); draft.set_reference("python", source); draft.add_tests(data["tests"])
        draft.payload["generator_settings"]["nocode"] = value
        for audience in ("student", "teacher"):
            result, exported, _ = self.request(mode="export", audience=audience, document=draft.package())
            self.assertEqual(result["status"], "ok", result)
            self.assertEqual([t["input"] for t in exported["tests"]], [t["input"] for t in data["tests"]])
        path = self.root / "big.json"; path.write_text(json.dumps(exported), encoding="utf-8")
        identifier = self.peer.request("problem_load", dict(path=str(path)))
        loaded, _ = self.peer.until(lambda e:e.get("request_id")==identifier)
        for language, solution in (("python",source),("cpp",cpp_source)):
            identifier = self.peer.request("judge", dict(problem_path=str(path), package_hash=loaded["result"]["problem"]["package_hash"],
                                                         language=language, source=solution, tools=TOOLS))
            finished, _ = self.peer.until(lambda e:e.get("request_id")==identifier and e.get("event")=="finished")
            self.assertEqual(finished["result"]["verdict"], "AC")
        huge = "9" * 6000
        value["fields"][0].update(min=huge, max=huge)
        value["groups"] = [dict(id="max", pattern="max", count=1)]
        result, data, _ = self.request(mode="preview", config=value)
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(data["tests"][0]["input"], huge+"\n")
        self.assertEqual(result["previews"][0]["bytes"], 6001)
        result, data, _ = self.request(mode="nocode", config=value, reference=dict(language="python", source=source))
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(data["tests"][0]["answer"].strip(), "1" + "9"*5999 + "8")
        result, data, _ = self.request(mode="nocode", config=value, reference=dict(language="cpp",source=cpp_source))
        self.assertEqual(result["status"],"ok",result)
        self.assertEqual(data["tests"][0]["answer"].strip(),"1"+"9"*5999+"8")

    def test_big_unique_arrays_distributions_and_matrix_match_python_integers(self):
        for lower, upper in [(10**80,10**80+19),(-10**80-19,-10**80),(-10**80,10**80)]:
            value = config()
            value["fields"][0].update(min=8,max=8)
            value["fields"][1].update(min=str(lower),max=str(upper),unique=True,order="ascending")
            value["groups"] = [dict(id=p,pattern=p,count=1) for p in ("min","max","random","near_min","near_max","even","odd","nonzero")]
            for distribution in ("uniform", "boundary", "near_zero", "clustered"):
                value["distribution"] = distribution
                result, data, _ = self.request(mode="nocode", config=value)
                self.assertEqual(result["status"], "ok", result)
                for test in data["tests"]:
                    numbers = list(map(int,test["input"].split()))[1:]
                    self.assertEqual(len(set(numbers)),8)
                    self.assertEqual(numbers,sorted(numbers))
                    self.assertTrue(all(lower<=n<=upper for n in numbers))
                    if test["provenance"]["pattern"]=="even": self.assertTrue(all(n%2==0 for n in numbers))
                    if test["provenance"]["pattern"]=="odd": self.assertTrue(all(n%2!=0 for n in numbers))
                    self.assertEqual(int(test["answer"]),sum(numbers))
        value = config(); value["fields"] = preset_fields("matrix")
        value["fields"][-1].update(min=str(10**100),max=str(10**100+9))
        result,data,_=self.request(mode="nocode",config=value,reference=dict(language="python",source="import sys\na=list(map(int,sys.stdin.read().split()));print(sum(a[2:]))"))
        self.assertEqual(result["status"],"ok",result)
        for test in data["tests"]:
            tokens=list(map(int,test["input"].split()))
            self.assertEqual(len(tokens)-2,tokens[0]*tokens[1]); self.assertEqual(int(test["answer"]),sum(tokens[2:]))

    def test_big_bounds_reject_lossy_values_and_oversize_dimensions(self):
        value=config(); value["fields"][0]["max"]="1"+"0"*100
        result,data,_=self.request(mode="preview",config=value)
        self.assertEqual(result["status"],"data_error"); self.assertIsNone(data)
        value["fields"]=[dict(name="x",type="int",min=0,max="1.5")]
        for invalid in ("1.5",1e100,"9"*(1024*1024+1)):
            value["fields"][0]["max"]=invalid
            result,data,_=self.request(mode="preview",config=value)
            self.assertEqual(result["status"],"data_error",result); self.assertIsNone(data)

    def test_file_stdout_python_and_cpp(self):
        sources = [("python", (ROOT / "examples/author/generate_array.py").read_text(encoding="utf-8")),
                   ("cpp", (ROOT / "examples/author/generate_array.cpp").read_text(encoding="utf-8"))]
        for language, source in sources:
            with self.subTest(language=language):
                result, data, events = self.request(mode="file", file_mode="stdout", count=3, seed=2027,
                                                   generator=dict(language=language, source=source))
                self.assertEqual(result["status"], "ok", result)
                self.assertEqual(len(data["tests"]), 3)
                self.assertEqual(sum(e.get("event") == "author_progress" and e["result"].get("phase") == "compile" for e in events), 2)

    def test_folder_generator_with_answers_and_missing_answers(self):
        source = (ROOT / "examples/author/generate_folder.py").read_text(encoding="utf-8")
        result, data, events = self.request(mode="file", file_mode="folder", count=10, seed=2027,
                                           generator=dict(language="python", source=source), reference={})
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(len(data["tests"]), 10)
        self.assertEqual(sum(e.get("event") == "author_progress" and e["result"].get("phase") == "compile" for e in events), 1)
        source = "from pathlib import Path\nfor i in range(3): Path(f'{i}.in').write_text('1\\n2\\n')"
        result, data, _ = self.request(mode="file", file_mode="folder", count=3, seed=0, generator=dict(language="python", source=source))
        self.assertEqual(result["status"], "ok", result)
        self.assertTrue(all(test["answer"] == "2\n" or test["answer"] == "2\r\n" for test in data["tests"]))

    def test_failures_never_commit_artifact(self):
        for source, expected in [("def broken(:", "compile_error"), ("raise RuntimeError('bad')", "runtime_error"),
                                 ("while True:pass", "timeout"), ("print('x'*1200000)", "output_limit")]:
            with self.subTest(status=expected):
                result, data, _ = self.request(mode="file", file_mode="stdout", count=3, seed=1, wall_ms=100,
                                               generator=dict(language="python", source=source))
                self.assertEqual(result["status"], expected, result)
                self.assertIsNone(data)
        broken = config(); broken["fields"][1]["length"] = "unknown"
        result, data, _ = self.request(mode="preview", config=broken)
        self.assertEqual(result["status"], "data_error")
        self.assertIsNone(data)

    def test_empty_output_is_valid_and_input_hash_is_recorded(self):
        result, data, _ = self.request(mode="answers", tests=[dict(id="empty", input="", visibility="sample")], reference=dict(language="python", source="pass"))
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(data["tests"][0]["answer"], "")
        self.assertEqual(data["tests"][0]["answer_origin"]["input_hash"], digest(""))

    def test_matrix_string_layout_file_io_and_boundaries_catch_wrong_solution(self):
        for kind in ("matrix", "string"):
            value = config(); value["fields"] = preset_fields(kind)
            if kind == "matrix":
                source = "from pathlib import Path\na=list(map(int,Path('TASK.INP').read_text().split()))\nPath('TASK.OUT').write_text(str(sum(a[2:]))+'\\n')"
                io = dict(mode="files", input_file="TASK.INP", output_file="TASK.OUT")
            else:
                source = "n=int(input());s=input();assert len(s)==n;print(len(set(s)))"
                io = dict(mode="stdio")
            result, data, _ = self.request(mode="nocode", config=value, reference=dict(language="python", source=source), io=io)
            self.assertEqual(result["status"], "ok", result)
            for test in data["tests"]:
                lines = test["input"].splitlines()
                if kind == "matrix":
                    rows, cols = map(int, lines[0].split())
                    self.assertEqual(len(lines) - 1, rows)
                    self.assertTrue(all(len(line.split()) == cols for line in lines[1:]))
                    self.assertEqual(int(test["answer"]), sum(map(int, " ".join(lines[1:]).split())))
                else:
                    self.assertEqual(int(lines[0]), len(lines[1]))
                    self.assertEqual(int(test["answer"]), len(set(lines[1])))
            if kind == "matrix":
                draft = ProblemDraft(); draft.document["io"] = io
                draft.set_reference("python", source); draft.add_tests(data["tests"])
                result, teacher, _ = self.request(mode="export", audience="teacher", document=draft.package())
                self.assertEqual(result["status"], "ok", result)
                path = self.root / "matrix.json"; path.write_text(json.dumps(teacher), encoding="utf-8")
                identifier = self.peer.request("problem_load", dict(path=str(path)))
                loaded, _ = self.peer.until(lambda e: e.get("request_id") == identifier)
                identifier = self.peer.request("judge", dict(problem_path=str(path), language="python", tools=TOOLS,
                                                             package_hash=loaded["result"]["problem"]["package_hash"],
                                                             source="from pathlib import Path;Path('TASK.OUT').write_text('0')"))
                event, _ = self.peer.until(lambda e: e.get("request_id") == identifier and e.get("event") == "finished")
                self.assertEqual(event["result"]["verdict"], "WA")

    def test_export_student_teacher_raw_and_stale_rejection(self):
        draft = ProblemDraft(); draft.document["tests"] = sample_tests()
        draft.set_reference("python", "print(input())")
        document = draft.package()
        result, student, _ = self.request(mode="export", audience="student", document=document)
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(len(student["tests"]), 3)
        self.assertEqual(student["solutions"], [])
        self.assertNotIn("authoring", student)
        self.assertTrue(all(set(t) == {"id", "input", "answer", "visibility"} for t in student["tests"]))
        result, teacher, _ = self.request(mode="export", audience="teacher", document=document)
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(len(teacher["tests"]), 5)
        package_path = self.root / "teacher.json"; package_path.write_text(json.dumps(teacher), encoding="utf-8")
        identifier = self.peer.request("problem_load", dict(path=str(package_path)))
        event, _ = self.peer.until(lambda e: e.get("request_id") == identifier)
        package_hash = event["result"]["problem"]["package_hash"]
        identifier = self.peer.request("judge", dict(problem_path=str(package_path), package_hash=package_hash, source="print(input())", language="python", tools=TOOLS))
        event, _ = self.peer.until(lambda e: e.get("request_id") == identifier and e.get("event") == "finished")
        self.assertEqual(event["result"]["verdict"], "AC")
        result, raw, _ = self.request(mode="export_tests", document=document, directory=str(self.root))
        self.assertEqual(result["status"], "ok", result)
        folder = Path(raw["directory"])
        self.assertEqual((folder / "t0.in").read_bytes(), b"0\n")
        self.assertTrue((folder / "problem.json").exists())
        document["tests"][0]["answer_origin"]["input_hash"] = "bad"
        result, data, _ = self.request(mode="export", audience="teacher", document=document)
        self.assertEqual(result["status"], "data_error")
        self.assertIsNone(data)

    def test_cancellation_does_not_publish_partial_answers(self):
        target = self.root / "cancel.json"
        identifier = self.peer.request("author", dict(mode="answers", tests=sample_tests(), reference=dict(language="python", source="import time;time.sleep(.15);print(input())"),
                                                     artifact_file=str(target), tools=TOOLS, io=dict(mode="stdio")))
        self.peer.until(lambda e: e.get("request_id") == identifier and e.get("event") == "author_progress" and e["result"].get("phase") == "answers" and e["result"].get("completed") == 1)
        self.peer.request("cancel", dict(job_id=identifier))
        event, _ = self.peer.until(lambda e: e.get("request_id") == identifier and e.get("event") == "finished")
        self.assertEqual(event["result"]["status"], "cancelled")
        self.assertFalse(target.exists())


class UiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="magide-M3-ui-")
        self.root = Path(self.temp.name)
        self.window = MainWindow(CORE, test_mode=True, recovery_dir=self.root / "recovery")
        self.window.show(); wait_for(lambda: self.window.core.ready)
        self.editor = self.window.new_problem_editor()
        self.editor.draft.set_reference("python", REFERENCE)
        self.editor.mark_modified()

    def tearDown(self):
        self.window.close(); self.window.deleteLater(); APP.processEvents(); self.temp.cleanup()

    def generate(self):
        self.editor.begin_job(dict(mode="nocode", config=config()))
        wait_for(lambda: not self.editor.busy, seconds=30)
        self.assertEqual(len(self.editor.draft.tests), 3, self.editor.message.text())
        # Generated tests are private; this fixture explicitly chooses three of them as examples.
        model = TestManager(self.editor).model
        for row in range(3):
            self.assertTrue(model.setData(model.index(row, 1), Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole))

    def test_mixed_tabs_markdown_preview_and_save_open_draft(self):
        self.assertIsInstance(self.window.editor, ProblemEditor)
        self.assertFalse(self.window.run_action.isEnabled())
        self.assertFalse(self.window.submit_action.isEnabled())
        self.assertFalse(self.window.panel_bar.isVisible())
        self.editor.statement_editor.setPlainText("# Bài toán mới\n\n## Input\n\nDữ liệu có dấu.\n")
        QTest.qWait(320)
        self.assertIn("Dữ liệu có dấu", self.editor.preview.toPlainText())
        path = self.root / "draft.magide.json"
        self.assertTrue(self.window.save_document(path))
        value = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(value["format"], "magide.author")
        self.window.new_document()
        self.assertTrue(self.window.run_action.isEnabled())
        self.assertTrue(self.window.code_tools.isVisible())
        self.assertTrue(self.window.panel_bar.isVisible())
        self.window.tabs.setCurrentWidget(self.editor)
        self.assertFalse(self.window.run_action.isEnabled())
        self.assertIs(self.window.text_editor, self.editor.statement_editor)
        self.window.find_text()
        self.window.find_dialog.query.setText("Dữ liệu")
        self.assertTrue(self.window.find_dialog.find())
        self.window.find_dialog.close()

    def test_generation_export_both_formats_and_stale_reference(self):
        self.generate()
        self.assertTrue(all(self.editor.draft.ready(t) for t in self.editor.draft.tests))
        student = self.root / "student.json"; teacher = self.root / "teacher.json"
        for audience, path in [("student", student), ("teacher", teacher)]:
            self.assertTrue(self.editor.request_export(audience, path))
            wait_for(lambda: not self.editor.busy)
            self.assertTrue(path.exists(), self.editor.message.text())
        public = json.loads(student.read_text(encoding="utf-8"))
        self.assertEqual(len(public["tests"]), 3)
        self.assertEqual(public["solutions"], [])
        self.assertNotIn("authoring", public)
        self.editor.draft.set_reference("python", REFERENCE + "\n# edited\n")
        self.editor.mark_modified()
        self.assertFalse(any(self.editor.draft.ready(t) for t in self.editor.draft.tests))
        self.assertFalse(self.editor.request_export("teacher", self.root / "stale.json"))
        self.assertFalse((self.root / "stale.json").exists())

    def test_generator_wizard_preview_then_create_and_file_one_click(self):
        dialog = GenerationDialog(self.editor.draft.payload["generator_settings"], self.window.preferences, self.editor)
        self.editor.generation_dialog = dialog
        dialog.requested.connect(self.editor.begin_job)
        dialog.settings_saved.connect(self.editor.remember_settings)
        dialog.cancel_requested.connect(self.editor.cancel_requested)
        dialog.show(); APP.processEvents()
        dialog.preview_button.click(); wait_for(lambda: not self.editor.busy)
        self.assertEqual(dialog.preview_tabs.count(), 3)
        self.assertIsNotNone(dialog.preview_key)
        dialog.create_button.click(); wait_for(lambda: not self.editor.busy, seconds=30)
        self.assertEqual(len(self.editor.draft.tests), 10)
        dialog = GenerationDialog(self.editor.draft.payload["generator_settings"], self.window.preferences, self.editor)
        self.editor.generation_dialog = dialog
        dialog.requested.connect(self.editor.begin_job); dialog.settings_saved.connect(self.editor.remember_settings)
        dialog.modes.setCurrentIndex(1)
        with patch("apps.desktop.author_dialogs.QFileDialog.getOpenFileName", return_value=(str(ROOT / "examples/author/generate_folder.py"), "")):
            dialog.choose_generator()
        dialog.file_mode.setCurrentIndex(dialog.file_mode.findData("folder"))
        dialog.file_count.setValue(10)
        dialog.show(); dialog.create_button.click()
        wait_for(lambda: not self.editor.busy, seconds=30)
        self.assertEqual(len(self.editor.draft.tests), 20, self.editor.message.text())

    def test_transaction_rejects_changed_revision_and_failed_reference(self):
        self.generate()
        original = deepcopy(self.editor.draft.tests)
        self.editor.draft.set_reference("python", "import time;time.sleep(.12);print(0)")
        self.editor.mark_modified()
        self.editor.request_answers([t["id"] for t in self.editor.draft.tests])
        self.editor.title.setText("Changed while running")
        wait_for(lambda: not self.editor.busy)
        self.assertEqual(self.editor.draft.tests, original)
        self.editor.draft.set_reference("python", "raise RuntimeError('failed reference')")
        self.editor.mark_modified()
        self.editor.begin_job(dict(mode="nocode", config=config()))
        wait_for(lambda: not self.editor.busy)
        self.assertEqual(self.editor.draft.tests, original)

    def test_autosave_recovery_restores_author_document_and_tests(self):
        self.generate()
        self.editor.title.setText("Bản soạn có dấu")
        self.assertTrue(self.window.autosave_now())
        expected = self.editor.draft.serialize()
        self.window.close()
        restored = MainWindow(CORE, test_mode=True, recovery_dir=self.root / "recovery")
        try:
            restored.show(); APP.processEvents()
            self.assertEqual(restored.tabs.count(), 1)
            self.assertIsInstance(restored.editor, ProblemEditor)
            self.assertEqual(restored.editor.draft.serialize(), expected)
        finally:
            restored.close(); restored.deleteLater()

    def test_manual_import_empty_answer_and_exact_three_samples(self):
        for i in range(4):
            (self.root / f"{i}.in").write_bytes(f"{i}\r\n".encode())
            (self.root / f"{i}.out").write_bytes(b"" if i == 0 else f"{i}\n".encode())
        self.editor.draft.add_tests(import_pairs([self.root / f"{i}.in" for i in range(4)]))
        self.editor.mark_modified()
        self.assertTrue(self.editor.draft.ready(self.editor.draft.tests[0]))
        self.assertEqual(self.editor.draft.tests[0]["input"], "0\r\n")
        manager = TestManager(self.editor)
        self.editor.test_manager = manager
        model = manager.model
        self.assertFalse(model.setData(model.index(3, 1), Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole))
        self.assertTrue(model.setData(model.index(0, 1), Qt.CheckState.Unchecked, Qt.ItemDataRole.CheckStateRole))
        self.assertTrue(model.setData(model.index(3, 1), Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole))
        dialog = TestDialog(self.editor.draft.tests[1], self.editor)
        dialog.input.insertPlainText("changed")
        self.assertFalse(dialog.confirm.isChecked())
        value = dialog.values()
        self.assertFalse(self.editor.draft.ready(value))
        dialog.deleteLater(); manager.deleteLater(); self.editor.test_manager = None

    def test_open_teacher_creates_separate_draft_and_does_not_overwrite(self):
        self.generate()
        path = self.root / "teacher.json"
        self.editor.request_export("teacher", path); wait_for(lambda: not self.editor.busy)
        original = path.read_bytes()
        self.assertTrue(self.window.open_document(path))
        imported = self.window.editor
        self.assertIsInstance(imported, ProblemEditor)
        self.assertIsNone(self.window.file_path)
        self.assertEqual(len(imported.draft.tests), 3)
        imported.title.setText("Changed title")
        self.window.autosave_now()
        self.assertEqual(path.read_bytes(), original)

    def test_options_and_generator_preferences_survive_reopening(self):
        def change_options():
            self.editor.wall_time.setValue(2.5)
            self.editor.checker.setCurrentIndex(self.editor.checker.findData("exact"))
            self.editor.io_mode.setCurrentIndex(self.editor.io_mode.findData("auto"))
            self.editor.io_input.setText("SUM.INP"); self.editor.io_output.setText("SUM.OUT")
            APP.activeModalWidget().accept()
        QTimer.singleShot(20, change_options)
        self.editor.show_options()
        self.assertEqual(self.editor.draft.document["limits"]["wall_ms"], 2500)
        self.assertEqual(self.editor.draft.document["io"]["input_file"], "SUM.INP")
        self.assertFalse(self.editor.options_panel.isVisible())
        settings = self.editor.draft.payload["generator_settings"]
        dialog = GenerationDialog(settings, self.window.preferences, self.editor)
        dialog.timeout.setValue(7)
        self.editor.remember_settings(dialog.settings_snapshot())
        restored = ProblemDraft.from_json(self.editor.draft.serialize())
        self.assertEqual(restored.document, self.editor.draft.document)
        self.assertEqual(restored.payload["generator_settings"]["wall_ms"], 7000)
        matrix = preset_fields("matrix")
        field = FieldDialog(matrix, 1, self.editor)
        self.assertTrue(field.values()["join_previous"])
        dialog.deleteLater(); field.deleteLater()

    def test_student_import_batch_ids_and_manual_reconfirmation(self):
        self.generate()
        path = self.root / "student.json"
        self.editor.request_export("student", path); wait_for(lambda: not self.editor.busy)
        imported = ProblemDraft.from_json(path.read_text(encoding="utf-8"))
        self.assertEqual(imported.payload["batch_number"], 1)
        self.assertEqual(imported.reference()["source"], "")
        self.assertTrue(all(imported.ready(t) for t in imported.tests))
        test = deepcopy(self.editor.draft.tests[0])
        test["input"] = test["input"].replace("\n", "\r\n")
        test["answer_origin"]["input_hash"] = digest(test["input"])
        test["answer_origin"]["source_hash"] = "outdated"
        dialog = TestDialog(test, self.editor, ready=self.editor.draft.ready(test))
        self.assertFalse(dialog.confirm.isChecked())
        dialog.confirm.setChecked(True)
        confirmed = dialog.values()
        self.assertEqual(confirmed["input"], test["input"])
        self.assertEqual(confirmed["answer_origin"]["kind"], "manual")
        self.assertTrue(self.editor.draft.ready(confirmed))
        dialog.deleteLater()

    def test_manual_sample_popup_and_automatic_random_remainder(self):
        samples = SamplesDialog(self.editor.draft, self.editor)
        for index, form in enumerate(samples.forms):
            form.input.setPlainText(f"1\n{index}\n")
            form.output.setPlainText(f"{index}\n")
            form.confirm.setChecked(True)
        samples.accept()
        self.assertTrue(self.editor.apply_samples(samples.updates))
        self.assertEqual(len(self.editor.draft.tests),3)
        self.assertTrue(all(t["visibility"]=="sample" and t["answer_origin"]["kind"]=="manual" for t in self.editor.draft.tests))
        original=deepcopy(self.editor.draft.tests)
        dialog=GenerationDialog(self.editor.draft.payload["generator_settings"],self.window.preferences,self.editor)
        dialog.total_count.setValue(100)
        even=next(group for group in dialog.group_controls if group[0]=="even")
        even[2].setCheckState(Qt.CheckState.Checked); even[3].setValue(10)
        value=dialog.config()
        self.assertEqual(sum(g["count"] for g in value["groups"] if g["pattern"]=="random"),88)
        self.assertEqual(value["total_count"],100)
        dialog.pattern_search.setText("doi xung")
        palindrome_row=next(i for i,g in enumerate(dialog.group_controls) if g[0]=="palindrome")
        self.assertFalse(dialog.groups.isRowHidden(palindrome_row))
        dialog.total_count.setValue(5)
        with self.assertRaises(ValueError): dialog.config()
        dialog.total_count.setValue(20)
        dialog.distribution.setCurrentIndex(dialog.distribution.findData("clustered"))
        self.editor.remember_settings(dialog.settings_snapshot())
        restored=ProblemDraft.from_json(self.editor.draft.serialize())
        self.assertEqual(restored.payload["generator_settings"]["nocode"]["total_count"],20)
        self.assertEqual(restored.payload["generator_settings"]["nocode"]["distribution"],"clustered")
        self.editor.begin_job(dict(mode="nocode",config=dialog.config()))
        wait_for(lambda:not self.editor.busy,seconds=30)
        self.assertEqual(self.editor.draft.tests[:3],original)
        self.assertEqual(len(self.editor.draft.tests),23,self.editor.message.text())
        self.assertTrue(all(t["visibility"]=="private" for t in self.editor.draft.tests[3:]))
        for audience in ("student","teacher"):
            path=self.root/(audience+".json")
            self.editor.request_export(audience,path); wait_for(lambda:not self.editor.busy)
            public=json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(len(public["tests"]),3 if audience=="student" else 23)
        samples.deleteLater(); dialog.deleteLater()

    def test_field_form_bignum_and_partial_samples_round_trip(self):
        dialog=FieldDialog([],parent=self.editor)
        dialog.minimum.setText("-10^100"); dialog.maximum.setText("10^100")
        field=dialog.values()
        self.assertEqual(field["min"],"-1"+"0"*100)
        self.assertEqual(field["max"],"1"+"0"*100)
        dialog.minimum.setText("9"*6000); dialog.maximum.setText("9"*6000)
        self.assertEqual(dialog.values()["max"],"9"*6000)
        self.editor.draft.payload["generator_settings"]["nocode"]["fields"]=[dialog.values()]
        self.assertEqual(ProblemDraft.from_json(self.editor.draft.serialize()).payload["generator_settings"]["nocode"]["fields"][0]["max"],"9"*6000)
        samples=SamplesDialog(self.editor.draft,self.editor)
        samples.forms[0].input.setPlainText("1\n5\n")
        samples.forms[0].output.setPlainText("5\n")
        samples.accept(); self.editor.apply_samples(samples.updates)
        self.assertEqual(len(self.editor.draft.tests),1)
        self.assertFalse(self.editor.draft.ready(self.editor.draft.tests[0]))
        self.assertFalse(self.editor.request_export("student",self.root/"incomplete.json"))
        samples=SamplesDialog(self.editor.draft,self.editor)
        samples.forms[0].confirm.setChecked(True)
        samples.accept(); self.editor.apply_samples(samples.updates)
        self.assertTrue(self.editor.draft.ready(self.editor.draft.tests[0]))
        dialog.deleteLater(); samples.deleteLater()


if __name__ == "__main__":
    result = unittest.main(verbosity=2, exit=False).result
    sys.exit(0 if result.wasSuccessful() and not SLOT_ERRORS else 1)
