"""Build a small, isolated CPython runtime for Windows portable Blockly/reference execution."""
from pathlib import Path
import shutil
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'build/embedded-python'

def build():
    if sys.platform!='win32':raise SystemExit('Portable CPython bundling currently targets Windows.')
    source=Path(sys.base_prefix);version=f'{sys.version_info.major}{sys.version_info.minor}'
    DEST.mkdir(parents=True,exist_ok=True)
    for name in('python.exe',f'python{version}.dll','python3.dll','vcruntime140.dll','vcruntime140_1.dll','LICENSE.txt'):
        path=source/name
        if path.is_file():shutil.copyfile(path,DEST/name)
    dlls=DEST/'DLLs';dlls.mkdir(exist_ok=True)
    for path in(source/'DLLs').iterdir():
        if path.suffix.lower()in('.pyd','.dll')and path.name not in('_tkinter.pyd','tcl86t.dll','tk86t.dll'):shutil.copyfile(path,dlls/path.name)
    excluded={'site-packages','__pycache__','test','tests','idlelib','tkinter','ensurepip','venv','turtledemo'}
    with zipfile.ZipFile(DEST/f'python{version}.zip','w',zipfile.ZIP_DEFLATED,compresslevel=6)as z:
        for path in(source/'Lib').rglob('*.py'):
            rel=path.relative_to(source/'Lib')
            if any(part in excluded for part in rel.parts)or path.name in('sitecustomize.py','usercustomize.py'):continue
            z.write(path,rel.as_posix())
    (DEST/f'python{version}._pth').write_text(f'python{version}.zip\nDLLs\n.\n',encoding='ascii')
    print('Portable CPython:',DEST,'bytes:',sum(p.stat().st_size for p in DEST.rglob('*')if p.is_file()))

if __name__=='__main__':build()
