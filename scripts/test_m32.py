"""Structured recipes, final-input validation and compact teacher UI against the real core."""
from copy import deepcopy
from collections import deque
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
import uuid
from unittest.mock import patch

from test_m2 import APP, CORE, TOOLS, SLOT_ERRORS, wait_for
from test_m1 import Peer
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from apps.desktop.author_model import ProblemDraft, digest
from apps.desktop.generation_model import RECIPES, defaults, recipe_fields, coverage, structured
from apps.desktop.generation_ui import GenerationDialog
from apps.desktop.main_window import MainWindow
from apps.desktop.recipe_editor import RecipeDialog, NodeDialog

ROOT=Path(__file__).resolve().parents[1]
REFERENCE=(ROOT/'examples/author/tree_queries.py').read_text(encoding='utf-8')
CPP=(ROOT/'examples/author/tree_queries.cpp').read_text(encoding='utf-8')
VALIDATOR=(ROOT/'examples/author/validate_tree_queries.py').read_text(encoding='utf-8')


def make_config(kind,**options):
    p=dict(defaults(),**options)
    if kind in ('tree','graph','dag','tree_queries') and 'n_max' not in options:p['n_max']=30
    fields,budgets=recipe_fields(kind,p)
    result=dict(seed=2027,total_count=8,fields=fields,groups=coverage(fields,'balanced',8),distribution='uniform')
    if structured(fields,budgets):result['engine']='structured-v1'
    if budgets:result['budgets']=budgets
    return result


def tree_config():
    return make_config('tree_queries',repeat=True,t_min=1,t_max=3,n_min=1,n_max=40,q_min=1,q_max=60,sum_n=80,sum_q=100)


