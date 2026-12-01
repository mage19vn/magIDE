"""Build only Bầy Mo. Never includes MagIDE/Core/AI modules or personal settings."""
import argparse
import importlib.metadata
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--dist-root",type=Path,default=ROOT/"build/baymo-dist-v151")
    parser.add_argument("--defaults",type=Path,help="Use this saved config.json as the packaged first-run defaults")
    args=parser.parse_args()
    os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
    sys.path.insert(0,str(ROOT))
    config_data=None;config_bytes=None
    if args.defaults:
        config_bytes=args.defaults.read_bytes();config_data=json.loads(config_bytes.decode("utf-8-sig"))
        if not isinstance(config_data,dict)or not isinstance(config_data.get("preferences"),dict)or not isinstance(config_data.get("telegram"),dict):raise ValueError("Expected a valid saved config.json")
    from PySide6.QtWidgets import QApplication
    from apps.bay_mo.art import Art
    from apps.bay_mo import VERSION
    app=QApplication.instance()or QApplication([])
    resources=ROOT/"build/baymo-resources";resources.mkdir(parents=True,exist_ok=True)
    icon=resources/"BayMo.ico"
    if not Art().thumbnail("strawberry",256).save(str(icon),"ICO"):raise RuntimeError("Could not write pet icon")
    licenses=resources/"licenses";licenses.mkdir(exist_ok=True)
    for package in ("PySide6-Essentials","PySide6-Addons","shiboken6"):
        distribution=importlib.metadata.distribution(package)
        for item in distribution.files or []:
            if "/licenses/"in str(item).replace("\\","/"):
                target=licenses/package/Path(item).name;target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(distribution.locate_file(item),target)
    for candidate in (Path(sys.base_prefix)/"LICENSE.txt",Path(sys.base_prefix)/"LICENSE"):
        if candidate.is_file():shutil.copyfile(candidate,licenses/"Python-LICENSE.txt");break
    version=resources/"version.txt"
    numeric_version=tuple(map(int,VERSION.split(".")))+(0,)
    version.write_text(f'''VSVersionInfo(ffi=FixedFileInfo(filevers={numeric_version!r},prodvers={numeric_version!r},mask=0x3f,flags=0,OS=0x40004,fileType=0x1,subtype=0x0,date=(0,0)),kids=[StringFileInfo([StringTable('040904B0',[StringStruct('FileDescription','Bầy Mo — Desktop Pet'),StringStruct('ProductName','Bầy Mo'),StringStruct('FileVersion','{VERSION}'),StringStruct('ProductVersion','{VERSION}'),StringStruct('OriginalFilename','BayMo.exe')])]),VarFileInfo([VarStruct('Translation',[1033,1200])])])''',encoding="utf-8")
    command=[sys.executable,"-m","PyInstaller","--noconfirm","--windowed","--onedir","--name","BayMo",
             "--icon",str(icon),"--version-file",str(version),"--specpath",str(ROOT/"build/baymo-spec"),
             "--workpath",str(ROOT/"build/baymo-work"),"--distpath",str(args.dist_root.resolve()),"--paths",str(ROOT)]
    for module in ("apps.desktop","PySide6.QtWebEngineCore","PySide6.QtWebEngineWidgets","PySide6.QtQml","PySide6.QtQuick","PySide6.QtTest"):
        command += ["--exclude-module",module]
    for source,target in [(ROOT/"apps/bay_mo/assets","apps/bay_mo/assets"),
                          (ROOT/"apps/bay_mo/gift.json","apps/bay_mo"),(licenses,"licenses")]:
        command += ["--add-data",str(source)+os.pathsep+target]
    command += [str(ROOT/"run_bay_mo.py")]
    result=subprocess.call(command,cwd=ROOT)
    if result:return result
    output=args.dist_root.resolve()/"BayMo"
    shutil.copyfile(ROOT/"apps/bay_mo/gift.json",output/"gift.json")
    shutil.copyfile(ROOT/"apps/bay_mo/config.example.json",output/"config.json")
    shutil.copyfile(ROOT/"apps/bay_mo/.env.example",output/".env.example")
    shutil.copyfile(ROOT/"docs/bay-mo/GUI-NGUOI-THUONG.txt",output/"DOC-TRUOC-KHI-GUI.txt")
    shutil.copyfile(ROOT/"docs/bay-mo/TELEGRAM.md",output/"HUONG-DAN-TELEGRAM.md")
    if config_data is not None:
        from apps.bay_mo.configuration import PortableConfig
        from apps.bay_mo.model import atomic_json
        if args.defaults.read_bytes()!=config_bytes:raise ValueError("Source defaults changed during build; run again to use the newest file.")
        (output/"config.json").write_bytes(config_bytes)
        # V3 may omit gift_message in config.json; retain its gift.json fallback.
        source_gift=args.defaults.parent/"gift.json"
        if source_gift.is_file():shutil.copyfile(source_gift,output/"gift.json")
        guide=output/"HUONG-DAN-TELEGRAM.md"
        guide.write_text(guide.read_text(encoding="utf-8").replace("bản ZIP mới không chứa token thật","bản này có sẵn cấu hình config V3, gồm Telegram nếu đã đặt"),encoding="utf-8")
        atomic_json(ROOT/"build/baymo-v14-defaults-build.json",{"source":str(args.defaults.resolve()),"sha256":hashlib.sha256(config_bytes).hexdigest(),"packaged_equal":True})
    return 0


if __name__=="__main__":raise SystemExit(main())
