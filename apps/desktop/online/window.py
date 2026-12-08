"""Non-modal online window: the website owns login/submission, MagIDE owns source copying."""
import hashlib
from pathlib import Path

from PySide6.QtCore import QSettings,QStandardPaths,QTimer,Qt,Signal,QUrl
from PySide6.QtGui import QKeySequence,QShortcut
from PySide6.QtWidgets import (QApplication,QCheckBox,QComboBox,QFrame,QHBoxLayout,QLabel,QLineEdit,
    QMenu,QPushButton,QProgressBar,QStackedWidget,QToolButton,QVBoxLayout,QWidget)
from ..editor import CodeEditor
from ..icons import icon
from ..statement_view import NoticeLabel
from .catalog import DZERO27,allowed_page
from shiboken6 import isValid

from ..window_controls import AppDialog as QDialog


class OnlineWindow(QDialog):
    visibility_changed=Signal(bool)
    def __init__(self,main,problem=DZERO27,settings=None,session_root=None):
        super().__init__(main,Qt.WindowType.Tool|Qt.WindowType.WindowTitleHint|Qt.WindowType.WindowSystemMenuHint|Qt.WindowType.WindowCloseButtonHint|Qt.WindowType.WindowMaximizeButtonHint)
        self.main=main;self.problem=problem;self.settings=settings or QSettings('Mage','MagIDE-PySide6')
        self.session_root=Path(session_root)if session_root else Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))/'online'/'uniedu'
        self.setProperty('popupInitialZoom',round(self.zoom_factor()*100))
        self.host=None;self.closing=False;self.resetting=False;self.selected_editor=None;self.copied=None;self.submit_url=None;self._sources_key=None;self.session_notice=''
        self.setObjectName('onlineWindow');self.setWindowTitle('Nộp online · UniEdu · '+problem.title);self.setMinimumSize(640,500)
        area=self.screen().availableGeometry();self.resize(min(1120,area.width()-50),min(860,area.height()-60))
        if self.settings.value('online/geometry')is not None:self.restoreGeometry(self.settings.value('online/geometry'))
        self.resize(self.size().boundedTo(area.size()))
        self.move(max(area.left(),min(self.x(),area.right()-self.width()+1)),max(area.top(),min(self.y(),area.bottom()-self.height()+1)))
        layout=QVBoxLayout(self);layout.setContentsMargins(14,12,14,12);layout.setSpacing(8)
        row=QHBoxLayout();title=QLabel('UniEdu');title.setObjectName('onlineTitle');row.addWidget(title)
        badge=QLabel(problem.title);badge.setObjectName('problemCode');row.addWidget(badge);row.addStretch()
        self.compact=QToolButton();self.compact.setIcon(icon('minus'));self.compact.setToolTip('Thu về icon Online');self.compact.setAccessibleName('Thu nhỏ cửa sổ online');self.compact.clicked.connect(self.hide);row.addWidget(self.compact)
        self.expand=QToolButton();self.expand.setIcon(icon('expand'));self.expand.setToolTip('Mở rộng · F11');self.expand.setAccessibleName('Mở rộng cửa sổ online');self.expand.clicked.connect(self.toggle_maximized);row.addWidget(self.expand)
        self.popup_toolbar_layout=row
        self.session_menu=QToolButton();self.session_menu.setIcon(icon('settings'));self.session_menu.setToolTip('Phiên website và cỡ trang');self.session_menu.setAccessibleName('Cài đặt phiên website');self.session_menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu=QMenu(self.session_menu);self.remember_action=menu.addAction('Ghi nhớ đăng nhập');self.remember_action.setCheckable(True);self.remember_action.setChecked(str(self.settings.value('online/remember',False)).lower()=='true');self.remember_action.toggled.connect(self.remember_changed)
        self.clear_action=menu.addAction('Xóa đăng nhập và cache trên máy này',self.clear_session);menu.addSeparator()
        menu.addAction('Phóng to trang',lambda:self.zoom(0.1));menu.addAction('Thu nhỏ trang',lambda:self.zoom(-0.1));menu.addAction('Cỡ trang 100%',lambda:self.zoom(reset=True));self.session_menu.setMenu(menu);row.addWidget(self.session_menu);layout.addLayout(row)
        session_row=QHBoxLayout()
        self.remember_checkbox=QCheckBox('Ghi nhớ đăng nhập')
        self.remember_checkbox.setChecked(self.remember_action.isChecked())
        self.remember_checkbox.setToolTip('Bật để giữ đăng nhập khi mở lại MagIDE. Tắt sẽ xóa dữ liệu phiên đã lưu nhưng giữ phiên hiện tại trong bộ nhớ. Thay đổi chế độ sẽ tải lại trang bằng GET.')
        self.remember_checkbox.toggled.connect(self.remember_action.setChecked)
        self.remember_action.toggled.connect(self.remember_checkbox.setChecked)
        session_row.addWidget(self.remember_checkbox)
        self.session_status=QLabel();self.session_status.setObjectName('readerCaption');session_row.addWidget(self.session_status,1)
        layout.addLayout(session_row)
        row=QHBoxLayout();self.back=QToolButton();self.back.setIcon(icon('back'));self.back.setToolTip('Quay lại');self.back.setAccessibleName('Quay lại trang trước');self.back.clicked.connect(lambda:self.host.view.back()if self.host else None);row.addWidget(self.back)
        self.forward=QToolButton();self.forward.setIcon(icon('forward'));self.forward.setToolTip('Đi tiếp');self.forward.setAccessibleName('Đi tiếp');self.forward.clicked.connect(lambda:self.host.view.forward()if self.host else None);row.addWidget(self.forward)
        self.reload=QToolButton();self.reload.setIcon(icon('refresh'));self.reload.setToolTip('Mở lại địa chỉ bằng GET · không gửi lại form');self.reload.setAccessibleName('Tải lại trang');self.reload.clicked.connect(self.reload_or_stop);row.addWidget(self.reload)
        self.address=QLineEdit(problem.url);self.address.setReadOnly(True);self.address.setAccessibleName('Địa chỉ website');row.addWidget(self.address,1)
        self.external=QPushButton('Trình duyệt ngoài');self.external.setIcon(icon('external'));self.external.clicked.connect(self.open_external);row.addWidget(self.external);layout.addLayout(row)
        row=QHBoxLayout();self.problem_button=QPushButton('Đề '+problem.title);self.problem_button.clicked.connect(self.open_problem);row.addWidget(self.problem_button)
        self.submit_button=QPushButton('Trang nộp');self.submit_button.setEnabled(False);self.submit_button.setToolTip('Dùng nút Nộp bài trên website. Liên kết trực tiếp chỉ bật khi đọc được từ trang đề.');self.submit_button.clicked.connect(lambda:self.host.load(self.submit_url)if self.host and self.submit_url else None);row.addWidget(self.submit_button)
        self.io=QLabel(problem.io_hint);self.io.setObjectName('readerCaption');self.io.setWordWrap(True);row.addWidget(self.io,1);layout.addLayout(row)
        self.progress=QProgressBar();self.progress.setMaximumHeight(3);self.progress.setTextVisible(False);self.progress.hide();layout.addWidget(self.progress)
        self.notice=NoticeLabel();layout.addWidget(self.notice)
        self.stack=QStackedWidget();layout.addWidget(self.stack,1)
        self.fallback=QWidget();box=QVBoxLayout(self.fallback);box.setContentsMargins(32,24,32,24);box.addStretch()
        mark=QLabel('Trang online');mark.setObjectName('onlineTitle');box.addWidget(mark)
        self.error_text=QLabel('Đang chuẩn bị trang UniEdu…');self.error_text.setTextFormat(Qt.TextFormat.PlainText);self.error_text.setWordWrap(True);box.addWidget(self.error_text)
        row=QHBoxLayout();self.retry=QPushButton('Mở lại trang bài');self.retry.clicked.connect(self.open_problem);row.addWidget(self.retry)
        outside=QPushButton('Mở bằng trình duyệt ngoài');outside.clicked.connect(self.open_external);row.addWidget(outside);row.addStretch();box.addLayout(row);box.addStretch();self.stack.addWidget(self.fallback)
        footer=QFrame();footer.setObjectName('onlineSource');source=QVBoxLayout(footer);source.setContentsMargins(12,10,12,10);source.setSpacing(6)
        row=QHBoxLayout();row.addWidget(QLabel('Nguồn'));self.sources=QComboBox();self.sources.setMinimumWidth(150);self.sources.setAccessibleName('Tab code để sao chép');self.sources.currentIndexChanged.connect(self.source_selected);row.addWidget(self.sources,1)
        self.language=QLabel();self.language.setObjectName('readerCaption');row.addWidget(self.language)
        self.copy_button=QPushButton('Sao chép mã');self.copy_button.setIcon(icon('copy'));self.copy_button.setObjectName('primaryButton');self.copy_button.clicked.connect(self.copy_source);row.addWidget(self.copy_button);source.addLayout(row)
        self.source_status=QLabel('Chọn tab code để sao chép.');self.source_status.setObjectName('readerCaption');self.source_status.setWordWrap(True);source.addWidget(self.source_status)
        hint=QLabel('Dán code, chọn ngôn ngữ và bấm Nộp trên website.');hint.setObjectName('readerCaption');source.addWidget(hint);layout.addWidget(footer)
        self.source_timer=QTimer(self);self.source_timer.setSingleShot(True);self.source_timer.setInterval(150);self.source_timer.timeout.connect(self.refresh_source_status)
        self.watch=QTimer(self);self.watch.setInterval(350);self.watch.timeout.connect(self.refresh_sources)
        self.shortcuts=[]
        for key,callback in(('F11',self.toggle_maximized),('F5',self.safe_reload),('Ctrl+R',self.safe_reload)):
            shortcut=QShortcut(QKeySequence(key),self);shortcut.activated.connect(callback);self.shortcuts.append(shortcut)
        for button in self.findChildren(QPushButton):button.setAutoDefault(False)
        self.refresh_sources();self.update_navigation();self.update_session_status()
    def open_for_editor(self,editor=None):
        self.refresh_sources()
        if self.selected_editor is None and isinstance(editor,CodeEditor):
            index=self.sources.findData(editor)
            if index>=0:self.sources.setCurrentIndex(index)
        self.show();self.raise_();self.activateWindow();self.watch.start()
        if self.resetting:return
        if not self.host:self.create_host()
        elif self.host.requested_remember!=self.remember_action.isChecked():self.release_host(self.create_host)
    def create_host(self,restore_state=None,target_url=None,force_temporary=False):
        if self.closing or self.resetting:return
        try:
            from .web_host import OnlineHost
            self.host=OnlineHost(self.problem,self.session_root,self.remember_action.isChecked(),self.stack,force_temporary=force_temporary);self.stack.addWidget(self.host)
            self.host.started.connect(self.load_started);self.host.progress.connect(self.progress.setValue);self.host.finished.connect(self.load_finished);self.host.url_changed.connect(self.address.setText)
            self.host.notice.connect(self.notice.setText);self.host.submit_found.connect(self.found_submit)
            self.host.page.form_started.connect(lambda:self.set_session_controls(False))
            self.host.view.setZoomFactor(self.zoom_factor());self.stack.setCurrentWidget(self.host)
            if self.host.last_error:self.session_notice=self.host.last_error;self.notice.setText(self.session_notice)
            self.update_session_status()
            if restore_state is not None:
                self.set_session_controls(False)
                self.host.restore_session(restore_state,lambda:self.host.load(target_url)if self.host and not self.closing and not self.host.stopped else None)
            else:self.host.load()
        except(ImportError,OSError,RuntimeError)as error:self.host=None;self.stack.setCurrentWidget(self.fallback);self.error_text.setText('Không mở được webview. '+str(error));self.update_navigation()
    def zoom_factor(self):
        try:return max(.5,min(2,float(self.settings.value('online/zoom',1))))
        except(ValueError,TypeError):return 1
    def zoom(self,delta=0,reset=False):
        value=1 if reset else max(.5,min(2,self.zoom_factor()+delta));self.settings.setValue('online/zoom',value)
        if self.popup_controls is not None:self.popup_controls.set_zoom(round(value*100))
        elif self.host:self.host.view.setZoomFactor(value)
    def popup_zoom_changed(self,percent):
        self.settings.setValue('online/zoom',percent/100)
    def remember_changed(self,value):
        self.settings.setValue('online/remember',value);self.settings.sync()
        self.update_session_status()
        if not self.host or self.closing or self.resetting:return
        if self.host.requested_remember==value and (self.host.remember or not value):return
        self.resetting=True;self.set_session_controls(False)
        old=self.host;owned_persistent=old.remember;target=old.last_url
        self.session_notice='Đang lưu phiên đăng nhập…'if value else'Đang chuyển sang phiên tạm…'
        self.notice.setText(self.session_notice)
        def snapshot_ready(state):
            if self.closing:return
            def switched(attempt=0):
                if self.closing:return
                temporary=False
                if value or owned_persistent:
                    from .web_host import clear_session_files
                    try:clear_session_files(self.session_root)
                    except(OSError,ValueError)as error:
                        if isinstance(error,OSError)and attempt<8:QTimer.singleShot(100,self,lambda:switched(attempt+1));return
                        temporary=value
                        self.session_notice='Đang dùng phiên tạm; chưa thể chuẩn bị dữ liệu phiên trên máy: '+str(error)
                    else:self.session_notice='Đã bật ghi nhớ đăng nhập trên máy này.'if value else'Phiên tạm · không giữ đăng nhập sau khi đóng MagIDE.'
                else:self.session_notice='Đã bật ghi nhớ đăng nhập trên máy này.'if value else'Phiên tạm · không giữ đăng nhập sau khi đóng MagIDE.'
                self.resetting=False;self.set_session_controls(True);self.create_host(state,target,temporary)
            self.release_host(lambda:QTimer.singleShot(0,self,switched))
        old.snapshot_session(snapshot_ready)
    def set_session_controls(self,enabled):
        self.remember_action.setEnabled(enabled);self.remember_checkbox.setEnabled(enabled);self.clear_action.setEnabled(enabled)
    def update_session_status(self):
        if not hasattr(self,'session_status'):return
        requested=self.remember_action.isChecked()
        actual=self.host.remember if self.host else requested
        self.session_status.setText('Cookie và cache được lưu trên máy'if actual else'Phiên tạm · không lưu đăng nhập'if not requested else'Phiên tạm · chưa thể lưu trên máy')
    def refresh_sources(self):
        editors=[(self.main.tabs.widget(i),self.main.tabs.tabText(i))for i in range(self.main.tabs.count())if isinstance(self.main.tabs.widget(i),CodeEditor)]
        key=tuple((id(e),label,e.language)for e,label in editors)
        if key==self._sources_key:return
        self._sources_key=key;previous=self.selected_editor if any(e is self.selected_editor for e,_ in editors)else None;self.sources.blockSignals(True);self.sources.clear();self.sources.addItem('Chọn tệp nguồn…',None)
        for i,(editor,label)in enumerate(editors):
            self.sources.addItem(f'{i+1} · {label}',editor);self.sources.setItemData(i+1,editor.property('filePath')or'Tệp chưa lưu',Qt.ItemDataRole.ToolTipRole)
        self.sources.setCurrentIndex(max(0,self.sources.findData(previous)));self.sources.blockSignals(False);self.source_selected()
    def source_selected(self,*_):
        editor=self.sources.currentData()
        if self.selected_editor is not editor:
            if self.selected_editor:
                try:self.selected_editor.textChanged.disconnect(self.schedule_source_status)
                except(RuntimeError,TypeError):pass
            self.selected_editor=editor;self.copied=None
            if editor:editor.textChanged.connect(self.schedule_source_status)
        self.refresh_source_status()
    def schedule_source_status(self):self.source_timer.start()
    def current_source(self):
        if self.selected_editor is None or not isValid(self.selected_editor)or self.main.tabs.indexOf(self.selected_editor)<0:return ''
        return self.selected_editor.toPlainText()
    def refresh_source_status(self):
        text=self.current_source();self.copy_button.setEnabled(bool(text.strip()))
        self.language.setText(('C++17'if self.selected_editor.language=='cpp'else'Python')if self.selected_editor and text else'')
        if not self.selected_editor:self.source_status.setText('Chọn một tab code đang mở.');return
        if not text.strip():self.source_status.setText('Tab nguồn đang trống. Nhập code trong editor trước.');return
        if self.copied:self.source_status.setText('Đã sao chép toàn bộ code.'if self.copied==hashlib.sha256(text.encode()).hexdigest()else'Mã đã đổi · Bấm Sao chép mã để cập nhật.')
        else:self.source_status.setText('Lấy toàn bộ nội dung hiện tại, kể cả code chưa lưu.')
    def copy_source(self):
        text=self.current_source()
        if not text.strip():self.refresh_source_status();return
        QApplication.clipboard().setText(text);self.copied=hashlib.sha256(text.encode()).hexdigest();self.refresh_source_status()
    def found_submit(self,url):
        if allowed_page(url,self.problem):self.submit_url=url;self.submit_button.setEnabled(True);self.submit_button.setToolTip(url)
    def open_problem(self):
        if self.host:self.host.load(self.problem.url)
        else:self.create_host()
    def safe_reload(self):
        if self.host:self.host.load(self.host.last_url)
        else:self.create_host()
    def reload_or_stop(self):
        if self.host and self.host.loading:self.host.stop()
        else:self.safe_reload()
    def load_started(self):
        self.notice.setText(self.session_notice);self.stack.setCurrentWidget(self.host);self.progress.setValue(0);self.progress.show();self.update_navigation()
    def load_finished(self,success,message):
        if not self.resetting:self.set_session_controls(True)
        self.progress.hide();self.update_navigation()
        if success:self.stack.setCurrentWidget(self.host)
        else:self.error_text.setText(message+'\nMã nguồn vẫn ở editor. Mở lại trang bài sẽ không gửi lại form.');self.stack.setCurrentWidget(self.fallback)
    def update_navigation(self):
        busy=self.host and self.host.loading
        self.back.setEnabled(bool(self.host and not busy and self.host.page.history().canGoBack()));self.forward.setEnabled(bool(self.host and not busy and self.host.page.history().canGoForward()))
        self.reload.setIcon(icon('stop'if busy else'refresh'));self.reload.setToolTip('Dừng tải trang'if busy else'Mở lại địa chỉ bằng GET · không gửi lại form')
    def open_external(self):
        if self.host:self.host.open_external()
        else:
            from PySide6.QtGui import QDesktopServices
            if not QDesktopServices.openUrl(QUrl(self.problem.url)):self.notice.setText('Không mở được trình duyệt. Sao chép địa chỉ ở thanh trên để mở thủ công.')
    def release_host(self,callback=lambda:None):
        if not self.host:callback();return
        host=self.host;self.host=None;self.stack.setCurrentWidget(self.fallback);self.stack.removeWidget(host);host.dispose(callback)
    def clear_session(self):
        if self.resetting:return
        self.resetting=True;self.set_session_controls(False);self.stack.setCurrentWidget(self.fallback);self.error_text.setText('Đang xóa phiên website…')
        def clear(attempt=0):
            from .web_host import clear_session_files
            try:clear_session_files(self.session_root)
            except(OSError,ValueError)as error:
                if isinstance(error,OSError)and attempt<8:QTimer.singleShot(100,self,lambda:clear(attempt+1));return
                self.remember_action.setChecked(False);self.session_notice='Chưa xóa hết dữ liệu phiên: '+str(error)+'. Đang dùng phiên tạm.';self.resetting=False;self.set_session_controls(True);self.create_host();return
            self.resetting=False;self.set_session_controls(True);self.submit_url=None;self.submit_button.setEnabled(False);self.session_notice='Đã xóa phiên website. Đăng nhập lại trên UniEdu khi cần.';self.create_host()
        self.release_host(lambda:QTimer.singleShot(0,self,clear))
    def toggle_maximized(self):
        if self.popup_controls is not None:
            self.popup_controls.toggle_maximized()
            return
        if self.isMaximized():self.showNormal();self.expand.setIcon(icon('expand'))
        else:self.showMaximized();self.expand.setIcon(icon('collapse'))
    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Escape and self.isMaximized():self.toggle_maximized();event.accept();return
        super().keyPressEvent(event)
    def showEvent(self,event):super().showEvent(event);self.visibility_changed.emit(True)
    def hideEvent(self,event):self.settings.setValue('online/geometry',self.saveGeometry());super().hideEvent(event);self.visibility_changed.emit(False);self.watch.stop()
    def closeEvent(self,event):self.hide();event.ignore()
    def shutdown(self):
        if self.closing:return
        self.closing=True;self.watch.stop();self.source_timer.stop();self.settings.setValue('online/geometry',self.saveGeometry());self.hide();self.release_host();self.settings.sync()
