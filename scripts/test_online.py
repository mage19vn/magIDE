"""Real QtWebEngine + loopback HTTP form tests; no account or remote submission is used."""
import os
os.environ.setdefault('QTWEBENGINE_DISABLE_SANDBOX','1')
os.environ.setdefault('QTWEBENGINE_CHROMIUM_FLAGS','--disable-gpu')
import json
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import time
import unittest
import subprocess
import sys
from unittest.mock import patch
from urllib.parse import parse_qs

from test_m2 import APP,CORE,SLOT_ERRORS,wait_for,fixture
from PySide6.QtCore import QCoreApplication,QEvent,QSettings,QUrl,QLockFile,Qt,QPoint
from PySide6.QtGui import QCloseEvent,QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from apps.desktop.main_window import MainWindow
from apps.desktop.online.catalog import OnlineProblem,allowed_page,origin,safe_external,submission_link
from apps.desktop.online.window import OnlineWindow

ROOT=Path(__file__).resolve().parents[1]
STYLE='body{background:#162131;color:#d7e6f0;font:16px Segoe UI,sans-serif;margin:34px}a{color:#98d5bd;margin-right:18px}h1{font-size:26px}textarea,input,select{background:#22354b;color:#edf8ff;border:1px solid #536f84;border-radius:6px;padding:9px;font:15px Consolas}textarea{display:block;width:90%;height:150px;margin:15px 0}button{background:#2c6c60;color:#e2fff2;border:0;border-radius:6px;padding:12px 20px;font:15px Segoe UI}small{color:#9db3c5}'

