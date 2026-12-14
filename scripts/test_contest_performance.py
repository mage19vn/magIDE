"""Real core/catalog regression: bounded process count, cache isolation and full validation."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from apps.desktop.contest_package import (ContestPackage, ContestProblem, decode_contest,
                                         encode_contest, problem_from_bytes)
from apps.desktop.package_io import convert
from apps.desktop import problem_inspector as module

CORE = Path(os.environ.get('MAGIDE_TEST_CORE', ROOT / 'target/debug' /
                          ('magide-core.exe' if sys.platform == 'win32' else 'magide-core'))).resolve()


class ContestPerformanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = json.loads((ROOT / 'examples/problems/DZERO27.json').read_text(encoding='utf-8'))
        cls.document['tests'] = cls.document['tests'][:1]
        cls.document.pop('progress_key', None)
        cls.problems = []
        for identifier in ('FAST_A', 'FAST_B'):
            document = dict(cls.document, id=identifier)
            raw = convert(json.dumps(document).encode(), encode=True, core_path=CORE)
            cls.problems.append(problem_from_bytes(raw, CORE))
        cls.encoded = encode_contest(ContestPackage('Fast', '', 0, cls.problems), CORE)

    def setUp(self):
        with module._CACHE_LOCK:
            module._CACHE.clear()

    def test_one_worker_for_all_problems_and_cached_reopen_preserves_bytes_and_metadata(self):
        with patch('subprocess.Popen', wraps=subprocess.Popen) as processes:
            loaded = decode_contest(self.encoded, CORE)
        self.assertEqual(processes.call_count, 2)  # manifest decode + one shared inspector
        self.assertEqual([p.info for p in loaded.problems], [p.info for p in self.problems])
        self.assertEqual([p.package for p in loaded.problems], [p.package for p in self.problems])
        loaded.problems[0].info['limits']['time_ms'] = -1
        with patch('subprocess.Popen', wraps=subprocess.Popen) as processes:
            reopened = decode_contest(self.encoded, CORE)
        self.assertEqual(processes.call_count, 1)  # manifest still checked, catalog entries already validated
        self.assertEqual([p.info for p in reopened.problems], [p.info for p in self.problems])

    def test_changed_package_is_revalidated_even_with_warm_cache_and_correct_archive_hashes(self):
        decode_contest(self.encoded, CORE)
        bad = copy.deepcopy(self.document)
        bad['id'] = 'FAST_A'
        bad['tests'][0].pop('answer', None)
        raw = convert(json.dumps(bad).encode(), encode=True, core_path=CORE)
        encoded = encode_contest(ContestPackage('Bad', '', 0, [ContestProblem(raw, self.problems[0].info)]), CORE)
        with self.assertRaises(ValueError):
            decode_contest(encoded, CORE)

    def test_shared_worker_and_temporary_files_are_released(self):
        with module.ProblemInspector(CORE) as inspector:
            first = inspector.inspect(self.problems[0].package)
            second = inspector.inspect(self.problems[1].package)
            process = inspector.process
            folder = Path(inspector.folder.name)
            self.assertNotEqual(first['id'], second['id'])
            self.assertIsNone(process.poll())
        self.assertIsNotNone(process.poll())
        self.assertFalse(folder.exists())

    def test_core_upgrade_invalidates_cached_metadata(self):
        with tempfile.TemporaryDirectory(prefix='Core version test ') as folder:
            import shutil
            copied = Path(folder) / CORE.name
            shutil.copy2(CORE, copied)
            with module.ProblemInspector(copied) as inspector:
                inspector.inspect(self.problems[0].package)
            stat = copied.stat()
            os.utime(copied, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
            with patch('subprocess.Popen', wraps=subprocess.Popen) as processes:
                with module.ProblemInspector(copied) as inspector:
                    inspector.inspect(self.problems[0].package)
            self.assertEqual(processes.call_count, 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
