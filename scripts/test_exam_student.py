"""Exercise the real student window with a temporary local TLS teacher."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox
from apps.desktop.exam_student import StudentWindow
from apps.desktop.exam_drafts import Drafts
from apps.desktop.exam_store import ExamStore
from apps.desktop.exam_net import ExamServer, call
from apps.desktop.main import default_core_path
from apps.desktop.theme import apply_theme

APP = QApplication.instance() or QApplication([])
APP.setStyle("Fusion")
apply_theme(APP, "dark")


class StudentTests(unittest.TestCase):
    def wait(self, predicate):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            QTest.qWait(15)
            if predicate():
                return
        self.fail(self.w.statusBar().currentMessage() + " " + self.w._run_panel.status_label.text())

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.store = ExamStore(root)
        self.addCleanup(self.store.close)
        self.store.authenticate("Q8!test-Teacher-2026")
        problems = [dict(id=p, title="Tổng", languages=["python", "cpp"], statement_md="In tổng hai số.",
                         tests=[dict(input="1 2", answer="3")]) for p in ("SUM", "SUM2")]
        code = self.store.create("Thi thử", 120, problems, {"01": "Học sinh"})["01"]
        self.server = ExamServer(self.store, root)
        self.addCleanup(self.server.stop)
        host = "127.0.0.1"
        self.port = self.server.start(host, 0)
        session = call(host, self.port, self.server.pin, "join", data=dict(sid="01", code=code))
        session.update(host=host, port=self.port, pin=self.server.pin)
        self.w = StudentWindow(root/"client", default_core_path(), {"python":sys.executable}, session)
        self.addCleanup(self.cleanup_window)
        self.w.resize(1100, 660)
        self.w.show()
        self.wait(lambda: self.w._server_remaining is not None)

    def cleanup_window(self):
        self.w._exit_verified = True
        self.w.close()
        self.w.deleteLater()
        APP.processEvents()

    def start_exam(self):
        self.store.control("start")
        self.w._poll_state()
        self.wait(lambda: self.w._current_pid == "SUM")
        self.assertEqual(self.w._examples_page.tests[0]["answer"], "3")
        self.w._examples_page.cards[0].use_button.click()
        self.assertEqual(self.w._run_panel.stdin(), "1 2")

    def test_session_revoked(self):
        self.start_exam()
        w = self.w
        w._editor.setPlainText("print(123)")
        w._handle_net_error("state", PermissionError("wrong certificate"))
        self.assertFalse(w._may_leave())
        self.store.control("reissue", sid="01")
        w._poll_state()
        self.wait(w._may_leave)
        self.assertTrue(w._editor.isReadOnly())
        w._request_exit()
        self.wait(lambda: not w.isVisible())
        self.assertFalse(w.retry_on_restart)
        with Drafts(w.root, w.session) as db:
            self.assertEqual(db.load()[0]["source"], "print(123)")

    def test_offline_reopen(self):
        self.start_exam()
        old = self.w
        old._editor.setPlainText("print(789)")
        self.wait(lambda: old._local_drafts.get("SUM", {}).get("source") == "print(789)")
        self.server.stop()
        self.cleanup_window()
        self.w = StudentWindow(old.root, default_core_path(), {"python": sys.executable}, old.session)
        self.w.showMaximized()
        self.wait(lambda: self.w._current_pid == "SUM")
        self.assertEqual(self.w._editor.toPlainText(), "print(789)")
        self.assertFalse(self.w._online)
        self.assertFalse(self.w._may_leave())

    def test_offline_expiry(self):
        self.start_exam()
        w = self.w
        self.server.stop()
        w._editor.setPlainText("print(456)")
        w._submit_current()
        self.wait(lambda: not w._online)
        w._server_remaining = 0
        w._on_tick()
        self.assertFalse(w._submit_btn.isEnabled())
        self.assertTrue(w._editor.isReadOnly())
        w._request_exit()
        self.wait(lambda: not w.isVisible())
        self.assertTrue(w.retry_on_restart)
        with Drafts(w.root, w.session) as db:
            self.assertTrue(db.expired())
            self.assertEqual(db.pending()[0]["source"], "print(456)")

    def test_window(self):
        w = self.w
        with patch.object(QMessageBox, "information"):
            self.assertFalse(w.close())
        self.start_exam()
        if os.getenv("EXAM_CAPTURE"):
            w.grab().save("build/exam-student.png")
        w._editor.setPlainText("print(sum(map(int,input().split())))")
        w._run_panel.set_stdin("1 2")
        w._run_code()
        self.wait(lambda: "3" in w._run_panel.output_edit.toPlainText())
        w._problem_list.setCurrentRow(1)
        w._problem_list.setCurrentRow(0)
        self.assertIn("print", w._editor.toPlainText())
        self.store.control("pause")
        w._poll_state()
        self.wait(lambda: w._exam_status == "paused")
        self.assertTrue(w._editor.isReadOnly())
        self.store.control("resume")
        w._poll_state()
        self.wait(lambda: not w._editor.isReadOnly())
        self.server.stop()
        w._submit_current()
        self.wait(lambda: not w._online)
        self.assertTrue(w._drafts.pending())
        self.server.start("127.0.0.1", self.port)
        w._manual_sync()
        self.wait(lambda: not w._drafts.pending())
        self.assertEqual(self.store.submissions()[0]["source"], w._editor.toPlainText())
        w._history_timer.stop()
        self.store.grade(self.store.submissions()[0]["submission_id"], 100, "AC")
        self.wait(lambda: any(s.get("score") == 100 for s in w._server_history))
        self.assertEqual(w._history_table.item(0, 5).text(), "AC")
        self.store.control("finish")
        w._poll_state()
        self.wait(lambda: w._exam_status == "finished")
        self.assertTrue(w._editor.isReadOnly())
        w._request_exit()
        self.wait(lambda: not w.isVisible())

if __name__ == "__main__":
    unittest.main()
