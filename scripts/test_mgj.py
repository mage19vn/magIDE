"""MGJ roundtrip, malformed packages, real UI export/import and reader checks."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from test_m2 import APP, CORE, wait_for
from test_m1 import Peer
from generate_sample_problem import build_problem
from apps.desktop.main_window import MainWindow
from apps.desktop.author_model import ProblemDraft
from apps.desktop.package_io import convert, unpack


class MgjTests(unittest.TestCase):
    def test_roundtrip_and_reject_corruption(self):
        for data in (b"", bytes(range(256))*16, "Ti\u1ebfng Vi\u1ec7t \U0001f600".encode("utf-8"), b"\0"*10000):
            encoded=convert(data,encode=True,core_path=CORE)
            self.assertEqual(convert(encoded,encode=False,core_path=CORE),data)
            with self.assertRaises(ValueError):
                convert(encoded[:-1],encode=False,core_path=CORE)
        with self.assertRaises(ValueError):
            convert(b"MGJ1\n",encode=False,core_path=CORE)

    def test_bad_package_does_not_crash_core(self):
        with tempfile.TemporaryDirectory(prefix="bad MGJ ") as folder:
            path=Path(folder)/"bad.mgj"
            peer=Peer([str(CORE)])
            try:
                for data in (b"MGJ1\n", b"not a package", b"{}"):
                    path.write_bytes(data)
                    identifier=peer.request("problem_load",dict(path=str(path)))
                    event,_=peer.until(lambda e:e.get("request_id")==identifier)
                    self.assertEqual(event["event"],"failed")
                identifier=peer.request("ping")
                event,_=peer.until(lambda e:e.get("request_id")==identifier)
                self.assertTrue(event["result"]["pong"])
            finally:
                peer.close()
                for stream in (peer.process.stdin,peer.process.stdout,peer.process.stderr):
                    stream.close()

    def test_editor_export_reader_copy_and_reimport(self):
        with tempfile.TemporaryDirectory(prefix="MGJ UI ") as folder:
            root=Path(folder)
            window=MainWindow(CORE,test_mode=True)
            window.show()
            try:
                wait_for(lambda:window.core.ready)
                editor=window.new_problem_editor(ProblemDraft.from_package(build_problem()))
                for audience in ("student","teacher"):
                    path=root/(audience+".mgj")
                    self.assertTrue(editor.request_export(audience,path))
                    wait_for(lambda:not editor.busy,seconds=30)
                    self.assertTrue(path.is_file(),editor.message.text())
                    self.assertTrue(path.read_bytes().startswith(b"MGJ2|"))
                    self.assertEqual(path.read_bytes().count(b"\n"),2)
                    self.assertTrue(window.open_problem(path))
                    wait_for(lambda:window.core.pending_problem is None)
                    self.assertEqual(window.problem["id"],"DZERO27")
                    self.assertEqual(window.problem["kind"],"statement" if audience=="student" else "judge")
                original_hash=window.problem["package_hash"]
                original_file_hash=window.problem["file_hash"]
                public=root/"copy-public.mgj"
                self.assertTrue(window.save_problem_copy(export_public=True,path=public),window.problem_widget.message.text())
                document=json.loads(unpack(public.read_bytes(),CORE,required=True))
                self.assertEqual(document["solutions"],[])
                self.assertTrue(all(t["visibility"]=="sample" for t in document["tests"]))
                legacy=root/"copy.json"
                self.assertTrue(window.save_problem_copy(path=legacy))
                self.assertEqual(json.loads(legacy.read_bytes())["id"],"DZERO27")
                self.assertTrue(window.open_problem(legacy))
                wait_for(lambda:window.core.pending_problem is None)
                self.assertEqual(window.problem["package_hash"],original_hash)
                self.assertNotEqual(window.problem["file_hash"],original_file_hash)
                self.assertTrue(window.open_document(root/"teacher.mgj"))
                self.assertIsInstance(window.editor.draft,ProblemDraft)
                self.assertEqual(len(window.editor.draft.tests),115)
            finally:
                window.close()
                window.deleteLater()
                APP.processEvents()


if __name__=="__main__":
    unittest.main(verbosity=2)
