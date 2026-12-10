"""An unprivileged web page with its own browser profile and user-driven navigation."""
from ..ui_config import ui_value, ui_text
import json
from pathlib import Path
import shutil
from urllib.parse import urlsplit

from PySide6.QtCore import QLockFile,QUrl,Signal,Qt,QTimer
from shiboken6 import delete as delete_object
from PySide6.QtGui import QDesktopServices
from PySide6.QtNetwork import QNetworkCookie
from PySide6.QtWidgets import QMenu,QVBoxLayout,QWidget
from PySide6.QtWebEngineCore import QWebEnginePage,QWebEngineProfile,QWebEngineScript,QWebEngineSettings,QWebEngineUrlRequestInterceptor
from PySide6.QtWebEngineWidgets import QWebEngineView
from .catalog import allowed_page,origin,safe_external,submission_link

class RemoteOnly(QWebEngineUrlRequestInterceptor):
    def __init__(self,problem,parent):super().__init__(parent);self.problem=problem
    def interceptRequest(self,info):
        url=info.requestUrl();text=url.toString()
        if url.scheme()in('data','blob','about'):return
        if not allowed_page(text,self.problem)and not safe_external(text):info.block(True)

class Page(QWebEnginePage):
    blocked=Signal(str)
    external=Signal(str)
    form_started=Signal()
    def __init__(self,profile,problem,parent):super().__init__(profile,parent);self.problem=problem
    def acceptNavigationRequest(self,url,kind,main):
        if url.toString()=='about:blank':return True
        if not main:return allowed_page(url.toString(),self.problem)or safe_external(url.toString())
        if allowed_page(url.toString(),self.problem):
            if main and kind==self.NavigationType.NavigationTypeFormSubmitted:self.form_started.emit()
            return True
        if main:
            if kind==self.NavigationType.NavigationTypeLinkClicked and safe_external(url.toString()):self.external.emit(url.toString())
            else:self.blocked.emit('Trang chuyển sang địa chỉ ngoài UniEdu. Dùng nút Trình duyệt ngoài nếu cần đăng nhập qua dịch vụ khác.')
        return False

