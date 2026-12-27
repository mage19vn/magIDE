"""Real LAN exam integration tests over TLS using ExamStore and ExamServer."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.desktop.exam_net import ExamServer, call
from apps.desktop.exam_store import ExamStore

STRONG_PASSWORD = "MagIDE!GiaoVien#2026"
ALT_STRONG_PASSWORD = "MagIDE!BackupKey#9876"


def sample_problems():
    return [
        {
            "id": "sum-ab",
            "title": "Tổng hai số",
            "statement_md": "Cho hai số nguyên a, b. In ra a + b.",
            "languages": ["python", "cpp"],
            "tests": [{"input": "2 3\n", "output": "5\n"}],
        },
        {
            "id": "max-arr",
            "title": "Giá trị lớn nhất",
            "statement_md": "Tìm phần tử lớn nhất trong dãy số.",
            "languages": ["python"],
            "tests": [{"input": "3\n1 9 4\n", "output": "9\n"}],
        },
    ]


def sample_roster():
    return {
        "SV01": "Nguyễn Văn An",
        "SV02": "Trần Thị Bình",
    }


def extract_code(result, sid):
    if isinstance(result, str):
        return result
    if isinstance(result, dict):
        if isinstance(result.get("code"), str):
            return result["code"]
        if isinstance(result.get(sid), str):
            return result[sid]
    raise AssertionError(f"Unexpected reissue result for {sid}: {result!r}")


def student_map(dashboard):
    return {row["sid"]: row for row in dashboard["students"]}


def find_submission(rows, submission_id):
    for row in rows:
        if row["submission_id"] == submission_id:
            return row
    raise AssertionError(f"Submission {submission_id} not found in {rows!r}")


class ExamLanIntegrationTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="exam-lan-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _start_server(self, store, root=None):
        server = ExamServer(store, root or self.root)
        port = server.start("127.0.0.1", 0)
        self.addCleanup(server.stop)
        self.assertIsInstance(port, int)
        self.assertGreater(port, 0)
        self.assertIsInstance(server.pin, str)
        self.assertEqual(len(server.pin), 64)
        int(server.pin, 16)
        return server, port

    def _new_initialized_exam(
        self,
        title="Kiểm tra giữa kỳ",
        seconds=120,
        problems=None,
        roster=None,
        start=False,
    ):
        store = ExamStore(self.root)
        self.addCleanup(store.close)
        self.assertFalse(store.initialized())
        self.assertTrue(store.authenticate(STRONG_PASSWORD))
        self.assertTrue(store.initialized())
        codes = store.create(
            title,
            seconds,
            problems if problems is not None else sample_problems(),
            roster if roster is not None else sample_roster(),
        )
        if start:
            store.control("start")
        server, port = self._start_server(store)
        return store, server, port, codes

    def _join(self, port, pin, sid, code):
        return call(
            "127.0.0.1",
            port,
            pin,
            "join",
            data={"sid": sid, "code": code},
        )

    def test_package_write_failure_preserves_previous_exam(self):
        store, *_ = self._new_initialized_exam(start=True)
        store.control("finish")
        previous = store.dashboard()["exam_id"]

        def fail(exam_id):
            raise OSError("disk full")

        with self.assertRaisesRegex(OSError, "disk full"):
            store.create("Demo", 120, sample_problems(), sample_roster(), save_packages=fail)
        self.assertEqual(store.dashboard()["exam_id"], previous)

    def test_password_setup_rejection_and_verification(self):
        store = ExamStore(self.root)
        self.addCleanup(store.close)
        self.assertFalse(store.initialized())

        for weak in ("", "123456", "abc", "password", "short1!"):
            try:
                accepted = store.authenticate(weak)
            except (ValueError, PermissionError):
                accepted = False
            self.assertFalse(accepted, f"Weak password unexpectedly accepted: {weak!r}")
            self.assertFalse(store.initialized())

        self.assertTrue(store.authenticate(STRONG_PASSWORD))
        self.assertTrue(store.initialized())
        self.assertFalse(store.authenticate(ALT_STRONG_PASSWORD))
        self.assertFalse(store.authenticate(""))
        self.assertTrue(store.authenticate(STRONG_PASSWORD))

        reopened = ExamStore(self.root)
        self.addCleanup(reopened.close)
        self.assertTrue(reopened.initialized())
        self.assertFalse(reopened.authenticate(ALT_STRONG_PASSWORD))
        self.assertTrue(reopened.authenticate(STRONG_PASSWORD))

    def test_lan_flow_and_tls_pin_verification(self):
        store, server, port, codes = self._new_initialized_exam(
            title="Thi LAN thực tế",
            seconds=180,
            start=False,
        )
        pin = server.pin
        wrong_pin = "0" * 64 if pin != "0" * 64 else "f" * 64

        with self.assertRaises(OSError):
            self._join(port, wrong_pin, "SV01", codes["SV01"])

        joined = self._join(port, pin, "SV01", codes["SV01"])
        token = joined["token"]
        self.assertTrue(token)
        self.assertEqual(joined["sid"], "SV01")
        self.assertEqual(joined["name"], "Nguyễn Văn An")
        self.assertEqual(joined["title"], "Thi LAN thực tế")
        exam_id = joined["exam_id"]
        self.assertTrue(exam_id)

        state = call("127.0.0.1", port, pin, "state", token=token, data={})
        self.assertEqual(state["status"], "waiting")
        self.assertEqual(state["exam_id"], exam_id)
        self.assertFalse(state["can_exit"])

        with self.assertRaises((ValueError, PermissionError)):
            call("127.0.0.1", port, pin, "manifest", token=token, data={})
        with self.assertRaises((ValueError, PermissionError)):
            call(
                "127.0.0.1",
                port,
                pin,
                "submit",
                token=token,
                data={
                    "problem_id": "sum-ab",
                    "language": "python",
                    "source": "print(5)\n",
                    "submission_id": uuid.uuid4().hex,
                },
            )
        with self.assertRaises((ValueError, PermissionError)):
            call("127.0.0.1", port, pin, "exit", token=token, data={})

        store.control("start")

        state_running = call("127.0.0.1", port, pin, "state", token=token, data={})
        self.assertEqual(state_running["status"], "running")
        self.assertGreater(state_running["remaining"], 0)
        self.assertFalse(state_running["can_exit"])

        manifest = call("127.0.0.1", port, pin, "manifest", token=token, data={})
        self.assertEqual(len(manifest["problems"]), 2)
        self.assertEqual([p["id"] for p in manifest["problems"]], ["sum-ab", "max-arr"])

        ckpt_res = call(
            "127.0.0.1",
            port,
            pin,
            "checkpoint",
            token=token,
            data={
                "problem_id": "sum-ab",
                "language": "python",
                "source": "a, b = map(int, input().split())\nprint(a + b)\n",
                "revision": 2,
            },
        )
        self.assertIsInstance(ckpt_res, dict)

        # Older revision must not overwrite revision 2.
        try:
            call(
                "127.0.0.1",
                port,
                pin,
                "checkpoint",
                token=token,
                data={
                    "problem_id": "sum-ab",
                    "language": "python",
                    "source": "old draft",
                    "revision": 1,
                },
            )
        except ValueError:
            pass

        restored = call("127.0.0.1", port, pin, "restore", token=token, data={})
        self.assertEqual(len(restored["drafts"]), 1)
        draft = restored["drafts"][0]
        self.assertEqual(draft["problem_id"], "sum-ab")
        self.assertEqual(draft["language"], "python")
        self.assertEqual(draft["revision"], 2)
        self.assertIn("a + b", draft["source"])

        sub_id = uuid.uuid4().hex
        receipt = call(
            "127.0.0.1",
            port,
            pin,
            "submit",
            token=token,
            data={
                "problem_id": "sum-ab",
                "language": "python",
                "source": "a, b = map(int, input().split())\nprint(a + b)\n",
                "submission_id": sub_id,
            },
        )
        self.assertEqual(receipt["submission_id"], sub_id)
        self.assertEqual(receipt["status"], "accepted")
        self.assertGreater(receipt["received"], 0)

        history = call("127.0.0.1", port, pin, "history", token=token, data={})
        self.assertEqual(len(history["submissions"]), 1)
        hrow = history["submissions"][0]
        self.assertEqual(hrow["submission_id"], sub_id)
        self.assertEqual(hrow["problem_id"], "sum-ab")
        self.assertEqual(hrow["status"], "accepted")
        self.assertEqual(hrow["language"], "python")
        self.assertIsNone(hrow["score"])

        dash = store.dashboard()
        self.assertEqual(dash["exam_id"], exam_id)
        self.assertEqual(dash["status"], "running")
        s1 = student_map(dash)["SV01"]
        self.assertGreater(s1["last_seen"], 0)
        self.assertEqual(s1["count"], 1)

        store.control("release")
        state_released = call("127.0.0.1", port, pin, "state", token=token, data={})
        self.assertTrue(state_released["can_exit"])
        exit_res = call("127.0.0.1", port, pin, "exit", token=token, data={})
        self.assertIsInstance(exit_res, dict)

        server.stop()
        with self.assertRaises(OSError):
            call("127.0.0.1", port, pin, "state", token=token, data={})

    def test_roles_no_remote_admin_and_cross_student_isolation(self):
        store, server, port, codes = self._new_initialized_exam(start=True)
        pin = server.pin

        s1_join = self._join(port, pin, "SV01", codes["SV01"])
        s2_join = self._join(port, pin, "SV02", codes["SV02"])
        t1, t2 = s1_join["token"], s2_join["token"]

        for admin_action in (
            "authenticate",
            "create",
            "control",
            "dashboard",
            "submissions",
            "grade",
            "review",
            "unknown_action",
        ):
            with self.assertRaises((PermissionError, ValueError)):
                call(
                    "127.0.0.1",
                    port,
                    pin,
                    admin_action,
                    token=t1,
                    data={"action": "finish"},
                )
            with self.assertRaises((PermissionError, ValueError)):
                store.handle(admin_action, t1, {"action": "finish"})

        for student_action in (
            "state",
            "manifest",
            "checkpoint",
            "restore",
            "submit",
            "history",
            "exit",
        ):
            with self.assertRaises(PermissionError):
                call("127.0.0.1", port, pin, student_action, token="", data={})
            with self.assertRaises(PermissionError):
                call("127.0.0.1", port, pin, student_action, token="bad-token", data={})

        call(
            "127.0.0.1",
            port,
            pin,
            "checkpoint",
            token=t1,
            data={
                "problem_id": "sum-ab",
                "language": "python",
                "source": "secret_sv01",
                "revision": 1,
            },
        )
        sub1 = uuid.uuid4().hex
        call(
            "127.0.0.1",
            port,
            pin,
            "submit",
            token=t1,
            data={
                "problem_id": "sum-ab",
                "language": "python",
                "source": "sv01_code",
                "submission_id": sub1,
            },
        )

        # Student 2 passing sid=SV01 must still only see SV02's own data.
        s2_restore = call(
            "127.0.0.1", port, pin, "restore", token=t2, data={"sid": "SV01"}
        )
        self.assertEqual(s2_restore["drafts"], [])

        s2_history = call(
            "127.0.0.1", port, pin, "history", token=t2, data={"sid": "SV01"}
        )
        self.assertEqual(s2_history["submissions"], [])

        # Student 2 submitting with spoofed sid must record under SV02.
        sub2 = uuid.uuid4().hex
        call(
            "127.0.0.1",
            port,
            pin,
            "submit",
            token=t2,
            data={
                "sid": "SV01",
                "problem_id": "sum-ab",
                "language": "python",
                "source": "sv02_code",
                "submission_id": sub2,
            },
        )
        row2 = find_submission(store.submissions(), sub2)
        self.assertEqual(row2["sid"], "SV02")

        # Student 2 cannot overwrite SV01's checkpoint via spoofed sid.
        call(
            "127.0.0.1",
            port,
            pin,
            "checkpoint",
            token=t2,
            data={
                "sid": "SV01",
                "problem_id": "sum-ab",
                "language": "python",
                "source": "spoofed_sv02",
                "revision": 99,
            },
        )
        s1_restore = call("127.0.0.1", port, pin, "restore", token=t1, data={})
        self.assertEqual(len(s1_restore["drafts"]), 1)
        self.assertEqual(s1_restore["drafts"][0]["source"], "secret_sv01")

    def test_time_extend_pause_resume_and_expiry(self):
        store, server, port, codes = self._new_initialized_exam(
            seconds=20, start=True
        )
        pin = server.pin
        token = self._join(port, pin, "SV01", codes["SV01"])["token"]

        s0 = call("127.0.0.1", port, pin, "state", token=token, data={})
        store.control("extend", seconds=60)
        s_ext = call("127.0.0.1", port, pin, "state", token=token, data={})
        self.assertGreaterEqual(s_ext["remaining"] - s0["remaining"], 55)

        store.control("pause")
        p1 = call("127.0.0.1", port, pin, "state", token=token, data={})
        self.assertEqual(p1["status"], "paused")

        # Submitting while paused must be rejected.
        try:
            res = call(
                "127.0.0.1",
                port,
                pin,
                "submit",
                token=token,
                data={
                    "problem_id": "sum-ab",
                    "language": "python",
                    "source": "print(1)\n",
                    "submission_id": uuid.uuid4().hex,
                },
            )
        except (ValueError, PermissionError):
            res = {"status": "rejected"}
        self.assertEqual(res["status"], "rejected")

        time.sleep(1.2)
        p2 = call("127.0.0.1", port, pin, "state", token=token, data={})
        self.assertEqual(p2["status"], "paused")
        self.assertLessEqual(abs(p1["remaining"] - p2["remaining"]), 1)

        store.control("resume")
        r1 = call("127.0.0.1", port, pin, "state", token=token, data={})
        self.assertEqual(r1["status"], "running")
        self.assertLessEqual(abs(r1["remaining"] - p2["remaining"]), 2)

        ok_receipt = call(
            "127.0.0.1",
            port,
            pin,
            "submit",
            token=token,
            data={
                "problem_id": "sum-ab",
                "language": "python",
                "source": "print(5)\n",
                "submission_id": uuid.uuid4().hex,
            },
        )
        self.assertEqual(ok_receipt["status"], "accepted")

        time.sleep(1.2)
        r2 = call("127.0.0.1", port, pin, "state", token=token, data={})
        self.assertLess(r2["remaining"], r1["remaining"])

        # Short exam expiration: remaining reaches 0 and submissions become late/rejected.
        store.control("finish")
        short_codes = store.create(
            "Đề ngắn",
            1,
            sample_problems(),
            sample_roster(),
        )
        store.control("start")
        short_token = self._join(port, pin, "SV01", short_codes["SV01"])["token"]
        time.sleep(1.6)
        expired_state = call(
            "127.0.0.1", port, pin, "state", token=short_token, data={}
        )
        self.assertEqual(expired_state["remaining"], 0)

        try:
            late_res = call(
                "127.0.0.1",
                port,
                pin,
                "submit",
                token=short_token,
                data={
                    "problem_id": "sum-ab",
                    "language": "python",
                    "source": "print(99)\n",
                    "submission_id": uuid.uuid4().hex,
                },
            )
            self.assertIn(late_res["status"], ("late", "rejected"))
        except ValueError:
            pass

    def test_retry_idempotency_and_concurrent_requests(self):
        store, server, port, codes = self._new_initialized_exam(start=True)
        pin = server.pin
        t1 = self._join(port, pin, "SV01", codes["SV01"])["token"]
        t2 = self._join(port, pin, "SV02", codes["SV02"])["token"]

        dup_id = uuid.uuid4().hex
        barrier = threading.Barrier(4)

        def retry_submit():
            barrier.wait()
            try:
                return call(
                    "127.0.0.1",
                    port,
                    pin,
                    "submit",
                    token=t1,
                    data={
                        "problem_id": "sum-ab",
                        "language": "python",
                        "source": "print(5)\n",
                        "submission_id": dup_id,
                    },
                )
            except ValueError:
                return None

        def other_submit():
            barrier.wait()
            return call(
                "127.0.0.1",
                port,
                pin,
                "submit",
                token=t2,
                data={
                    "problem_id": "sum-ab",
                    "language": "python",
                    "source": "print(6)\n",
                    "submission_id": uuid.uuid4().hex,
                },
            )

        with ThreadPoolExecutor(max_workers=4) as pool:
            f_dup = [pool.submit(retry_submit) for _ in range(3)]
            f_other = pool.submit(other_submit)
            dup_results = [f.result() for f in f_dup]
            other_result = f_other.result()

        self.assertTrue(any(r is not None for r in dup_results))
        for res in dup_results:
            if res is not None:
                self.assertEqual(res["submission_id"], dup_id)
                self.assertEqual(res["status"], "accepted")
        self.assertEqual(other_result["status"], "accepted")

        # Duplicate submission_id must appear exactly once.
        matching = [s for s in store.submissions() if s["submission_id"] == dup_id]
        self.assertEqual(len(matching), 1)
        self.assertEqual(len(store.submissions()), 2)

        # Reusing SV01's submission_id from SV02 must not overwrite SV01's row.
        try:
            call(
                "127.0.0.1",
                port,
                pin,
                "submit",
                token=t2,
                data={
                    "problem_id": "sum-ab",
                    "language": "python",
                    "source": "hijack",
                    "submission_id": dup_id,
                },
            )
        except (ValueError, PermissionError):
            pass
        row = find_submission(store.submissions(), dup_id)
        self.assertEqual(row["sid"], "SV01")
        self.assertEqual(row["source"], "print(5)\n")

    def test_scoring_best_accepted_per_problem_and_review(self):
        store, server, port, codes = self._new_initialized_exam(start=True)
        pin = server.pin
        token = self._join(port, pin, "SV01", codes["SV01"])["token"]

        def submit(problem_id, source):
            sid = uuid.uuid4().hex
            receipt = call(
                "127.0.0.1",
                port,
                pin,
                "submit",
                token=token,
                data={
                    "problem_id": problem_id,
                    "language": "python",
                    "source": source,
                    "submission_id": sid,
                },
            )
            self.assertEqual(receipt["status"], "accepted")
            return sid

        p1_a = submit("sum-ab", "v1")
        p1_b = submit("sum-ab", "v2")
        p1_c = submit("sum-ab", "v3")
        p2_a = submit("max-arr", "v4")

        store.grade(p1_a, 40, "Partial")
        self.assertEqual(student_map(store.dashboard())["SV01"]["score"], 40)

        store.grade(p1_b, 90, "Almost AC")
        self.assertEqual(student_map(store.dashboard())["SV01"]["score"], 90)

        store.grade(p1_c, 60, "Lower retry")
        self.assertEqual(student_map(store.dashboard())["SV01"]["score"], 90)

        store.grade(p2_a, 75, "Good")
        self.assertEqual(student_map(store.dashboard())["SV01"]["score"], 165)

        store.review(p1_b, False)
        self.assertEqual(find_submission(store.submissions(), p1_b)["status"], "rejected")
        self.assertEqual(student_map(store.dashboard())["SV01"]["score"], 135)

        store.review(p1_b, True)
        self.assertEqual(find_submission(store.submissions(), p1_b)["status"], "accepted")
        self.assertEqual(student_map(store.dashboard())["SV01"]["score"], 165)

        history = call("127.0.0.1", port, pin, "history", token=token, data={})
        h_b = find_submission(history["submissions"], p1_b)
        self.assertEqual(h_b["score"], 90)
        self.assertEqual(h_b["verdict"], "Almost AC")
        self.assertEqual(h_b["status"], "accepted")

        with self.assertRaises(ValueError):
            store.grade(p1_a, -1, "Invalid")
        with self.assertRaises(ValueError):
            store.grade(p1_a, 101, "Invalid")
        with self.assertRaises(ValueError):
            store.grade(uuid.uuid4().hex, 50, "Missing")
        with self.assertRaises(ValueError):
            store.review(uuid.uuid4().hex, False)

    def test_reissue_revokes_old_token_and_preserves_work(self):
        store, server, port, codes = self._new_initialized_exam(start=True)
        pin = server.pin
        old_code = codes["SV01"]

        t1_old = self._join(port, pin, "SV01", old_code)["token"]
        t2 = self._join(port, pin, "SV02", codes["SV02"])["token"]

        call(
            "127.0.0.1",
            port,
            pin,
            "checkpoint",
            token=t1_old,
            data={
                "problem_id": "sum-ab",
                "language": "python",
                "source": "kept_draft",
                "revision": 3,
            },
        )
        sub_id = uuid.uuid4().hex
        call(
            "127.0.0.1",
            port,
            pin,
            "submit",
            token=t1_old,
            data={
                "problem_id": "sum-ab",
                "language": "python",
                "source": "kept_submission",
                "submission_id": sub_id,
            },
        )

        new_code = extract_code(store.control("reissue", sid="SV01"), "SV01")
        self.assertTrue(new_code)
        self.assertNotEqual(new_code, old_code)

        for action in ("state", "manifest", "restore", "history"):
            with self.assertRaises(PermissionError):
                call("127.0.0.1", port, pin, action, token=t1_old, data={})

        with self.assertRaises((PermissionError, ValueError)):
            self._join(port, pin, "SV01", old_code)

        t1_new = self._join(port, pin, "SV01", new_code)["token"]
        self.assertNotEqual(t1_new, t1_old)

        restored = call("127.0.0.1", port, pin, "restore", token=t1_new, data={})
        self.assertEqual(restored["drafts"][0]["source"], "kept_draft")
        self.assertEqual(restored["drafts"][0]["revision"], 3)

        history = call("127.0.0.1", port, pin, "history", token=t1_new, data={})
        self.assertEqual(history["submissions"][0]["submission_id"], sub_id)

        # Student 2 remains unaffected.
        s2_state = call("127.0.0.1", port, pin, "state", token=t2, data={})
        self.assertEqual(s2_state["status"], "running")

    def test_persistence_across_restart_and_historical_exam(self):
        store1, server1, port1, codes1 = self._new_initialized_exam(
            title="Đề số 1", seconds=300, start=True
        )
        exam1_id = store1.dashboard()["exam_id"]
        token1 = self._join(port1, server1.pin, "SV01", codes1["SV01"])["token"]

        call(
            "127.0.0.1",
            port1,
            server1.pin,
            "checkpoint",
            token=token1,
            data={
                "problem_id": "sum-ab",
                "language": "python",
                "source": "persisted_draft",
                "revision": 4,
            },
        )
        sub_id = uuid.uuid4().hex
        call(
            "127.0.0.1",
            port1,
            server1.pin,
            "submit",
            token=token1,
            data={
                "problem_id": "sum-ab",
                "language": "python",
                "source": "persisted_code",
                "submission_id": sub_id,
            },
        )
        store1.grade(sub_id, 88, "AC gần đủ")
        server1.stop()

        # Reopen fresh store and server on the same directory.
        store2 = ExamStore(self.root)
        self.addCleanup(store2.close)
        self.assertTrue(store2.initialized())
        self.assertFalse(store2.authenticate(ALT_STRONG_PASSWORD))
        self.assertTrue(store2.authenticate(STRONG_PASSWORD))

        dash2 = store2.dashboard()
        self.assertEqual(dash2["exam_id"], exam1_id)
        self.assertEqual(dash2["title"], "Đề số 1")
        self.assertEqual(dash2["status"], "running")
        self.assertEqual(student_map(dash2)["SV01"]["score"], 88)
        self.assertEqual(student_map(dash2)["SV01"]["count"], 1)

        sub_row = find_submission(store2.submissions(), sub_id)
        self.assertEqual(sub_row["source"], "persisted_code")
        self.assertEqual(sub_row["score"], 88)
        self.assertEqual(sub_row["verdict"], "AC gần đủ")

        server2, port2 = self._start_server(store2)
        restored = call("127.0.0.1", port2, server2.pin, "restore", token=token1, data={})
        self.assertEqual(restored["drafts"][0]["source"], "persisted_draft")
        self.assertEqual(restored["drafts"][0]["revision"], 4)
        history = call("127.0.0.1", port2, server2.pin, "history", token=token1, data={})
        self.assertEqual(history["submissions"][0]["submission_id"], sub_id)

        with self.assertRaises(ValueError):
            store2.create("Next", 240, sample_problems()[:1], {"SV03": "Student"})
        store2.control("finish")
        codes2 = store2.create("Đề số 2", 240, sample_problems()[:1], {"SV03": "Lê Minh"})
        dash_new = store2.dashboard()
        self.assertNotEqual(dash_new["exam_id"], exam1_id)
        self.assertEqual(dash_new["title"], "Đề số 2")
        self.assertEqual(dash_new["status"], "waiting")
        self.assertIn("SV03", codes2)
        self.assertEqual(len(store2.submissions()), 0)

    def test_rejected_actions_and_finish_exit_flow(self):
        store, server, port, codes = self._new_initialized_exam(start=False)
        pin = server.pin

        # Invalid joins.
        with self.assertRaises((PermissionError, ValueError)):
            self._join(port, pin, "UNKNOWN", codes["SV01"])
        with self.assertRaises((PermissionError, ValueError)):
            self._join(port, pin, "SV01", "WRONG-CODE")

        token = self._join(port, pin, "SV01", codes["SV01"])["token"]
        # One-time code cannot be reused.
        with self.assertRaises((PermissionError, ValueError)):
            self._join(port, pin, "SV01", codes["SV01"])

        # Invalid teacher control calls.
        for action, sid, seconds in (
            ("bogus", "", 0),
            ("pause", "", 0),
            ("resume", "", 0),
            ("extend", "", 0),
            ("extend", "", -10),
            ("reissue", "UNKNOWN", 0),
        ):
            with self.assertRaises(ValueError):
                store.control(action, sid=sid, seconds=seconds)

        store.control("start")

        with self.assertRaises(ValueError):
            call(
                "127.0.0.1",
                port,
                pin,
                "checkpoint",
                token=token,
                data={
                    "problem_id": "no-such-problem",
                    "language": "python",
                    "source": "x",
                    "revision": 1,
                },
            )
        with self.assertRaises(ValueError):
            call(
                "127.0.0.1",
                port,
                pin,
                "submit",
                token=token,
                data={
                    "problem_id": "no-such-problem",
                    "language": "python",
                    "source": "x",
                    "submission_id": uuid.uuid4().hex,
                },
            )
        with self.assertRaises(ValueError):
            call(
                "127.0.0.1",
                port,
                pin,
                "submit",
                token=token,
                data={
                    "problem_id": "sum-ab",
                    "language": "python",
                    "source": "x",
                    "submission_id": "",
                },
            )

        store.control("finish")
        state_fin = call("127.0.0.1", port, pin, "state", token=token, data={})
        self.assertEqual(state_fin["status"], "finished")
        self.assertTrue(state_fin["can_exit"])

        with self.assertRaises(ValueError):
            store.control("start")
        with self.assertRaises(ValueError):
            store.control("pause")

        # After finish, student can exit.
        exit_res = call("127.0.0.1", port, pin, "exit", token=token, data={})
        self.assertIsInstance(exit_res, dict)


if __name__ == "__main__":
    unittest.main()
