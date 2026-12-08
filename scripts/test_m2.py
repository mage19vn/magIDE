"""M2 protocol and native UI integration against the real Rust core/toolchains."""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import traceback
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from test_m1 import Peer
from generate_sample_problem import build_problem, answer, independent_answer
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QFontDatabase, QTextDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from apps.desktop.main_window import MainWindow
from apps.desktop.problem_ui import JudgeModel, MarkdownView, SolutionDialog, public_problem
from apps.desktop.theme import load_theme

CORE = Path(os.environ.get("MAGIDE_TEST_CORE", str(ROOT / "target/debug/magide-core.exe")))
SAMPLE = ROOT / "examples/problems/DZERO27.json"
TOOLS = dict(python=sys.executable, cpp=shutil.which("g++") or "g++")
APP = QApplication.instance() or QApplication([])
APP.setStyle("Fusion")
for name in ("segoeui.ttf", "segoeuib.ttf", "consola.ttf", "consolab.ttf"):
    font_path = Path("C:/Windows/Fonts") / name
    if font_path.is_file():
        QFontDatabase.addApplicationFont(str(font_path))
APP.setFont(QFont("Segoe UI", 10))
APP.setStyleSheet(load_theme())
SLOT_ERRORS = []


def slot_error(kind, value, tb):
    SLOT_ERRORS.append(value)
    traceback.print_exception(kind, value, tb)


sys.excepthook = slot_error


def fixture():
    return dict(format="magide.problem", schema_version=1, kind="judge", id="echo", title="Đề kiểm tra tiếng Việt",
                statement_md="# Đề kiểm tra\n\nĐọc và in lại số nguyên.\n\n```text\n2\n```",
                languages=["cpp", "python"], limits=dict(wall_ms=1000, memory_mib=256, output_bytes=65536),
                checker=dict(type="tokens", version=1), io=dict(mode="stdio"),
                solutions=[dict(language="python", source="n=int(input()); print(n)\n", explanation_md="Đọc và in lại.")],
                tests=[dict(id="sample", input="2\n", answer="2\n", visibility="sample"),
                       dict(id="hidden", input="12345\n", answer="12345\n", visibility="private")])


