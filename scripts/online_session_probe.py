"""A separate-process login persistence probe against the loopback test website."""
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('QTWEBENGINE_DISABLE_SANDBOX','1')
os.environ.setdefault('QTWEBENGINE_CHROMIUM_FLAGS','--disable-gpu')
from test_m2 import APP,CORE,wait_for
from PySide6.QtCore import QCoreApplication,QEvent,QSettings
from PySide6.QtTest import QTest
from apps.desktop.main_window import MainWindow
from apps.desktop.online.catalog import OnlineProblem
from apps.desktop.online.window import OnlineWindow

action,folder,url=sys.argv[1:]
assert action in ('write','read','clear')
assert urlsplit(url).hostname=='127.0.0.1'
root=Path(folder);root.mkdir(parents=True,exist_ok=True)
settings=QSettings(str(root/'settings.ini'),QSettings.Format.IniFormat)
if action=='write':settings.setValue('online/remember',True);settings.sync()
main=MainWindow(CORE,test_mode=True,recovery_dir=root/('recovery-'+action))
main.show()
window=OnlineWindow(main,OnlineProblem(url=url),settings,root/'session');main.online_window=window

def loaded(path):
    wait_for(lambda:window.host and not window.resetting and not window.host.loading and window.host.last_url.endswith(path),seconds=15)

def js(source):
    values=[];window.host.page.runJavaScript(source,values.append)
    wait_for(lambda:bool(values));return values[0]

try:
    window.open_for_editor(main.editor);loaded('/problem/dzero27')
    if action=='write':
        window.host.load(url.replace('/problem/dzero27','/submit/dzero27'));loaded('/login')
        js("document.getElementById('login').click();true");loaded('/problem/dzero27')
        js("localStorage.setItem('remember-probe','ok');true")
    elif action=='read':
        assert window.remember_checkbox.isChecked()
        assert not window.host.profile.isOffTheRecord()
        assert js("localStorage.getItem('remember-probe')")=='ok'
    else:
        window.clear_session();loaded('/problem/dzero27')
        assert js("localStorage.getItem('remember-probe') === null")
    text=js('document.body.innerText')
    assert ('Đã đăng nhập fixture'in text)==(action!='clear'),action
finally:
    main.close();main.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);APP.processEvents();QTest.qWait(100)
print(json.dumps(dict(action=action,status='ok',separate_process=True)))
