"""Non-modal online window: the website owns login/submission, MagIDE owns source copying."""
from ..ui_config import ui_caption, ui_text, ui_value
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
        super().__init__(main,Qt.WindowType.Tool)
        # Override AppDialog's standard buttons. Omitting the system menu as
        # well as CloseButtonHint removes the native [x] on Windows entirely.
        from ..ui_config import ui_window_flags
        self.setWindowFlags(ui_window_flags(Qt.WindowType.Tool, 'online'))
        self.main=main;self.problem=problem;self.settings=settings or QSettings('Mage','MagIDE-PySide6')
        self.session_root=Path(session_root)if session_root else Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))/'online'/'uniedu'
        self.setProperty('popupInitialZoom',round(self.zoom_factor()*100))
        self.host=None;self.closing=False;self.resetting=False;self.selected_editor=None;self.copied=None;self.submit_url=None;self._sources_key=None;self.session_notice=''
        self.setObjectName('onlineWindow');self.setWindowTitle(ui_text('Nộp online · UniEdu · '+problem.title));self.setMinimumSize(ui_value('online.window.OnlineWindow.__init__.setMinimumSize.1.0'),ui_value('online.window.OnlineWindow.__init__.setMinimumSize.1.1'))
        area=self.screen().availableGeometry();self.resize(min(1120,area.width()-50),min(860,area.height()-60))
        if self.settings.value('online/geometry')is not None:self.restoreGeometry(self.settings.value('online/geometry'))
        self.resize(self.size().boundedTo(area.size()))
        self.move(max(area.left(),min(self.x(),area.right()-self.width()+1)),max(area.top(),min(self.y(),area.bottom()-self.height()+1)))
        layout=QVBoxLayout(self);layout.setContentsMargins(ui_value('online.window.OnlineWindow.__init__.setContentsMargins.1.0'),ui_value('online.window.OnlineWindow.__init__.setContentsMargins.1.1'),ui_value('online.window.OnlineWindow.__init__.setContentsMargins.1.2'),ui_value('online.window.OnlineWindow.__init__.setContentsMargins.1.3'));layout.setSpacing(ui_value('online.window.OnlineWindow.__init__.setSpacing.1.0'))
        row=title_row=QHBoxLayout();title=QLabel(ui_text(ui_value('online.window.OnlineWindow.__init__.QLabel.1.0')));title.setObjectName('onlineTitle');row.addWidget(title)
        self.problem_button=QPushButton(ui_text(ui_value('online.window.OnlineWindow.__init__.QPushButton.1.0')));self.problem_button.setToolTip(ui_text(problem.title+' · '+problem.io_hint));self.problem_button.clicked.connect(self.open_problem);row.addWidget(self.problem_button)
        self.submit_button=QPushButton(ui_text(ui_value('online.window.OnlineWindow.__init__.QPushButton.2.0')));self.submit_button.setEnabled(False);self.submit_button.setToolTip(ui_text(ui_value('online.window.OnlineWindow.__init__.setToolTip.2.0')));self.submit_button.clicked.connect(lambda:self.host.load(self.submit_url)if self.host and self.submit_url else None);row.addWidget(self.submit_button);row.addStretch()
        self.compact=QToolButton();self.compact.setIcon(icon('minus'));self.compact.setToolTip(ui_text(ui_value('online.window.OnlineWindow.__init__.setToolTip.3.0')));self.compact.setAccessibleName(ui_text(ui_value('online.window.OnlineWindow.__init__.setAccessibleName.1.0')));self.compact.clicked.connect(self.hide);row.addWidget(self.compact)
        self.popup_toolbar_layout=row
        self.session_menu=QToolButton();self.session_menu.setIcon(icon('settings'));self.session_menu.setToolTip(ui_text(ui_value('online.window.OnlineWindow.__init__.setToolTip.4.0')));self.session_menu.setAccessibleName(ui_text(ui_value('online.window.OnlineWindow.__init__.setAccessibleName.2.0')));self.session_menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu=QMenu(ui_text(self.session_menu));self.remember_action=menu.addAction(ui_text(ui_value('online.window.OnlineWindow.__init__.addAction.1.0')));self.remember_action.setCheckable(True);self.remember_action.setChecked(str(self.settings.value('online/remember',False)).lower()=='true');self.remember_action.toggled.connect(self.remember_changed)
        self.clear_action=menu.addAction(ui_text(ui_value('online.window.OnlineWindow.__init__.addAction.2.0')),ui_text(self.clear_session));menu.addSeparator()
        menu.addAction(ui_text(ui_value('online.window.OnlineWindow.__init__.addAction.3.0')),ui_text(lambda:self.zoom(0.1)));menu.addAction(ui_text(ui_value('online.window.OnlineWindow.__init__.addAction.4.0')),ui_text(lambda:self.zoom(-0.1)));menu.addAction(ui_text(ui_value('online.window.OnlineWindow.__init__.addAction.5.0')),ui_text(lambda:self.zoom(reset=True)));self.session_menu.setMenu(menu);row.addWidget(self.session_menu);layout.addLayout(row)
        self.remember_checkbox=QCheckBox(ui_text(ui_value('online.window.OnlineWindow.__init__.QCheckBox.1.0')))
        self.remember_checkbox.setChecked(self.remember_action.isChecked())
        self.remember_checkbox.setToolTip(ui_text(ui_value('online.window.OnlineWindow.__init__.setToolTip.5.0')))
        self.remember_checkbox.toggled.connect(self.remember_action.setChecked)
        self.remember_action.toggled.connect(self.remember_checkbox.setChecked)
        self.session_status=QLabel();self.session_status.setObjectName('readerCaption')
        title_row.insertWidget(3,self.session_status);title_row.insertWidget(4,self.remember_checkbox)
        row=QHBoxLayout();self.back=QToolButton();self.back.setIcon(icon('back'));self.back.setToolTip(ui_text(ui_value('online.window.OnlineWindow.__init__.setToolTip.6.0')));self.back.setAccessibleName(ui_text(ui_value('online.window.OnlineWindow.__init__.setAccessibleName.3.0')));self.back.clicked.connect(lambda:self.host.view.back()if self.host else None);row.addWidget(self.back)
        self.forward=QToolButton();self.forward.setIcon(icon('forward'));self.forward.setToolTip(ui_text(ui_value('online.window.OnlineWindow.__init__.setToolTip.7.0')));self.forward.setAccessibleName(ui_text(ui_value('online.window.OnlineWindow.__init__.setAccessibleName.4.0')));self.forward.clicked.connect(lambda:self.host.view.forward()if self.host else None);row.addWidget(self.forward)
        self.reload=QToolButton();self.reload.setIcon(icon('refresh'));self.reload.setToolTip(ui_text(ui_value('online.window.OnlineWindow.__init__.setToolTip.8.0')));self.reload.setAccessibleName(ui_text(ui_value('online.window.OnlineWindow.__init__.setAccessibleName.5.0')));self.reload.clicked.connect(self.reload_or_stop);row.addWidget(self.reload)
        self.address=QLineEdit(problem.url);self.address.setReadOnly(True);self.address.setAccessibleName(ui_text(ui_value('online.window.OnlineWindow.__init__.setAccessibleName.6.0')));row.addWidget(self.address,1)
        self.external=QPushButton(ui_text(ui_value('online.window.OnlineWindow.__init__.QPushButton.3.0')));self.external.setIcon(icon('external'));self.external.clicked.connect(self.open_external);row.addWidget(self.external);layout.addLayout(row)
        self.progress=QProgressBar();self.progress.setFixedHeight(ui_value('online.window.OnlineWindow.__init__.setFixedHeight.1.0'));self.progress.setTextVisible(False);self.progress.setObjectName('onlineProgress');sp=self.progress.sizePolicy();sp.setRetainSizeWhenHidden(True);self.progress.setSizePolicy(sp);self.progress.hide();layout.addWidget(self.progress)
        self.notice=NoticeLabel();layout.addWidget(self.notice)
        self.stack=QStackedWidget();layout.addWidget(self.stack,1);self.popup_embedded_content=self.stack;self.page_loaded=False
        self.fallback=QWidget();box=QVBoxLayout(self.fallback);box.setContentsMargins(ui_value('online.window.OnlineWindow.__init__.setContentsMargins.2.0'),ui_value('online.window.OnlineWindow.__init__.setContentsMargins.2.1'),ui_value('online.window.OnlineWindow.__init__.setContentsMargins.2.2'),ui_value('online.window.OnlineWindow.__init__.setContentsMargins.2.3'));box.addStretch()
        mark=QLabel(ui_text(ui_value('online.window.OnlineWindow.__init__.QLabel.3.0')));mark.setObjectName('onlineTitle');box.addWidget(mark)
        self.error_text=QLabel(ui_text(ui_value('online.window.OnlineWindow.__init__.QLabel.4.0')));self.error_text.setTextFormat(Qt.TextFormat.PlainText);self.error_text.setWordWrap(True);box.addWidget(self.error_text)
        row=QHBoxLayout();self.retry=QPushButton(ui_text(ui_value('online.window.OnlineWindow.__init__.QPushButton.4.0')));self.retry.clicked.connect(self.open_problem);row.addWidget(self.retry)
        outside=QPushButton(ui_text(ui_value('online.window.OnlineWindow.__init__.QPushButton.5.0')));outside.clicked.connect(self.open_external);row.addWidget(outside);row.addStretch();box.addLayout(row);box.addStretch();self.stack.addWidget(self.fallback)
        footer=QFrame();footer.setObjectName('onlineSource');source=QVBoxLayout(footer);source.setContentsMargins(ui_value('online.window.OnlineWindow.__init__.setContentsMargins.3.0'),ui_value('online.window.OnlineWindow.__init__.setContentsMargins.3.1'),ui_value('online.window.OnlineWindow.__init__.setContentsMargins.3.2'),ui_value('online.window.OnlineWindow.__init__.setContentsMargins.3.3'));source.setSpacing(ui_value('online.window.OnlineWindow.__init__.setSpacing.2.0'))
        row=QHBoxLayout();row.addWidget(QLabel(ui_text(ui_value('online.window.OnlineWindow.__init__.QLabel.7.0'))));self.sources=QComboBox();self.sources.setMinimumWidth(ui_value('online.window.OnlineWindow.__init__.setMinimumWidth.1.0'));self.sources.setAccessibleName(ui_text(ui_value('online.window.OnlineWindow.__init__.setAccessibleName.7.0')));self.sources.currentIndexChanged.connect(self.source_selected);row.addWidget(self.sources,1)
        self.language=QLabel();self.language.setObjectName('readerCaption');row.addWidget(self.language)
        self.copy_button=QPushButton(ui_text(ui_value('online.window.OnlineWindow.__init__.QPushButton.6.0')));self.copy_button.setIcon(icon('copy'));self.copy_button.setObjectName('primaryButton');self.copy_button.clicked.connect(self.copy_source);row.addWidget(self.copy_button);source.addLayout(row)
        self.source_status=QLabel(ui_text(ui_value('online.window.OnlineWindow.__init__.QLabel.6.0')));self.source_status.setObjectName('readerCaption');self.source_status.setWordWrap(True);source.addWidget(self.source_status)
        self.copy_button.setToolTip(ui_text(ui_value('online.window.OnlineWindow.__init__.setToolTip.9.0')));layout.addWidget(footer)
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
        # Let the window paint before initializing Chromium on the GUI thread.
        QTimer.singleShot(0,self,self.ensure_host)
    def ensure_host(self):
        if self.closing or self.resetting or not self.isVisible():return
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
            if self.host.last_error:self.session_notice=self.host.last_error;self.notice.setText(ui_caption(self.notice, self.session_notice))
            self.update_session_status()
            if restore_state is not None:
                self.set_session_controls(False)
                self.host.restore_session(restore_state,lambda:self.host.load(target_url)if self.host and not self.closing and not self.host.stopped else None)
            else:self.host.load()
        except(ImportError,OSError,RuntimeError)as error:self.host=None;self.stack.setCurrentWidget(self.fallback);self.error_text.setText(ui_caption(self.error_text, 'Không mở được webview. '+str(error)));self.update_navigation()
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
        self.notice.setText(ui_caption(self.notice, self.session_notice))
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
        self.session_status.setText(ui_caption(self.session_status, 'Cookie và cache được lưu trên máy'if actual else'Phiên tạm · không lưu đăng nhập'if not requested else'Phiên tạm · chưa thể lưu trên máy'))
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
        self.language.setText(ui_caption(self.language, ('C++17'if self.selected_editor.language=='cpp'else'Python')if self.selected_editor and text else''))
        if not self.selected_editor:self.source_status.setText(ui_caption(self.source_status, ui_value('online.window.OnlineWindow.refresh_source_status.setText.2.0')));return
        if not text.strip():self.source_status.setText(ui_caption(self.source_status, ui_value('online.window.OnlineWindow.refresh_source_status.setText.3.0')));return
        if self.copied:self.source_status.setText(ui_caption(self.source_status, 'Đã sao chép toàn bộ code.'if self.copied==hashlib.sha256(text.encode()).hexdigest()else'Mã đã đổi · Bấm Sao chép mã để cập nhật.'))
        else:self.source_status.setText(ui_caption(self.source_status, ui_value('online.window.OnlineWindow.refresh_source_status.setText.5.0')))
    def copy_source(self):
        text=self.current_source()
        if not text.strip():self.refresh_source_status();return
        QApplication.clipboard().setText(text);self.copied=hashlib.sha256(text.encode()).hexdigest();self.refresh_source_status()
    def found_submit(self,url):
        if allowed_page(url,self.problem):self.submit_url=url;self.submit_button.setEnabled(True);self.submit_button.setToolTip(ui_text(url))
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
        self.notice.setText(ui_caption(self.notice, self.session_notice));self.progress.setValue(0);self.progress.show();self.update_navigation()
        if self.page_loaded:self.stack.setCurrentWidget(self.host)
        else:self.error_text.setText(ui_caption(self.error_text, ui_value('online.window.OnlineWindow.load_started.setText.2.0')));self.retry.setEnabled(False);self.stack.setCurrentWidget(self.fallback)
    def load_finished(self,success,message):
        if not self.resetting:self.set_session_controls(True)
        self.progress.hide();self.update_navigation()
        self.retry.setEnabled(True)
        if success:self.page_loaded=True;self.stack.setCurrentWidget(self.host)
        else:self.error_text.setText(ui_caption(self.error_text, message+'\nMã nguồn vẫn ở editor. Mở lại trang bài sẽ không gửi lại form.'));self.stack.setCurrentWidget(self.fallback)
    def update_navigation(self):
        busy=self.host and self.host.loading
        self.back.setEnabled(bool(self.host and not busy and self.host.page.history().canGoBack()));self.forward.setEnabled(bool(self.host and not busy and self.host.page.history().canGoForward()))
        self.reload.setIcon(icon('stop'if busy else'refresh'));self.reload.setToolTip(ui_text('Dừng tải trang'if busy else'Mở lại địa chỉ bằng GET · không gửi lại form'))
    def open_external(self):
        if self.host:self.host.open_external()
        else:
            from PySide6.QtGui import QDesktopServices
            if not QDesktopServices.openUrl(QUrl(self.problem.url)):self.notice.setText(ui_caption(self.notice, ui_value('online.window.OnlineWindow.open_external.setText.1.0')))
    def release_host(self,callback=lambda:None):
        if not self.host:callback();return
        host=self.host;self.host=None;self.page_loaded=False;self.stack.setCurrentWidget(self.fallback);self.stack.removeWidget(host);host.dispose(callback)
    def clear_session(self):
        if self.resetting:return
        self.resetting=True;self.set_session_controls(False);self.stack.setCurrentWidget(self.fallback);self.error_text.setText(ui_caption(self.error_text, ui_value('online.window.OnlineWindow.clear_session.setText.1.0')))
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
        if self.isMaximized():self.showNormal()
        else:self.showMaximized()
    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Escape and self.isMaximized():self.toggle_maximized();event.accept();return
        super().keyPressEvent(event)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'session_status'):self.session_status.setVisible(self.width()>=860)
    def showEvent(self,event):super().showEvent(event);self.visibility_changed.emit(True)
    def hideEvent(self,event):self.settings.setValue('online/geometry',self.saveGeometry());super().hideEvent(event);self.visibility_changed.emit(False);self.watch.stop()
    def reject(self):
        # Escape and the native close button dismiss this reusable window.
        self.hide()
    def closeEvent(self,event):
        self.hide()
        event.accept()
    def shutdown(self):
        if self.closing:return
        self.closing=True;self.watch.stop();self.source_timer.stop();self.settings.setValue('online/geometry',self.saveGeometry());self.hide();self.release_host();self.settings.sync()
