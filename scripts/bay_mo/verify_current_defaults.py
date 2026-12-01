"""Verify saved defaults in an isolated first run; never connect to the real bot."""
import json
import os
from pathlib import Path
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from apps.bay_mo.controller import PetController
from apps.bay_mo.configuration import PortableConfig
from apps.bay_mo.model import clean_preferences,atomic_json


def main():
    report=json.loads((ROOT/"build/baymo-current-settings-release.json").read_text(encoding="utf-8"))
    folder=Path(report["folder"]).resolve()
    assert folder.parent==ROOT.resolve()
    config=PortableConfig(folder,environ={});expected=clean_preferences(config.initial_preferences())
    app=QApplication.instance()or QApplication([]);app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(prefix="baymo-defaults-",dir=ROOT/"build")as directory:
        profile=Path(directory);assert profile.resolve().is_relative_to((ROOT/"build").resolve())
        settings=QSettings(str(profile/"preferences.ini"),QSettings.Format.IniFormat)
        controller=PetController(app,settings=settings,test_mode=True,profile_dir=profile,config_dir=folder,notification_db=profile/"no-notification-store.db")
        try:
            for key,value in expected.items():
                if key!="visible":assert controller.preferences[key]==value,f"Default differs: {key}"
            assert controller.config.telegram_token==config.telegram_token
            assert not controller.sharing.active and not controller.sharing.pending
            assert not controller.telegram.requests
            assert not(profile/"chat.json").exists()
            result={"status":"ok","preferences_verified":len(expected),"telegram_defaults_verified":True,
                    "network_requests":0,"sharing_session_started":False,"real_notification_store_opened":False}
            atomic_json(ROOT/"build/baymo-current-defaults-check.json",result)
            print(json.dumps(result))
        finally:
            controller.shutdown();controller.deleteLater();app.processEvents()


if __name__=="__main__":main()
