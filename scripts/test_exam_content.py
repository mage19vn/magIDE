"""Exercise the bundled exam with a real core and Python toolchain."""
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from apps.desktop.exam_content import judge, prepare, sample_path
from apps.desktop.main import default_core_path


class ExamContentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.core = Path(os.environ.get("MAGIDE_TEST_CORE") or default_core_path())
        cls.title, cls.seconds, cls.public, cls.packages = prepare(sample_path(), cls.core)

    def test_demo_public_fields(self):
        self.assertEqual(self.seconds, 3600)
        self.assertEqual(list(self.packages), ["SUM2", "MAG_BS01", "MAG_CC01"])
        self.assertEqual(len(self.public), 3)
        self.assertEqual(len(self.public[0]["tests"]), 2)
        for doc in self.public:
            self.assertEqual(set(doc), {"id", "title", "statement_md", "languages", "limits", "tests"})
            self.assertTrue(doc["tests"])
            for test in doc["tests"]:
                self.assertEqual(test["visibility"], "sample")
                self.assertEqual(set(test), {"id", "input", "answer", "visibility"})

    def test_demo_scoring(self):
        for source, expected in [("print(sum(map(int, input().split())))", (100, "AC")),
                                 ("print(0)", (33.33, "WA")),
                                 ("print('wrong')", (0, "WA"))]:
            with self.subTest(expected=expected):
                self.assertEqual(judge(self.packages["SUM2"], self.core, "python", source,
                                       {"python": sys.executable}), expected)


if __name__ == "__main__":
    unittest.main()
