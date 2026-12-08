"""Full Blockly compiler/runtime, real Rust author pipeline and offline Qt/JS integration."""
import os
# Headless CI nests Chromium inside the execution sandbox; product startup keeps Chromium sandboxing on.
os.environ.setdefault('QTWEBENGINE_DISABLE_SANDBOX','1')
os.environ.setdefault('QTWEBENGINE_CHROMIUM_FLAGS','--disable-gpu')
from copy import deepcopy
from collections import deque
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
import uuid

from test_m2 import APP, CORE, TOOLS, SLOT_ERRORS, wait_for
from test_m1 import Peer
from PySide6.QtCore import QCoreApplication,QEvent,Qt
from apps.desktop.blockly.compiler import CompileError,compile_workspace
from apps.desktop.blockly.codec import pack,unpack
from apps.desktop.blockly.model import EXAMPLES,Builder,defaults,example,from_nocode
from apps.desktop.blockly.runtime import Context,MAX_BITS
from apps.desktop.generation_model import defaults as no_defaults,recipe_fields
from apps.desktop.generation_ui import GenerationDialog
from apps.desktop.main_window import MainWindow
from apps.desktop.author_model import ProblemDraft

ROOT=Path(__file__).resolve().parents[1]


def run_program(workspace,context=None,seed=2027,index=1):
    result=compile_workspace(workspace)
    with tempfile.TemporaryDirectory(prefix='magide-blockly-runtime-')as folder:
        path=Path(folder)/'generator.py';path.write_text(result.source,encoding='utf-8')
        process=subprocess.run([sys.executable,str(path),str(seed),str(index)],input=json.dumps(context or{}).encode(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=folder,timeout=10)
        return process.returncode,process.stdout.decode('utf-8'),process.stderr.decode('utf-8')


def walk_blocks(value):
    if isinstance(value,dict):
        if str(value.get('type','')).startswith('mag_'):yield value
        for item in value.values():yield from walk_blocks(item)
    elif isinstance(value,list):
        for item in value:yield from walk_blocks(item)


class CompilerTests(unittest.TestCase):
    def test_bit_operations_match_python_for_signed_and_big_integers(self):
        import operator
        ctx=Context(0);big=2**256+2**127+5
        for a in(-big,-13,-1,0,1,13,big):
            for b in(-1024,-1,0,1,1025):
                for name,op in(('bit_and',operator.and_),('bit_or',operator.or_),('bit_xor',operator.xor)):
                    self.assertEqual(ctx.bits(name,a,b),op(a,b),(name,a,b))
            self.assertEqual(ctx.bits('bit_not',a),~a);self.assertEqual(ctx.bits('popcount',a),a.bit_count());self.assertEqual(ctx.bits('bit_length',a),a.bit_length());self.assertEqual(ctx.bits('lowbit',a),a&-a)
            for k in(0,1,64,256,513):
                self.assertEqual(ctx.bits('shl',a,k),a<<k);self.assertEqual(ctx.bits('shr',a,k),a>>k)
                self.assertEqual(ctx.bits('bit_get',a,k),(a>>k)&1)
                self.assertEqual(ctx.bits('bit_set',a,k),a|(1<<k));self.assertEqual(ctx.bits('bit_clear',a,k),a&~(1<<k));self.assertEqual(ctx.bits('bit_flip',a,k),a^(1<<k))
                self.assertEqual(ctx.bits('bit_mask',k),2**k-1)
        self.assertEqual(ctx.bits('shr',-7,10**100),-1);self.assertEqual(ctx.bits('shr',7,10**100),0);self.assertEqual(ctx.bits('shl',0,10**100),0)
        for name,args in(('shl',(1,MAX_BITS)),('bit_mask',(MAX_BITS+1,)),('bit_get',(1,-1)),('bit_set',(1,MAX_BITS)),('bit_mask',(-1,)),('bit_xor',(True,1)),('bit_not',('1',))):
            with self.subTest(name=name,args=args),self.assertRaises(ValueError):ctx.bits(name,*args)

    def test_bit_formulas_preserve_power_and_work_in_generator_bounds(self):
        b=Builder();n=b.node;state=b.workspace([
            n('random',dict(VAR='x',MIN='1 << 128',MAX='bit_mask(256)',ROLE='data')),
            n('write',dict(EXPR='[13 & 10, 13 | 10, bit_xor(13,10), ~13, 3 << 70, (2^256) >> 200, popcount(bit_mask(256)), bit_length(x), lowbit(12), (~5) & bit_mask(8), 2^10, bit_get(x,128)]'))])
        code,output,error=run_program(state,dict(pattern='min'))
        self.assertEqual(code,0,error);self.assertEqual(list(map(int,output.split())),[8,15,7,-14,3<<70,2**56,256,129,4,250,1024,1])
        for expression in('bit_xor(1)','popcount("x")','1 << True','~False'):
            bad=Builder();workspace=bad.workspace([bad.node('write',dict(EXPR=expression))])
            with self.subTest(expression=expression),self.assertRaises(CompileError):compile_workspace(workspace)

    def test_bit_value_blocks_execute_all_options_and_report_socket_errors(self):
        b=Builder();n=b.node;body=[]
        cases=[('bit_binary',dict(LEFT='13',OP=op,RIGHT='2'),expected)for op,expected in(('bit_and',0),('bit_or',15),('bit_xor',15),('shl',52),('shr',3))]
        cases += [('bit_not',dict(VALUE='5'),-6),('bit_get',dict(VALUE='10',BIT='1'),1),('bit_mask',dict(WIDTH='256'),2**256-1)]
        cases += [('bit_update',dict(VALUE='10',BIT='0',OP=op),v)for op,v in(('bit_set',11),('bit_clear',10),('bit_flip',11))]
        cases += [('bit_info',dict(VALUE='12',OP=op),v)for op,v in(('popcount',2),('bit_length',4),('lowbit',4))]
        for kind,fields,_ in cases:body += [n('assign',dict(VAR='result'),VALUE=n(kind,fields)),n('write',dict(EXPR='result'))]
        code,output,error=run_program(b.workspace(body));self.assertEqual(code,0,error);self.assertEqual(list(map(int,output.split())),[v for _,_,v in cases])
        b=Builder();bad=b.node('bit_binary',dict(OP='shl',LEFT='1',RIGHT='-1'));workspace=b.workspace([b.node('assign',dict(VAR='x'),VALUE=bad)])
        code,output,error=run_program(workspace);self.assertEqual(code,1);self.assertEqual(output,'');self.assertIn(bad['id'],error)
    def test_large_flat_workspace_roundtrips_and_broken_links_fail(self):
        b=Builder();state=b.workspace([b.node('write',dict(EXPR='1'))for _ in range(1000)])
        draft=ProblemDraft();draft.payload['generator_settings']['blockly']['workspace']=state
        restored=ProblemDraft.from_json(draft.serialize()).payload['generator_settings']['blockly']['workspace']
        self.assertEqual(compile_workspace(restored).program_hash,compile_workspace(state).program_hash)
        self.assertEqual(pack(unpack(state)),state)
        for target in ('missing',state['roots'][0]):
            broken=deepcopy(state);broken['blocks']['blocks'][-2]['next']={'block':target}
            with self.assertRaises(CompileError):compile_workspace(broken)

    def test_disabled_statement_does_not_execute_and_value_error_names_socket(self):
        b=Builder();bad=b.node('write',dict(EXPR='1/0'));bad['disabledReasons']=['MANUALLY_DISABLED']
        state=b.workspace([bad,b.node('write',dict(EXPR='7'))]);code,output,error=run_program(state)
        self.assertEqual((code,output),(0,'7\n'),error)
        b=Builder();value=b.node('expression',dict(EXPR='1/0'));state=b.workspace([b.node('assign',dict(VAR='x'),VALUE=value)])
        code,output,error=run_program(state);self.assertEqual(code,1);self.assertIn(value['id'],error);self.assertEqual(output,'')

    def test_nocode_budget_conversion_reserves_future_cases(self):
        fields=[dict(name='T',type='int',min=3,max=3),dict(name='cases',type='repeat',count='T',fields=[dict(name='n',type='int',min=1,max=8)])]
        state=from_nocode(fields,{'n':10})
        code,output,error=run_program(state,dict(pattern='max'))
        self.assertEqual(code,0,error);t,*values=map(int,output.split());self.assertEqual(t,3);self.assertEqual(sum(values),10);self.assertTrue(all(x>=1 for x in values))
        nested=deepcopy(fields);nested[1]['fields']=[dict(name='inner',type='repeat',count='1',fields=fields[1]['fields'])]
        with self.assertRaises(ValueError):from_nocode(nested,{'n':10})

    def test_all_starter_examples_compile_run_and_are_repeatable(self):
        for key,*_ in EXAMPLES:
            with self.subTest(key=key):
                a=run_program(example(key));b=run_program(example(key));self.assertEqual(a,b);self.assertEqual(a[0],0,a[2]);self.assertNotIn('\r',a[1])

    def test_generated_program_hash_ignores_canvas_position_and_tracks_semantics(self):
        state=example('array');first=compile_workspace(state);state['blocks']['blocks'][0].update(x=800,y=600,collapsed=True)
        self.assertEqual(compile_workspace(state).program_hash,first.program_hash)
        next(b for b in walk_blocks(state)if b['type']=='mag_random')['fields']['MAX']='200'
        self.assertNotEqual(compile_workspace(state).program_hash,first.program_hash)

    def test_unknown_or_orphan_blocks_duplicate_ids_scope_and_types_are_rejected(self):
        for mutation in ('unknown','unknown_field','duplicate','orphan','scope','type'):
            state=example('array');blocks=list(walk_blocks(state))
            if mutation=='unknown':blocks[1]['type']='run_arbitrary_js'
            if mutation=='unknown_field':blocks[1]['fields']['FUTURE_OPTION']='new_behavior'
            if mutation=='duplicate':blocks[1]['id']=blocks[0]['id']
            if mutation=='orphan':state['blocks']['blocks'].append(dict(type='mag_write',id='orphan',fields={'EXPR':'0'}))
            if mutation=='scope':blocks[1]['fields']['MAX']='missing'
            if mutation=='type':next(b for b in blocks if b['type']=='mag_array')['fields']['MIN']='"hello"'
            with self.subTest(mutation=mutation),self.assertRaises(CompileError):compile_workspace(state)

    def test_code_injection_fields_and_float_constants_do_not_execute(self):
        for value in ('__import__("os").system("bad")','(lambda: 2)()','1.5','a.__class__'):
            state=example('array');next(b for b in walk_blocks(state)if b['type']=='mag_random')['fields']['MAX']=value
            with self.subTest(value=value),self.assertRaises(CompileError):compile_workspace(state)

    def test_nocode_conversion_preserves_nested_input_and_records(self):
        for key in ('array','matrix','tree_queries','queries'):
            fields,_=recipe_fields(key,dict(no_defaults(),repeat=True,t_min=2,t_max=2,n_max=10,q_max=10))
            state=from_nocode(fields);code,output,error=run_program(state)
            self.assertEqual(code,0,(key,error));self.assertEqual(int(output.split()[0]),2)

    def test_functions_retry_maps_while_break_and_custom_python(self):
        b=Builder();n=b.node
        body=[n('assign',dict(VAR='x',EXPR='0')),
              n('retry',dict(TRIES='20',COND='x > 0'),BODY=[n('random',dict(VAR='x',MIN='0',MAX='10',ROLE='data',POLICY='pure'))]),
              n('assign',dict(VAR='d',EXPR='map()')),n('collection',dict(VAR='d',OP='put',KEY='1',VALUE='x')),
              n('while',dict(COND='x < 20'),BODY=[n('assign',dict(VAR='x',EXPR='x+1')),n('if',dict(COND='x >= 12'),THEN=[n('break')])]),
              n('assign',dict(VAR='answer',EXPR='double(x)')),n('write',dict(EXPR='[x, answer, d[1]]'))]
        function=n('python',dict(NAME='double',PARAMS='value:int',RETURNS='int',CODE='return value*2'))
        code,output,error=run_program(b.workspace(body,[function]));self.assertEqual(code,0,error)
        x,answer,previous=map(int,output.split());self.assertEqual(x,12);self.assertEqual(answer,24);self.assertGreater(previous,0)

    def test_raw_python_return_type_and_infeasible_retry_have_block_diagnostics(self):
        b=Builder();n=b.node;fn=n('python',dict(NAME='bad',PARAMS='',RETURNS='int',CODE='return "text"'))
        state=b.workspace([n('assign',dict(VAR='x',EXPR='bad()'))],[fn]);code,_,error=run_program(state)
        self.assertEqual(code,1);self.assertIn('MAGIDE_BLOCK_ERROR:',error);self.assertIn(fn['id'],error)
        b=Builder();n=b.node;retry=n('retry',dict(TRIES='2',COND='False'),BODY=[n('write',dict(EXPR='123'))]);state=b.workspace([retry])
        code,output,error=run_program(state);self.assertEqual(code,1);self.assertEqual(output,'');self.assertIn('MAGIDE_BLOCK_ERROR:',error)

    def test_big_math_unique_sign_patterns_and_resource_bounds(self):
        for unique in(False,True):
            a=Context(2027,distribution='clustered').array(100,-10**20,10**20,unique)
            self.assertLessEqual(max(a)-min(a),99 if unique else 32)
            if unique:self.assertEqual(len(set(a)),100)
        for pattern in ('positive','negative','nonzero','even','odd'):
            ctx=Context(2027,pattern=pattern);a=ctx.array(20,-100,100,True);self.assertEqual(len(set(a)),20)
            self.assertTrue(all(x>0 if pattern=='positive'else x<0 if pattern=='negative'else x!=0 if pattern=='nonzero'else x%2==0 if pattern=='even'else x%2!=0 for x in a))
        with self.assertRaises(ValueError):Context(0).array(100000,0,10**1000)
        with self.assertRaises(ValueError):Context(0).arith('^',2,10**9)
        with self.assertRaises(ValueError):Context(0).graph(10,1000)

    def test_graphs_are_exact_unique_connected_and_dag_is_acyclic(self):
        for directed,dag in ((False,False),(True,False),(True,True)):
            n=35;capacity=n*(n-1)//(1 if directed and not dag else 2)
            for m in (n-1,capacity):
                edges=Context(2027).graph(n,m,0,directed,True,dag);self.assertEqual(len(edges),m)
                canonical=[tuple(row)if directed else tuple(sorted(row))for row in edges];self.assertEqual(len(set(canonical)),m)
                graph=[[]for _ in range(n)];degree=[0]*n;direct=[[]for _ in range(n)]
                for a,b in edges:self.assertNotEqual(a,b);graph[a].append(b);graph[b].append(a);direct[a].append(b);degree[b]+=1
                seen={0};queue=deque([0])
                while queue:
                    for v in graph[queue.popleft()]:
                        if v not in seen:seen.add(v);queue.append(v)
                self.assertEqual(len(seen),n)
                if dag:
                    queue=deque(i for i in range(n)if degree[i]==0);visited=0
                    while queue:
                        visited+=1
                        for v in direct[queue.popleft()]:
                            degree[v]-=1
                            if degree[v]==0:queue.append(v)
                    self.assertEqual(visited,n)

    def test_set_iteration_and_list_conversion_are_stable_across_process_hash_seeds(self):
        b=Builder();n=b.node;state=b.workspace([n('assign',dict(VAR='S',EXPR="{'b','a','c'}")),n('foreach',dict(VAR='item',VALUES='S'),BODY=[n('write',dict(EXPR='item'))])])
        self.assertEqual(run_program(state)[1],'a\nb\nc\n')


class CoreTests(unittest.TestCase):
    def setUp(self):self.temp=tempfile.TemporaryDirectory(prefix='magide-m36-core-');self.root=Path(self.temp.name);self.peer=Peer([str(CORE)])
    def tearDown(self):
        self.peer.request('shutdown');self.peer.process.wait(timeout=5);self.peer.close()
        for stream in(self.peer.process.stdin,self.peer.process.stdout,self.peer.process.stderr):stream.close()
        self.temp.cleanup()
    def request(self,key='array',mode='preview',workspace=None,groups=None,**extra):
        compiled=compile_workspace(workspace or example(key));groups=groups or[dict(id='min',pattern='min',count=1),dict(id='max',pattern='max',count=1),dict(id='random',pattern='random',count=2)]
        config=dict(engine='blockly-v1',runtime_version='magide-blockly-1',program_hash=compiled.program_hash,seed=2027,total_count=sum(g['count']for g in groups),groups=groups)
        path=self.root/(uuid.uuid4().hex+'.json');params=dict(mode=mode,config=config,generator=dict(language='python',source=compiled.source),tools=TOOLS,artifact_file=str(path),batch_id='b0001',reference=dict(language='python',source='print(0)'));params.update(extra)
        rid=self.peer.request('author',params);event,events=self.peer.until(lambda e:e.get('request_id')==rid and e.get('event')in('finished','failed'),seconds=45)
        self.assertEqual(event['event'],'finished',event)
        return event['result'],json.loads(path.read_text(encoding='utf-8'))if path.exists()else None,events
    def test_preview_matches_batch_byte_for_byte_trace_and_group_seed_stability(self):
        result,data,_=self.request('permutation');self.assertEqual(result['status'],'ok',result)
        self.assertTrue(result['previews'][0]['blockly']['variables']);preview=data['tests']
        result,data,_=self.request('permutation','blockly');self.assertEqual(result['status'],'ok',result)
        self.assertEqual([t['input']for t in preview],[t['input']for t in data['tests'][:3]])
        self.assertTrue(all(t['answer']=='0\r\n'or t['answer']=='0\n'for t in data['tests']))
        r,other,_=self.request('permutation',groups=[dict(id='random',pattern='random',count=2)])
        self.assertEqual(r['status'],'ok',r);self.assertEqual(other['tests'][0]['input'],preview[2]['input'])

    def test_stateful_queries_never_delete_absent_values(self):
        result,data,_=self.request('stateful');self.assertEqual(result['status'],'ok',result)
        for test in data['tests']:
            lines=test['input'].splitlines();q=int(lines[0]);self.assertEqual(len(lines),q+1);values=set()
            for row in lines[1:]:
                kind,value=map(int,row.split())
                if kind==1:values.add(value)
                else:self.assertIn(value,values);values.remove(value)

    def test_bitmask_preview_and_saved_tests_match_exactly(self):
        result,data,_=self.request('bitmask');self.assertEqual(result['status'],'ok',result);preview=[t['input']for t in data['tests']]
        result,data,_=self.request('bitmask','blockly');self.assertEqual(result['status'],'ok',result)
        self.assertEqual(preview,[t['input']for t in data['tests'][:3]])
        for test in data['tests']:
            k,x,changed,ones=map(int,test['input'].split())
            self.assertTrue(0<=x<2**k);self.assertEqual(changed,x^(1<<(k-1)));self.assertEqual(ones,x.bit_count())
        self.assertEqual(int(data['tests'][1]['input'].split()[0]),256)

    def test_repeated_tree_queries_respect_budgets_and_tree_properties(self):
        result,data,_=self.request('tree_queries');self.assertEqual(result['status'],'ok',result)
        for test in data['tests']:
            values=iter(map(int,test['input'].split()));total_n=total_q=0
            for _ in range(next(values)):
                n,q=next(values),next(values);total_n+=n;total_q+=q;edges=[]
                for _ in range(n-1):edges.append((next(values),next(values)))
                self.assertEqual(len({tuple(sorted(e))for e in edges}),n-1)
                for _ in range(q):self.assertTrue(1<=next(values)<=n);self.assertTrue(1<=next(values)<=n)
            self.assertLessEqual(total_n,80);self.assertLessEqual(total_q,100);self.assertIsNone(next(values,None))

    def test_big_integer_bounds_and_validator_rollback(self):
        result,data,_=self.request('bignum');self.assertEqual(result['status'],'ok',result)
        self.assertEqual(int(data['tests'][0]['input']),0);self.assertEqual(int(data['tests'][1]['input']),2**256-1)
        result,data,_=self.request('array','blockly',validator=dict(language='python',source='raise SystemExit(1)'))
        self.assertEqual(result['status'],'data_error');self.assertIsNone(data)

    def test_runtime_error_has_block_identity_and_no_artifact(self):
        state=example('array');bad=next(b for b in walk_blocks(state)if b['type']=='mag_array');bad['fields'].update(MIN='1',MAX='0')
        result,data,_=self.request(workspace=state)
        self.assertEqual(result['status'],'runtime_error',result);self.assertIsNone(data);self.assertIn(bad['id'],result['diagnostic'])

    def test_cancel_blockly_execution_and_failed_reference_publish_nothing(self):
        result,data,_=self.request('array','blockly',reference=dict(language='python',source='raise SystemExit(9)'))
        self.assertEqual(result['status'],'runtime_error',result);self.assertIsNone(data)
        b=Builder();fn=b.node('python',dict(NAME='spin',PARAMS='',RETURNS='int',CODE='while True: pass'))
        compiled=compile_workspace(b.workspace([b.node('write',dict(EXPR='spin()'))],[fn]));path=self.root/'cancel.json'
        rid=self.peer.request('author',dict(mode='blockly',config=dict(engine='blockly-v1',runtime_version='magide-blockly-1',program_hash=compiled.program_hash,seed=2027,total_count=1,groups=[dict(id='random',pattern='random',count=1)]),generator=dict(language='python',source=compiled.source),tools=TOOLS,wall_ms=30000,artifact_file=str(path),reference=dict(language='python',source='print(0)')))
        self.peer.until(lambda e:e.get('request_id')==rid and e.get('event')=='author_progress'and e.get('result',{}).get('phase')=='generate')
        start=time.monotonic();self.peer.request('cancel',dict(job_id=rid))
        event,_=self.peer.until(lambda e:e.get('request_id')==rid and e.get('event')=='finished',seconds=5)
        self.assertEqual(event['result']['status'],'cancelled');self.assertFalse(path.exists());self.assertLess(time.monotonic()-start,3)


class UiTests(unittest.TestCase):
    def test_theme_switch_keeps_workspace_and_generator_source(self):
        from apps.desktop.theme import apply_theme
        before = self.js("JSON.stringify(window.magide.save().workspace)")
        source = self.blocks.generator()['source']
        try:
            apply_theme(APP, 'light')
            wait_for(lambda: self.js("document.documentElement.style.colorScheme") == 'light')
            self.assertEqual(self.js("JSON.stringify(window.magide.save().workspace)"), before)
            self.assertEqual(self.blocks.generator()['source'], source)
        finally:
            apply_theme(APP, 'dark')

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='magide-m36-ui-');self.root=Path(self.temp.name)
        self.window=MainWindow(CORE,test_mode=True,recovery_dir=self.root/'recovery');self.window.show();wait_for(lambda:self.window.core.ready)
        self.editor=self.window.new_problem_editor();self.editor.draft.set_reference('python','print(0)');self.editor.mark_modified()
        self.dialog=GenerationDialog(self.editor.draft.payload['generator_settings'],self.window.preferences,self.editor);self.editor.generation_dialog=self.dialog
        self.dialog.requested.connect(self.editor.begin_job);self.dialog.settings_saved.connect(self.editor.remember_settings);self.dialog.cancel_requested.connect(self.editor.cancel_requested)
        self.dialog.show();self.dialog.modes.setCurrentIndex(2);self.blocks=self.dialog.blockly_workbench;wait_for(lambda:self.blocks.host and self.blocks.host.loaded,seconds=15)
    def tearDown(self):
        if self.editor.busy:self.editor.cancel_requested.emit();wait_for(lambda:not self.editor.busy,seconds=10)
        self.dialog.reject();wait_for(lambda:not self.dialog.isVisible(),seconds=4)
        self.window.close();self.window.deleteLater();APP.processEvents();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);APP.processEvents();self.temp.cleanup()
    def js(self,script):
        result=[];self.blocks.host.page.runJavaScript('{'+script+'}',lambda value:result.append(value));wait_for(lambda:len(result)>0,seconds=5);return result[0]
    def test_real_canvas_edit_preview_one_click_create_and_saved_workspace(self):
        self.js("window.magide.workspace.getAllBlocks(false).find(b=>b.type==='mag_random').setFieldValue('20','MAX');window.magide.flush();true")
        wait_for(lambda:any(b.get('fields',{}).get('MAX')=='20'for b in walk_blocks(self.blocks.state['workspace'])))
        self.blocks.count.setText('6');self.dialog.create_button.click();wait_for(lambda:not self.dialog.isVisible(),seconds=40)
        self.assertEqual(len(self.editor.draft.tests),6,self.editor.message.text())
        for test in self.editor.draft.tests:
            n,*a=map(int,test['input'].split());self.assertLessEqual(n,20);self.assertEqual(len(a),n);self.assertEqual(set(a),set(range(n)))
        self.assertEqual(self.editor.draft.payload['generator_settings']['active_mode'],'blockly')
        saved=ProblemDraft.from_json(self.editor.draft.serialize());self.assertEqual(saved.payload['generator_settings']['blockly']['total_count'],6)
        self.assertTrue(any(b.get('fields',{}).get('MAX')=='20'for b in walk_blocks(saved.payload['generator_settings']['blockly']['workspace'])))

    def test_search_advanced_blocks_multiline_and_export_source(self):
        self.js("document.getElementById('search').value='hoan vi';document.getElementById('search').dispatchEvent(new Event('input'));true")
        self.assertIn('mag_permutation',json.loads(self.js("JSON.stringify(window.magide.workspace.getFlyout().getWorkspace().getAllBlocks(false).map(b=>b.type))")))
        self.blocks.examples.setCurrentIndex(self.blocks.examples.findData('functions'));self.blocks.use_example()
        wait_for(lambda:self.js("window.magide.workspace.getAllBlocks(false).some(b=>b.type==='mag_function')"))
        self.assertIn('def _fn_fib',self.blocks.result.source)
        self.blocks.preview_button.click();wait_for(lambda:not self.editor.busy and len(self.blocks.preview_data)>0,seconds=25)
        self.assertTrue(self.blocks.variables.topLevelItemCount()>0)
        self.blocks.restore_previous();self.assertEqual(self.blocks.result.features,['permutation','random','write'])

    def test_bit_blocks_are_searchable_and_generate_from_real_canvas(self):
        self.assertTrue(self.js("window.magide.workspace.getToolbox().getToolboxItems().some(item=>item.getName()==='Bit & mặt nạ')"))
        self.blocks.examples.setCurrentIndex(self.blocks.examples.findData('bitmask'));self.blocks.use_example()
        wait_for(lambda:self.js("window.magide.workspace.getAllBlocks(false).some(b=>b.type==='mag_bit_update')"))
        self.js("document.getElementById('search').value='XOR';document.getElementById('search').dispatchEvent(new Event('input'));true")
        self.assertIn('mag_bit_binary',json.loads(self.js("JSON.stringify(window.magide.workspace.getFlyout().getWorkspace().getAllBlocks(false).map(b=>b.type))")))
        self.js("window.magide.workspace.getAllBlocks(false).find(b=>b.type==='mag_bit_update').setFieldValue('bit_clear','OP');window.magide.flush();true")
        self.blocks.preview_button.click();wait_for(lambda:not self.editor.busy and bool(self.blocks.preview_data),seconds=25)
        for preview in self.blocks.preview_data:
            k,x,changed,ones=map(int,preview['input'].split());self.assertEqual(changed,x&~(1<<(k-1)));self.assertEqual(ones,x.bit_count())

    def test_canvas_connections_rename_busy_and_cosmetic_edits_keep_preview(self):
        self.js("const w=window.magide.workspace,m=w.getVariableMap(),v=m.getAllVariables().find(v=>v.getName()==='n');m.renameVariable(v,'size');window.magide.flush();true")
        wait_for(lambda:self.blocks.result is not None and any(v['name']=='size'for v in self.blocks.result.variables))
        self.assertTrue(any(b.get('fields',{}).get('LENGTH')=='size'for b in walk_blocks(self.blocks.state['workspace'])))
        self.js("const w=window.magide.workspace,b=w.newBlock('mag_write');b.initSvg();b.render();b.setFieldValue('42','EXPR');let tail=w.getTopBlocks(false).find(b=>b.type==='mag_start').getInputTargetBlock('BODY');while(tail.getNextBlock())tail=tail.getNextBlock();tail.nextConnection.connect(b.previousConnection);window.magide.flush();true")
        self.blocks.preview_button.click();wait_for(lambda:not self.editor.busy and bool(self.blocks.preview_data),seconds=25)
        self.assertTrue(self.blocks.input.toPlainText().endswith('42\n'));old=self.blocks.result.program_hash;preview=deepcopy(self.blocks.preview_data)
        self.js("window.magide.workspace.getTopBlocks(false)[0].moveBy(24,24);window.magide.flush();true")
        APP.processEvents();self.assertEqual(self.blocks.result.program_hash,old);self.assertEqual(self.blocks.preview_data,preview)
        self.blocks.set_busy(True);self.blocks.set_busy(False)
        self.assertFalse(self.js("window.magide.save().workspace.blocks.blocks.some(b=>b.editable===false||b.deletable===false||b.movable===false)"))

    def test_invalid_workspace_is_saved_on_close_and_modes_keep_independent_settings(self):
        self.blocks.seed.setText('2^32-1');self.blocks.count.setText('7')
        self.js("window.magide.workspace.getAllBlocks(false).find(b=>b.type==='mag_random').setFieldValue('undefined_name','MAX');window.magide.flush();true")
        wait_for(lambda:self.blocks.problem is not None)
        self.dialog.modes.setCurrentIndex(1);self.dialog.seed.setText('42');self.dialog.total_count.setValue(3);self.dialog.modes.setCurrentIndex(2)
        self.assertEqual(self.blocks.seed.text(),'2^32-1');self.assertEqual(self.blocks.count.text(),'7')
        self.dialog.reject();wait_for(lambda:not self.dialog.isVisible(),seconds=4)
        stored=self.editor.draft.payload['generator_settings']['blockly'];self.assertEqual(stored['seed_expression'],'2^32-1')
        self.assertTrue(any(b.get('fields',{}).get('MAX')=='undefined_name'for b in walk_blocks(stored['workspace'])))

    def test_small_viewport_and_native_import_from_nocode(self):
        self.dialog.resize(900,650);APP.processEvents()
        self.assertTrue(self.dialog.create_button.isVisible());self.assertTrue(self.blocks.preview_button.isVisible())
        self.assertGreater(self.blocks.splitter.width(),700)
        self.blocks.import_nocode(recipe_fields('matrix',no_defaults())[0]);self.assertIsNotNone(self.blocks.result)
        self.assertIn('matrix',self.blocks.result.features)

    def test_canvas_first_layout_settings_and_results_on_small_screen(self):
        self.dialog.resize(900,650);APP.processEvents()
        self.assertFalse(self.blocks.preview_panel.isVisible())
        self.assertGreater(self.blocks.host.view.width(),850);self.assertGreater(self.blocks.host.view.height(),400)
        self.blocks.settings_button.click();APP.processEvents()
        self.assertTrue(self.blocks.count.isVisible());self.assertTrue(self.blocks.seed.isVisible())
        self.assertEqual(self.blocks.inspector_stack.currentIndex(),1)
        self.blocks.count.setText('7');self.blocks.seed.setText('2^32-1')
        self.blocks.toggle_preview.click();self.assertEqual(self.blocks.inspector_stack.currentIndex(),0)
        self.assertFalse(self.blocks.settings_button.isChecked())
        self.blocks.close_inspector.click();APP.processEvents();self.assertFalse(self.blocks.preview_panel.isVisible())
        self.assertEqual(self.blocks.count.text(),'7');self.assertEqual(self.blocks.seed.text(),'2^32-1')
        self.blocks.preview_button.click();wait_for(lambda:not self.editor.busy and bool(self.blocks.preview_data),seconds=25)
        self.assertTrue(self.blocks.preview_panel.isVisible());self.assertTrue(self.blocks.toggle_preview.isChecked())

    def test_library_zoom_empty_guide_and_context_help_are_functional(self):
        errors=[];self.blocks.host.error.connect(errors.append)
        self.assertEqual(self.js("getComputedStyle(document.querySelector('.blocklyText')).fontSize"),'15px')
        self.assertEqual(self.js('window.magide.workspace.scale'),1)
        self.js("document.getElementById('zoom-in').click();true");self.assertGreater(self.js('window.magide.workspace.scale'),1)
        self.js("document.getElementById('zoom').click();document.getElementById('library').click();true")
        self.assertEqual(self.js('window.magide.workspace.scale'),1)
        self.assertTrue(self.js('window.magide.save().viewport.libraryHidden'))
        self.js("document.getElementById('search').value='hoan vi';document.getElementById('search').dispatchEvent(new Event('input'));true")
        self.assertFalse(self.js('window.magide.save().viewport.libraryHidden'))
        self.js("document.getElementById('clear-search').click();window.magide.workspace.getAllBlocks(false).find(b=>b.type==='mag_random').select();true")
        wait_for(lambda:self.js("!document.getElementById('block-help').hidden"))
        self.assertEqual(self.js("document.getElementById('block-title').textContent"),'Sinh số nguyên')
        self.blocks.set_workspace(example('empty'));wait_for(lambda:self.js("!document.getElementById('empty-guide').hidden"))
        self.js("document.getElementById('start-data').click();true")
        self.assertIn('mag_array',json.loads(self.js("JSON.stringify(window.magide.workspace.getFlyout().getWorkspace().getAllBlocks(false).map(b=>b.type))")))
        self.assertEqual(errors,[])

    def test_maximized_canvas_restores_with_escape_without_closing(self):
        from PySide6.QtTest import QTest
        self.assertFalse(hasattr(self.blocks, "focus_button"))
        QTest.keyClick(self.dialog,Qt.Key.Key_F11);APP.processEvents();self.assertTrue(self.dialog.isMaximized())
        QTest.keyClick(self.dialog,Qt.Key.Key_Escape);APP.processEvents()
        self.assertTrue(self.dialog.isVisible());self.assertFalse(self.dialog.isMaximized())

    def test_unknown_blocks_remain_intact_and_cached_python_is_rebuilt(self):
        state=defaults();state['workspace']['blocks']['blocks'][1]['type']='future_block'
        self.blocks.load_program(state);self.assertIsNotNone(self.blocks.problem);self.assertTrue(self.blocks.host.read_only_error)
        done=[];self.blocks.flush(lambda:done.append(True));wait_for(lambda:bool(done))
        self.assertEqual(self.blocks.snapshot()['workspace'],state['workspace'])
        state=defaults();state['generated_source']='raise RuntimeError("untrusted cache")'
        self.blocks.load_program(state);self.assertFalse(self.blocks.host.read_only_error)
        self.assertNotIn('untrusted cache',self.blocks.generator()['source'])

    def test_blockly_draft_recovery_preserves_program_and_seed(self):
        self.blocks.seed.setText('2^32-1');self.blocks.count.setText('7')
        self.js("window.magide.workspace.getAllBlocks(false).find(b=>b.type==='mag_random').setFieldValue('21','MAX');window.magide.flush();true")
        self.dialog.reject();wait_for(lambda:not self.dialog.isVisible(),seconds=4)
        self.assertTrue(self.window.autosave_now());expected=self.editor.draft.serialize();self.window.close()
        restored=MainWindow(CORE,test_mode=True,recovery_dir=self.root/'recovery')
        try:
            restored.show();APP.processEvents();self.assertEqual(restored.editor.draft.serialize(),expected)
            settings=restored.editor.draft.payload['generator_settings']['blockly'];self.assertEqual(settings['seed_expression'],'2^32-1')
            code,output,error=run_program(settings['workspace'],seed=2**32-1);self.assertEqual(code,0,error);self.assertLessEqual(int(output.split()[0]),21)
        finally:restored.close();restored.deleteLater()


if __name__=='__main__':
    result=unittest.main(verbosity=2,exit=False).result
    sys.exit(0 if result.wasSuccessful()and not SLOT_ERRORS else 1)