class OnlineHost(QWidget):
    started=Signal()
    finished=Signal(bool,str)
    progress=Signal(int)
    url_changed=Signal(str)
    notice=Signal(str)
    submit_found=Signal(str)
    def __init__(self,problem,session_root,remember=False,parent=None,*,force_temporary=False):
        super().__init__(parent);self.problem=problem;self.session_root=Path(session_root).resolve();self.remember=remember and not force_temporary;self.requested_remember=remember
        self.lock=None;self.closing=False;self.had_form=False;self.last_url=problem.url;self.last_error='';self.loading=False;self.stopped=False
        self.timeout=QTimer(self);self.timeout.setSingleShot(True);self.timeout.setInterval(30000);self.timeout.timeout.connect(lambda:self.stop('Trang chưa tải xong sau 30 giây. Bạn có thể thử lại hoặc dùng trình duyệt ngoài.'))
        if self.remember:
            try:
                self.session_root.mkdir(parents=True,exist_ok=True);self.lock=QLockFile(str(self.session_root/'profile.lock'))
                if not self.lock.tryLock(0):self.remember=False;self.last_error='Phiên website đang được cửa sổ khác sử dụng; lần này dùng phiên tạm.'
            except OSError:self.remember=False;self.last_error='Không lưu được phiên website; lần này dùng phiên tạm.'
        self.profile=QWebEngineProfile('MagIDE-UniEdu',self)if self.remember else QWebEngineProfile(self)
        if self.remember:
            self.profile.setPersistentStoragePath(str(self.session_root/'storage'));self.profile.setCachePath(str(self.session_root/'cache'))
            self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
            self.profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.DiskHttpCache)
            self.profile.setHttpCacheMaximumSize(100*1024*1024)
        else:
            self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
            self.profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
        self.cookies={};self.restore_script=None
        self.profile.cookieStore().cookieAdded.connect(self.cookie_added)
        self.profile.cookieStore().cookieRemoved.connect(self.cookie_removed)
        self.profile.cookieStore().loadAllCookies()
        self.interceptor=RemoteOnly(problem,self.profile);self.profile.setUrlRequestInterceptor(self.interceptor)
        self.profile.downloadRequested.connect(lambda item:(item.cancel(),self.notice.emit('Tải tệp bằng trình duyệt ngoài nếu cần.')))
        layout=QVBoxLayout(self);layout.setContentsMargins(ui_value('online.web_host.OnlineHost.__init__.setContentsMargins.1.0'),ui_value('online.web_host.OnlineHost.__init__.setContentsMargins.1.1'),ui_value('online.web_host.OnlineHost.__init__.setContentsMargins.1.2'),ui_value('online.web_host.OnlineHost.__init__.setContentsMargins.1.3'));self.view=QWebEngineView(self);layout.addWidget(self.view)
        self.page=Page(self.profile,problem,self.view);self.view.setPage(self.page)
        from ..theme_tokens import colors
        from PySide6.QtGui import QColor
        background=QColor(colors()['bg']);self.page.setBackgroundColor(background)  # No white flash before the first paint in dark theme.
        for attribute in('LocalContentCanAccessFileUrls','LocalContentCanAccessRemoteUrls','JavascriptCanAccessClipboard','JavascriptCanPaste','ErrorPageEnabled'):
            self.page.settings().setAttribute(getattr(QWebEngineSettings.WebAttribute,attribute),False)
        self.page.permissionRequested.connect(lambda permission:permission.deny())
        self.page.certificateError.connect(lambda error:(error.rejectCertificate(),self.notice.emit('Chứng chỉ website không hợp lệ; không tiếp tục kết nối.')))
        self.page.blocked.connect(self.notice);self.page.external.connect(self.open_external)
        self.page.form_started.connect(self.form_started);self.page.newWindowRequested.connect(self.new_window)
        self.page.loadingChanged.connect(self.loading_changed)
        self.page.urlChanged.connect(self.address_changed);self.view.loadProgress.connect(self.progress)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self.context_menu)
    @staticmethod
    def cookie_key(cookie):
        return (bytes(cookie.name()),cookie.domain().lstrip('.').casefold(),cookie.path())
    def cookie_added(self,cookie):
        self.cookies[self.cookie_key(cookie)]=QNetworkCookie(cookie)
    def cookie_removed(self,cookie):
        self.cookies.pop(self.cookie_key(cookie),None)
    def snapshot_session(self,callback):
        """Keep session data in memory only while switching this browser profile."""
        hostname=urlsplit(self.problem.url).hostname or ''
        completed=[False]
        def done(value):
            if self.closing or completed[0]:return
            completed[0]=True
            try:storage=json.loads(value)if isinstance(value,str)else{}
            except(ValueError,TypeError):storage={}
            if not isinstance(storage,dict):storage={}
            cookies=[QNetworkCookie(cookie)for cookie in self.cookies.values()
                     if not cookie.domain()or hostname==cookie.domain().lstrip('.')or hostname.endswith('.'+cookie.domain().lstrip('.'))]
            callback(dict(cookies=cookies,local=storage.get('local',{}),session=storage.get('session',{})))
        if not allowed_page(self.page.url().toString(),self.problem):done(None);return
        self.page.runJavaScript("JSON.stringify((()=>{try{return {local:Object.assign({},localStorage),session:Object.assign({},sessionStorage)}}catch(e){return {}}})())",done)
        QTimer.singleShot(1500,self,lambda:done(None))
    def restore_session(self,state,callback):
        """Seed cookies before the first request, storage before site scripts run."""
        self.loading=True;self.started.emit()
        storage={key:state.get(key,{})for key in('local','session')}
        script=QWebEngineScript();script.setName('magide-session-transfer');script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld);script.setRunsOnSubFrames(False)
        expected=origin(self.problem.url)
        script.setSourceCode("(()=>{if(location.origin!=="+json.dumps(expected)+")return;const s="+json.dumps(storage)+";try{localStorage.clear();sessionStorage.clear();for(const [k,v]of Object.entries(s.local))localStorage.setItem(k,v);for(const [k,v]of Object.entries(s.session))sessionStorage.setItem(k,v)}catch(e){}})();")
        self.restore_script=script;self.page.scripts().insert(script)
        self.profile.cookieStore().deleteAllCookies()
        cookies=state.get('cookies',[])
        if not cookies:callback();return
        store=self.profile.cookieStore();pending={self.cookie_key(cookie):bytes(cookie.value())for cookie in cookies};finished=[False]
        def complete():
            if finished[0]or self.closing:return
            finished[0]=True
            try:store.cookieAdded.disconnect(added)
            except(RuntimeError,TypeError):pass
            callback()
        def added(cookie):
            key=self.cookie_key(cookie)
            if key in pending and pending[key]==bytes(cookie.value()):pending.pop(key)
            if not pending:complete()
        store.cookieAdded.connect(added)
        for cookie in cookies:store.setCookie(cookie,QUrl(self.problem.url))
        QTimer.singleShot(2000,self,complete)
    def context_menu(self,point):
        menu=QMenu(ui_text(self))
        for name in('Cut','Copy','Paste','SelectAll'):menu.addAction(ui_text(self.page.action(getattr(QWebEnginePage.WebAction,name))))
        menu.exec(self.view.mapToGlobal(point))
    def form_started(self):self.had_form=True
    def address_changed(self,url):
        if allowed_page(url.toString(),self.problem):self.last_url=url.toString();self.url_changed.emit(self.last_url)
    def load(self,url=None):
        if self.closing:return
        target=url or self.problem.url
        if not allowed_page(target,self.problem):self.notice.emit('Địa chỉ không thuộc trang UniEdu đã chọn.');return
        self.stopped=False;self.loading=True;self.timeout.start();self.started.emit()
        self.page.setUrl(QUrl(target))  # Always a new GET, including retry/reload after form submission.
    def stop(self,message='Đã dừng tải trang.'):
        self.page.triggerAction(QWebEnginePage.WebAction.Stop);self.timeout.stop();self.stopped=True;self.loading=False
        if not self.closing:self.finished.emit(False,message)
    def open_external(self,url=None):
        target=url or self.last_url
        if not safe_external(target):self.notice.emit('Chỉ mở địa chỉ HTTPS công khai trong trình duyệt ngoài.');return False
        ok=QDesktopServices.openUrl(QUrl(target))
        if not ok:self.notice.emit('Không mở được trình duyệt. Bạn có thể sao chép địa chỉ ở thanh trên.')
        return ok
    def new_window(self,request):
        if not request.isUserInitiated():return
        target=request.requestedUrl().toString()
        if allowed_page(target,self.problem):request.openIn(self.page)
        else:self.open_external(target)
    def loading_changed(self,info):
        if self.closing or self.stopped:return
        status=info.status();states=info.LoadStatus
        if status==states.LoadStartedStatus:
            self.loading=True;self.last_error='';self.timeout.start();self.started.emit();return
        if status not in(states.LoadSucceededStatus,states.LoadFailedStatus,states.LoadStoppedStatus):return
        self.timeout.stop();self.loading=False;success=status==states.LoadSucceededStatus
        if self.restore_script:
            self.page.scripts().remove(self.restore_script);self.restore_script=None
        if self.had_form:self.page.history().clear();self.had_form=False  # Avoid going Back to a POST entry.
        self.last_error=''if success else('Đã dừng tải trang.'if status==states.LoadStoppedStatus else info.errorString()or'Không kết nối được website.')
        self.finished.emit(success,self.last_error)
        if success and urlsplit(self.last_url).path==urlsplit(self.problem.url).path:
            identity=self.last_url
            def discovered(value):
                if not self.closing and self.last_url==identity:
                    try:link=submission_link(json.loads(value),self.problem)
                    except(ValueError,TypeError):link=None
                    if link:self.submit_found.emit(link)
            self.page.runJavaScript("JSON.stringify(Array.from(document.querySelectorAll('a[href]')).slice(0,500).map(a=>({text:a.textContent.trim(),url:a.href})))",discovered)
    def dispose(self,callback):
        if self.closing:return
        self.closing=True;self.stop();self.view.setPage(None)
        delete_object(self.page);delete_object(self.profile)
        if self.lock:self.lock.unlock()
        callback();self.deleteLater()

def clear_session_files(root):
    root=Path(root).resolve()
    root.mkdir(parents=True,exist_ok=True);lock=QLockFile(str(root/'profile.lock'))
    if not lock.tryLock(0):raise ValueError('Phiên đang được cửa sổ khác sử dụng; chưa xóa dữ liệu của phiên đó.')
    try:
        for name in('storage','cache'):
            target=(root/name).resolve()
            if target.parent!=root or target==root:raise ValueError('Đường dẫn phiên website không hợp lệ.')
            if target.exists():shutil.rmtree(target)
    finally:lock.unlock()
