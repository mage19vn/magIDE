"""Star scale, public export, catalog filtering and bundled MAG_BS UI integration."""
import json
from pathlib import Path
import tempfile
import unittest
from test_m2 import APP,CORE,SLOT_ERRORS,wait_for
from generate_sample_problem import build_problem
from apps.desktop.author_model import ProblemDraft
from apps.desktop.difficulty import stars_text,validate_stars
from apps.desktop.contest_library import ContestLibraryDialog,read_catalog
from apps.desktop.contest_package import load_contest
from apps.desktop.main_window import MainWindow
from apps.desktop.package_io import unpack
from PySide6.QtCore import Qt

ROOT=Path(__file__).resolve().parents[1]


class DifficultyTests(unittest.TestCase):
    def test_scale_zero_unrated_and_invalid_values(self):
        self.assertNotEqual(stars_text(0),stars_text(None))
        for value in range(7):
            self.assertEqual(stars_text(value).count('★'),value)
            self.assertEqual(validate_stars(value),value)
        for value in (-1,7,True,1.5,'2'):
            with self.assertRaises(ValueError):validate_stars(value)
            payload=ProblemDraft().payload;payload['document']['difficulty_stars']=value
            with self.assertRaises(ValueError):ProblemDraft(payload)

    def test_author_zero_six_float_and_student_export_roundtrip(self):
        with tempfile.TemporaryDirectory(prefix='stars-export-') as folder:
            window=MainWindow(CORE,test_mode=True);window.show()
            try:
                wait_for(lambda:window.core.ready)
                editor=window.new_problem_editor(ProblemDraft.from_package(build_problem()))
                self.assertIsNone(editor.difficulty.currentData())
                editor.difficulty.setCurrentIndex(editor.difficulty.findData(0))
                self.assertEqual(editor.draft.document['difficulty_stars'],0)
                editor.difficulty.setCurrentIndex(editor.difficulty.findData(6))
                editor.checker.setCurrentIndex(editor.checker.findData('float'))
                editor.abs_tolerance.setValue(0.00001)
                editor.rel_tolerance.setValue(0)
                editor.title.setText('Kiểm tra sao và sai số')
                self.assertEqual(editor.draft.document['checker'],dict(type='float',version=1,absolute_tolerance=0.00001,relative_tolerance=0))
                editor.abs_tolerance.setValue(0)
                self.assertTrue(any('sai số' in issue for issue in editor.draft.export_issues()))
                editor.abs_tolerance.setValue(0.00001)
                path=Path(folder)/'student.mgj'
                self.assertTrue(editor.request_export('student',path))
                wait_for(lambda:not editor.busy,seconds=60)
                doc=json.loads(unpack(path.read_bytes(),CORE,required=True))
                self.assertEqual(doc['difficulty_stars'],6)
                self.assertEqual(doc['checker']['absolute_tolerance'],0.00001)
                self.assertFalse(doc['solutions'])
                self.assertEqual(len(doc['tests']),3)
                window.open_problem(path);wait_for(lambda:window.core.pending_problem is None)
                self.assertIn('6 sao',window.problem_widget.difficulty_label.text())
            finally:
                window.close();window.deleteLater();APP.processEvents()
        self.assertFalse(SLOT_ERRORS,SLOT_ERRORS)

    def test_library_filters_and_whole_contest_entry(self):
        contests,errors=read_catalog();self.assertFalse(errors,errors)
        contest=next(item for item in contests if item['id']=='mag-bs-25')
        self.assertEqual(len(contest['problems']),25)
        self.assertEqual([entry['id'] for entry in contest['problems']],[f'MAG_BS{i:02}' for i in range(1,26)])
        self.assertEqual([sum(entry['difficulty_stars']==stars for entry in contest['problems']) for stars in (1,2,3)],[6,12,7])
        dialog=ContestLibraryDialog()
        try:
            dialog.search.setText('MAG_BS')
            group=next(dialog.tree.topLevelItem(i) for i in range(dialog.tree.topLevelItemCount()) if dialog.tree.topLevelItem(i).data(0,Qt.ItemDataRole.UserRole)['id']=='mag-bs-25')
            for stars,count in ((1,6),(2,12),(3,7),(0,0),(6,0)):
                dialog.star_filter.setCurrentIndex(dialog.star_filter.findData(stars))
                self.assertEqual(sum(not group.child(i).isHidden() for i in range(group.childCount())),count)
            dialog.star_filter.setCurrentIndex(0)
            dialog.tree.setCurrentItem(group);dialog.selection_changed()
            self.assertTrue(dialog.open_button.isEnabled())
            dialog.choose();self.assertEqual(dialog.selected_path,contest['package'])
        finally:dialog.close();dialog.deleteLater();APP.processEvents()

    def test_all_25_mgc_metadata_private_content_and_ui(self):
        window=MainWindow(CORE,test_mode=True);window.show()
        try:
            wait_for(lambda:window.core.ready)
            window.mag_bs_action.trigger()
            wait_for(lambda:window.contests.task is None,seconds=180)
            self.assertIsNotNone(window.contests.contest,window.statusBar().currentMessage())
            contest=window.contests.contest
            self.assertEqual(len(contest.problems),25)
            self.assertEqual([p.info['difficulty_stars'] for p in contest.problems],[1]*6+[2]*12+[3]*7)
            for index,entry in enumerate(contest.problems,1):
                document=json.loads(unpack(entry.package,CORE,required=True))
                self.assertEqual(document['id'],f'MAG_BS{index:02}')
                self.assertFalse(document['solutions'])
                self.assertNotIn('authoring',document)
                self.assertEqual(sum(t['visibility']=='sample' for t in document['tests']),3)
                self.assertIn('Trong thế giới của Bò và Mây',document['statement_md'])
                self.assertNotIn('Dành cho giáo viên',document['statement_md'])
            for stars,count in ((1,6),(2,12),(3,7),(0,0),(6,0)):
                window.contest_reader.star_filter.setCurrentIndex(window.contest_reader.star_filter.findData(stars))
                self.assertEqual(sum(not window.contest_reader.cards.item(i).isHidden() for i in range(25)),count)
            window.contest_reader.star_filter.setCurrentIndex(0)
            dock=window.panels['statement'];dock.setFloating(True);dock.resize(1060,850);dock.show();APP.processEvents()
            output=ROOT/'build/mag-bs-integration';output.mkdir(parents=True,exist_ok=True)
            dock.grab().save(str(output/'stars-overview.png'))
            self.assertTrue(window.contests.select_problem(10))
            wait_for(lambda:window.core.pending_problem is None,seconds=60)
            self.assertEqual(window.problem['id'],'MAG_BS11')
            self.assertEqual(window.problem['checker']['type'],'float')
            self.assertIn('2 sao',window.problem_widget.difficulty_label.text())
            dock.grab().save(str(output/'stars-reader.png'))
        finally:
            window.close();window.deleteLater();APP.processEvents()
        self.assertFalse(SLOT_ERRORS,SLOT_ERRORS)


if __name__=='__main__':unittest.main(verbosity=2)
