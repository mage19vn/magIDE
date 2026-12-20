"""Rebuild approved MAG_BS student/teacher MGJ files and the bundled MGC contest."""
import argparse
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from apps.desktop.contest_package import ContestPackage, encode_contest, problem_from_bytes
from apps.desktop.package_io import convert
from apps.desktop.problem_ui import atomic_write
from apps.desktop.toolchains import resolve_tools
from mag_bs_reference import solve
from mag_bs_solutions import cpp_source
from mag_bs_cases import cases_for


def matches(actual,expected,floating):
    a,b=actual.split(),expected.split()
    if len(a)!=len(b):return False
    if not floating:return a==b
    try:return all(Decimal(x).is_finite() and abs(Decimal(x)-Decimal(y))<=Decimal('0.00001') for x,y in zip(a,b))
    except Exception:return False


def markdown(problem):
    def paras(text):return text.strip()+'\n\n'
    content='# '+problem['title']+'\n\n'+paras(problem['story'])
    content+='## Yêu cầu\n\n'+paras(problem['task'])
    content+='## Dữ liệu vào\n\n'+paras(problem['input'])
    content+='## Dữ liệu ra\n\n'+paras(problem['output'])
    content+='## Giới hạn\n\n'+'\n'.join('- '+item for item in problem['constraints'])+'\n\n'
    content+='## Ví dụ\n\n### Input\n\n```text\n'+problem['sample_input']+'```\n\n### Output\n\n```text\n'+problem['sample_output']+'```\n\n'
    content+='## Giải thích ví dụ\n\n'+paras(problem['explanation'])
    return content


def build(core,compiler=None):
    return build_collection(core,compiler,'mag-bs','MAG_BS','Bò và Mây · 25 chuyện MAG_BS',
        'Chặt nhị phân, nơi mỗi lần chặt đôi, bạn bỏ được nửa đống rắc rối. Mây chặt 25 bài, Bò đi tìm nửa kia.',
        cpp_source,cases_for,solve,floating_ids=(17,18,19,20))


def build_collection(core,compiler,folder,prefix,title,description,cpp_source,cases_for,solve,floating_ids=()):
    source=ROOT/'examples/author'/folder
    content=json.loads((source/'statements.json').read_text(encoding='utf-8'))
    tools=resolve_tools(dict(cpp=compiler or shutil.which('g++') or 'g++',python=sys.executable))
    cpp=tools['cpp'];environment=dict(os.environ)
    environment['PATH']=str(Path(cpp).resolve().parent)+os.pathsep+environment.get('PATH','')
    destination=ROOT/'examples/contests'/folder
    report=[];public_entries=[];documents=[];teacher_files=[];catalog=[]
    with tempfile.TemporaryDirectory(prefix=folder+'-verify-') as temporary:
        work=Path(temporary)
        for problem in content:
            identifier=problem['id'];kind=problem['source_number'];floating=kind in floating_ids
            stars=1 if problem['number']<=6 else 2 if problem['number']<=18 else 3
            assert stars==problem['difficulty_stars']
            code=cpp_source(kind);cpp_file=work/(identifier+'.cpp');exe=work/(identifier+'.exe')
            cpp_file.write_text(code,encoding='utf-8')
            compiled=subprocess.run([cpp,'-std=c++17','-O2',str(cpp_file),'-o',str(exe)],capture_output=True,env=environment,timeout=90)
            if compiled.returncode:raise ValueError(compiled.stderr.decode('utf-8','replace'))
            tests=[]
            for index,(name,input_text) in enumerate(cases_for(problem)):
                expected=solve(kind,input_text)
                if index==0:
                    assert matches(expected,problem['sample_output'],floating),(identifier,'sample changed')
                    expected=problem['sample_output']
                checked=subprocess.run([str(exe)],input=input_text.encode(),capture_output=True,env=environment,timeout=30)
                actual=checked.stdout.decode('utf-8')
                if checked.returncode or not matches(actual,expected,floating):
                    raise ValueError(f'{identifier} {name}: C++/oracle disagree: {actual[:200]!r} vs {expected[:200]!r}')
                assert len(input_text.encode())<=1024*1024 and len(expected.encode())<=1024*1024,(identifier,name)
                tests.append(dict(id=f't{index+1:03d}_{name}',visibility='sample' if index<3 else 'private',input=input_text,answer=expected))
            checker=dict(type='float' if floating else 'tokens',version=1)
            if floating:checker.update(absolute_tolerance=0.00001,relative_tolerance=0)
            document=dict(format='magide.problem',schema_version=1,kind='judge',audience='contest',id=identifier,
                          title=problem['title'],difficulty_stars=stars,statement_md=markdown(problem),
                          languages=['cpp','python'],limits=dict(wall_ms=problem['seconds']*1000,memory_mib=256,output_bytes=8388608),
                          checker=checker,io=dict(mode='stdio'),solutions=[],tests=tests)
            encoded=convert(json.dumps(document,ensure_ascii=False,separators=(',',':')).encode(),encode=True,core_path=core)
            entry=problem_from_bytes(encoded,core)
            public_entries.append(entry);documents.append((identifier+'.mgj',encoded))
            teacher=dict(document);teacher.pop('audience',None)
            teacher['solutions']=[dict(language='cpp',source=code,explanation_md=problem.get('teacher') or ('# Lập luận tham chiếu\n\n'+problem['topic']+'\n\nDùng chặt nhị phân thông thường, giữ đúng quy tắc và điều kiện biên trong câu chuyện. Lời giải dưới đây là bản đối chiếu dùng để kiểm tra toàn bộ bộ test.'))]
            teacher_raw=convert(json.dumps(teacher,ensure_ascii=False,separators=(',',':')).encode(),encode=True,core_path=core)
            problem_from_bytes(teacher_raw,core)
            teacher_files.append((identifier+'-teacher.mgj',teacher_raw))
            catalog.append(dict(id=identifier,title=problem['title'],file=identifier+'.mgj',difficulty_stars=stars))
            item=dict(id=identifier,stars=stars,tests=len(tests),samples=3,checker=checker['type'],cpp_vs_oracle='PASS',bytes=len(encoded))
            report.append(item)
            print(f'{identifier}: {stars} stars, {len(tests)} tests, C++/oracle PASS',flush=True)
    contest=ContestPackage(title,description,0,public_entries)
    mgc=encode_contest(contest,core)
    manifest=dict(format='magide.contest',schema_version=1,id=f'{folder}-{len(content)}',title=contest.title,description=contest.description,package=prefix+'.mgc',problems=catalog)
    destination.mkdir(parents=True,exist_ok=True)
    for name,data in documents:atomic_write(destination/name,data)
    for name,data in teacher_files:atomic_write(source/name,data)
    atomic_write(destination/(prefix+'.mgc'),mgc)
    atomic_write(destination/'contest.json',(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n').encode())
    result=dict(problems=report,tests=sum(item['tests'] for item in report),stars={str(s):sum(item['stars']==s for item in report) for s in range(1,4)},mgc_bytes=len(mgc),mgj_bytes=sum(len(raw) for _,raw in documents),sha256=hashlib.sha256(mgc).hexdigest())
    output=ROOT/'build'/(folder+'-integration');output.mkdir(parents=True,exist_ok=True)
    (output/'build-report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({key:value for key,value in result.items() if key!='problems'},indent=2),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--core',type=Path,default=ROOT/'target/debug/magide-core.exe')
    parser.add_argument('--cpp')
    args=parser.parse_args();build(args.core,args.cpp)