def write_package(path, package):
    path.write_text(json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8")


def wait_for(predicate, seconds=15):
    end = time.monotonic() + seconds
    while not predicate() and time.monotonic() < end:
        QTest.qWait(10)
    if not predicate():
        raise AssertionError("Timed out waiting for asynchronous UI/core state")


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="magide M2 tiếng Việt ")
        self.root = Path(self.temp.name)
        self.peer = Peer([str(CORE)])
        identifier = self.peer.request("hello")
        hello, _ = self.peer.until(lambda e: e.get("request_id") == identifier)
        self.assertIn("judge", hello["result"]["capabilities"])

    def tearDown(self):
        self.peer.request("shutdown")
        self.peer.process.wait(timeout=5)
        self.peer.close()
        for stream in (self.peer.process.stdin, self.peer.process.stdout, self.peer.process.stderr):
            stream.close()
        self.temp.cleanup()

    def load(self, path):
        identifier = self.peer.request("problem_load", dict(path=str(path)))
        result, _ = self.peer.until(lambda e: e.get("request_id") == identifier and e.get("event") in ("finished", "failed"))
        return result

    def judge(self, package=None, source="n=int(input()); print(n)\n", language="python", path=None, tools=None, package_hash=None):
        if path is None:
            path = self.root / "problem.json"
            write_package(path, package or fixture())
        loaded = self.load(path)
        self.assertEqual(loaded["event"], "finished", loaded)
        view = loaded["result"]["problem"]
        identifier = self.peer.request("judge", dict(problem_path=str(path), package_hash=package_hash or view["package_hash"],
                                                     language=language, source=source, tools=tools or TOOLS))
        event, events = self.peer.until(lambda e: e.get("request_id") == identifier and e.get("event") in ("finished", "failed"), seconds=90)
        self.assertEqual(event["event"], "finished", event)
        sequences = [e["seq"] for e in events if e.get("request_id") == identifier]
        self.assertEqual(sequences, sorted(set(sequences)))
        return event["result"], events, view

    def test_dzero27_generated_package_and_both_solutions(self):
        document = json.loads(SAMPLE.read_text(encoding="utf-8"))
        self.assertEqual(document, build_problem())
        self.assertEqual(len(document["tests"]), 115)
        for test in document["tests"]:
            self.assertEqual(int(test["answer"]), independent_answer(int(test["input"])))
        for solution in document["solutions"]:
            with self.subTest(language=solution["language"]):
                result, events, view = self.judge(path=SAMPLE, source=solution["source"], language=solution["language"])
                self.assertEqual((result["status"], result["verdict"], result["passed"]), ("completed", "AC", 115), result)
                self.assertEqual(sum(e.get("event") == "phase" and e["result"].get("phase") == "compile" for e in events), 1)
                self.assertEqual(result["source_hash"], hashlib.sha256(solution["source"].encode()).hexdigest())
                canonical = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
                self.assertEqual(result["package_hash"], hashlib.sha256(canonical).hexdigest())
                self.assertTrue(result["toolchain"]["version"])
                self.assertFalse(result["memory_enforced"])
                for test in view["tests"]:
                    if test["visibility"] == "private":
                        self.assertNotIn("input", test)
                        self.assertNotIn("answer", test)
                for event in events:
                    if event.get("event") == "test_finished" and event["result"]["visibility"] == "private":
                        for key in ("input", "answer", "actual_preview", "stderr_preview"):
                            self.assertNotIn(key, event["result"])

    def test_wrong_answer_compile_runtime_timeout_output_verdicts(self):
        package = fixture()
        cases = [("print(0)", "python", "WA"), ("not valid c++", "cpp", "CE"),
                 ("def broken(:", "python", "CE"), ("raise RuntimeError('failure')", "python", "RE"),
                 ("while True: pass", "python", "TLE"), ("import os; os.write(1,b'x'*100000)", "python", "OLE")]
        for source, language, verdict in cases:
            with self.subTest(verdict=verdict, language=language):
                # Only the timeout case needs a tight wall limit. Windows Python
                # startup may itself exceed 100 ms on a loaded build machine.
                package["limits"]["wall_ms"] = 100 if verdict == "TLE" else 1000
                result, events, _ = self.judge(package, source, language)
                self.assertEqual(result["status"], "completed", result)
                self.assertEqual(result["verdict"], verdict, result)
                self.assertEqual(result["completed"], 0 if verdict == "CE" else 2)
                self.assertFalse(any(e.get("event") == "output" for e in events))

    def test_missing_tool_is_system_error(self):
        result, _, _ = self.judge(tools=dict(python="magide-no-such-python", cpp=TOOLS["cpp"]))
        self.assertEqual(result["status"], "system_error")
        self.assertIsNone(result["verdict"])

    def test_exact_tokens_empty_and_non_utf8_output(self):
        package = fixture()
        package["tests"] = [package["tests"][0]]
        package["checker"]["type"] = "exact"
        result, _, _ = self.judge(package, "import os;os.write(1,b'2\\r\\n')")
        self.assertEqual(result["verdict"], "WA")
        package["checker"]["type"] = "tokens"
        result, _, _ = self.judge(package, "import os;os.write(1,b' 2\\r\\n')")
        self.assertEqual(result["verdict"], "AC")
        package["tests"][0]["answer"] = ""
        result, _, _ = self.judge(package, "pass")
        self.assertEqual(result["verdict"], "AC")
        result, events, _ = self.judge(package, "import os;os.write(1,bytes([255,0]))")
        self.assertEqual(result["verdict"], "WA")
        self.assertTrue(any("\ufffd" in e.get("result", {}).get("actual_preview", "") for e in events))

    def test_file_io_auto_required_and_output_limit(self):
        package = fixture()
        package["io"] = dict(mode="auto", input_file="DZERO27.INP", output_file="DZERO27.OUT")
        source = "n=int(open('DZERO27.INP').read());open('DZERO27.OUT','w').write(str(n))"
        result, _, _ = self.judge(package, source)
        self.assertEqual(result["verdict"], "AC")
        result, _, _ = self.judge(package, "print(input());open('DZERO27.OUT','w').close()")
        self.assertEqual(result["verdict"], "WA")
        result, _, _ = self.judge(package, "open('DZERO27.OUT','wb').write(b'x'*100000)")
        self.assertEqual(result["verdict"], "OLE")
        result, _, _ = self.judge(package, "from pathlib import Path;Path('DZERO27.OUT').mkdir();print(input())")
        self.assertEqual(result["verdict"], "WA")
        package["io"]["mode"] = "files"
        result, _, _ = self.judge(package, "print(input())")
        self.assertEqual(result["verdict"], "WA")

    def test_fresh_working_directory_each_test(self):
        result, _, _ = self.judge(source="from pathlib import Path\nassert not Path('marker').exists()\nPath('marker').touch()\nprint(input())")
        self.assertEqual(result["verdict"], "AC")

    def test_cancel_between_tests_does_not_become_ac(self):
        path = self.root / "cancel.json"
        package = fixture()
        package["tests"] += [dict(id="third", visibility="private", input="3", answer="3")]
        write_package(path, package)
        view = self.load(path)["result"]["problem"]
        identifier = self.peer.request("judge", dict(problem_path=str(path), package_hash=view["package_hash"], language="python",
                                                     source="import time\ntime.sleep(.15)\nprint(input())", tools=TOOLS))
        self.peer.until(lambda e: e.get("request_id") == identifier and e.get("event") == "test_started" and e["result"]["index"] == 1)
        self.peer.request("cancel", dict(job_id=identifier))
        event, _ = self.peer.until(lambda e: e.get("request_id") == identifier and e.get("event") == "finished")
        self.assertEqual(event["result"]["status"], "cancelled")
        self.assertIsNone(event["result"]["verdict"])
        self.assertEqual(event["result"]["completed"], 1)
        self.assertEqual(event["result"]["not_run"], 2)

    def test_invalid_packages_are_rejected_and_core_survives(self):
        path = self.root / "bad.json"
        cases = []
        invalid = fixture(); invalid["schema_version"] = 99; cases.append(invalid)
        invalid = fixture(); del invalid["tests"][0]["answer"]; cases.append(invalid)
        invalid = fixture(); invalid["tests"].append(invalid["tests"][0]); cases.append(invalid)
        invalid = fixture(); invalid["limits"]["wall_ms"] = 0; cases.append(invalid)
        invalid = fixture(); invalid["io"] = dict(mode="files", input_file="../x", output_file="x"); cases.append(invalid)
        invalid = fixture(); invalid["tests"] = []; cases.append(invalid)
        for document in cases:
            write_package(path, document)
            self.assertEqual(self.load(path)["event"], "failed")
        path.write_text("not JSON", encoding="utf-8")
        self.assertEqual(self.load(path)["event"], "failed")
        self.assertEqual(self.load(self.root / "missing.json")["event"], "failed")
        identifier = self.peer.request("ping")
        event, _ = self.peer.until(lambda e: e.get("request_id") == identifier)
        self.assertTrue(event["result"]["pong"])

    def test_changed_package_is_data_error(self):
        result, _, _ = self.judge(package_hash="0" * 64)
        self.assertEqual(result["status"], "data_error")
        self.assertNotEqual(result.get("verdict"), "AC")

    def test_public_export_has_no_solution_private_or_seed_and_cannot_judge(self):
        document = build_problem()
        exported = public_problem(document)
        self.assertEqual(exported["solutions"], [])
        self.assertNotIn("generator", exported)
        self.assertTrue(all(t["visibility"] == "sample" for t in exported["tests"]))
        result, _, view = self.judge(exported)
        self.assertEqual(view["kind"], "statement")
        self.assertEqual(result["status"], "data_error")


class UiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="magide-m2-ui-")
        self.root = Path(self.temp.name)
        self.path = self.root / "echo.json"
        write_package(self.path, fixture())
        self.window = MainWindow(CORE, test_mode=True)
        self.window.show()
        wait_for(lambda: self.window.core.ready)

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        APP.processEvents()
        self.temp.cleanup()

    def load(self, path=None):
        self.assertTrue(self.window.open_problem(path or self.path))
        wait_for(lambda: self.window.core.pending_problem is None)
        self.assertIsNotNone(self.window.problem)

    def local_header_source(self):
        folder = self.root / "thư viện C++ có dấu và khoảng trắng"
        (folder / "detail").mkdir(parents=True)
        (folder / "constant.h").write_text("#pragma once\nconstexpr int OFFSET = 0;\n", encoding="utf-8")
        (folder / "detail" / "identity.h").write_text(
            '#pragma once\n#include "../constant.h"\ninline int identity(int n) { return n + OFFSET; }\n', encoding="utf-8")
        (folder / "local.h").write_text('#pragma once\n#include "detail/identity.h"\n', encoding="utf-8")
        path = folder / "solution.cpp"
        path.write_text("#error compile the editor snapshot instead\n", encoding="utf-8")
        self.window.set_editor_preferences(dict(self.window.preferences, auto_save=False))
        self.assertTrue(self.window.open_document(path))
        self.window.editor.setPlainText(
            '#include <iostream>\n#include "local.h"\nint main() {\n'
            '    int n; std::cin >> n;\n    std::cout << identity(n) << std::endl;\n}\n')
        return folder

    def test_cpp_local_headers_run_and_submit(self):
        folder = self.local_header_source()
        self.window.input_box.setPlainText("37\n")
        results = []
        self.window.core.job_event.connect(lambda event, result: results.append(result) if event == "finished" else None)
        self.window.run_code()
        wait_for(lambda: self.window.core.active_job is None, seconds=45)
        self.assertEqual(results[-1]["status"], "ok", results[-1])
        self.assertEqual(self.window.output.toPlainText().strip(), "37")
        # Header edits on disk must be read again on the next build.
        (folder / "constant.h").write_text("#pragma once\nconstexpr int OFFSET = 5;\n", encoding="utf-8")
        self.window.run_code()
        wait_for(lambda: self.window.core.active_job is None, seconds=45)
        self.assertEqual(results[-1]["status"], "ok", results[-1])
        self.assertEqual(self.window.output.toPlainText().strip(), "42")
        (folder / "constant.h").write_text("#pragma once\nconstexpr int OFFSET = 0;\n", encoding="utf-8")
        self.load()
        self.assertTrue(self.window.submit_code())
        wait_for(lambda: self.window.core.active_job is None, seconds=45)
        self.assertEqual(self.window.problem_widget.result["verdict"], "AC", self.window.problem_widget.result)
        self.assertEqual(self.window.problem_widget.result["passed"], 2)
        self.assertTrue((folder / "solution.cpp").read_text(encoding="utf-8").startswith("#error"))

    def test_cpp_local_headers_debug(self):
        self.local_header_source()
        self.window.input_box.setPlainText("42\n")
        self.window.editor.toggle_breakpoint(5)
        results, stops = [], []
        def capture(event, result):
            if event == "finished":
                results.append(result)
            elif event == "debug" and result.get("kind") == "stopped":
                stops.append(result)
        self.window.core.job_event.connect(capture)
        self.window.run_code(debug=True)
        for _ in range(5):
            wait_for(lambda: self.window.debug_paused or self.window.core.active_job is None, seconds=45)
            if self.window.core.active_job is None:
                break
            self.window.debug_control("continue")
        wait_for(lambda: self.window.core.active_job is None, seconds=15)
        self.assertEqual(results[-1]["status"], "ok", results[-1])
        self.assertTrue(any(stop.get("line") == 5 for stop in stops), stops)
        self.assertEqual(self.window.output.toPlainText().strip(), "42")

    def test_untitled_cpp_does_not_use_another_tabs_headers(self):
        self.local_header_source()
        source = self.window.editor.toPlainText()
        self.window.new_document()
        self.window.editor.setPlainText(source)
        self.window.editor.set_language("cpp")
        results = []
        self.window.core.job_event.connect(lambda event, result: results.append(result) if event == "finished" else None)
        self.window.run_code()
        wait_for(lambda: self.window.core.active_job is None, seconds=45)
        self.assertEqual(results[-1]["status"], "compile_error", results[-1])

    def test_read_markdown_submit_unsaved_and_mark_stale(self):
        self.load()
        panel = self.window.problem_widget
        self.assertIn("Đề kiểm tra", panel.statement.toPlainText())
        self.assertIn("Input", panel.samples.toPlainText())
        self.assertTrue(self.window.submit_action.isEnabled())
        self.window.editor.set_language("python")
        source = "import time\ntime.sleep(.12)\nprint(input())\n"
        self.window.editor.setPlainText(source)
        self.window.submit_action.trigger()
        self.assertFalse(self.window.run_action.isEnabled())
        self.assertFalse(self.window.open_problem_action.isEnabled())
        self.assertFalse(self.window.editor.isReadOnly())
        self.window.editor.insertPlainText("# modified after submit\n")
        heartbeat = []
        timer = QTimer()
        timer.setInterval(10)
        timer.timeout.connect(lambda: heartbeat.append(1))
        timer.start()
        wait_for(lambda: self.window.core.active_job is None)
        timer.stop()
        self.assertGreater(len(heartbeat), 5)
        self.assertEqual(panel.result["verdict"], "AC")
        self.assertEqual(panel.result["source_hash"], hashlib.sha256(source.encode()).hexdigest())
        self.assertTrue(panel.stale)
        self.assertIn("Mã đã thay đổi", panel.summary.text())
        panel.table.setCurrentIndex(panel.model.index(0, 0)); panel.show_detail()
        self.assertIn("Thực tế", panel.detail.toPlainText())
        panel.table.setCurrentIndex(panel.model.index(1, 0)); panel.show_detail()
        self.assertNotIn("12345", panel.detail.toPlainText())
        self.assertIn("Test ẩn", panel.detail.toPlainText())

    def test_open_sample_solution_copy_and_public_json(self):
        self.load(SAMPLE)
        self.assertEqual(self.window.problem["id"], "DZERO27")
        dialog = SolutionDialog(self.window.problem, self.window.preferences, self.window)
        dialog.use_solution.connect(self.window.open_template)
        first = self.window.editor
        first.setPlainText("keep current code")
        dialog.open_solution()
        self.assertEqual(first.toPlainText(), "keep current code")
        self.assertEqual(self.window.editor.language, "cpp")
        self.assertIn("n /= 5", self.window.editor.toPlainText())
        copied = self.root / "copy.json"
        self.assertTrue(self.window.save_problem_copy(path=copied))
        self.assertEqual(copied.read_bytes(), SAMPLE.read_bytes())
        public = self.root / "public.json"
        self.assertTrue(self.window.save_problem_copy(export_public=True, path=public))
        document = json.loads(public.read_text(encoding="utf-8"))
        self.assertEqual(document["solutions"], [])
        self.load(public)
        self.assertFalse(self.window.submit_action.isEnabled())
        dialog.deleteLater()

    def test_load_error_preserves_current_problem(self):
        self.load()
        self.assertTrue(self.window.open_problem(self.root / "missing.json"))
        wait_for(lambda: self.window.core.pending_problem is None)
        self.assertEqual(self.window.problem["id"], "echo")
        self.assertIn("Không mở được đề", self.window.problem_widget.message.text())
        self.assertTrue(self.window.run_action.isEnabled())

    def test_cancel_in_ui_and_keep_unrun_tests(self):
        self.load()
        self.window.editor.set_language("python")
        self.window.editor.setPlainText("import time\ntime.sleep(5)\nprint(input())")
        self.assertTrue(self.window.submit_code())
        wait_for(lambda: any(row["verdict"] == "RUNNING" for row in self.window.problem_widget.model.rows))
        self.window.stop_action.trigger()
        wait_for(lambda: self.window.core.active_job is None)
        self.assertEqual(self.window.problem_widget.result["status"], "cancelled")
        self.assertNotIn("AC", [row["verdict"] for row in self.window.problem_widget.model.rows])

    def test_markdown_html_resources_and_private_display_are_blocked(self):
        view = MarkdownView()
        view.show_markdown("# Tiếng Việt\n\n<script>bad()</script>\n\n![local](file:///C:/Windows/secret.png)")
        self.assertFalse(view.openLinks())
        self.assertFalse(view.openExternalLinks())
        self.assertIsNone(view.loadResource(QTextDocument.ResourceType.ImageResource, "https://example.invalid/image"))
        model = JudgeModel()
        model.reset_tests([dict(id="x", visibility="private")])
        model.update_test(dict(id="x", verdict="WA", actual_preview="private output", stderr_preview="secret", input="hidden"))
        for key in ("actual_preview", "stderr_preview", "input"):
            self.assertNotIn(key, model.rows[0])
        view.deleteLater()

    def test_reader_opens_at_top_and_navigates_headings_without_duplicate_title(self):
        self.load(SAMPLE)
        APP.processEvents()
        panel = self.window.problem_widget
        reader = panel.statement
        self.assertEqual(reader.verticalScrollBar().value(), 0)
        self.assertEqual(reader.textCursor().position(), 0)
        self.assertNotIn(self.window.problem["title"], reader.toPlainText())
        self.assertEqual(panel.reader_page.jump.currentIndex(), 0)
        headings = reader.headings
        index = next(i for i, heading in enumerate(headings) if heading["title"] == "Input")
        panel.reader_page.jump.setCurrentIndex(index + 1)
        panel.reader_page.jump.activated.emit(index + 1)
        self.assertEqual(reader.textCursor().block().text(), "Input")
        self.assertGreater(reader.verticalScrollBar().value(), 0)
        original = self.window.problem["statement_md"]
        size = reader.text_size
        panel.reader_page.larger.click()
        self.assertEqual(reader.text_size, size + 1)
        first = reader.document().begin()
        cursor = reader.textCursor()
        cursor.setPosition(first.position())
        cursor.movePosition(cursor.MoveOperation.NextCharacter, cursor.MoveMode.KeepAnchor)
        self.assertEqual(cursor.charFormat().fontPointSize(), size + 1)
        self.assertEqual(self.window.problem["statement_md"], original)

    def test_sample_copy_preserves_whitespace_and_use_input_does_not_run(self):
        package = fixture()
        package["tests"][0]["input"] = "\t2  \r\n"
        write_package(self.path, package)
        self.load()
        samples = self.window.problem_widget.samples
        self.assertEqual(len(samples.cards), 1)
        card = samples.cards[0]
        card.input.copy_button.click()
        self.assertEqual(APP.clipboard().text(), "\t2  \r\n")
        self.assertEqual(card.input.copy_button.text(), "Đã chép")
        card.output.copy_button.click()
        self.assertEqual(APP.clipboard().text(), "2\n")
        card.use_button.click()
        self.assertEqual(self.window.input_box.toPlainText(), "\t2  \n")
        self.assertTrue(self.window.input_box.isVisible())
        self.assertFalse(self.window.output.isVisible())
        self.assertIsNone(self.window.core.active_job)
        self.assertNotIn("12345", samples.toPlainText())

    def test_truncated_samples_cannot_copy_or_use_partial_input(self):
        package = fixture()
        package["tests"][0]["input"] = "x" * 5000
        write_package(self.path, package)
        self.load()
        card = self.window.problem_widget.samples.cards[0]
        self.assertFalse(card.input.copy_button.isEnabled())
        self.assertFalse(card.use_button.isEnabled())
        APP.clipboard().setText("keep clipboard")
        card.input.copy_button.click()
        self.assertEqual(APP.clipboard().text(), "keep clipboard")

    def test_reader_and_samples_adapt_to_narrow_and_wide_windows(self):
        self.load(SAMPLE)
        panel = self.window.problem_widget
        dock = self.window.panels["statement"]
        if not dock.isFloating():
            dock.setFloating(True)
        dock.show()
        dock.resize(540, 740)
        panel.tabs.setCurrentIndex(1)
        APP.processEvents()
        self.assertLessEqual(panel.width(), 560)
        card = panel.samples.cards[0]
        self.assertGreater(card.output.geometry().top(), card.input.geometry().top())
        self.assertEqual(panel.samples.horizontalScrollBar().maximum(), 0)
        self.assertTrue(panel.submit_button.isVisible())
        dock.resize(1120, 850)
        panel.tabs.setCurrentIndex(0)
        APP.processEvents()
        self.assertFalse(panel.reader_page.sidebar.isVisible())
        self.assertTrue(panel.reader_page.jump.isVisible())
        self.assertIsNone(panel.findChild(type(panel.open_button), "readerFocusButton"))
        QTest.keyClick(panel.statement, Qt.Key.Key_F11)
        APP.processEvents()
        self.assertTrue(dock.isMaximized())
        panel.statement.setFocus()
        QTest.keyClick(panel.statement, Qt.Key.Key_Escape)
        APP.processEvents()
        self.assertFalse(dock.isMaximized())

    def test_reader_notices_do_not_reserve_empty_space(self):
        self.load()
        message = self.window.problem_widget.message
        self.assertTrue(message.isHidden())
        message.setText("Kiểm tra thông báo")
        self.assertFalse(message.isHidden())
        message.clear()
        self.assertTrue(message.isHidden())

    def test_submit_shortcut_works_with_focus_in_floating_reader(self):
        self.load()
        self.window.editor.set_language("python")
        self.window.editor.setPlainText("print(input())")
        self.window.panels["statement"].activateWindow()
        self.window.problem_widget.statement.setFocus()
        APP.processEvents()
        QTest.keyClick(self.window.problem_widget.statement, Qt.Key.Key_Return,
                       Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
        wait_for(lambda: self.window.core.active_job is not None, seconds=2)
        wait_for(lambda: self.window.core.active_job is None)
        self.assertEqual(self.window.problem_widget.result["verdict"], "AC")


if __name__ == "__main__":
    if not CORE.is_file():
        raise SystemExit("Build the M2 core first: dev.cmd build")
    result = unittest.main(verbosity=2, exit=False).result
    sys.exit(0 if result.wasSuccessful() and not SLOT_ERRORS else 1)
