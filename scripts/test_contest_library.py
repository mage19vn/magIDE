"""Bundled contest loading, build preparation, portable paths and offline judging."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from test_m2 import APP, CORE, wait_for
from generate_sample_problem import build_problem, CPP_SOLUTION, PYTHON_SOLUTION
from build_contest_bundle import build_contest
from apps.desktop.contest_library import ContestLibraryDialog, library_root, read_catalog
from apps.desktop.main_window import MainWindow
from apps.desktop.package_io import unpack
from PySide6.QtWidgets import QDialog
from PySide6.QtCore import Qt


class ContestLibraryTests(unittest.TestCase):
    def test_bundled_library_search_open_and_offline_judge(self):
        with tempfile.TemporaryDirectory(prefix="library-ui-") as temporary:
            window=MainWindow(CORE,test_mode=True,recovery_dir=Path(temporary)/"recovery")
            window.show()
            try:
                wait_for(lambda:window.core.ready)
                dialog=ContestLibraryDialog(window)
                self.assertFalse(dialog.errors,dialog.errors)
                self.assertGreaterEqual(dialog.tree.topLevelItemCount(),1)
                group=next(dialog.tree.topLevelItem(i) for i in range(dialog.tree.topLevelItemCount()) if dialog.tree.topLevelItem(i).data(0,Qt.ItemDataRole.UserRole)["id"]=="demo-2027")
                child=group.child(0)
                dialog.search.setText("no-such-problem-123")
                self.assertTrue(group.isHidden())
                dialog.search.setText("DZERO27")
                self.assertFalse(group.isHidden())
                dialog.tree.setCurrentItem(child)
                dialog.choose()
                self.assertEqual(dialog.result(),QDialog.DialogCode.Accepted)
                with patch("apps.desktop.main_window.ContestLibraryDialog",return_value=dialog),patch.object(dialog,"exec",return_value=QDialog.DialogCode.Accepted):
                    self.assertTrue(window.open_contest_library())
                wait_for(lambda:window.core.pending_problem is None)
                self.assertEqual(window.problem["id"],"DZERO27")
                self.assertEqual(window.problem["audience"],"contest")
                self.assertEqual(window.problem["solutions"],[])
                self.assertFalse(window.solution_action.isEnabled())
                self.assertNotIn("authoring",window.problem)
                for test in window.problem["tests"]:
                    if test["visibility"]=="private":
                        self.assertNotIn("input",test)
                        self.assertNotIn("answer",test)
                cpp=bool(shutil.which("g++"))
                window.editor.setPlainText(CPP_SOLUTION if cpp else PYTHON_SOLUTION)
                window.editor.language="cpp" if cpp else "python"
                self.assertTrue(window.submit_code())
                wait_for(lambda:window.core.active_job is None,seconds=60)
                self.assertEqual(window.problem_widget.result["verdict"],"AC",window.problem_widget.result)
                self.assertEqual(window.problem_widget.result["passed"],135)
            finally:
                window.close();window.deleteLater();APP.processEvents()

    def test_prepare_complete_practice_package_without_author_secrets(self):
        with tempfile.TemporaryDirectory(prefix="contest-build-") as temporary:
            root=Path(temporary)
            document=build_problem()
            document["tests"]=[t for t in document["tests"] if t["visibility"]=="sample"]+[next(t for t in document["tests"] if t["visibility"]=="private")]
            source=root/"teacher.json"
            source.write_text(json.dumps(document),encoding="utf-8")
            output=root/"catalog"
            destination=build_contest("small","Small contest",[source],output,CORE)
            contests,errors=read_catalog(output)
            self.assertFalse(errors,errors)
            self.assertEqual(len(contests),1)
            package=json.loads(unpack((destination/"DZERO27.mgj").read_bytes(),CORE,required=True))
            self.assertEqual(package["kind"],"judge")
            self.assertEqual(package["solutions"],[])
            self.assertEqual(len(package["tests"]),4)
            self.assertNotIn("generator",package)
            self.assertTrue(all(set(t)=={"id","input","answer","visibility"} for t in package["tests"]))
            with self.assertRaises(ValueError):
                build_contest("small","Do not overwrite",[source],output,CORE)
            with self.assertRaises(ValueError):
                build_contest("duplicate","Duplicate",[source,source],output,CORE)
            self.assertFalse((output/"duplicate").exists())

    def test_bad_manifest_is_reported_and_empty_library_is_usable(self):
        with tempfile.TemporaryDirectory(prefix="contest-catalog-") as temporary:
            root=Path(temporary)
            dialog=ContestLibraryDialog(root=root)
            self.assertFalse(dialog.open_button.isEnabled())
            dialog.close();dialog.deleteLater()
            (root/"outside.json").write_text("{}",encoding="utf-8")
            folder=root/"bad";folder.mkdir()
            (folder/"contest.json").write_text(json.dumps(dict(format="magide.contest",schema_version=1,id="bad",title="Bad",problems=[dict(id="x",title="Outside",file="../outside.json")])),encoding="utf-8")
            contests,errors=read_catalog(root)
            self.assertEqual(contests,[])
            self.assertEqual(len(errors),1)

    def test_frozen_build_resolves_bundled_assets(self):
        with tempfile.TemporaryDirectory(prefix="contest-portable-") as temporary:
            bundle=Path(temporary).resolve()
            shutil.copytree(ROOT/"examples/contests",bundle/"examples/contests")
            with patch.object(sys,"frozen",True,create=True),patch.object(sys,"_MEIPASS",str(bundle),create=True):
                self.assertEqual(library_root(),bundle/"examples/contests")
                contests,errors=read_catalog()
                self.assertFalse(errors,errors)
                self.assertGreaterEqual(len(contests),1)
                self.assertTrue(contests[0]["problems"][0]["path"].is_relative_to(bundle))


if __name__=="__main__":
    unittest.main(verbosity=2)
