"""Real webview smoke, with an optional loopback-only form fixture for portable builds."""
from urllib.parse import urlsplit
from PySide6.QtCore import QTimer,QSettings
from PySide6.QtWidgets import QApplication
from .catalog import DZERO27,OnlineProblem
from .window import OnlineWindow

def start(main,finish,fixture_url=None):
    if fixture_url:
        parsed=urlsplit(fixture_url)
        if parsed.scheme!='http'or parsed.hostname!='127.0.0.1'or not parsed.port or parsed.path!='/problem/dzero27':
            finish(False,{'error':'Online smoke fixtures must use the local loopback test server.'});return
        problem=OnlineProblem(url=fixture_url)
    else:problem=DZERO27
    editor=main.editor;editor.set_language('python');source='# Mã chưa lưu\n\nprint(2)\n';editor.setPlainText(source)
    settings=QSettings(str(main.recovery.root/'online-smoke.ini'),QSettings.Format.IniFormat)
    window=OnlineWindow(main,problem,settings=settings,session_root=main.recovery.root/'online-smoke-session');main.online_window=window
    window.open_for_editor(editor);state={'step':0};timer=QTimer(window);timer.setInterval(40)
    def poll():
        try:
            host=window.host
            if host is None:return
            if not host.loading and host.last_error:raise RuntimeError(host.last_error)
            if state['step']==0 and not host.loading and window.stack.currentWidget()is host:
                window.copy_button.click()
                if QApplication.clipboard().text()!=source:raise AssertionError('Source clipboard mismatch')
                if host.page.webChannel()is not None:raise AssertionError('Remote page must have no native bridge')
                if not fixture_url:
                    timer.stop();finish(True,{'target':host.last_url,'title':host.page.title(),'submit_link':window.submit_url,'clipboard':True,'live':True});return
                if not window.submit_url:return
                state['step']=1;window.submit_button.click()
            elif state['step']==1 and not host.loading and host.last_url.endswith('/login'):
                state['step']=2;host.page.runJavaScript("document.getElementById('login').click()")
            elif state['step']==2 and not host.loading and host.last_url.endswith('/problem/dzero27'):
                state['step']=3;window.submit_button.click()
            elif state['step']==3 and not host.loading and host.last_url.endswith('/submit/dzero27'):
                import json
                state['step']=4;host.page.runJavaScript('document.getElementById("code").value='+json.dumps(source)+';document.getElementById("submit").click()')
            elif state['step']==4 and not host.loading and host.last_url.endswith('/submission/42'):
                timer.stop();finish(True,{'fixture':True,'clipboard':True,'login':True,'result_page':host.last_url,'webchannel':False})
        except Exception as error:timer.stop();finish(False,{'error':str(error)})
    timer.timeout.connect(poll);timer.start()
