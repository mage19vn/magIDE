"""Reader/teacher UI and real generator preview regressions."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from test_m2 import APP, CORE
from test_m1 import Peer
from generate_sample_problem import build_problem
from apps.desktop.author_model import ProblemDraft
from apps.desktop.generation_ui import GenerationDialog
from apps.desktop.preferences import DEFAULTS
from apps.desktop.problem_editor import ProblemEditor
from apps.desktop.statement_view import MarkdownView
from apps.desktop.theme_tokens import colors, select_theme, theme_name
from PySide6.QtGui import QTextDocument


class ReaderAuthoringTests(unittest.TestCase):
    def test_font_theme_and_unchanged_preview_do_not_reparse_markdown(self):
        view=MarkdownView()
        view.resize(750,600)
        view.show()
        source='# Demo\n\n## Input\n\n**Bold** and `code`.\n\n| n | value |\n|---|---|\n|1|2|\n\n```cpp\n  std::cout << 42;\n```\n\n'+('Paragraph\n\n'*100)
        calls=[]
        theme=theme_name()
        original=QTextDocument.setMarkdown
        def count(document,*args):
            calls.append(1)
            return original(document,*args)
        try:
            with patch.object(QTextDocument,'setMarkdown',new=count):
                view.show_markdown(source,hide_title='Demo')
                APP.processEvents()
                contents=view.toPlainText()
                headings=list(view.headings)
                cursor=view.document().find('std::cout')
                view.setTextCursor(cursor)
                view.set_text_size(14)
                select_theme("light")
                view.refresh_theme()
                inline=view.document().find("code")
                self.assertEqual(inline.charFormat().foreground().color().name(),colors()["string"])
                view.show_markdown(source,hide_title='Demo',preserve_position=True)
                APP.processEvents()
                self.assertEqual(len(calls),1)
                self.assertEqual(view.toPlainText(),contents)
                self.assertEqual(view.headings,headings)
                self.assertEqual(view.textCursor().selectedText(),'std::cout')
                self.assertIn('  std::cout << 42;',contents)
                self.assertFalse(view.openExternalLinks())
        finally:
            select_theme(theme)
            view.close();view.deleteLater();APP.processEvents()

    def test_student_preview_is_public_bounded_and_matches_reader(self):
        draft=ProblemDraft.from_package(build_problem())
        sample=next(t for t in draft.tests if t['visibility']=='sample')
        sample['input']='x'*6000
        sample.pop('answer',None)
        draft.document['authoring']={'secret':'private teacher notes'}
        editor=ProblemEditor(DEFAULTS,draft=draft)
        editor.resize(1250,800);editor.show()
        try:
            editor.show_student_preview();APP.processEvents()
            dialog=editor.student_preview_dialog
            panel=dialog.reader
            public=panel.problem
            self.assertEqual(panel.audience_label.text(),'Bản học sinh')
            self.assertEqual(editor.student_preview_action.text(),'Xem bản học sinh')
            self.assertEqual(public['solutions'],[])
            self.assertNotIn('authoring',public)
            self.assertNotIn('generator',public)
            self.assertEqual(len(public['tests']),3)
            self.assertTrue(all(t['visibility']=='sample' for t in public['tests']))
            self.assertLessEqual(len(public['tests'][0]['input'].encode()),4096)
            self.assertTrue(public['tests'][0]['input_truncated'])
            self.assertEqual(public['tests'][0]['answer'],'')
            self.assertFalse(panel.samples.cards[0].input.copy_button.isEnabled())
            self.assertFalse(panel.solution_button.isVisible())
            self.assertFalse(panel.submit_button.isVisible())
            self.assertNotEqual(panel.message.text(),'')
            self.assertIn('DZERO27.INP',panel.limits_line.text())
            dialog.resize(520,650);APP.processEvents()
            self.assertFalse(panel.online_button.isVisible())
            self.assertFalse(panel.reader_page.sidebar.isVisible())
            self.assertEqual(draft.tests[0]['input'],'x'*6000)
            (ROOT/'build').mkdir(exist_ok=True)
            dialog.grab().save(str(ROOT/'build/student-reader-preview.png'))
            dialog.close();APP.processEvents()
            self.assertIsNone(editor.student_preview_dialog)
            editor.grab().save(str(ROOT/'build/teacher-markdown-preview.png'))
        finally:
            editor.close();editor.deleteLater();APP.processEvents()

    def test_real_generator_preview_reports_sample_count_and_duplicates(self):
        with tempfile.TemporaryDirectory(prefix='author-preview-') as folder:
            peer=Peer([str(CORE)])
            try:
                config=dict(seed=2027,fields=[dict(name='n',type='int',min=1,max=1)],groups=[dict(id='random',pattern='random',count=24)])
                identifier=peer.request('author',dict(mode='preview',config=config,artifact_file=str(Path(folder)/'preview.json')))
                event,_=peer.until(lambda e:e.get('request_id')==identifier and e.get('event')=='finished')
                result=event['result']
                self.assertEqual(result['status'],'ok',result)
                self.assertEqual(result['count'],24)
                self.assertEqual(result['preview_count'],3)
                self.assertEqual(result['duplicate_inputs'],2)
                self.assertEqual(len({p['input_hash'] for p in result['previews']}),1)
                editor=ProblemEditor(DEFAULTS)
                dialog=GenerationDialog(editor.draft.payload['generator_settings'],DEFAULTS,editor)
                try:
                    dialog.job_event('finished',result)
                    self.assertIn('3 Input',dialog.preview_caption.text())
                    self.assertIn('24 test',dialog.preview_caption.text())
                    self.assertIn('2 Input',dialog.message.text())
                    self.assertIn('byte',dialog.preview_tabs.tabToolTip(1))
                finally:
                    dialog.close();dialog.deleteLater();editor.close();editor.deleteLater();APP.processEvents()
            finally:
                peer.close()
                for stream in (peer.process.stdin,peer.process.stdout,peer.process.stderr):stream.close()


if __name__=='__main__':
    unittest.main(verbosity=2)
