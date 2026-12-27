"""Unit tests for durable LAN exam drafts and submission outbox."""
from pathlib import Path
import sys
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from apps.desktop.exam_drafts import Drafts


class ExamDraftsTests(unittest.TestCase):
    def _session(self, exam_id="exam-1", sid="sv001", pin="aabbcc", token="tok-1", host="127.0.0.1", port=9000):
        return {
            "exam_id": exam_id,
            "sid": sid,
            "pin": pin,
            "token": token,
            "host": host,
            "port": port,
            "name": "Nguyen Van A",
            "title": "Test Contest",
        }

    def test_save_load_persistence_and_revision_increment(self):
        with tempfile.TemporaryDirectory(prefix="exam-drafts-") as tmp:
            root = Path(tmp)
            drafts = Drafts(root, self._session())
            self.assertEqual(drafts.load(), [])
            rev1 = drafts.save("P1", "cpp", "int main(){}", cursor=5, stdin="1 2\n")
            rev2 = drafts.save("P1", "python", "print(1)", cursor=8, stdin="3\n")
            rev_p2 = drafts.save("P2", "cpp", "")
            self.assertEqual((rev1, rev2, rev_p2), (1, 2, 1))
            drafts.close()

            reopened = Drafts(root, self._session(token="tok-new", host="10.0.0.2", port=9999))
            try:
                loaded = reopened.load()
                self.assertEqual(
                    loaded,
                    [
                        {
                            "problem_id": "P1",
                            "language": "python",
                            "source": "print(1)",
                            "revision": 2,
                            "cursor": 8,
                            "stdin": "3\n",
                        },
                        {
                            "problem_id": "P2",
                            "language": "cpp",
                            "source": "",
                            "revision": 1,
                            "cursor": 0,
                            "stdin": "",
                        },
                    ],
                )
            finally:
                reopened.close()

    def test_merge_imports_only_newer_and_preserves_local_cursor_stdin(self):
        with tempfile.TemporaryDirectory(prefix="exam-drafts-") as tmp:
            drafts = Drafts(Path(tmp), self._session())
            try:
                drafts.save("P1", "cpp", "local-v1", cursor=12, stdin="abc")
                drafts.save("P1", "cpp", "local-v2", cursor=20, stdin="xyz")
                drafts.merge(
                    [
                        {"problem_id": "P1", "language": "python", "source": "stale", "revision": 2},
                        {"problem_id": "P1", "language": "python", "source": "remote-v1", "revision": 1},
                        {"problem_id": "P2", "language": "cpp", "source": "remote-p2", "revision": 5},
                    ]
                )
                by_id = {d["problem_id"]: d for d in drafts.load()}
                self.assertEqual(by_id["P1"]["source"], "local-v2")
                self.assertEqual(by_id["P1"]["revision"], 2)
                self.assertEqual(by_id["P2"]["source"], "remote-p2")
                self.assertEqual(by_id["P2"]["revision"], 5)

                drafts.merge(
                    [{"problem_id": "P1", "language": "python", "source": "remote-v7", "revision": 7}]
                )
                by_id = {d["problem_id"]: d for d in drafts.load()}
                self.assertEqual(by_id["P1"]["source"], "remote-v7")
                self.assertEqual(by_id["P1"]["language"], "python")
                self.assertEqual(by_id["P1"]["revision"], 7)
                self.assertEqual(by_id["P1"]["cursor"], 20)
                self.assertEqual(by_id["P1"]["stdin"], "xyz")

                next_rev = drafts.save("P1", "python", "local-after-merge")
                self.assertEqual(next_rev, 8)
            finally:
                drafts.close()

    def test_outbox_ack_and_receipts_include_problem_id_and_language(self):
        with tempfile.TemporaryDirectory(prefix="exam-drafts-") as tmp:
            root = Path(tmp)
            drafts = Drafts(root, self._session())
            sid1 = drafts.enqueue("P1", "cpp", "int main(){return 0;}")
            sid2 = drafts.enqueue("P2", "python", "print(42)")
            self.assertEqual(len(sid1), 32)
            self.assertNotEqual(sid1, sid2)
            self.assertEqual(
                drafts.pending(),
                [
                    {"problem_id": "P1", "language": "cpp", "source": "int main(){return 0;}", "submission_id": sid1},
                    {"problem_id": "P2", "language": "python", "source": "print(42)", "submission_id": sid2},
                ],
            )
            drafts.ack({"submission_id": sid1, "status": "accepted", "received": 1700000001})
            drafts.close()

            reopened = Drafts(root, self._session())
            try:
                self.assertEqual(
                    reopened.pending(),
                    [{"problem_id": "P2", "language": "python", "source": "print(42)", "submission_id": sid2}],
                )
                self.assertEqual(
                    reopened.receipts(),
                    [
                        {
                            "submission_id": sid1,
                            "problem_id": "P1",
                            "language": "cpp",
                            "status": "accepted",
                            "received": 1700000001,
                        }
                    ],
                )
                # Ack is idempotent.
                reopened.ack({"submission_id": sid1, "status": "accepted", "received": 1700000001})
                self.assertEqual(len(reopened.receipts()), 1)
                with self.assertRaises(ValueError):
                    reopened.ack({"submission_id": "unknown", "status": "accepted", "received": 1700000002})
            finally:
                reopened.close()

    def test_sessions_are_isolated(self):
        with tempfile.TemporaryDirectory(prefix="exam-drafts-") as tmp:
            root = Path(tmp)
            a = Drafts(root, self._session(exam_id="exam-1", sid="sv001", pin="pin1"))
            b = Drafts(root, self._session(exam_id="exam-1", sid="sv002", pin="pin1"))
            c = Drafts(root, self._session(exam_id="exam-2", sid="sv001", pin="pin1"))
            d = Drafts(root, self._session(exam_id="exam-1", sid="sv001", pin="pin2"))
            try:
                a.save("P1", "cpp", "A")
                sub_a = a.enqueue("P1", "cpp", "A")
                b.save("P1", "python", "B")
                c.save("P1", "cpp", "C")
                d.save("P1", "cpp", "D")

                self.assertEqual(a.load()[0]["source"], "A")
                self.assertEqual(b.load()[0]["source"], "B")
                self.assertEqual(c.load()[0]["source"], "C")
                self.assertEqual(d.load()[0]["source"], "D")
                self.assertEqual(len(a.pending()), 1)
                self.assertEqual(b.pending(), [])
                self.assertEqual(c.pending(), [])
                self.assertEqual(d.pending(), [])
                with self.assertRaises(ValueError):
                    b.ack({"submission_id": sub_a, "status": "accepted", "received": 1})
            finally:
                a.close()
                b.close()
                c.close()
                d.close()

    def test_validation_and_closed_guard(self):
        with tempfile.TemporaryDirectory(prefix="exam-drafts-") as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                Drafts(root, {"exam_id": "", "sid": "sv001"})
            with self.assertRaises(ValueError):
                Drafts(root, {"exam_id": "exam-1", "sid": ""})
            drafts = Drafts(root, self._session(exam_id="../evil", sid="sv/001"))
            self.assertEqual(drafts.db_path.parent, root)
            with self.assertRaises(ValueError):
                drafts.save("P1", "cpp", "x", cursor=-1)
            with self.assertRaises(ValueError):
                drafts.save("P1", "cpp", "x", cursor=True)
            with self.assertRaises(ValueError):
                drafts.merge([{"problem_id": "P1", "language": "cpp", "source": "x", "revision": -1}])
            drafts.close()
            drafts.close()
            with self.assertRaises(ValueError):
                drafts.load()

    def test_thread_safety(self):
        with tempfile.TemporaryDirectory(prefix="exam-drafts-") as tmp:
            drafts = Drafts(Path(tmp), self._session())
            errors = []

            def worker(idx):
                try:
                    for j in range(15):
                        drafts.save("P1", "cpp", f"{idx}-{j}")
                        sub_id = drafts.enqueue("P1", "cpp", f"{idx}-{j}")
                        drafts.ack({"submission_id": sub_id, "status": "accepted", "received": 100 + j})
                except Exception as exc:  # pragma: no cover
                    errors.append(exc)

            try:
                threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
                self.assertEqual(errors, [])
                self.assertEqual(drafts.load()[0]["revision"], 60)
                self.assertEqual(drafts.pending(), [])
                self.assertEqual(len(drafts.receipts()), 60)
            finally:
                drafts.close()


if __name__ == "__main__":
    unittest.main()
