"""Rebuild reusable programs and a fully judged offline permutation problem."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from test_m1 import Peer
from apps.desktop.blockly.model import EXAMPLES,defaults,example
from apps.desktop.blockly.compiler import compile_workspace
from apps.desktop.author_model import ProblemDraft,digest

def write(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def main():
    output=ROOT/'examples/author';programs=output/'blockly';programs.mkdir(exist_ok=True)
    for key,*_ in EXAMPLES:
        settings=defaults();settings['workspace']=example(key);result=compile_workspace(settings['workspace'])
        settings.update(program_hash=result.program_hash,generated_source=result.source)
        write(programs/(key+'.blockly.json'),dict(format='magide.blockly',blockly=settings))
    settings=defaults();compiled=compile_workspace(settings['workspace'])
    groups=[dict(id=p,pattern=p,count=1,size_mode='auto')for p in('min','max','ascending','descending')]+[dict(id='random',pattern='random',count=8,size_mode='auto')]
    settings.update(groups=groups,total_count=12,strategy='custom',program_hash=compiled.program_hash,generated_source=compiled.source)
    reference=(output/'blockly_inversions.py').read_text(encoding='utf-8');cpp=(output/'blockly_inversions.cpp').read_text(encoding='utf-8')
    validator=dict(language='python',source=(output/'validate_blockly_permutation.py').read_text(encoding='utf-8'))
    tools=dict(python=sys.executable,cpp=shutil.which('g++')or'g++');peer=Peer([str(ROOT/'target/debug/magide-core.exe')])
    try:
        with tempfile.TemporaryDirectory(prefix='magide-blockly-examples-')as folder:
            def author(**params):
                path=Path(folder)/'artifact.json';path.unlink(missing_ok=True)
                params.update(tools=tools,artifact_file=str(path),wall_ms=3000)
                rid=peer.request('author',params);event,_=peer.until(lambda e:e.get('request_id')==rid and e.get('event')in('finished','failed'),seconds=90)
                assert event.get('result',{}).get('status')=='ok',event
                return json.loads(path.read_text(encoding='utf-8'))
            data=author(mode='blockly',config=dict(engine='blockly-v1',runtime_version='magide-blockly-1',program_hash=compiled.program_hash,seed=2027,total_count=12,groups=groups),generator=dict(language='python',source=compiled.source),reference=dict(language='python',source=reference),validator=validator,batch_id='b0001')
            draft=ProblemDraft();draft.document.update(id='BLOCKLY_PERMUTATION',title='Đếm nghịch thế của hoán vị',statement_md='''## Mô tả

Cho hoán vị **a** gồm n số nguyên từ **0 đến n−1**. Đếm số cặp vị trí (i, j) thỏa **i < j** và **aᵢ > aⱼ**.

## Input

- Dòng đầu chứa số nguyên n (1 ≤ n ≤ 100000).
- Dòng thứ hai chứa n phần tử của hoán vị, cách nhau bởi dấu cách.

## Output

In số cặp nghịch thế. Kết quả có thể vượt số nguyên 32 bit.

## Ghi chú

Với hoán vị `2 0 3 1`, có ba cặp nghịch thế: (2, 0), (2, 1), (3, 1).
''',limits=dict(wall_ms=2000,memory_mib=256,output_bytes=1048576))
            draft.set_reference('python',reference,'Duyệt từ trái sang phải. Fenwick đếm các phần tử trước đó ≤ aᵢ; phần còn lại tạo nghịch thế. O(n log n), bộ nhớ O(n).')
            draft.document['solutions'].append(dict(language='cpp',source=cpp,explanation_md='Cây Fenwick; dùng long long cho đáp án. O(n log n).'))
            for i,values in enumerate(([0],[2,0,3,1],[4,3,2,1,0])):
                text=str(len(values))+'\n'+' '.join(map(str,values))+'\n';answer=sum(a>b for j,a in enumerate(values)for b in values[j+1:])
                draft.add_tests([dict(id='sample'+str(i+1),input=text,answer=str(answer)+'\n',visibility='sample',answer_origin=dict(kind='manual',input_hash=digest(text)))])
            for test in data['tests']:
                _,*a=map(int,test['input'].split());expected=sum(x>y for j,x in enumerate(a)for y in a[j+1:])
                assert int(test['answer'])==expected
            draft.add_tests(data['tests'],auto_samples=False);draft.payload['generator_settings'].update(active_mode='blockly',blockly=settings,validator=dict(enabled=True,**validator));draft.sync_batch_number()
            write(output/'BLOCKLY_PERMUTATION.magide.json',draft.payload)
            for audience in('student','teacher'):
                package=author(mode='export',audience=audience,document=draft.package(),validator=validator)
                path=output/('BLOCKLY_PERMUTATION-'+audience+'.json');write(path,package)
                if audience=='student':
                    assert len(package['tests'])==3 and not package['solutions'] and 'authoring'not in package
                else:
                    rid=peer.request('problem_load',dict(path=str(path)));loaded,_=peer.until(lambda e:e.get('request_id')==rid)
                    for language,source in(('python',reference),('cpp',cpp)):
                        rid=peer.request('judge',dict(problem_path=str(path),package_hash=loaded['result']['problem']['package_hash'],language=language,source=source,tools=tools))
                        event,_=peer.until(lambda e:e.get('request_id')==rid and e.get('event')=='finished',seconds=90)
                        assert event['result']['verdict']=='AC',event
                        print(language,event['result']['verdict'],len(package['tests']))
            print(f'Saved {len(EXAMPLES)} reusable Blockly programs and draft/student/teacher problem packages.')
    finally:
        peer.request('shutdown');peer.process.wait(timeout=5);peer.close()
        for stream in(peer.process.stdin,peer.process.stdout,peer.process.stderr):stream.close()

if __name__=='__main__':main()
