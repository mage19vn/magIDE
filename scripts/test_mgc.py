"""MGC data integrity, native editor/reader navigation and real offline judging."""
import copy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from test_m2 import APP, CORE, SLOT_ERRORS, TOOLS, wait_for
from generate_sample_problem import build_problem, PYTHON_SOLUTION
from apps.desktop.contest_package import (MAGIC, ContestPackage, decode_contest, encode_contest,
                                         problem_from_bytes, load_contest)
from apps.desktop.package_io import convert
from apps.desktop.contest_ui import ContestBuilderDialog
from apps.desktop.main_window import MainWindow
from PySide6.QtCore import Qt, QCoreApplication, QEvent
from PySide6.QtTest import QTest
from unittest.mock import patch


def archive_bytes(entries):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries:
            archive.writestr(name, data)
    payload = stream.getvalue()
    return MAGIC + hashlib.sha256(payload).hexdigest().encode() + b"\n" + payload


class MgcTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="mgc-integration-")
        cls.root = Path(cls.temp.name).resolve()
        document = build_problem()
        cls.entries = []
        for identifier in ("DZERO27", "DZERO28"):
            value = copy.deepcopy(document)
            value["id"] = identifier
            value["title"] = "Tổng chữ số · " + identifier
            raw = convert(json.dumps(value, ensure_ascii=False).encode(), encode=True, core_path=CORE)
            cls.entries.append(problem_from_bytes(raw, CORE))
        cls.contest = ContestPackage("Luyện tập · Hai bài", "Bộ đề tiếng Việt\nĐọc đề, thử ví dụ và nộp offline.", 90, cls.entries)
        cls.encoded = encode_contest(cls.contest, CORE)
        cls.path = cls.root / "Luyện tập.mgc"
        cls.path.write_bytes(cls.encoded)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_roundtrip_preserves_mgj_bytes_and_compresses(self):
        decoded = load_contest(self.path, CORE)
        self.assertEqual(decoded.title, self.contest.title)
        self.assertEqual(decoded.duration_minutes, 90)
        self.assertEqual([p.package for p in decoded.problems], [p.package for p in self.entries])
        self.assertLess(len(self.encoded), sum(len(p.package) for p in self.entries) // 2)
        for actual, expected in zip(decoded.problems, self.entries):
            self.assertEqual(actual.info, expected.info)

    def test_corruption_duplicate_ids_empty_and_bad_schema_rejected(self):
        broken = bytearray(self.encoded)
        broken[-20] ^= 1
        with self.assertRaises(ValueError):
            decode_contest(bytes(broken), CORE)
        for problems in ([], [self.entries[0], self.entries[0]]):
            with self.assertRaises(ValueError):
                encode_contest(ContestPackage("Test", "", 0, problems), CORE)
        with self.assertRaises(ValueError):
            problem_from_bytes(b'{"format":"magide.problem"}', CORE, encoded=False)
        with self.assertRaises(ValueError):
            decode_contest(b"MGC9\ninvalid", CORE)

    def test_traversal_extra_files_and_inner_tampering_rejected(self):
        _, _, payload = self.encoded[len(MAGIC):].partition(b"\n")
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            entries = [(info.filename, archive.read(info)) for info in archive.infolist()]
        for extra in ("../outside.mgj", "problems/9999.mgj"):
            with self.assertRaises(ValueError):
                decode_contest(archive_bytes(entries + [(extra, b"bad")]), CORE)
        bad = [(name, data + b"x" if name == "problems/0000.mgj" else data) for name, data in entries]
        with self.assertRaises(ValueError):
            decode_contest(archive_bytes(bad), CORE)
        with self.assertRaises(ValueError):
            decode_contest(archive_bytes(entries + [entries[0]]), CORE)

    def test_archive_expansion_and_ui_reload_with_active_search(self):
        from apps.desktop.contest_ui import ContestReader
        from apps.desktop.problem_ui import ProblemPanel
        with patch("apps.desktop.contest_package.MAX_EXPANDED", 100):
            with self.assertRaises(ValueError):
                decode_contest(self.encoded, CORE)
        reader = ContestReader(ProblemPanel())
        try:
            reader.load(ContestPackage("One", "", 0, self.entries[:1]))
            reader.search.setText("missing")
            reader.load(self.contest)
            self.assertEqual(reader.cards.count(), 2)
            self.assertEqual(reader.search.text(), "")
            self.assertFalse(reader.cards.item(1).isHidden())
        finally:
            reader.close()
            reader.deleteLater()
            APP.processEvents()
        self.assertFalse(SLOT_ERRORS, SLOT_ERRORS)

    def test_native_open_switch_keep_code_judge_export_and_restore_single(self):
        window = MainWindow(CORE, test_mode=True)
        window.show()
        try:
            wait_for(lambda: window.core.ready)
            window.tools.update(TOOLS)
            self.assertTrue(window.open_document(str(self.path)))
            wait_for(lambda: window.contests.task is None)
            self.assertIsNotNone(window.contests.contest)
            self.assertEqual(window.contest_reader.stack.currentIndex(), 0)
            self.assertIsNone(window.problem)
            self.assertFalse(window.submit_action.isEnabled())
            self.assertTrue(window.contests.select_problem(0))
            wait_for(lambda: window.core.pending_problem is None)
            self.assertEqual(window.problem["id"], "DZERO27")
            first = window.editor
            first.set_language("python")
            first.setPlainText(PYTHON_SOLUTION)
            self.assertTrue(window.submit_code())
            self.assertFalse(window.contest_reader.next.isEnabled())
            wait_for(lambda: window.core.active_job is None, seconds=90)
            self.assertEqual(window.problem_widget.result["verdict"], "AC", window.problem_widget.result)
            self.assertEqual(window.problem_widget.result["passed"], self.entries[0].info["tests"])
            self.assertEqual(window.contest_reader.progress.value(), 1)
            self.assertTrue(window.contests.select_problem(1))
            wait_for(lambda: window.core.pending_problem is None)
            self.assertIsNot(window.editor, first)
            self.assertEqual(window.problem["id"], "DZERO28")
            window.editor.setPlainText("# Bài B\n")
            self.assertTrue(window.contests.select_problem(0))
            wait_for(lambda: window.core.pending_problem is None)
            self.assertIs(window.editor, first)
            self.assertEqual(window.editor.toPlainText(), PYTHON_SOLUTION)
            second = window.contests.code_tabs[1]
            second.document().setModified(False)
            window.close_tab(window.tabs.indexOf(second))
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self.assertTrue(window.contests.select_problem(1))
            wait_for(lambda: window.core.pending_problem is None)
            self.assertEqual(window.editor.toPlainText(), "")
            self.assertTrue(window.contests.select_problem(0))
            wait_for(lambda: window.core.pending_problem is None)
            self.assertIs(window.editor, first)
            exported = self.root / "exported.mgj"
            self.assertTrue(window.contests.export_problem(exported))
            self.assertEqual(exported.read_bytes(), self.entries[0].package)
            window.contest_reader.search.setText("DZERO28")
            self.assertTrue(window.contest_reader.cards.item(0).isHidden())
            self.assertFalse(window.contest_reader.cards.item(1).isHidden())
            # A corrupt replacement never destroys the current contest or cached MGJs.
            broken = self.root / "broken.mgc"
            broken.write_bytes(b"broken")
            self.assertTrue(window.contests.open(broken))
            wait_for(lambda: window.contests.task is None)
            self.assertEqual(window.contests.contest.title, self.contest.title)
            self.assertTrue(window.problem_path.exists())
            self.assertTrue(window.open_problem(exported))
            wait_for(lambda: window.core.pending_problem is None)
            self.assertIsNone(window.contests.contest)
            self.assertFalse(window.contest_reader.header.isVisible())
            self.assertEqual(window.problem["id"], "DZERO27")
            self.assertTrue(window.problem_path.exists())
        finally:
            window.close()
            window.deleteLater()
            APP.processEvents()
        self.assertFalse(SLOT_ERRORS, SLOT_ERRORS)

    def test_builder_add_reorder_atomic_failure_and_save(self):
        dialog = ContestBuilderDialog(CORE)
        dialog.show()
        try:
            paths = []
            for index, entry in enumerate(self.entries):
                path = self.root / f"source-{index}.mgj"
                path.write_bytes(entry.package)
                paths.append(path)
            dialog.add_files(paths)
            wait_for(lambda: dialog.task is None)
            self.assertEqual(len(dialog.problems), 2)
            dialog.list.setCurrentRow(1)
            dialog.move(-1)
            self.assertEqual(dialog.problems[0].info["id"], "DZERO28")
            dialog.add_files([paths[0]])
            wait_for(lambda: dialog.task is None)
            self.assertEqual(len(dialog.problems), 2)
            self.assertIn("Mã bài", dialog.notice.text())
            dialog.title.setText("Bộ đề từ UI")
            dialog.duration.setValue(45)
            output = self.root / "created.mgc"
            dialog.save(output)
            wait_for(lambda: dialog.task is None)
            saved = load_contest(output, CORE)
            self.assertEqual(saved.title, "Bộ đề từ UI")
            self.assertEqual(saved.duration_minutes, 45)
            self.assertEqual([entry.info["id"] for entry in saved.problems], ["DZERO28", "DZERO27"])
        finally:
            dialog.close()
            dialog.deleteLater()
            APP.processEvents()
        self.assertFalse(SLOT_ERRORS, SLOT_ERRORS)


if __name__ == "__main__":
    unittest.main(verbosity=2)
