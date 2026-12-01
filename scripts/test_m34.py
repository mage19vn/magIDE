"""Math limits, per-case variable bounds and handwritten Input templates through the real core."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
import uuid

from test_m2 import APP, CORE, TOOLS, SLOT_ERRORS
from test_m1 import Peer
from apps.desktop.author_model import ProblemDraft, normalize_integer_bound
from apps.desktop.generation_model import apply_input_template, defaults, input_template, recipe_fields, scalar
from apps.desktop.generation_ui import GenerationDialog
from apps.desktop.math_input import MathInput, normalize_math
from apps.desktop.recipe_editor import NodeDialog, RecipeDialog


class MathTests(unittest.TestCase):
    def test_exact_integer_arithmetic_and_precedence(self):
        for source, expected in [("2^64",2**64),("2^64-1",2**64-1),("2^3^2",512),
                                 ("-2^2",-4),("(-2)^2",4),("2**8",256),("min(2^10,500)",500),
                                 ("max(1,3-10)",1),("(3+7)*10^2",1000),("−2×3",-6),("-7%3",-1)]:
            with self.subTest(source=source): self.assertEqual(normalize_math(source),str(expected))
        huge=normalize_integer_bound("2^20000")
        self.assertEqual(len(huge),6021);self.assertEqual(huge[:15],"398027684033796")
        self.assertEqual(normalize_math("10^6000+1"),"1"+"0"*5999+"1")

    def test_invalid_fractional_code_and_unbounded_arithmetic_are_rejected(self):
        for source in ("1.5", "1e3", "2^-1", "1/0", "__import__('os')", "a[0]", "2^2^1000", "2+", "min(1)"):
            with self.subTest(source=source), self.assertRaises(ValueError): normalize_math(source)
        widget=MathInput(0,100000,"10^5");self.assertEqual(widget.value(),100000)
        widget.setText("2^64")
        with self.assertRaises(ValueError):widget.value()
        widget.deleteLater()

    def test_node_keeps_entered_formulas_and_variable_bounds(self):
        node=NodeDialog(scalar("x",0,100),available={})
        node.maximum.setText("2^64-1");saved=node.values()
        self.assertEqual(saved['max'],str(2**64-1));self.assertEqual(saved['math']['max'],'2^64-1')
        reopened=NodeDialog(saved,available={});self.assertEqual(reopened.maximum.text(),'2^64-1')
        array=NodeDialog(dict(name='a',type='array',length='n',min=0,max='n'),available={'n':scalar('n',1,100)})
        self.assertEqual(array.values()['max'],'n');array.maximum.setText('n^2');self.assertEqual(array.values()['max'],'n^2')
        for d in (node,reopened,array):d.deleteLater()


class TemplateTests(unittest.TestCase):
    def test_reorder_group_and_repeat_scope(self):
        fields,_=recipe_fields('queries',dict(defaults(),repeat=True))
        template='t\ncases:\n    n q a\n    queries'
        result=apply_input_template(fields,template)
        self.assertEqual(input_template(result),template)
        self.assertTrue(result[1]['fields'][2]['join_previous'])
        self.assertNotIn('join_previous',fields[1]['fields'][2])
        for bad in ('t\ncases:\n n q\n a a\n queries', 't\ncases:\n a n q\n queries', 't\ncases:\n n q a', 't\nunknown'):
            with self.subTest(bad=bad),self.assertRaises(ValueError):apply_input_template(fields,bad)

    def test_editor_applies_handwritten_template_and_blocks_invalid_save(self):
        fields,budgets=recipe_fields('matrix',defaults());composer=RecipeDialog(fields,budgets)
        composer.layout_view.setPlainText('r\nc\na');composer.accept()
        self.assertFalse(composer.fields[1]['join_previous'])
        bad=RecipeDialog(fields,budgets);bad.layout_view.setPlainText('r');bad.accept()
        self.assertIn('thiếu biến',bad.message.text());self.assertEqual(bad.result(),0)
        composer.deleteLater();bad.deleteLater()

    def test_main_form_math_template_roundtrip_and_mode_restore(self):
        settings=ProblemDraft().payload['generator_settings'];dialog=GenerationDialog(settings,{})
        dialog.recipe.setCurrentIndex(dialog.recipe.findData('array'))
        dialog.widgets['n_max'].setText('2^5');dialog.widgets['value_min'].setText('0');dialog.widgets['value_max'].setText('n')
        dialog.total_count.setText('2^3');dialog.seed.setText('2^64-1');dialog.layout_view.setPlainText('n a')
        config=dialog.config();self.assertEqual(config['seed'],2**64-1);self.assertEqual(config['fields'][0]['max'],32)
        self.assertEqual(config['fields'][1]['max'],'n');self.assertTrue(config['fields'][1]['join_previous'])
        self.assertEqual(config['ui']['parameters']['n_max'],'2^5')
        self.assertEqual(config['ui']['input_template'],'n a')
        saved=dialog.settings_snapshot();restored=GenerationDialog(saved,{})
        self.assertEqual(restored.layout_view.toPlainText(),'n a');self.assertEqual(restored.widgets['n_max'].text(),'2^5')
        self.assertEqual(restored.seed.text(),'2^64-1')
        restored.modes.setCurrentIndex(1);self.assertTrue(restored.layout_view.isReadOnly())
        restored.modes.setCurrentIndex(0);self.assertFalse(restored.layout_view.isReadOnly());self.assertEqual(restored.layout_view.toPlainText(),'n a')
        restored.layout_view.setPlainText('a')
        with self.assertRaisesRegex(ValueError,'thiếu biến'):restored.config()
        restored.use_automatic_template();self.assertEqual(restored.layout_view.toPlainText(),'n\na')
        for d in (dialog,restored):d.deleteLater()

    def test_incomplete_formula_survives_mode_change_and_bad_count_stays_editable(self):
        dialog=GenerationDialog(ProblemDraft().payload['generator_settings'],{})
        dialog.recipe.setCurrentIndex(dialog.recipe.findData('array'));dialog.widgets['n_max'].setText('2^')
        dialog.modes.setCurrentIndex(1);dialog.modes.setCurrentIndex(0)
        self.assertEqual(dialog.widgets['n_max'].text(),'2^');self.assertTrue(dialog.message.text())
        dialog.widgets['n_max'].setText('2^5');dialog.total_count.setText('2^')
        dialog.modes.setCurrentIndex(1);self.assertEqual(dialog.modes.currentIndex(),0)
        dialog.total_count.setText('2^2');self.assertEqual(dialog.config()['total_count'],4)
        dialog.deleteLater()


class RealInputTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='magide-m34-');self.peer=Peer([str(CORE)])
    def tearDown(self):
        self.peer.request('shutdown');self.peer.process.wait(timeout=5);self.peer.close()
        for stream in (self.peer.process.stdin,self.peer.process.stdout,self.peer.process.stderr):stream.close()
        self.temp.cleanup()
    def generate(self,fields,engine='structured-v1',budgets=None):
        config=dict(seed=2027,fields=fields,groups=[dict(id='random',pattern='random',count=3)])
        if engine:config['engine']=engine
        if budgets:config['budgets']=budgets
        path=Path(self.temp.name)/(uuid.uuid4().hex+'.json')
        request=self.peer.request('author',dict(mode='preview',config=config,artifact_file=str(path),tools=TOOLS,batch_id='b0001',reference=dict(language='python',source='print(0)')))
        event,_=self.peer.until(lambda e:e.get('request_id')==request and e.get('event') in ('finished','failed'),seconds=30)
        self.assertEqual(event['result']['status'],'ok',event)
        return json.loads(path.read_text(encoding='utf-8'))['tests']

    def test_dependent_array_bounds_and_permutations(self):
        for upper,unique in [('n',False),('n-1',True),('n^2',False)]:
            fields,_=recipe_fields('array',dict(defaults(),n_min='2^1',n_max='2^5',value_min='0',value_max=upper,unique=unique))
            fields=apply_input_template(fields,'n a')
            for test in self.generate(fields):
                self.assertEqual(len(test['input'].splitlines()),1)
                n,*a=map(int,test['input'].split());self.assertEqual(len(a),n)
                self.assertTrue(all(0<=x<=(n*n if upper=='n^2' else n if upper=='n' else n-1)for x in a))
                if unique:self.assertEqual(set(a),set(range(n)))

    def test_same_line_arrays_strings_and_powers_work_in_both_engines(self):
        fields=[scalar('n',2,2),dict(name='a',type='array',length='n',min=7,max=7),dict(name='s',type='string',length='n',alphabet='x')]
        fields=apply_input_template(fields,'n a s')
        for engine in (None,'structured-v1'):
            for test in self.generate(fields,engine):self.assertEqual(test['input'],'2 7 7 xx\n')
        fields=[scalar('n',3,3),dict(name='a',type='array',length='n^2',min='2^64-1',max='2^64-1')]
        for test in self.generate(fields):self.assertEqual(test['input'],'3\n'+ ' '.join([str(2**64-1)]*9)+'\n')

    def test_handwritten_repeated_template_with_math_budget(self):
        fields,budgets=recipe_fields('array',dict(defaults(),repeat=True,t_min=2,t_max=2,n_min=2,n_max=2,value_min=1,value_max=1))
        fields=apply_input_template(fields,'t\ncases:\n    n a')
        for test in self.generate(fields,budgets={'n':'2^3'}):self.assertEqual(test['input'],'2\n2 1 1\n2 1 1\n')


if __name__=='__main__':
    result=unittest.main(verbosity=2,exit=False).result
    sys.exit(0 if result.wasSuccessful() and not SLOT_ERRORS else 1)