def tree_oracle(text):
    data=iter(map(int,text.split()));answers=[];cases=next(data);sum_n=sum_q=0
    for _ in range(cases):
        n,q=next(data),next(data);sum_n+=n;sum_q+=q;graph=[[] for _ in range(n)]
        for _ in range(n-1):
            a,b=next(data)-1,next(data)-1;assert 0<=a<n and 0<=b<n and a!=b
            graph[a].append(b);graph[b].append(a)
        for _ in range(q):
            a,b=next(data)-1,next(data)-1;assert 0<=a<n and 0<=b<n
            distance=[-1]*n;distance[a]=0;queue=deque([a])
            while queue:
                u=queue.popleft()
                for v in graph[u]:
                    if distance[v]<0:distance[v]=distance[u]+1;queue.append(v)
            assert all(d>=0 for d in distance)
            answers.append(distance[b])
    assert sum_n<=80 and sum_q<=100 and next(data,None) is None
    return answers


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='magide-m32-');self.root=Path(self.temp.name);self.peer=Peer([str(CORE)])
    def tearDown(self):
        self.peer.request('shutdown');self.peer.process.wait(timeout=5);self.peer.close()
        for stream in (self.peer.process.stdin,self.peer.process.stdout,self.peer.process.stderr):stream.close()
        self.temp.cleanup()
    def request(self,**params):
        path=self.root/(uuid.uuid4().hex+'.json');params.setdefault('tools',TOOLS);params.setdefault('batch_id','b0001');params.setdefault('reference',dict(language='python',source='print(0)'))
        params.update(artifact_file=str(path));identifier=self.peer.request('author',params)
        event,events=self.peer.until(lambda e:e.get('request_id')==identifier and e.get('event') in ('finished','failed'),seconds=60)
        self.assertEqual(event['event'],'finished',event)
        return event['result'],json.loads(path.read_text(encoding='utf-8')) if path.exists() else None,events

    def test_all_quick_recipes_preview_and_repeatability(self):
        for kind,_,_ in RECIPES:
            if kind=='custom':continue
            with self.subTest(kind=kind):
                config=make_config(kind,n_max=20,q_max=30,r_max=5,c_max=7)
                result,data,_=self.request(mode='preview',config=config)
                self.assertEqual(result['status'],'ok',result);self.assertEqual(len(data['tests']),3)
                repeated,again,_=self.request(mode='preview',config=config)
                self.assertEqual(again,data)

    def test_repeated_tree_queries_budget_validator_and_two_reference_languages(self):
        for language,source in [('python',REFERENCE),('cpp',CPP)]:
            result,data,events=self.request(mode='nocode',config=tree_config(),reference=dict(language=language,source=source),validator=dict(language='python',source=VALIDATOR))
            self.assertEqual(result['status'],'ok',result);self.assertEqual(len(data['tests']),8)
            self.assertEqual(sum(e.get('event')=='author_progress' and e['result'].get('phase')=='compile' for e in events),2)
            for test in data['tests']:
                self.assertEqual(list(map(int,test['answer'].split())),tree_oracle(test['input']))
                self.assertEqual(test['input_validation']['input_hash'],digest(test['input']))
                self.assertEqual(test['provenance']['engine'],'structured-v1')

    def test_dense_directed_and_dag_have_exact_unique_edges(self):
        for directed,dag in [(False,False),(True,False),(True,True)]:
            kind='dag' if dag else 'graph';config=make_config(kind,n_min=40,n_max=40,directed=directed,edges_max=1560 if directed and not dag else 780)
            config['groups']=[dict(id='dense',pattern='graph_dense',count=1,size_mode='max')];config['total_count']=1
            result,data,_=self.request(mode='preview',config=config)
            self.assertEqual(result['status'],'ok',result)
            lines=data['tests'][0]['input'].splitlines();n,m=map(int,lines[0].split());edges=[tuple(map(int,s.split())) for s in lines[1:]]
            keys=edges if directed else [tuple(sorted(e)) for e in edges]
            self.assertEqual(len(edges),m);self.assertEqual(len(set(keys)),m);self.assertTrue(all(a!=b and 1<=a<=n and 1<=b<=n for a,b in edges))
            if dag:
                degree=[0]*(n+1);graph=[[] for _ in range(n+1)]
                for a,b in edges:graph[a].append(b);degree[b]+=1
                queue=deque(i for i in range(1,n+1) if not degree[i]);done=0
                while queue:
                    a=queue.popleft();done+=1
                    for b in graph[a]:
                        degree[b]-=1
                        if not degree[b]:queue.append(b)
                self.assertEqual(done,n)

    def test_complex_generation_work_is_bounded_and_large_tables_are_practical(self):
        config=make_config('graph',n_min=200,n_max=200,edges_max=19900)
        config['groups']=[dict(id='dense',pattern='graph_dense',count=1,size_mode='max')];config['total_count']=1
        start=time.monotonic();result,data,_=self.request(mode='preview',config=config)
        self.assertEqual(result['status'],'ok',result);self.assertEqual(len(data['tests'][0]['input'].splitlines()),19901)
        print(f' dense 19900 edges: {time.monotonic()-start:.3f}s',flush=True)
        config=make_config('intervals',n_min=1000,n_max=1000,q_min=30000,q_max=30000)
        config['groups']=[dict(id='random',pattern='random',count=1)];config['total_count']=1
        start=time.monotonic();result,data,_=self.request(mode='preview',config=config)
        self.assertEqual(result['status'],'ok',result)
        lines=data['tests'][0]['input'].splitlines();self.assertEqual(len(lines),30001)
        self.assertTrue(all(1<=a<=b<=1000 for a,b in (map(int,s.split()) for s in lines[1:])))
        print(f' dependent 30000 rows: {time.monotonic()-start:.3f}s',flush=True)
        bad=tree_config();bad['budgets']['n']=0
        result,data,_=self.request(mode='preview',config=bad)
        self.assertEqual(result['status'],'data_error');self.assertIsNone(data)

    def test_validator_rejection_diagnostics_and_export_revalidation(self):
        config=make_config('scalar',value_min='1',value_max='10')
        reject="import sys\nn=int(input())\nif n>1:\n print('n is too large');sys.exit(1)"
        result,data,_=self.request(mode='nocode',config=config,validator=dict(language='python',source=reject))
        self.assertEqual(result['status'],'data_error',result);self.assertIsNone(data);self.assertIn('n is too large',result['diagnostic']);self.assertIn('g-max',result['message'])
        cpp_validator='#include <iostream>\nint main(){long long n;std::cin>>n;if(n<0){std::cerr<<"negative";return 1;}}'
        result,data,events=self.request(mode='nocode',config=config,validator=dict(language='cpp',source=cpp_validator))
        self.assertEqual(result['status'],'ok',result)
        draft=ProblemDraft();draft.add_tests(data['tests']);draft.set_reference('python','print(0)')
        document=draft.package();document['tests'][0].update(input='-1\n',answer='0\n',answer_origin=dict(kind='manual',input_hash=digest('-1\n')))
        # Old validation metadata must never bypass the final check after editing.
        result,artifact,_=self.request(mode='export',audience='teacher',document=document,validator=dict(language='cpp',source=cpp_validator))
        self.assertEqual(result['status'],'data_error',result);self.assertIsNone(artifact);self.assertIn('negative',result['diagnostic'])

    def test_file_generation_uses_validator_and_invalid_schema_keeps_core_alive(self):
        source='import sys;print(sys.argv[2])'
        result,data,_=self.request(mode='file',file_mode='stdout',count=3,seed=2027,generator=dict(language='python',source=source),validator=dict(language='python',source='assert int(input())>0'))
        self.assertEqual(result['status'],'ok',result);self.assertEqual(len(data['tests']),3)
        for bad in [dict(fields=[]),dict(fields=[dict(name='x',type='array',length="__import__('os')",min=0,max=1)]),dict(fields=[dict(name='n',type='int',min=1,max=10),dict(name='a',type='array',length='n/0',min=0,max=1)])]:
            config=tree_config();config.update(bad)
            result,data,_=self.request(mode='preview',config=config);self.assertEqual(result['status'],'data_error',result);self.assertIsNone(data)
        result,data,_=self.request(mode='preview',config=tree_config());self.assertEqual(result['status'],'ok',result)

    def test_cancel_validator_publishes_no_artifact_and_unknown_engine_is_rejected(self):
        path=self.root/'cancel-validator.json'
        identifier=self.peer.request('author',dict(mode='preview',config=make_config('array',n_max=5),tools=TOOLS,artifact_file=str(path),
                                                  validator=dict(language='python',source='import time;time.sleep(2)'),wall_ms=5000))
        self.peer.until(lambda e:e.get('request_id')==identifier and e.get('event')=='author_progress' and e['result'].get('phase')=='validate')
        self.peer.request('cancel',dict(job_id=identifier))
        finished,_=self.peer.until(lambda e:e.get('request_id')==identifier and e.get('event')=='finished')
        self.assertEqual(finished['result']['status'],'cancelled');self.assertFalse(path.exists())
        bad=make_config('array');bad['engine']='future-engine'
        result,data,_=self.request(mode='preview',config=bad);self.assertEqual(result['status'],'data_error');self.assertIsNone(data)


class UiTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='magide-m32-ui-');self.root=Path(self.temp.name)
        self.window=MainWindow(CORE,test_mode=True,recovery_dir=self.root/'recovery');self.window.show();wait_for(lambda:self.window.core.ready)
        self.editor=self.window.new_problem_editor();self.editor.draft.set_reference('python',(ROOT/'examples/author/sum_array.py').read_text(encoding='utf-8'));self.editor.mark_modified()
    def tearDown(self):
        self.window.close();self.window.deleteLater();APP.processEvents();self.temp.cleanup()
    def dialog(self):
        dialog=GenerationDialog(self.editor.draft.payload['generator_settings'],self.window.preferences,self.editor)
        self.editor.generation_dialog=dialog;dialog.requested.connect(self.editor.begin_job);dialog.settings_saved.connect(self.editor.remember_settings);dialog.cancel_requested.connect(self.editor.cancel_requested)
        dialog.show();APP.processEvents();return dialog

    def test_one_click_creates_complete_batch_and_persists_recipe(self):
        dialog=self.dialog();dialog.total_count.setValue(12);dialog.strategy.setCurrentIndex(dialog.strategy.findData('balanced'))
        self.assertFalse(dialog.advanced.isVisible());self.assertIn('n',dialog.layout_view.toPlainText())
        dialog.create_button.click();wait_for(lambda:not dialog.isVisible(),seconds=40)
        self.assertEqual(len(self.editor.draft.tests),12,self.editor.message.text());self.assertTrue(all(self.editor.draft.ready(t) for t in self.editor.draft.tests))
        self.assertEqual(self.editor.draft.payload['generator_settings']['nocode']['ui']['strategy'],'balanced')
        self.assertEqual(self.editor.draft.payload['generator_settings']['nocode']['total_count'],12)

    def test_complex_parameters_preview_and_file_settings_stay_separate(self):
        dialog=self.dialog();dialog.recipe.setCurrentIndex(dialog.recipe.findData('tree_queries'));dialog.widgets['repeat'].setChecked(True)
        dialog.widgets['t_max'].setValue(3);dialog.widgets['n_max'].setValue(40);dialog.widgets['q_max'].setValue(60);dialog.widgets['sum_n'].setValue(80);dialog.widgets['sum_q'].setValue(100)
        self.assertEqual(dialog.config()['engine'],'structured-v1');self.assertIn('cases:',dialog.layout_view.toPlainText())
        dialog.total_count.setValue(14);dialog.preview_button.click();wait_for(lambda:not self.editor.busy)
        self.assertEqual(dialog.preview_tabs.count(),4);self.assertIsNotNone(dialog.preview_key)
        dialog.modes.setCurrentIndex(1)
        with patch('apps.desktop.generation_ui.QFileDialog.getOpenFileName',return_value=(str(ROOT/'examples/author/generate_folder.py'),'')):dialog.choose_generator()
        dialog.seed.setText('42');dialog.total_count.setValue(10);dialog.file_mode.setCurrentIndex(1)
        settings=dialog.settings_snapshot();self.assertEqual(settings['nocode']['total_count'],14);self.assertEqual(settings['file']['seed'],42)
        dialog.create_button.click();wait_for(lambda:not dialog.isVisible(),seconds=30)
        self.assertEqual(len(self.editor.draft.tests),10,self.editor.message.text())

    def test_composer_nested_nodes_dependent_bounds_and_budgets(self):
        config=tree_config();composer=RecipeDialog(config['fields'],config['budgets'],self.editor)
        self.assertGreater(composer.tree.topLevelItemCount(),1)
        repeat=composer.tree.topLevelItem(1);self.assertEqual(repeat.childCount(),4)
        composer.budget_name.setCurrentText('n');composer.budget_limit.setValue(90);composer.set_budget();self.assertEqual(composer.budgets['n'],90)
        node=NodeDialog(dict(name='r',type='int',min='l',max='n'),self.editor,only_integer=True)
        self.assertEqual(node.values()['min'],'l');self.assertEqual(node.values()['max'],'n')
        self.editor.draft.payload['generator_settings']['nocode']=dict(config,fields=composer.fields,budgets=composer.budgets)
        self.assertEqual(ProblemDraft.from_json(self.editor.draft.serialize()).payload['generator_settings']['nocode']['budgets']['n'],90)
        composer.deleteLater();node.deleteLater()

    def test_validator_failure_preserves_existing_tests_and_export_file(self):
        old=[dict(id=f's{i}',input='1\n',answer='0\n',visibility='sample',answer_origin=dict(kind='manual',input_hash=digest('1\n')))for i in range(3)]
        self.editor.draft.add_tests(old);self.editor.mark_modified();original=deepcopy(self.editor.draft.tests)
        self.editor.draft.payload['generator_settings']['validator']=dict(enabled=True,language='python',source='raise ValueError("rejected")')
        path=self.root/'existing.json';path.write_bytes(b'keep original')
        self.editor.request_export('teacher',path);wait_for(lambda:not self.editor.busy)
        self.assertEqual(path.read_bytes(),b'keep original');self.assertEqual(self.editor.draft.tests,original)
        self.editor.begin_job(dict(mode='nocode',config=make_config('array',n_max=10)))
        wait_for(lambda:not self.editor.busy);self.assertEqual(self.editor.draft.tests,original)

    def test_compatible_coverage_unique_order_and_small_window(self):
        for unique in (False,True):
            fields,_=recipe_fields('array',dict(defaults(),n_max=100,unique=unique,order='ascending'))
            groups=coverage(fields,'balanced',12);self.assertNotIn('descending',[g['pattern'] for g in groups])
            if unique:self.assertNotIn('equal',[g['pattern'] for g in groups])
        self.window.resize(1100,740);dialog=self.dialog();dialog.resize(900,650)
        self.assertTrue(dialog.create_button.isVisible());self.assertTrue(dialog.preview_tabs.isVisible())
        self.assertGreater(dialog.preview_tabs.width(),250);self.assertFalse(dialog.advanced.isVisible());dialog.reject()

    def test_group_editor_recovers_after_reducing_total_and_preserves_stress(self):
        dialog=self.dialog();dialog.custom_groups=[dict(id='min',pattern='min',count=5,size_mode='auto')]
        dialog.total_count.setValue(2)
        with self.assertRaises(ValueError):dialog.config()
        with patch('apps.desktop.generation_ui.GroupsDialog.exec',return_value=0) as opened:
            dialog.customize_groups();self.assertEqual(opened.call_count,1)
        from apps.desktop.generation_ui import GroupsDialog
        fields,_=recipe_fields('array',dict(defaults(),n_max=100))
        groups=GroupsDialog(coverage(fields,'stress',10),fields,10,dialog)
        self.assertEqual(groups.values()[-1]['size_mode'],'max')
        groups.deleteLater();dialog.reject()


if __name__=='__main__':
    result=unittest.main(verbosity=2,exit=False).result
    sys.exit(0 if result.wasSuccessful() and not SLOT_ERRORS else 1)
