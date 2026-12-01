"""Verify exported generators with bundled CPython, without system Python/Node on PATH."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from apps.desktop.blockly.compiler import compile_workspace
from apps.desktop.blockly.model import Builder,example

def main():
    python=ROOT/'dist/MagIDE/_internal/python/python.exe';env=dict(os.environ,PATH=str(Path(os.environ['SystemRoot'])/'System32'),PYTHONPATH='')
    with tempfile.TemporaryDirectory(prefix='MagIDE portable ')as folder:
        b=Builder();huge=b.workspace([b.node('write',dict(EXPR='2^10000'))])
        checks=[]
        for key,state in [('permutation',example('permutation')),('bigint_10001_bits',huge),('tree_queries',example('tree_queries')),('bitmask',example('bitmask'))]:
            path=Path(folder)/'bộ sinh độc lập.py';path.write_text(compile_workspace(state).source,encoding='utf-8')
            args=[str(path),'2027','1']
            actual=subprocess.run([str(python),*args],cwd=folder,env=env,input=b'',capture_output=True,timeout=15)
            expected=subprocess.run([sys.executable,*args],cwd=folder,input=b'',capture_output=True,timeout=15)
            assert actual.returncode==expected.returncode==0,(key,actual.stderr,expected.stderr)
            assert actual.stdout==expected.stdout,key
            checks.append(dict(program=key,bytes=len(actual.stdout)))
        result=dict(status='ok',python=str(python),exported_generators=checks)
        (ROOT/'build/blockly-portable-exports.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))

if __name__=='__main__':main()
