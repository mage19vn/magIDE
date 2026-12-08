"""Native author workbench around the offline Blockly canvas and real core previews."""
from copy import deepcopy
import json
from pathlib import Path
import re

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QCheckBox,QComboBox,QFileDialog,QFormLayout,QHBoxLayout,QLabel,
    QListWidget,QListWidgetItem,QMenu,QPlainTextEdit,QPushButton,QScrollArea,QSplitter,QStackedWidget,QTabWidget,QToolButton,QTreeWidget,
    QTreeWidgetItem,QVBoxLayout,QWidget)

from ..author_dialogs import dialog_buttons
from ..editor import CodeEditor
from ..icons import icon
from ..generation_model import coverage, PATTERN_INFO
from ..math_input import MathInput, bounded_math
from ..problem_ui import atomic_write
from ..statement_view import NoticeLabel
from .compiler import CompileError, compile_workspace
from .catalog import BY_TYPE
from .model import EXAMPLES, check_settings, defaults, example, from_nocode,unsupported_blocks


from ..window_controls import AppDialog as QDialog


class BlockWorkbench(QWidget):
    settings_changed=Signal()
    preview_requested=Signal()
    validator_requested=Signal()
    import_nocode_requested=Signal()
    def __init__(self,settings,preferences,remaining,parent=None):
        super().__init__(parent);candidate=deepcopy(settings)if settings is not None else defaults()
        self.state=candidate if isinstance(candidate,dict)else dict(defaults(),schema_version=-1,unsupported_settings=candidate);self.preferences=preferences
        self.remaining=remaining;self.host=None;self.result=None;self.problem=None;self.preview_data=[];self.old_program=None;self.busy=False;self._preview_hash=None;self.runtime_issue=None
        self.setObjectName('blocklyWorkbench');layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(6)
        toolbar=QWidget();toolbar.setObjectName('blocklyToolbar');row=QHBoxLayout(toolbar);row.setContentsMargins(0,2,0,2);row.setSpacing(6)
        self.examples=QComboBox();self.examples.setMinimumWidth(160);self.examples.setMaximumWidth(275);self.examples.setAccessibleName('Mẫu chương trình Blockly')
        for key,title,hint,_ in EXAMPLES:self.examples.addItem(title,key);self.examples.setItemData(self.examples.count()-1,hint,Qt.ItemDataRole.ToolTipRole)
        row.addWidget(self.examples,1)
        self.apply_example=QPushButton('Dùng mẫu');self.apply_example.clicked.connect(self.use_example);row.addWidget(self.apply_example)
        self.restore_example=QToolButton();self.restore_example.setIcon(icon('refresh'));self.restore_example.setToolTip('Hoàn tác đổi mẫu');self.restore_example.setAccessibleName('Hoàn tác đổi mẫu');self.restore_example.clicked.connect(self.restore_previous);self.restore_example.hide();row.addWidget(self.restore_example)
        self.file_button=QToolButton();self.file_button.setIcon(icon('folder'));self.file_button.setToolTip('Mở, lưu bộ sinh hoặc xuất Python');self.file_button.setAccessibleName('Tệp và tái sử dụng');self.file_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu=QMenu(self.file_button);menu.addAction('Mở bộ sinh .blockly.json…',self.open_program);menu.addAction('Lưu bộ sinh .blockly.json…',lambda:self.flush(self.save_program));menu.addSeparator()
        menu.addAction('Xuất generator Python chạy độc lập…',lambda:self.flush(self.export_python));menu.addAction('Chuyển bản sao từ NoCode…',self.import_nocode_requested)
        self.file_button.setMenu(menu);row.addWidget(self.file_button);row.addStretch()
        self.settings_button=QPushButton('Cấu hình');self.settings_button.setIcon(icon('settings'));self.settings_button.setCheckable(True);self.settings_button.setToolTip('Số test, seed, nhóm phủ và tùy chọn chạy');row.addWidget(self.settings_button)
        self.toggle_preview=QPushButton('Kết quả');self.toggle_preview.setIcon(icon('output'));self.toggle_preview.setCheckable(True);self.toggle_preview.setToolTip('Mở Input, biến, lỗi và mã Python');row.addWidget(self.toggle_preview)
        self.preview_button=QPushButton('Chạy thử');self.preview_button.setIcon(icon('play'));self.preview_button.setObjectName('blocklyRun');self.preview_button.setToolTip('Sinh tối đa 3 Input để xem trước');self.preview_button.clicked.connect(self.preview_requested);row.addWidget(self.preview_button)
        self.focus_button=QToolButton();self.focus_button.setIcon(icon('expand'));self.focus_button.setCheckable(True);self.focus_button.setToolTip('Phóng to cửa sổ ghép khối');self.focus_button.setAccessibleName('Phóng to cửa sổ Blockly');self.focus_button.toggled.connect(self.toggle_maximized);row.addWidget(self.focus_button)
        layout.addWidget(toolbar)
        self.hint=QLabel('Kéo khối từ thư viện vào chương trình. Nhập công thức như 2^64 hoặc n-1.');self.hint.hide()
        self.splitter=QSplitter(Qt.Orientation.Horizontal);self.splitter.setObjectName('blocklySplitter');self.splitter.setChildrenCollapsible(False);self.splitter.setHandleWidth(6);layout.addWidget(self.splitter,1)
        self.canvas_host=QWidget();self.canvas_layout=QVBoxLayout(self.canvas_host);self.canvas_layout.setContentsMargins(0,0,0,0);self.splitter.addWidget(self.canvas_host)
        right=QWidget();right.setObjectName('blocklyInspector');right.setMinimumWidth(310);right.setMaximumWidth(540);panel=QVBoxLayout(right);panel.setContentsMargins(12,12,12,10);panel.setSpacing(10)
        row=QHBoxLayout();self.inspector_title=QLabel('Kết quả chạy thử');self.inspector_title.setObjectName('blocklyPanelTitle');row.addWidget(self.inspector_title,1)
        self.close_inspector=QToolButton();self.close_inspector.setIcon(icon('close'));self.close_inspector.setToolTip('Đóng panel để mở rộng canvas');self.close_inspector.setAccessibleName('Đóng panel Blockly');self.close_inspector.clicked.connect(lambda:self.show_inspector(None));row.addWidget(self.close_inspector);panel.addLayout(row)
        self.inspector_stack=QStackedWidget();panel.addWidget(self.inspector_stack,1)
        results=QWidget();result_layout=QVBoxLayout(results);result_layout.setContentsMargins(0,0,0,0);result_layout.setSpacing(8);self.inspector_stack.addWidget(results)
        self.preview_caption=QLabel('Bấm Chạy thử để xem Input và giá trị biến.');self.preview_caption.setWordWrap(True);self.preview_caption.setObjectName('readerCaption');result_layout.addWidget(self.preview_caption)
        self.tabs=QTabWidget();self.tabs.setStyleSheet('QTabBar::tab { min-width: 30px; padding: 8px 9px; }');result_layout.addWidget(self.tabs,1)
        input_page=QWidget();input_layout=QVBoxLayout(input_page);input_layout.setContentsMargins(0,8,0,0)
        self.input_select=QComboBox();self.input_select.addItem('Chưa chạy xem trước');self.input_select.currentIndexChanged.connect(self.show_input);input_layout.addWidget(self.input_select)
        self.input=QPlainTextEdit();self.input.setReadOnly(True);self.input.setFont(QFont('Consolas',10));self.input.setPlaceholderText('Input sinh ra sẽ xuất hiện ở đây.\n\nVí dụ hoán vị:\n5\n2 0 4 1 3');input_layout.addWidget(self.input,1);self.tabs.addTab(input_page,'Input')
        self.variables=QTreeWidget();self.variables.setHeaderLabels(['Biến','Kiểu / giá trị']);self.variables.setColumnWidth(0,85);self.variables.itemClicked.connect(self.inspect_trace);self.tabs.addTab(self.variables,'Biến')
        self.errors=QListWidget();self.errors.itemClicked.connect(lambda item:self.focus_error(item));self.tabs.addTab(self.errors,'Lỗi')
        self.code=CodeEditor()
        if preferences:self.code.apply_preferences(preferences)
        self.code.set_language('python');self.code.setReadOnly(True);self.tabs.addTab(self.code,'Python')
        self.splitter.addWidget(right);self.splitter.setSizes([1000,360]);self.splitter.setStretchFactor(0,1);self.splitter.setStretchFactor(1,0)
        self.preview_panel=right;self.toggle_preview.toggled.connect(self.toggle_preview_panel);self.settings_button.toggled.connect(lambda checked:self.show_inspector('settings'if checked else None))
        area=QScrollArea();area.setWidgetResizable(True);area.setFrameShape(QScrollArea.Shape.NoFrame);self.inspector_stack.addWidget(area)
        controls=QWidget();area.setWidget(controls);form=QFormLayout(controls);form.setContentsMargins(0,0,4,0);form.setVerticalSpacing(14);form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.seed=MathInput(0,2**64-1,self.state.get('seed_expression',self.state.get('seed',2027)));self.seed.setAccessibleName('Seed Blockly')
        self.count=MathInput(1,max(1,remaining),self.state.get('count_expression',self.state.get('total_count',10)));self.count.setAccessibleName('Số test Blockly')
        form.addRow('Số test mới',self.count);form.addRow('Seed · cùng seed, cùng dữ liệu',self.seed)
        self.strategy=QComboBox()
        for title,key in [('Cân bằng · biên + random','balanced'),('Ngẫu nhiên','random'),('Tải lớn','stress'),('Tự chọn nhóm','custom')]:self.strategy.addItem(title,key)
        self.strategy.setCurrentIndex(max(0,self.strategy.findData(self.state.get('strategy','balanced'))));form.addRow('Phân bổ test',self.strategy)
        self.groups_button=QPushButton('Điều chỉnh nhóm phủ…');self.groups_button.clicked.connect(self.edit_groups);form.addRow(self.groups_button)
        self.validator_button=QPushButton('Kiểm tra ràng buộc Input…');self.validator_button.clicked.connect(self.validator_requested);form.addRow(self.validator_button)
        self.more=QToolButton();self.more.setText('Tùy chọn chạy nâng cao');self.more.setCheckable(True);self.more.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon);self.more.setArrowType(Qt.ArrowType.RightArrow);form.addRow(self.more)
        self.advanced=QWidget();advanced=QFormLayout(self.advanced);advanced.setContentsMargins(0,0,0,0);advanced.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows);advanced.setVerticalSpacing(12)
        self.distribution=QComboBox()
        for title,key in [('Đều','uniform'),('Thiên biên','boundary'),('Gần 0','near_zero'),('Theo cụm','clustered')]:self.distribution.addItem(title,key)
        self.distribution.setCurrentIndex(max(0,self.distribution.findData(self.state.get('distribution','uniform'))))
        self.timeout=MathInput(1,60,self.state.get('timeout_seconds',3))
        self.trace=QCheckBox('Ghi trace cả lô');self.trace.setChecked(self.state.get('trace',False));self.trace.setToolTip('Preview luôn có giá trị biến và số bước. Bật lựa chọn này khi cần chẩn đoán từng test trong lô.')
        advanced.addRow('Phân bố random',self.distribution);advanced.addRow('Giây / test',self.timeout);advanced.addRow(self.trace);form.addRow(self.advanced);self.advanced.hide();self.more.toggled.connect(self.advanced.setVisible);self.more.toggled.connect(lambda checked:self.more.setArrowType(Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow))
        summary=QHBoxLayout();self.readiness=QLabel();self.readiness.setObjectName('blocklyReadiness');summary.addWidget(self.readiness)
        self.plan=QLabel();self.plan.setObjectName('readerCaption');summary.addWidget(self.plan,1);layout.addLayout(summary)
        self.message=NoticeLabel();self.message.setObjectName('blocklyStatus');layout.addWidget(self.message)
        self.compile_timer=QTimer(self);self.compile_timer.setSingleShot(True);self.compile_timer.setInterval(220);self.compile_timer.timeout.connect(self.compile_now)
        for widget in(self.seed,self.count,self.timeout):widget.textChanged.connect(self.controls_changed)
        for widget in(self.strategy,self.distribution):widget.currentIndexChanged.connect(self.controls_changed)
        self.trace.toggled.connect(self.controls_changed)
        self.create_host();self.compile_now()
        self.show_inspector(self.state.get('inspector_tab','results')if self.state.get('inspector_open',False)else None)
        for button in self.findChildren(QPushButton):button.setAutoDefault(False)
    def create_host(self):
        try:
            check_settings(self.state)
            from .web_host import BlocklyHost
            self.host=BlocklyHost(self.state,self.canvas_host);self.canvas_layout.addWidget(self.host)
            self.host.changed.connect(self.workspace_changed);self.host.error.connect(self.host_error);self.host.edit_multiline.connect(self.edit_multiline)
            self.host.ready.connect(self.host_ready)
        except (ImportError,ValueError)as error:
            label=QLabel('Không mở được canvas Blockly.\n'+str(error)+'\nChạy dev.cmd setup rồi mở lại ứng dụng.');label.setWordWrap(True);self.canvas_layout.addWidget(label)
            self.host_error(str(error))
    def workspace_changed(self,state):
        self.state.update(deepcopy(state));self.compile_timer.start();self.settings_changed.emit()
    def host_ready(self):
        if self.host:
            self.compile_now()
            if self.result:self.host.set_scopes(self.result.scopes)
    def controls_changed(self,*_):
        self.update_plan();self.settings_changed.emit()
    def toggle_preview_panel(self,visible):
        self.show_inspector('results'if visible else None)
    def show_inspector(self,section):
        visible=section is not None
        for button,checked in((self.toggle_preview,section=='results'),(self.settings_button,section=='settings')):
            button.blockSignals(True);button.setChecked(checked);button.blockSignals(False)
        self.preview_panel.setVisible(visible)
        if visible:
            self.inspector_stack.setCurrentIndex(1 if section=='settings'else 0)
            self.inspector_title.setText('Cấu hình lô test'if section=='settings'else'Kết quả chạy thử')
            if self.preview_panel.width()<310:self.splitter.setSizes([max(420,self.width()-366),360])
        self.state.update(inspector_open=visible,inspector_tab=section or self.state.get('inspector_tab','results'),preview_hidden=not visible)
        self.settings_changed.emit()
    def toggle_maximized(self,enabled):
        window=self.window()
        if enabled:window.showMaximized()
        else:window.showNormal()
        self.focus_button.setIcon(icon('collapse'if enabled else'expand'));self.focus_button.setToolTip('Khôi phục cửa sổ'if enabled else'Phóng to cửa sổ ghép khối')
    def host_error(self,message):
        self.message.setText(message)
    def compile_now(self):
        self.compile_timer.stop();self.errors.clear();self.problem=None
        try:
            check_settings(self.state)
            result=compile_workspace(self.state['workspace']);previous=self.result;self.result=result
            self.readiness.setText('● Hợp lệ')
            self.readiness.setStyleSheet('color:#8ecfbc;')
            self.readiness.setToolTip(f'{len(result.scopes)} khối thực hiện · Chạy thử để xem Input thực')
            changed=not previous or previous.program_hash!=result.program_hash
            if changed:
                self.code.setPlainText(result.source.split('\n# PROGRAM\n',1)[-1]);self.variables.clear()
                for variable in result.variables:QTreeWidgetItem(self.variables,[variable['name'],variable['type']])
            if self.host:self.host.set_scopes(result.scopes)
            for warning in result.warnings:self.errors.addItem(warning)
            if self.runtime_issue and self.runtime_issue['hash']==result.program_hash:self.add_error(self.runtime_issue['message'],self.runtime_issue['block_id'])
            else:self.runtime_issue=None
            if self._preview_hash and self._preview_hash!=result.program_hash:self.preview_caption.setText('Chương trình đã đổi. Xem trước hoặc Tạo để chạy snapshot mới.')
            if not self.errors.count():self.errors.addItem('Chưa có lỗi. Xem trước để kiểm tra Input và giá trị biến.')
            if changed:self.message.clear()
        except (ValueError,TypeError,KeyError)as error:
            self.result=None;self.problem=error;self.readiness.setText('● Cần sửa khối')
            self.readiness.setStyleSheet('color:#edb3a7;')
            self.add_error(str(error),getattr(error,'block_id',''));self.code.clear()
        self.update_plan()
    def add_error(self,message,block_id=''):
        item=QListWidgetItem(message);item.setData(Qt.ItemDataRole.UserRole,block_id);self.errors.addItem(item)
    def focus_error(self,item):
        if self.host and item.data(Qt.ItemDataRole.UserRole):self.host.focus_block(item.data(Qt.ItemDataRole.UserRole))
    def feature_fields(self):
        fields=[]
        def walk(value):
            if isinstance(value,list):
                for item in value:walk(item)
            elif isinstance(value,dict):
                kind=value.get('type','').removeprefix('mag_');f=value.get('fields',{})
                if kind in('array','matrix','string','permutation','tree','graph','points'):
                    fields.append(dict(name='a',type=kind,unique=f.get('UNIQUE')in(True,'TRUE'),order=f.get('ORDER','any'),connected=f.get('CONNECTED')in(True,'TRUE')))
                if kind=='intervals':fields.extend([dict(name='queries',type='records',count='q',variants=[]),dict(name='l',type='int',min=0,max=100)])
                for key,child in value.items():
                    if key!='fields':walk(child)
        walk(self.state['workspace'])
        return fields or[dict(name='x',type='int',min=0,max=100)]
    def group_plan(self,total):
        if self.strategy.currentData()!='custom':return coverage(self.feature_fields(),self.strategy.currentData(),total)
        groups=[deepcopy(g)for g in self.state.get('groups',[])if g.get('pattern')!='random'];fixed=sum(g['count']for g in groups)
        if fixed>total:raise ValueError(f'Nhóm phủ dùng {fixed} test, vượt tổng {total}; mở Nhóm… để giảm.')
        old=next((g for g in self.state.get('groups',[])if g.get('pattern')=='random'),{})
        if fixed<total:groups.append(dict(id=old.get('id','random'),pattern='random',count=total-fixed,size_mode=old.get('size_mode','max'if self.strategy.currentData()=='stress'else'auto')))
        return groups
    def update_plan(self):
        try:
            total=self.count.value();groups=self.group_plan(total);random=sum(g['count']for g in groups if g['pattern']=='random')
            self.plan.setText(f'{total} test · {total-random} tình huống + {random} random · seed {self.seed.text()}')
            self.plan.setToolTip('\n'.join(PATTERN_INFO.get(g['pattern'],(g['pattern'],' '))[0]+f" ×{g['count']}"for g in groups))
        except ValueError as error:self.plan.setText(str(error))
    def config(self):
        self.compile_now()
        if self.problem:raise self.problem
        total=self.count.value();seed=self.seed.value()
        return dict(engine='blockly-v1',runtime_version='magide-blockly-1',program_hash=self.result.program_hash,
                    seed=seed,total_count=total,groups=self.group_plan(total),distribution=self.distribution.currentData(),trace=self.trace.isChecked())
    def generator(self):
        if not self.result:self.config()
        return dict(language='python',source=self.result.source)
    def snapshot(self):
        try:check_settings(self.state)
        except ValueError:return deepcopy(self.state.get('unsupported_settings',self.state))
        if self.state.get('schema_version',1)!=1 or unsupported_blocks(self.state.get('workspace',{})):return deepcopy(self.state.get('unsupported_settings',self.state))
        value=deepcopy(self.state);value.update(schema_version=1,seed_expression=self.seed.text(),count_expression=self.count.text(),strategy=self.strategy.currentData(),distribution=self.distribution.currentData(),trace=self.trace.isChecked())
        for key,widget in [('seed',self.seed),('total_count',self.count),('timeout_seconds',self.timeout)]:
            try:value[key]=widget.value()
            except ValueError:pass
        if self.result:value.update(program_hash=self.result.program_hash,generated_source=self.result.source,compiler_version='1.0.0',runtime_version='magide-blockly-1')
        else:value.pop('generated_source',None);value.pop('program_hash',None)
        return value
    def flush(self,callback):
        if self.host:self.host.flush(callback)
        else:callback()
    def set_workspace(self,workspace,backup=True):
        if backup:self.old_program=deepcopy(self.state);self.restore_example.show()
        self.state['workspace']=deepcopy(workspace);self.state['viewport']={};self.state['schema_version']=1;self.state.pop('unsupported_settings',None)
        if not self.host:
            while self.canvas_layout.count():
                item=self.canvas_layout.takeAt(0)
                if item.widget():item.widget().deleteLater()
            self.create_host()
        if self.host:self.host.load_state(self.state)
        self.compile_now();self.settings_changed.emit()
    def use_example(self):
        key=self.examples.currentData();self.set_workspace(example(key));self.hint.setText(next(x[2]for x in EXAMPLES if x[0]==key))
    def restore_previous(self):
        if self.old_program:
            self.state,self.old_program=self.old_program,None;self.restore_example.hide()
            self.apply_controls(self.state)
            if self.host:self.host.load_state(self.state)
            self.compile_now();self.settings_changed.emit()
    def import_nocode(self,fields,budgets=None):
        try:
            candidate=from_nocode(fields,budgets);compile_workspace(candidate);self.set_workspace(candidate);self.hint.setText('Đã tạo bản sao từ NoCode, giữ cận và ngân sách được hỗ trợ. Bộ sinh NoCode ban đầu được giữ riêng.')
        except ValueError as error:self.message.setText(str(error))
    def edit_groups(self):
        try:
            from ..generation_ui import GroupsDialog
            dialog=GroupsDialog(self.group_plan(self.count.value()),self.feature_fields(),self.count.value(),self)
            if dialog.exec()==QDialog.DialogCode.Accepted:
                self.state['groups']=dialog.values();self.strategy.setCurrentIndex(self.strategy.findData('custom'));self.controls_changed()
        except ValueError as error:self.message.setText(str(error))
    def edit_multiline(self,identity,key,text):
        dialog=QDialog(self);dialog.resize(720,470);dialog.setWindowTitle('Nội dung hàm Python'if key=='CODE'else'Khuôn Input')
        layout=QVBoxLayout(dialog);hint=QLabel('Nhập thân hàm, dùng tên tham số đã khai báo. Hàm chạy qua core khi sinh test.'if key=='CODE'else'Dùng {tên_biến}, dấu cách và xuống dòng để bố trí Input.');hint.setWordWrap(True);layout.addWidget(hint)
        editor=QPlainTextEdit(text);editor.setFont(QFont('Consolas',11));layout.addWidget(editor,1);dialog_buttons(dialog,layout)
        if dialog.exec()==QDialog.DialogCode.Accepted and self.host:self.host.set_field(identity,key,editor.toPlainText())
    def open_program(self):
        path,_=QFileDialog.getOpenFileName(self,'Mở bộ sinh Blockly','','Bộ sinh Blockly (*.blockly.json);;JSON (*.json)')
        if not path:return
        try:
            if Path(path).stat().st_size>8*1024*1024:raise ValueError('Bộ sinh vượt 8 MiB.')
            value=json.loads(Path(path).read_text(encoding='utf-8'))
            if not isinstance(value,dict):raise ValueError('Tệp bộ sinh cần một đối tượng JSON.')
            value=check_settings(value.get('blockly',value))
            self.load_program(value);self.hint.setText('Đã mở '+Path(path).name)
        except(OSError,ValueError,RecursionError)as error:self.message.setText(str(error))
    def load_program(self,value):
        value=check_settings(value);self.old_program=self.snapshot();self.restore_example.show();self.state=deepcopy(value)
        self.apply_controls(value)
        if self.host:self.host.load_state(self.state)
        self.compile_now();self.settings_changed.emit()
    def apply_controls(self,value):
        widgets=(self.seed,self.count,self.strategy,self.distribution,self.timeout,self.trace)
        for widget in widgets:widget.blockSignals(True)
        self.seed.setText(str(value.get('seed_expression',value.get('seed',2027))));self.count.setText(str(value.get('count_expression',value.get('total_count',10))))
        self.strategy.setCurrentIndex(max(0,self.strategy.findData(value.get('strategy','balanced'))));self.distribution.setCurrentIndex(max(0,self.distribution.findData(value.get('distribution','uniform'))))
        self.timeout.setText(str(value.get('timeout_seconds',3)));self.trace.setChecked(value.get('trace',False))
        for widget in widgets:widget.blockSignals(False)
        self.show_inspector(value.get('inspector_tab','results')if value.get('inspector_open',False)else None)
    def save_program(self):
        path,_=QFileDialog.getSaveFileName(self,'Lưu bộ sinh Blockly','generator.blockly.json','Bộ sinh Blockly (*.blockly.json)')
        if path:
            try:atomic_write(path,json.dumps(dict(format='magide.blockly',blockly=self.snapshot()),ensure_ascii=False,indent=2).encode('utf-8'));self.message.setText('Đã lưu chương trình khối.')
            except OSError as error:self.message.setText(str(error))
    def export_python(self):
        try:self.config()
        except ValueError as error:self.message.setText(str(error));return
        path,_=QFileDialog.getSaveFileName(self,'Xuất generator Python chạy độc lập','generator.py','Python (*.py)')
        if path:
            try:atomic_write(path,self.result.source.encode('utf-8'));self.message.setText('Đã xuất Python kèm runtime. Chạy: python generator.py SEED INDEX')
            except OSError as error:self.message.setText(str(error))
    def preview_result(self,result):
        self.show_inspector('results')
        self.runtime_issue=None;self.errors.clear();self.errors.addItem('Chương trình và Input đã được kiểm tra thành công.')
        self.preview_data=result.get('previews',[]);self._preview_hash=self.result.program_hash if self.result else None
        self.input_select.blockSignals(True);self.input_select.clear()
        for i,preview in enumerate(self.preview_data):
            provenance=preview.get('provenance',{});pattern=provenance.get('pattern','random')
            self.input_select.addItem(f"{i+1} · {PATTERN_INFO.get(pattern,(pattern,''))[0]} · {preview['bytes']} B")
        self.input_select.blockSignals(False);self.show_input(0);self.tabs.setCurrentIndex(0)
        self.preview_caption.setText(f"{len(self.preview_data)} Input hợp lệ · lô dự kiến {result.get('count',0)} test")
    def show_input(self,index):
        if not 0<=index<len(self.preview_data):return
        value=self.preview_data[index];self.input.setPlainText(value['input']+(f"\n[Preview thu gọn từ {value['bytes']} byte]" if value['bytes']>4096 else ''))
        if value['bytes']==0:self.input.setPlaceholderText('Input rỗng · 0 byte')
        data=value.get('blockly')or{};self.variables.clear()
        self.value_root=QTreeWidgetItem(self.variables,['Giá trị cuối',str(len(data.get('variables',{})))+' biến'])
        self.display_trace_variables(data.get('variables',{}))
        timeline=QTreeWidgetItem(self.variables,['Lộ trình',str(data.get('steps',0))+' bước/phần tử'])
        labels={}
        def collect(value):
            if isinstance(value,list):
                for item in value:collect(item)
            elif isinstance(value,dict):
                if value.get('type')in BY_TYPE:labels[value.get('id','')]=BY_TYPE[value['type']]['label']
                for item in value.values():collect(item)
        collect(self.state['workspace'])
        snapshot={}
        for event in data.get('timeline',[]):
            snapshot.update(event.get('changed',{}));item=QTreeWidgetItem(timeline,[str(event['step']),labels.get(event['block_id'],'Khối chương trình')]);item.setData(0,Qt.ItemDataRole.UserRole,dict(block_id=event['block_id'],variables=deepcopy(snapshot),step=event['step']))
            item.setToolTip(1,'Bấm để chọn khối và xem các giá trị trước khối đó.')
        self.value_root.setExpanded(True)
        self.message.setText(f"Input {index+1} hợp lệ · {value['bytes']} byte")
        self.message.setToolTip(f"{data.get('steps',0)} bước/phần tử · seed {value.get('provenance',{}).get('seed','')}")
    def display_trace_variables(self,variables):
        self.value_root.takeChildren()
        for name,variable in variables.items():
            item=QTreeWidgetItem(self.value_root,[name,variable['preview']]);item.setToolTip(1,variable['type']+(f" · {variable['size']} phần tử"if variable.get('size')is not None else'')+'\n'+variable['preview'])
    def inspect_trace(self,item,*_):
        data=item.data(0,Qt.ItemDataRole.UserRole)
        if isinstance(data,dict):
            self.display_trace_variables(data['variables']);self.value_root.setText(0,'Trước khối');self.preview_caption.setText(f"Lộ trình · bước {data['step']} · bấm Input để đối chiếu dữ liệu")
            if self.host:self.host.focus_block(data['block_id'])
    def runtime_error(self,result):
        self.show_inspector('results')
        self.errors.clear();message=result.get('message','Không chạy được chương trình khối.');block_id=''
        match=re.search(r'MAGIDE_BLOCK_ERROR:(\{[^\n]+\})',result.get('diagnostic',''))
        if match:
            try:data=json.loads(match[1]);message=data['message'];block_id=data.get('block_id','')
            except(ValueError,KeyError):pass
        self.add_error(message,block_id);self.tabs.setCurrentIndex(2);self.message.setText(message)
        self.runtime_issue=dict(hash=self.result.program_hash if self.result else'',message=message,block_id=block_id)
        if block_id and self.host:self.host.focus_block(block_id)
    def set_busy(self,busy):
        self.busy=busy
        for widget in(self.apply_example,self.restore_example,self.examples,self.file_button,self.seed,self.count,self.strategy,self.groups_button,self.validator_button,self.timeout,self.distribution,self.trace,self.preview_button):widget.setEnabled(not busy)
        if self.host:self.host.set_busy(busy)
    def release(self):
        self.compile_timer.stop()
        if self.host:self.host.deleteLater();self.host=None
