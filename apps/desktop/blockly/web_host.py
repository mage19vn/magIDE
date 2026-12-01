"""Lazy Qt WebEngine host for the bundled, offline-only Blockly editor."""
import json
from pathlib import Path
import time
import uuid

from PySide6.QtCore import QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtWidgets import QVBoxLayout, QWidget
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineUrlRequestInterceptor, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView

from .catalog import BLOCKS, GROUPS
from .model import check_settings,unsupported_blocks
from ..theme_tokens import colors, events, theme_name

ASSETS=Path(__file__).resolve().parents[1]/'assets'/'blockly'


class LocalOnly(QWebEngineUrlRequestInterceptor):
    def interceptRequest(self,info):
        url=info.requestUrl();scheme=url.scheme()
        if scheme=='file':
            path=Path(url.toLocalFile()).resolve()
            if not path.is_relative_to(ASSETS.resolve()):info.block(True)
        elif scheme not in('qrc','data','about'):info.block(True)


class Page(QWebEnginePage):
    console_error=Signal(str)
    def javaScriptConsoleMessage(self,level,message,line,source):
        if level==QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:self.console_error.emit(f'Blockly: {message} (dòng {line})')


class Bridge(QObject):
    def __init__(self,host):super().__init__(host);self.host=host
    @Slot(result=str)
    def initialize(self):
        return json.dumps(dict(session=self.host.session,catalog=BLOCKS,groups=GROUPS,state=self.host.state,theme=dict(name=theme_name(),colors=colors())),ensure_ascii=False)
    @Slot()
    def editorReady(self):
        self.host.loaded=True;self.host.load_ms=round((time.monotonic()-self.host.started)*1000);self.host.ready.emit()
    @Slot(str)
    def workspaceChanged(self,payload):
        try:
            if len(payload.encode('utf-8'))>3*1024*1024:raise ValueError('Workspace vượt 3 MiB.')
            data=json.loads(payload)
            if data.get('session')!=self.host.session:return
            self.host.apply_snapshot(data)
        except (ValueError,TypeError,RecursionError)as error:self.host.error.emit(str(error))
    @Slot(str,str,str)
    def editMultiline(self,block,key,value):self.host.edit_multiline.emit(block,key,value)


class BlocklyHost(QWidget):
    changed=Signal(object)
    ready=Signal()
    error=Signal(str)
    edit_multiline=Signal(str,str,str)
    def __init__(self,state,parent=None):
        super().__init__(parent);self.state=dict(workspace=state['workspace'],viewport=state.get('viewport',{}))
        self.session=uuid.uuid4().hex;self.loaded=False;self.started=time.monotonic();self.load_ms=None
        self.read_only_error=False
        if unsupported_blocks(self.state['workspace']):raise ValueError('Bộ sinh có khối từ phiên bản khác; dữ liệu được giữ nguyên. Hãy dùng bản MagIDE tương thích hoặc chọn mẫu mới.')
        if not(ASSETS/'vendor'/'blockly_compressed.js').is_file():raise ValueError('Thiếu thư viện Blockly offline. Chạy dev.cmd blockly-setup.')
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0)
        self.view=QWebEngineView(self);layout.addWidget(self.view)
        self.profile=QWebEngineProfile(self)
        self.profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies)
        self.interceptor=LocalOnly(self.profile);self.profile.setUrlRequestInterceptor(self.interceptor)
        self.page=Page(self.profile,self.view);self.view.setPage(self.page)
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls,False)
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows,False)
        self.page.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled,False)
        self.page.console_error.connect(self.error)
        self.bridge=Bridge(self);self.channel=QWebChannel(self.page);self.channel.registerObject('magideBridge',self.bridge);self.page.setWebChannel(self.channel)
        self.view.loadFinished.connect(self.loaded_page)
        events.changed.connect(self.refresh_theme)
        self.view.setUrl(QUrl.fromLocalFile(str(ASSETS/'index.html')))
    def refresh_theme(self,*_):
        if self.loaded:self.page.runJavaScript('window.magide.setTheme('+json.dumps(dict(name=theme_name(),colors=colors()))+')')
    def loaded_page(self,success):
        if not success:self.error.emit('Không mở được canvas Blockly offline. Kiểm tra tài nguyên trong assets/blockly.')
    def apply_snapshot(self,data):
        if self.read_only_error:return
        candidate=dict(schema_version=1,workspace=data.get('workspace'),viewport=data.get('viewport',{}))
        candidate=check_settings(candidate)
        self.state=dict(workspace=candidate['workspace'],viewport=candidate['viewport']);self.changed.emit(self.state)
    def load_state(self,state):
        self.state=dict(workspace=state['workspace'],viewport=state.get('viewport',{}))
        self.read_only_error=state.get('schema_version',1)!=1 or bool(unsupported_blocks(state['workspace']))
        self.view.setEnabled(not self.read_only_error)
        if self.read_only_error:self.error.emit('Bộ sinh có loại khối chưa hỗ trợ; đang giữ nguyên dữ liệu gốc. Chọn mẫu mới hoặc mở bằng phiên bản tương thích.');return
        if self.loaded:self.page.runJavaScript('window.magide.load('+json.dumps(self.state,ensure_ascii=False)+')')
    def focus_block(self,identity):
        if self.loaded:self.page.runJavaScript('window.magide.focusBlock('+json.dumps(identity)+')')
    def set_busy(self,busy):
        self.view.setEnabled(not busy and not self.read_only_error)
        if self.loaded:self.page.runJavaScript('window.magide.setBusy('+('true'if busy else'false')+')')
    def set_field(self,identity,key,value):
        if self.loaded:self.page.runJavaScript('window.magide.setField('+','.join(json.dumps(x)for x in(identity,key,value))+')')
    def set_scopes(self,scopes):
        if self.loaded:self.page.runJavaScript('window.magide.setScopes('+json.dumps(scopes)+')')
    def flush(self,callback):
        if not self.loaded or self.read_only_error:callback();return
        called=[False]
        def done(value=None):
            if called[0]:return
            called[0]=True
            if isinstance(value,str):
                try:self.apply_snapshot(json.loads(value))
                except (ValueError,TypeError):pass
            callback()
        self.page.runJavaScript('JSON.stringify(window.magide.save())',done)
        QTimer.singleShot(1500,self,done)
