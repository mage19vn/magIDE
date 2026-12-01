"""Check V3 defaults on a blank profile with all networking/capture disabled."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from apps.bay_mo.configuration import PortableConfig
from apps.bay_mo.controller import PetController
from apps.bay_mo.model import atomic_json,clean_preferences


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--folder",type=Path,required=True);args=parser.parse_args()
    source=ROOT/"Bầy Mo 1.4.4/config.json";folder=args.folder.resolve()
    assert folder.is_relative_to(ROOT.resolve())
    assert source.read_bytes()==(folder/"config.json").read_bytes(),"The package must contain exactly the current V3 defaults."
    config=PortableConfig(folder,environ={})
    gift=json.loads((folder/"gift.json").read_text(encoding="utf-8-sig"))
    expected=clean_preferences({**gift,**config.initial_preferences()})
    source_gift=source.parent/"gift.json"
    assert source_gift.read_bytes()==(folder/"gift.json").read_bytes()
    app=QApplication.instance()or QApplication([]);app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="baymo-v14-defaults-",dir=ROOT/"build")as directory:
        profile=Path(directory);settings=QSettings(str(profile/"preferences.ini"),QSettings.Format.IniFormat)
        with patch.object(sys,"frozen",True,create=True),patch.object(sys,"executable",str(folder/"BayMo.exe")):
            controller=PetController(app,settings=settings,test_mode=True,profile_dir=profile,config_dir=folder,notification_db=profile/"missing.db")
        try:
            for key,value in expected.items():
                if key!="visible":assert controller.preferences[key]==value,f"Incorrect default: {key}"
            assert controller.config.telegram_token==config.telegram_token
            assert not controller.telegram.requests and not controller.sharing.active and not controller.sharing.pending
            assert not controller.sharing.permissions and not controller.sharing.record.get("sources")
            assert not (folder/"sharing-consent.dat").exists()
            result={"status":"ok","v3_config_equal":True,"v3_gift_equal":True,"preferences_verified":len(expected),"network_requests":0,"camera_sessions":0,
                    "source_sha256":hashlib.sha256(source.read_bytes()).hexdigest()}
            atomic_json(ROOT/"build/baymo-v14-defaults-check.json",result);print(json.dumps(result))
        finally:controller.shutdown();controller.deleteLater();app.processEvents()


if __name__=="__main__":main()
