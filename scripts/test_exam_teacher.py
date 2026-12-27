"""Teacher dialog, real sample, localhost transport and explicit grading."""
import os
import sys
import tempfile
import unittest
import uuid
import zipfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication, QMessageBox, QFileDialog
from PySide6.QtTest import QTest
from apps.desktop.exam_teacher import TeacherDialog
from apps.desktop.exam_net import call
from apps.desktop.main import default_core_path
from apps.desktop.theme import apply_theme

APP = QApplication.instance() or QApplication([])


class TeacherTests(unittest.TestCase):
    def test_teacher_session(self):
        apply_theme(APP, "dark")
        with tempfile.TemporaryDirectory() as tmp, patch.object(QMessageBox, "critical") as critical, \
                patch.object(QMessageBox, "warning", return_value=QMessageBox.Cancel) as warning:
            root = Path(tmp)
            d = TeacherDialog(root, default_core_path(), {"python": sys.executable})
            try:
                d.show()
                d.edit_host.setText("127.0.0.1")
                d.spin_port.setValue(0)
                d.edit_roster.setPlainText("001,Alice\n002,Bob")
                d._load_sample_package()
                for _ in range(900):
                    if not d._busy_tags:
                        break
                    QTest.qWait(50)
                self.assertEqual(len(d._prepared_problems), 3, warning.call_args)
                d._create_exam()
                critical.assert_not_called()
                self.assertEqual(set(d._codes), {"001", "002"})
                self.assertEqual(d.table_students.columnCount(), 5)
                target = ("127.0.0.1", d._server_port, d.server.pin)
                token = call(*target, "join", data={"sid":"001","code":d._codes["001"]})["token"]
                d.btn_start.click()
                self.assertEqual(call(*target, "state", token)["status"], "running")
                sub_id = uuid.uuid4().hex
                pid = d._prepared_problems[0]["id"]
                source = "print('Hello')\n"
                call(*target, "submit", token, dict(problem_id=pid, source=source,
                     language="python", submission_id=sub_id))
                d.refresh_data()
                d.tabs.setCurrentIndex(2)
                d.table_subs.selectRow(0)
                self.assertEqual(d.edit_source_view.toPlainText(), source)
                d.btn_run_judge.click()
                warning.assert_called_once()
                self.assertFalse(d._busy_tags)
                self.assertIsNone(d.store.submissions()[0]["score"])
                d.spin_score.setValue(89)
                d.btn_save_grade.click()
                self.assertEqual(d.store.submissions()[0]["score"], 89)
                d.edit_sub_filter.setText("unmatched")
                self.assertIsNone(d._selected_submission())
                self.assertFalse(d.btn_run_judge.isEnabled())
                dest = root / "submissions.zip"
                with patch.object(QFileDialog,"getSaveFileName",return_value=(str(dest), "")):
                    d._export_sources()
                with zipfile.ZipFile(dest) as archive:
                    self.assertEqual(archive.read(f"001/{pid}/{sub_id}.py"), source.encode())
                other = call(*target, "join", data={"sid":"002","code":d._codes["002"]})["token"]
                def submit(student):
                    return call(*target, "submit", student, dict(problem_id="SUM2",
                        source="print(sum(map(int,input().split())))", language="python",
                        submission_id=uuid.uuid4().hex))

                def wait_batch():
                    for _ in range(600):
                        QTest.qWait(50)
                        if not d._judge_total:
                            return
                    self.fail("Grading queue timed out")

                submit(token)
                submit(other)
                warning.return_value = QMessageBox.Yes
                # Once job 2 starts, job 1 must already be visible over TLS.
                with patch.object(d, "_next_judge", wraps=d._next_judge) as advance:
                    d.btn_judge_all.click()
                    for _ in range(400):
                        if advance.call_count >= 2:
                            break
                        QTest.qWait(50)
                    self.assertEqual(advance.call_count, 2)
                    scores = [s["score"] for student in (token, other)
                              for s in call(*target, "history", student)["submissions"]]
                    self.assertCountEqual(scores, [89, 100, None])
                wait_batch()
                self.assertEqual(d.btn_judge_all.text(), "Chấm tất cả")
                self.assertEqual(sorted(s["score"] for s in d.store.submissions()), [89, 100, 100])
                for student in (token, other):
                    state = call(*target, "state", student, {"grade_version": ""})
                    self.assertIn(100, [s["score"] for s in state["submissions"]])
                    self.assertNotIn("submissions", call(*target, "state", student,
                                                         {"grade_version": state["grade_version"]}))
                submit(token)
                submit(other)
                with patch("apps.desktop.exam_content.judge", return_value=(71, "WA")) as judge:
                    d.btn_judge_all.click()
                    d.btn_judge_all.click()
                    wait_batch()
                    self.assertEqual(judge.call_count, 1)
                submit(other)
                with patch("apps.desktop.exam_content.judge", side_effect=[OSError("test"), (50, "WA")]):
                    d.btn_judge_all.click()
                    wait_batch()
                self.assertEqual(len(d._judge_errors), 1)
                self.assertEqual(sum(s["score"] is None for s in d.store.submissions()), 1)
                self.assertIn(50, [s["score"] for s in d.store.submissions()])
                APP.processEvents()
                self.assertLessEqual(d.width(), 1366)
                self.assertLessEqual(d.height(), 730)
            finally:
                d._shutdown()
                d.close()
                d.deleteLater()
                APP.processEvents()

if __name__ == "__main__":
    unittest.main()
