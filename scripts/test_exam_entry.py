"""Check the role gate and join a real local exam without touching user settings."""
import os
import secrets
import sys
import tempfile
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from apps.desktop import exam_entry as entry
from apps.desktop.exam_content import prepare, sample_path, judge
from apps.desktop.exam_net import ExamServer, call, SessionRevoked
from apps.desktop.exam_store import ExamStore
from apps.desktop.main import default_core_path

APP = QApplication.instance() or QApplication([])


class ExamEntryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.core = Path(os.getenv("MAGIDE_TEST_CORE") or default_core_path())

    def test_provision_and_login(self):
        w = QWidget()
        w.core_path, w.tools = self.core, {}
        password = secrets.token_hex(18) + "Aa0!"
        with patch.object(entry, "exam_root", return_value=self.root), \
                patch.object(entry, "teacher_allowed", return_value=False) as allowed, \
                patch.object(entry.QMessageBox, "warning") as warning, \
                patch.object(entry.QInputDialog, "getText") as ask, \
                patch("apps.desktop.exam_teacher.TeacherDialog") as teacher:
            entry.open_teacher(w)
            ask.assert_not_called()
            teacher.assert_not_called()
            allowed.return_value = True
            ask.return_value = (password, True)
            entry.open_teacher(w)
            self.assertEqual(ask.call_count, 2)
            teacher.assert_called_once()
            ask.return_value = ("wrong", True)
            entry.open_teacher(w)
            teacher.assert_called_once()
            self.assertEqual(warning.call_count, 2)
            ask.return_value = (password, True)
            entry.open_teacher(w)
            self.assertEqual(teacher.call_count, 2)

    def test_sample_submission_and_recovery(self):
        title, seconds, problems, packages = prepare(sample_path(), self.core)
        store = ExamStore(self.root)
        self.addCleanup(store.close)
        store.authenticate(secrets.token_hex(20) + "Aa0!")
        roster = {f"S{i:02d}": f"Student {i}" for i in range(40)}
        codes = store.create(title, seconds, problems, roster)
        server = ExamServer(store, self.root)
        port = server.start("127.0.0.1", 0)
        self.addCleanup(server.stop)
        address = ("127.0.0.1", port, server.pin)
        dialog = entry.JoinDialog()
        dialog.address.setText(f"127.0.0.1:{port}#{server.pin}")
        dialog.sid.setText("S00")
        dialog.code.setText(codes["S00"])
        dialog.show()
        dialog.join.click()
        deadline = time.monotonic() + 10
        while dialog.worker and time.monotonic() < deadline:
            QTest.qWait(20)
        self.assertTrue(dialog.session, dialog.message.text())
        entry.save_session(self.root, dialog.session)
        token = entry.load_session(self.root)["token"]
        self.assertEqual(dialog.session["token"], token)
        store.control("start")
        self.assertEqual(call(*address, "manifest", token)["problems"], problems)
        tokens = [token] + [store.handle("join", "", dict(sid=sid, code=codes[sid]))["token"]
                            for sid in list(roster)[1:]]
        source = "print(sum(map(int,input().split())))"
        def submit(t):
            return call(*address, "submit", t, dict(problem_id="SUM2", language="python",
                        source=source, submission_id=uuid.uuid4().hex))
        with ThreadPoolExecutor(max_workers=40) as pool:
            receipts = list(pool.map(submit, tokens))
        self.assertEqual(len(store.submissions()), 40)
        result = judge(packages["SUM2"], self.core, "python", source, {"python": sys.executable})
        store.grade(receipts[0]["submission_id"], *result)
        self.assertEqual(call(*address, "history", token)["submissions"][0]["score"], 100)
        self.assertIsNone(call(*address, "history", tokens[1])["submissions"][0]["score"])
        store.control("release", "S00")
        self.assertFalse(call(*address, "state", tokens[1])["can_exit"])
        call(*address, "exit", token)
        with self.assertRaises(SessionRevoked):
            call(*address, "state", token)
        entry.clear_session(self.root)
        self.assertIsNone(entry.load_session(self.root))


if __name__ == "__main__":
    unittest.main()