class FixtureHandler(BaseHTTPRequestHandler):
    posts=[]
    def log_message(self,*_):pass
    def send(self,body='',status=200,location=None,cookie=None):
        data=('<!doctype html><meta charset="utf-8"><style>'+STYLE+'</style>'+body).encode()
        self.send_response(status)
        if location:self.send_header('Location',location)
        if cookie:self.send_header('Set-Cookie',cookie)
        self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(data)));self.end_headers()
        try:self.wfile.write(data)
        except(BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
    def do_GET(self):
        if self.path.startswith('/failure'):self.send('Website fixture tạm ngừng',503);return
        if self.path.startswith('/slow'):time.sleep(.7)
        if self.path.startswith('/login'):
            self.send('<h1>Đăng nhập · website mẫu cục bộ</h1><form method="post" action="/login"><input name="user" value="fixture-student"><button id="login">Đăng nhập</button></form>');return
        if self.path.startswith('/submit/dzero27'):
            if 'session=fixture'not in self.headers.get('Cookie',''):self.send(status=302,location='/login');return
            self.send('<small>Website mẫu cục bộ · không gửi lên UniEdu</small><h1>Nộp DZERO27</h1><form method="post" action="/submit/dzero27"><select name="language"><option>Python</option><option>C++17</option></select><textarea name="code" id="code"></textarea><button id="submit">Nộp bài mẫu</button></form>');return
        if self.path.startswith('/submission/'):
            self.send('<h1>Kết quả fixture: AC</h1><p>Kết quả mô phỏng để kiểm thử điều hướng, không phải UniEdu.</p>');return
        login='Đã đăng nhập fixture'if 'session=fixture'in self.headers.get('Cookie','')else'Chưa đăng nhập'
        self.send('<small>Website mẫu cục bộ · không phải trang UniEdu thật</small><h1>DZERO27 · Giải mã tín hiệu vệ tinh</h1><p>Input: DZERO27.INP · Output: DZERO27.OUT</p><p>'+login+'</p><p>Tìm số chữ số 0 ở cuối N! với N ≤ 10¹⁸, lấy dư 10⁹+7.</p><pre>Input: 10\nOutput: 2</pre><a href="/submit/dzero27">Nộp bài</a><a href="/failure">Trang lỗi</a><a href="/login" target="_blank">Đăng nhập</a>')
    def do_POST(self):
        data=self.rfile.read(int(self.headers.get('Content-Length','0'))).decode();type(self).posts.append((self.path,parse_qs(data)))
        if self.path=='/login':self.send(status=303,location='/problem/dzero27',cookie='session=fixture; HttpOnly; SameSite=Lax; Path=/')
        else:self.send(status=303,location='/submission/42')

class PolicyTests(unittest.TestCase):
    def test_session_clear_does_not_delete_another_running_profiles_data(self):
        from apps.desktop.online.web_host import clear_session_files
        with tempfile.TemporaryDirectory()as folder:
            root=Path(folder);(root/'storage').mkdir();sentinel=root/'storage'/'keep';sentinel.write_text('other session')
            lock=QLockFile(str(root/'profile.lock'));self.assertTrue(lock.tryLock(0))
            try:
                with self.assertRaises(ValueError):clear_session_files(root)
                self.assertTrue(sentinel.exists())
            finally:lock.unlock()
    def test_exact_origin_and_discovered_submit_link(self):
        good='https://oj.uniedu.vn/problem/dzero27'
        self.assertTrue(allowed_page(good));self.assertTrue(allowed_page('https://oj.uniedu.vn:443/login'))
        for url in('http://oj.uniedu.vn','https://oj.uniedu.vn.evil.test/','https://name@oj.uniedu.vn/','file:///C:/secret','javascript:alert(1)','https://oj.uniedu.vn:bad/'):
            self.assertFalse(allowed_page(url),url)
        for url in('file:///C:/a','http://example.org','https://localhost/a','https://127.0.0.1/a','https://192.168.1.1/a'):self.assertFalse(safe_external(url))
        self.assertTrue(safe_external('https://example.org/docs'))
        self.assertIsNone(submission_link([dict(text='Nộp bài',url='https://other.test/submit/dzero27')]))
        self.assertEqual(submission_link([dict(text='Nộp bài',url='https://oj.uniedu.vn/actual-route/dzero27')]),'https://oj.uniedu.vn/actual-route/dzero27')

class OnlineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),FixtureHandler);cls.server.daemon_threads=True
        threading.Thread(target=cls.server.serve_forever,daemon=True).start()
        cls.problem=OnlineProblem(url=f'http://127.0.0.1:{cls.server.server_port}/problem/dzero27')
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close()
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='magide-online-');self.root=Path(self.temp.name);self.main=MainWindow(CORE,test_mode=True,recovery_dir=self.root/'recovery');self.main.show()
        self.settings=QSettings(str(self.root/'settings.ini'),QSettings.Format.IniFormat);self.window=OnlineWindow(self.main,self.problem,self.settings,self.root/'session');self.main.online_window=self.window
        self.editor=self.main.editor;self.editor.set_language('python');self.editor.setPlainText('# Tiếng Việt\n\nprint(2)\n')
        self.window.open_for_editor(self.editor);wait_for(lambda:self.window.host and not self.window.host.loading and self.window.submit_button.isEnabled(),seconds=15)
    def tearDown(self):
        self.main.close();self.main.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);APP.processEvents();QTest.qWait(70);self.temp.cleanup()
    def js(self,text):
        result=[];self.window.host.page.runJavaScript('{'+text+'}',lambda value:result.append(value));wait_for(lambda:bool(result));return result[0]
    def loaded(self,path):wait_for(lambda:self.window.host and not self.window.resetting and not self.window.host.loading and self.window.host.last_url.endswith(path),seconds=15)
    def login(self):
        self.window.submit_button.click();self.loaded('/login');self.js("document.getElementById('login').click();true");self.loaded('/problem/dzero27')
    def test_unsaved_unicode_full_copy_and_source_does_not_follow_active_tab(self):
        cursor=self.editor.textCursor();cursor.setPosition(0);cursor.setPosition(3,QTextCursor.MoveMode.KeepAnchor);self.editor.setTextCursor(cursor)
        self.window.copy_button.click();self.assertEqual(QApplication.clipboard().text(),self.editor.toPlainText())
        other=self.main.new_document();other.setPlainText('print(999)');self.window.refresh_sources();self.assertIs(self.window.selected_editor,self.editor)
        self.editor.appendPlainText('# thay đổi');wait_for(lambda:'Mã đã đổi'in self.window.source_status.text());self.assertNotEqual(QApplication.clipboard().text(),self.editor.toPlainText())
        self.window.copy_button.click();self.assertEqual(QApplication.clipboard().text(),self.editor.toPlainText())
        self.editor.document().setModified(False);self.main.close_tab(self.main.tabs.indexOf(self.editor));wait_for(lambda:self.window.selected_editor is None)
        self.assertFalse(self.window.copy_button.isEnabled())
    def test_login_submit_result_and_reload_never_reposts(self):
        self.login();self.window.submit_button.click();self.loaded('/submit/dzero27');text=self.editor.toPlainText();self.window.copy_button.click()
        self.js("document.getElementById('code').value="+json.dumps(QApplication.clipboard().text())+";document.getElementById('submit').click();true")
        self.loaded('/submission/42');self.assertEqual([x.replace('\r\n','\n')for x in FixtureHandler.posts[-1][1]['code']],[text]);count=len(FixtureHandler.posts)
        self.window.safe_reload();self.loaded('/submission/42');QTest.qWait(150);self.assertEqual(len(FixtureHandler.posts),count)
        self.assertFalse(self.window.host.page.history().canGoBack());self.assertEqual(self.editor.toPlainText(),text)
    def test_error_retry_and_loading_do_not_block_copy(self):
        self.window.host.load(self.problem.url.replace('/problem/dzero27','/failure'));wait_for(lambda:self.window.stack.currentWidget()is self.window.fallback)
        self.assertIn('Mã nguồn vẫn ở editor',self.window.error_text.text());self.window.copy_button.click();self.assertEqual(QApplication.clipboard().text(),self.editor.toPlainText())
        self.window.retry.click();self.loaded('/problem/dzero27');self.assertIs(self.window.stack.currentWidget(),self.window.host)
        self.window.host.load(self.problem.url.replace('/problem/dzero27','/slow'));wait_for(lambda:self.window.host.loading);self.window.copy_button.click();self.assertTrue(self.window.progress.isVisible());self.assertEqual(QApplication.clipboard().text(),self.editor.toPlainText())
        self.window.host.stop();wait_for(lambda:not self.window.host.loading)
    def test_remote_page_has_no_bridge_and_external_links_use_system_browser(self):
        self.assertTrue(self.window.host.profile.isOffTheRecord());self.assertIsNone(self.window.host.page.webChannel())
        self.assertEqual(self.js('typeof qt'),'undefined')
        with patch('apps.desktop.online.web_host.QDesktopServices.openUrl',return_value=True)as opened:
            self.window.host.open_external('https://example.org/path');self.assertEqual(opened.call_args.args[0].toString(),'https://example.org/path')
        previous=self.window.host.last_url;self.window.host.load('https://other.test/');self.assertEqual(self.window.host.last_url,previous);self.assertIn('Địa chỉ',self.window.notice.text())
        self.main.core.close();self.main.update_run_actions();self.assertTrue(self.main.online_action.isEnabled());self.assertTrue(self.window.copy_button.isEnabled())

    def test_keyboard_paste_and_copy_stay_inside_the_web_form(self):
        self.login();self.window.submit_button.click();self.loaded('/submit/dzero27');self.window.copy_button.click()
        # Offscreen Qt has no native active window, so document.hasFocus() can
        # stay false. Verify the actual editor target and keyboard behavior.
        view=self.window.host.view.focusProxy()or self.window.host.view;view.setFocus();self.js("document.getElementById('code').focus();true")
        wait_for(lambda:self.js("document.activeElement.id==='code'"))
        QTest.keyClick(view,Qt.Key.Key_V,Qt.KeyboardModifier.ControlModifier)
        wait_for(lambda:self.js("document.getElementById('code').value")==self.editor.toPlainText())
        self.js("document.getElementById('code').value='from website only';document.getElementById('code').focus();true")
        QTest.keyClick(view,Qt.Key.Key_A,Qt.KeyboardModifier.ControlModifier);QTest.keyClick(view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        wait_for(lambda:QApplication.clipboard().text()=='from website only')
        self.assertNotEqual(self.editor.toPlainText(),'from website only')

    def test_user_popup_link_opens_in_existing_webview(self):
        point=json.loads(self.js("JSON.stringify((()=>{const r=document.querySelector('a[target]').getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})())"))
        QTest.mouseClick(self.window.host.view.focusProxy()or self.window.host.view,Qt.MouseButton.LeftButton,pos=QPoint(int(point['x']),int(point['y'])))
        self.loaded('/login');self.assertIn('Đăng nhập',self.js('document.body.innerText'))
    def test_remembered_cookies_storage_and_clear_session(self):
        self.window.remember_action.setChecked(True);self.window.hide();self.window.open_for_editor(self.editor);self.loaded('/problem/dzero27')
        self.assertFalse(self.window.host.profile.isOffTheRecord());self.login();self.js("localStorage.setItem('fixture','saved');true");QTest.qWait(150)
        self.window.release_host();self.window.create_host();self.loaded('/problem/dzero27')
        # Cookie-store initialization is asynchronous after replacing a profile.
        # Check persistence once the stored cookie has actually been delivered.
        wait_for(lambda:any(bytes(c.name())==b'session'and bytes(c.value())==b'fixture'
                            for c in self.window.host.cookies.values()))
        self.window.safe_reload();self.loaded('/problem/dzero27')
        self.assertEqual(self.js("localStorage.getItem('fixture')"),'saved');self.assertIn('Đã đăng nhập fixture',self.js('document.body.innerText'))
        self.window.clear_session();wait_for(lambda:not self.window.resetting and self.window.host and not self.window.host.loading,seconds=15)
        self.assertNotEqual(self.js("localStorage.getItem('fixture')"),'saved');self.assertIn('Chưa đăng nhập',self.js('document.body.innerText'));self.assertTrue(self.window.copy_button.isEnabled())
    def test_enable_cache_after_login_preserves_cookie_and_storage(self):
        self.login();self.js("localStorage.setItem('fixture','current-session');true")
        post_count=len(FixtureHandler.posts)
        self.window.remember_checkbox.setChecked(True);self.loaded('/problem/dzero27')
        self.assertTrue(self.window.host.remember)
        self.assertIn('Đã đăng nhập fixture',self.js('document.body.innerText'))
        self.assertEqual(self.js("localStorage.getItem('fixture')"),'current-session')
        self.assertEqual(len(FixtureHandler.posts),post_count)
        self.assertEqual(self.window.host.profile.cachePath(),str((self.root/'session'/'cache').resolve()))
        self.window.shutdown();self.window.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);APP.processEvents()
        settings=QSettings(str(self.root/'settings.ini'),QSettings.Format.IniFormat)
        self.window=OnlineWindow(self.main,self.problem,settings,self.root/'session');self.main.online_window=self.window
        self.window.open_for_editor(self.editor);self.loaded('/problem/dzero27')
        self.assertTrue(self.window.remember_checkbox.isChecked())
        self.assertIn('Đã đăng nhập fixture',self.js('document.body.innerText'))
        self.assertEqual(self.js("localStorage.getItem('fixture')"),'current-session')
    def test_disable_cache_keeps_current_login_but_removes_saved_session(self):
        self.window.remember_checkbox.setChecked(True);self.loaded('/problem/dzero27');self.login()
        self.js("localStorage.setItem('fixture','session-only');true")
        self.window.remember_checkbox.setChecked(False);self.loaded('/problem/dzero27')
        self.assertTrue(self.window.host.profile.isOffTheRecord())
        self.assertIn('Đã đăng nhập fixture',self.js('document.body.innerText'))
        self.assertEqual(self.js("localStorage.getItem('fixture')"),'session-only')
        self.assertFalse((self.root/'session'/'storage').exists())
        self.window.release_host();self.window.create_host();self.loaded('/problem/dzero27')
        self.assertIn('Chưa đăng nhập',self.js('document.body.innerText'))
        self.assertTrue(self.js("localStorage.getItem('fixture') === null"))
    def test_cache_lock_falls_back_without_claiming_login_is_saved(self):
        root=self.root/'session';root.mkdir(parents=True,exist_ok=True)
        lock=QLockFile(str(root/'profile.lock'));self.assertTrue(lock.tryLock(0))
        try:
            self.window.remember_checkbox.setChecked(True);self.loaded('/problem/dzero27')
            self.assertFalse(self.window.host.remember)
            self.assertTrue(self.window.host.profile.isOffTheRecord())
            self.assertIn('chưa thể lưu',self.window.session_status.text())
        finally:lock.unlock()
    def test_enabling_cache_replaces_stale_saved_storage_with_current_session(self):
        self.window.remember_checkbox.setChecked(True);self.loaded('/problem/dzero27')
        self.login();self.js("localStorage.setItem('old-account-only','stale');true")
        self.window.shutdown();self.window.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);APP.processEvents()
        self.settings.setValue('online/remember',False)
        self.window=OnlineWindow(self.main,self.problem,self.settings,self.root/'session');self.main.online_window=self.window
        self.window.open_for_editor(self.editor);self.loaded('/problem/dzero27')
        self.assertIn('Chưa đăng nhập',self.js('document.body.innerText'))
        self.login();self.js("localStorage.setItem('current-account','current');true")
        self.window.remember_checkbox.setChecked(True);self.loaded('/problem/dzero27')
        self.assertTrue(self.js("localStorage.getItem('old-account-only') === null"))
        self.assertEqual(self.js("localStorage.getItem('current-account')"),'current')
    def test_login_cache_survives_independent_process_restart(self):
        for action in ('write','read','clear','clear'):
            result=subprocess.run([sys.executable,str(ROOT/'scripts/online_session_probe.py'),action,str(self.root/'process-probe'),self.problem.url],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=35)
            self.assertEqual(result.returncode,0,result.stderr[-3000:])
            self.assertIn('"status": "ok"',result.stdout)
    def test_popup_zoom_matches_page_and_existing_window_controls(self):
        self.window.popup_controls.set_zoom(150)
        self.assertAlmostEqual(self.window.zoom_factor(),1.5)
        self.assertAlmostEqual(self.window.host.view.zoomFactor(),1.5)
        self.window.zoom(-.1)
        self.assertEqual(self.window.popup_controls.percent,140)
        self.assertAlmostEqual(self.window.host.view.zoomFactor(),1.4)
        QTest.keyClick(self.window.host.view,Qt.Key.Key_0,Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.window.popup_controls.percent,100)
        self.assertAlmostEqual(self.window.host.view.zoomFactor(),1)
        before=self.window.size()
        QTest.keyClick(self.window,Qt.Key.Key_F11);APP.processEvents()
        self.assertTrue(self.window.isMaximized())
        QTest.keyClick(self.window.host.view,Qt.Key.Key_Escape);APP.processEvents()
        self.assertFalse(self.window.isMaximized())
        self.assertEqual(self.window.size(),before)

    def test_window_reused_minimized_and_no_markdown_source(self):
        flags=self.window.windowFlags()
        self.assertTrue(flags & Qt.WindowType.CustomizeWindowHint)
        self.assertFalse(flags & Qt.WindowType.WindowCloseButtonHint)
        self.assertFalse(flags & Qt.WindowType.WindowSystemMenuHint)
        old=self.window.host;self.window.compact.click();self.assertFalse(self.window.isVisible());self.main.open_online();self.assertIs(self.window.host,old)
        self.main.new_problem_editor();self.window.refresh_sources();self.assertEqual(self.window.sources.count(),2)
        self.window.resize(800,650);QTest.qWait(150);self.assertTrue(self.window.copy_button.isVisible());self.assertGreater(self.window.host.view.height(),250)
        QTest.keyClick(self.window,Qt.Key.Key_F11);self.assertTrue(self.window.isMaximized())
        self.window.toggle_maximized();self.assertFalse(self.window.isMaximized())
        if os.environ.get('MAGIDE_ONLINE_CAPTURE'):
            self.window.resize(1120,860);QTest.qWait(600);self.window.grab().save(str(ROOT/'docs/screenshots/m41-online-fixture.png'))

    def test_native_close_and_escape_keep_live_form_when_reopened(self):
        self.login();self.window.submit_button.click();self.loaded('/submit/dzero27')
        self.js("document.getElementById('code').value='unsent draft';true")
        host=self.window.host
        for dismiss in ('event','close','escape'):
            if dismiss=='event':
                event=QCloseEvent();APP.sendEvent(self.window,event)
                self.assertTrue(event.isAccepted())
            elif dismiss=='close':self.assertTrue(self.window.close())
            else:QTest.keyClick(self.window,Qt.Key.Key_Escape)
            self.assertFalse(self.window.isVisible())
            self.assertFalse(self.window.watch.isActive())
            self.assertFalse(self.window.closing)
            self.main.open_online();APP.processEvents()
            self.assertIs(self.window.host,host)
            self.assertTrue(self.window.watch.isActive())
            self.assertEqual(self.js("document.getElementById('code').value"),'unsent draft')

    def test_online_keeps_web_surface_opaque(self):
        with patch('apps.desktop.window_controls.fade_in')as fade:
            self.window.hide();self.window.open_for_editor(self.editor);APP.processEvents()
            fade.assert_not_called()
        self.assertEqual(self.window.windowOpacity(),1.0)

    def test_first_open_defers_web_host_and_cancelled_open_skips_creation(self):
        dialog=OnlineWindow(self.main,self.problem,self.settings,self.root/'deferred-session')
        try:
            with patch.object(dialog,'create_host')as create:
                dialog.open_for_editor(self.editor)
                create.assert_not_called()
                dialog.close();APP.processEvents()
                create.assert_not_called()
        finally:dialog.shutdown();dialog.deleteLater()

    def test_public_menu_bubble_and_problem_button_use_the_same_window(self):
        self.window.shutdown();self.window.deleteLater();self.main.online_window=None
        factory=OnlineWindow
        with patch('apps.desktop.online.window.OnlineWindow',side_effect=lambda main,**kw:factory(main,self.problem,**kw)):
            self.main.online_action.trigger()
        self.window=self.main.online_window;wait_for(lambda:self.window.submit_button.isEnabled())
        self.assertTrue(self.main.online_chip.isChecked());host=self.window.host
        self.main.online_chip.click();self.assertFalse(self.window.isVisible());self.assertFalse(self.main.online_chip.isChecked())
        data=fixture();data['id']='DZERO27';self.main.problem_widget.load_problem(data,'fixture.json')
        self.main.panels['statement'].show();APP.processEvents()
        self.assertTrue(self.main.problem_widget.online_button.isVisible())
        self.main.problem_widget.online_button.click();self.assertIs(self.window.host,host);self.assertTrue(self.window.isVisible());self.assertTrue(self.main.online_chip.isChecked())

if __name__=='__main__':
    result=unittest.main(verbosity=2,exit=False).result
    raise SystemExit(0 if result.wasSuccessful()and not SLOT_ERRORS else 1)
