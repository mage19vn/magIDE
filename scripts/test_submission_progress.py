"""Compact portable history and one live code document per problem identity."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import zlib

from test_m2 import APP, CORE, SLOT_ERRORS, TOOLS, fixture, wait_for
from apps.desktop.author_model import ProblemDraft
from apps.desktop.contest_package import ContestPackage, encode_contest, problem_from_bytes
from apps.desktop.main_window import MainWindow
from apps.desktop.package_io import convert
from apps.desktop.problem_ui import public_problem
from apps.desktop.submission_progress import MAGIC, ProgressStore, problem_key, sidecar_path


class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name)/'magide-progress.mgp'
        self.store = ProgressStore(self.path)
        self.key = problem_key(fixture())

    def tearDown(self): self.temp.cleanup()

    def record(self, verdict, store=None):
        store = store or self.store
        index = store.begin(self.key, 'python', 2)
        return store.finish(self.key, index, dict(status='completed', verdict=verdict,
                            passed=2 if verdict == 'AC' else 0, total=2,
                            source='SECRET SOURCE', diagnostic='PRIVATE DATA'), 'python')

    def test_ac_stays_accepted_and_history_contains_no_source(self):
        for verdict in ('WA', 'AC', 'WA'): self.record(verdict)
        state = ProgressStore(self.path).get(self.key)
        self.assertEqual(state['attempts'], 3)
        self.assertTrue(state['accepted'])
        self.assertEqual(state['last_verdict'], 'WA')
        raw = zlib.decompress(self.path.read_bytes()[len(MAGIC):])
        self.assertNotIn(b'SECRET', raw)
        self.assertNotIn(b'PRIVATE', raw)
        self.assertLess(self.path.stat().st_size, 180)

    def test_key_shared_by_public_teacher_core_view_and_encodings(self):
        teacher = fixture()
        public = public_problem(teacher)
        view = dict(teacher, package_hash='different', file_hash='different')
        view['tests'] = [dict(id='sample', visibility='sample')]
        self.assertEqual(problem_key(teacher), problem_key(public))
        self.assertEqual(problem_key(teacher), problem_key(view))
        a, b = ProblemDraft(), ProblemDraft()
        self.assertNotEqual(a.document['progress_key'], b.document['progress_key'])
        key = a.document['progress_key']
        a.document['title'] = 'Renamed'
        self.assertEqual(problem_key(a.package()), key)
        other = dict(teacher, statement_md='Different problem')
        self.assertNotEqual(self.key, problem_key(other))

    def test_concurrent_store_instances_do_not_overwrite_attempts(self):
        other = ProgressStore(self.path)
        first = self.store.begin(self.key, 'python', 2)
        second = other.begin(self.key, 'cpp', 2)
        other.finish(self.key, second, dict(status='completed', verdict='AC', passed=2, total=2), 'cpp')
        self.store.finish(self.key, first, dict(status='cancelled', total=2), 'python')
        state = self.store.get(self.key)
        self.assertEqual(state['attempts'], 2)
        self.assertTrue(state['accepted'])

    def test_unfinished_submission_survives_restart(self):
        self.store.begin(self.key, 'cpp', 3)
        state = ProgressStore(self.path).get(self.key)
        self.assertEqual(state['last_verdict'], 'unfinished')
        self.assertFalse(state['accepted'])

    def test_corruption_and_atomic_write_failure_preserve_original(self):
        self.record('WA')
        before = self.path.read_bytes()
        with patch('apps.desktop.submission_progress.zlib.compress', side_effect=OSError('disk full')):
            with self.assertRaises(OSError): self.record('AC')
        self.assertEqual(before, self.path.read_bytes())
        self.path.write_bytes(b'broken')
        with self.assertRaises(ValueError): self.record('AC')
        self.assertEqual(self.path.read_bytes(), b'broken')

    def test_copy_export_merges_without_duplicate_history(self):
        self.record('WA')
        target = Path(self.temp.name)/'other'/'magide-progress.mgp'
        self.store.export_to(target, self.key)
        self.record('AC')
        self.store.export_to(target, self.key)
        self.store.export_to(target, self.key)
        self.assertEqual(ProgressStore(target).get(self.key)['attempts'], 2)
        self.assertTrue(ProgressStore(target).get(self.key)['accepted'])


class ProgressIntegrationTests(unittest.TestCase):
    def setUp(self):
        SLOT_ERRORS.clear()
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.document = fixture()
        self.path = self.root/'practice.mgj'
        self.path.write_bytes(convert(json.dumps(self.document).encode(), encode=True, core_path=CORE))
        self.windows = []

    def tearDown(self):
        for window in self.windows:
            window.close()
            window.deleteLater()
        APP.processEvents()
        self.temp.cleanup()
        self.assertFalse(SLOT_ERRORS, SLOT_ERRORS)

    def window(self, recovery=None):
        window = MainWindow(CORE, test_mode=True, recovery_dir=recovery)
        window.progress_dir = None  # Real sidecars, confined to this test's temporary folder.
        self.windows.append(window)
        window.tools.update(TOOLS)
        window.show()
        wait_for(lambda: window.core.ready)
        return window

    def load(self, window, path=None):
        self.assertTrue(window.open_problem(path or self.path))
        wait_for(lambda: window.core.pending_problem is None)

    def judge(self, window, source):
        window.editor.set_language('python')
        window.editor.setPlainText(source)
        self.assertTrue(window.submit_code())
        wait_for(lambda: window.core.active_job is None)

    def contest(self):
        entry = problem_from_bytes(self.path.read_bytes(), CORE)
        path = self.root/'practice.mgc'
        path.write_bytes(encode_contest(ContestPackage('Practice', '', 0, [entry]), CORE))
        return path

    def test_reopen_standalone_and_contest_reuses_code_tab(self):
        window = self.window()
        self.load(window)
        editor = window.editor
        editor.setPlainText('student draft')
        for _ in range(2):
            self.load(window)
            self.assertIs(window.editor, editor)
            self.assertEqual(window.tabs.count(), 1)
        contest = self.contest()
        for _ in range(2):
            self.assertTrue(window.contests.open(contest))
            wait_for(lambda: window.contests.task is None)
            self.assertTrue(window.contests.select_problem(0))
            wait_for(lambda: window.core.pending_problem is None)
            self.assertIs(window.editor, editor)
            self.assertEqual(window.tabs.count(), 1)
        editor.document().setModified(False)
        window.close_tab(window.tabs.indexOf(editor))
        self.assertTrue(window.contests.select_problem(0))
        self.assertIsNot(window.editor, editor)
        self.assertEqual(window.tabs.count(), 1)

    def test_real_judge_ac_persists_after_restart_and_portable_copy(self):
        window = self.window()
        self.load(window)
        for source in ('print(0)', 'print(input())', 'print(0)'):
            self.judge(window, source)
        state = window.progress_store.get(window.progress_key)
        self.assertEqual(state['attempts'], 3)
        self.assertTrue(state['accepted'])
        self.assertEqual(state['last_verdict'], 'WA')
        self.assertIn('Đã nộp 3 lần', window.problem_widget.saved_progress.text())
        window.close()
        other_folder = self.root/'another-machine'
        other_folder.mkdir()
        moved = other_folder/self.path.name
        shutil.copy2(self.path, moved)
        shutil.copy2(sidecar_path(self.path), sidecar_path(moved))
        other = self.window()
        self.load(other, moved)
        self.assertEqual(other.progress_store.get(other.progress_key)['attempts'], 3)
        self.assertIn('Đã đạt AC', other.problem_widget.saved_progress.text())
        self.assertEqual(other.editor.toPlainText(), '')
        self.assertLess(sidecar_path(moved).stat().st_size, 180)

    def test_contest_overview_reads_standalone_progress_and_export(self):
        window = self.window()
        self.load(window)
        self.judge(window, 'print(input())')
        contest = self.contest()
        self.assertTrue(window.contests.open(contest))
        wait_for(lambda: window.contests.task is None)
        self.assertEqual(window.contest_reader.results[0]['verdict'], 'AC')
        self.assertEqual(window.contest_reader.progress.value(), 1)
        self.assertTrue(window.contests.select_problem(0))
        wait_for(lambda: window.core.pending_problem is None)
        destination = self.root/'exported'/'task.mgj'
        destination.parent.mkdir()
        self.assertTrue(window.contests.export_problem(destination))
        self.assertTrue(sidecar_path(destination).exists())
        self.assertTrue(ProgressStore(sidecar_path(destination)).get(window.progress_key)['accepted'])

    def test_recovered_code_keeps_problem_identity(self):
        recovery = self.root/'recovery'
        window = self.window(recovery)
        self.load(window)
        window.editor.setPlainText('unsaved student draft')
        window.close()
        other = self.window(recovery)
        recovered = other.editor
        self.load(other)
        self.assertIs(other.editor, recovered)
        self.assertEqual(other.tabs.count(), 1)
        self.assertEqual(other.editor.toPlainText(), 'unsaved student draft')

    def test_first_problem_adopts_already_open_source_file(self):
        window = self.window()
        source = self.root/'student.cpp'
        source.write_text('int main() {}', encoding='utf-8')
        window.open_document(source)
        editor = window.editor
        self.load(window)
        self.assertIs(window.editor, editor)
        self.assertEqual(window.tabs.count(), 1)
        self.assertEqual(window.file_path, source)
        self.assertEqual(editor.toPlainText(), 'int main() {}')


if __name__ == '__main__':
    unittest.main(verbosity=2)
