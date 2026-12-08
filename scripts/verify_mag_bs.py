"""Judge every bundled MAG_BS package with real Rust, C++17 and Python processes."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from test_m1 import Peer
from apps.desktop.package_io import unpack
from apps.desktop.toolchains import resolve_tools
from mag_bs_reference import standalone_python


def verify(core,python_only=False):
    content=json.loads((ROOT/'examples/author/mag-bs/statements.json').read_text(encoding='utf-8'))
    tools=resolve_tools(dict(cpp='g++',python=sys.executable));peer=Peer([str(core)])
    records=[]
    def request(method,params):
        identifier=peer.request(method,params)
        event,_=peer.until(lambda value:value.get('request_id')==identifier and value.get('event') in ('finished','failed'),seconds=300)
        assert event['event']=='finished',event
        return event['result']
    try:
        for problem in content:
            path=ROOT/'examples/contests/mag-bs'/(problem['id']+'.mgj')
            loaded=request('problem_load',dict(path=str(path)))['problem']
            assert loaded['difficulty_stars']==problem['difficulty_stars']
            assert not loaded['solutions'] and loaded['audience']=='contest'
            assert all('input' not in test and 'answer' not in test for test in loaded['tests'] if test['visibility']=='private')
            teacher=json.loads(unpack((ROOT/'examples/author/mag-bs'/(problem['id']+'-teacher.mgj')).read_bytes(),core,required=True))
            sources=[('python',standalone_python(problem['source_number']))]
            if not python_only:sources.insert(0,('cpp',teacher['solutions'][0]['source']))
            for language,source in sources:
                result=request('judge',dict(problem_path=str(path),package_hash=loaded['package_hash'],language=language,source=source,tools=tools))
                assert result['verdict']=='AC' and result['passed']==len(loaded['tests']),(problem['id'],language,result)
                records.append(dict(id=problem['id'],language=language,verdict='AC',tests=result['passed']))
                print(f"{problem['id']} {language}: AC {result['passed']}/{len(loaded['tests'])}",flush=True)
        path=ROOT/'examples/contests/mag-bs/MAG_BS11.mgj'
        loaded=request('problem_load',dict(path=str(path)))['problem']
        for label,source,expected in (
            ('different_decimal_precision',"import sys,math\na=sys.stdin.read().split()\nprint('\\n'.join(format(math.sqrt(float(x)),'.6f') for x in a[1:]))\n",'AC'),
            ('reject_nan',"import sys\nn=int(sys.stdin.readline());print('\\n'.join(['nan']*n))\n",'WA'),
            ('reject_low_precision',"import sys,math\na=sys.stdin.read().split()\nprint('\\n'.join(format(math.sqrt(float(x)),'.3f') for x in a[1:]))\n",'WA')):
            result=request('judge',dict(problem_path=str(path),package_hash=loaded['package_hash'],language='python',source=source,tools=tools))
            assert result['verdict']==expected,(label,result)
            print(f'Float checker {label}: {expected}',flush=True)
        output=ROOT/'build/mag-bs-integration';output.mkdir(parents=True,exist_ok=True)
        report=dict(status='ok',problems=25,submissions=records,cpp_python_pairs=not python_only,float_checker=['precision accepted','NaN rejected','bad rounding rejected'])
        (output/'judge-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        return report
    finally:
        peer.close()
        for stream in(peer.process.stdin,peer.process.stdout,peer.process.stderr):stream.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--core',type=Path,default=ROOT/'target/debug/magide-core.exe');parser.add_argument('--python-only',action='store_true');args=parser.parse_args();verify(args.core,args.python_only)
