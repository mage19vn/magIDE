"""Native author workbench around the offline Blockly canvas and real core previews."""
from ..ui_config import ui_caption, ui_text, ui_value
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
        self.setObjectName('blocklyWorkbench');layout=QVBoxLayout(self);layout.setContentsMargins(ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.1.0'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.1.1'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.1.2'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.1.3'));layout.setSpacing(ui_value('blockly.workbench.BlockWorkbench.__init__.setSpacing.1.0'))
        toolbar=QWidget();toolbar.setObjectName('blocklyToolbar');row=QHBoxLayout(toolbar);row.setContentsMargins(ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.2.0'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.2.1'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.2.2'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.2.3'));row.setSpacing(ui_value('blockly.workbench.BlockWorkbench.__init__.setSpacing.2.0'))
        self.examples=QComboBox();self.examples.setMinimumWidth(ui_value('blockly.workbench.BlockWorkbench.__init__.setMinimumWidth.1.0'));self.examples.setMaximumWidth(ui_value('blockly.workbench.BlockWorkbench.__init__.setMaximumWidth.1.0'));self.examples.setAccessibleName(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.setAccessibleName.1.0')))
        for key,title,hint,_ in EXAMPLES:self.examples.addItem(title,key);self.examples.setItemData(self.examples.count()-1,hint,Qt.ItemDataRole.ToolTipRole)
        row.addWidget(self.examples,1)
        self.apply_example=QPushButton(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.QPushButton.1.0')));self.apply_example.clicked.connect(self.use_example);row.addWidget(self.apply_example)
        self.restore_example=QToolButton();self.restore_example.setIcon(icon('refresh'));self.restore_example.setToolTip(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.setToolTip.1.0')));self.restore_example.setAccessibleName(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.setAccessibleName.2.0')));self.restore_example.clicked.connect(self.restore_previous);self.restore_example.hide();row.addWidget(self.restore_example)
        self.file_button=QToolButton();self.file_button.setIcon(icon('folder'));self.file_button.setToolTip(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.setToolTip.2.0')));self.file_button.setAccessibleName(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.setAccessibleName.3.0')));self.file_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu=QMenu(ui_text(self.file_button));menu.addAction(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.addAction.1.0')),ui_text(self.open_program));menu.addAction(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.addAction.2.0')),ui_text(lambda:self.flush(self.save_program)));menu.addSeparator()
        menu.addAction(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.addAction.3.0')),ui_text(lambda:self.flush(self.export_python)));menu.addAction(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.addAction.4.0')),ui_text(self.import_nocode_requested))
        self.file_button.setMenu(menu);row.addWidget(self.file_button);row.addStretch()
        self.settings_button=QPushButton(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.QPushButton.2.0')));self.settings_button.setIcon(icon('settings'));self.settings_button.setCheckable(True);self.settings_button.setToolTip(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.setToolTip.3.0')));row.addWidget(self.settings_button)
        self.toggle_preview=QPushButton(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.QPushButton.3.0')));self.toggle_preview.setIcon(icon('output'));self.toggle_preview.setCheckable(True);self.toggle_preview.setToolTip(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.setToolTip.4.0')));row.addWidget(self.toggle_preview)
        self.preview_button=QPushButton(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.QPushButton.4.0')));self.preview_button.setIcon(icon('play'));self.preview_button.setObjectName('blocklyRun');self.preview_button.setToolTip(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.setToolTip.5.0')));self.preview_button.clicked.connect(self.preview_requested);row.addWidget(self.preview_button)
        layout.addWidget(toolbar)
        self.hint=QLabel(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.QLabel.1.0')));self.hint.hide()
        self.splitter=QSplitter(Qt.Orientation.Horizontal);self.splitter.setObjectName('blocklySplitter');self.splitter.setChildrenCollapsible(False);self.splitter.setHandleWidth(ui_value('blockly.workbench.BlockWorkbench.__init__.setHandleWidth.1.0'));layout.addWidget(self.splitter,1)
        self.canvas_host=QWidget();self.canvas_layout=QVBoxLayout(self.canvas_host);self.canvas_layout.setContentsMargins(ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.3.0'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.3.1'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.3.2'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.3.3'));self.splitter.addWidget(self.canvas_host)
        right=QWidget();right.setObjectName('blocklyInspector');right.setMinimumWidth(ui_value('blockly.workbench.BlockWorkbench.__init__.setMinimumWidth.2.0'));right.setMaximumWidth(ui_value('blockly.workbench.BlockWorkbench.__init__.setMaximumWidth.2.0'));panel=QVBoxLayout(right);panel.setContentsMargins(ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.4.0'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.4.1'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.4.2'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.4.3'));panel.setSpacing(ui_value('blockly.workbench.BlockWorkbench.__init__.setSpacing.3.0'))
        row=QHBoxLayout();self.inspector_title=QLabel(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.QLabel.2.0')));self.inspector_title.setObjectName('blocklyPanelTitle');row.addWidget(self.inspector_title,1)
        self.close_inspector=QToolButton();self.close_inspector.setIcon(icon('close'));self.close_inspector.setToolTip(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.setToolTip.6.0')));self.close_inspector.setAccessibleName(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.setAccessibleName.4.0')));self.close_inspector.clicked.connect(lambda:self.show_inspector(None));row.addWidget(self.close_inspector);panel.addLayout(row)
        self.inspector_stack=QStackedWidget();panel.addWidget(self.inspector_stack,1)
        results=QWidget();result_layout=QVBoxLayout(results);result_layout.setContentsMargins(ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.5.0'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.5.1'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.5.2'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.5.3'));result_layout.setSpacing(ui_value('blockly.workbench.BlockWorkbench.__init__.setSpacing.4.0'));self.inspector_stack.addWidget(results)
        self.preview_caption=QLabel(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.QLabel.3.0')));self.preview_caption.setWordWrap(True);self.preview_caption.setObjectName('readerCaption');result_layout.addWidget(self.preview_caption)
        self.tabs=QTabWidget();self.tabs.setStyleSheet(ui_value('blockly.workbench.stylesheet.1'));result_layout.addWidget(self.tabs,1)
        input_page=QWidget();input_layout=QVBoxLayout(input_page);input_layout.setContentsMargins(ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.6.0'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.6.1'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.6.2'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.6.3'))
        self.input_select=QComboBox();self.input_select.addItem('Chưa chạy xem trước');self.input_select.currentIndexChanged.connect(self.show_input);input_layout.addWidget(self.input_select)
        self.input=QPlainTextEdit();self.input.setReadOnly(True);self.input.setFont(QFont(ui_value('blockly.workbench.BlockWorkbench.__init__.QFont.1.0'),ui_value('blockly.workbench.BlockWorkbench.__init__.QFont.1.1')));self.input.setPlaceholderText(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.setPlaceholderText.1.0')));input_layout.addWidget(self.input,1);self.tabs.addTab(ui_text(input_page),ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.addTab.1.1')))
        self.variables=QTreeWidget();self.variables.setHeaderLabels(ui_value('blockly.workbench.BlockWorkbench.__init__.setHeaderLabels.1.0'));self.variables.setColumnWidth(ui_value('blockly.workbench.BlockWorkbench.__init__.setColumnWidth.1.0'),ui_value('blockly.workbench.BlockWorkbench.__init__.setColumnWidth.1.1'));self.variables.itemClicked.connect(self.inspect_trace);self.tabs.addTab(ui_text(self.variables),ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.addTab.2.1')))
        self.errors=QListWidget();self.errors.itemClicked.connect(lambda item:self.focus_error(item));self.tabs.addTab(ui_text(self.errors),ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.addTab.3.1')))
        self.code=CodeEditor()
        if preferences:self.code.apply_preferences(preferences)
        self.code.set_language('python');self.code.setReadOnly(True);self.tabs.addTab(ui_text(self.code),ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.addTab.4.1')))
        self.splitter.addWidget(right);self.splitter.setSizes(ui_value('blockly.workbench.BlockWorkbench.__init__.setSizes.1.0'));self.splitter.setStretchFactor(0,1);self.splitter.setStretchFactor(1,0)
        self.preview_panel=right;self.toggle_preview.toggled.connect(self.toggle_preview_panel);self.settings_button.toggled.connect(lambda checked:self.show_inspector('settings'if checked else None))
        area=QScrollArea();area.setWidgetResizable(True);area.setFrameShape(QScrollArea.Shape.NoFrame);self.inspector_stack.addWidget(area)
        controls=QWidget();area.setWidget(controls);form=QFormLayout(controls);form.setContentsMargins(ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.7.0'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.7.1'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.7.2'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.7.3'));form.setVerticalSpacing(ui_value('blockly.workbench.BlockWorkbench.__init__.setVerticalSpacing.1.0'));form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.seed=MathInput(0,2**64-1,self.state.get('seed_expression',self.state.get('seed',2027)));self.seed.setAccessibleName(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.setAccessibleName.5.0')))
        self.count=MathInput(1,max(1,remaining),self.state.get('count_expression',self.state.get('total_count',10)));self.count.setAccessibleName(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.setAccessibleName.6.0')))
        form.addRow(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.addRow.1.0')),ui_text(self.count));form.addRow(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.addRow.2.0')),ui_text(self.seed))
        self.strategy=QComboBox()
        for title,key in [('Cân bằng · biên + random','balanced'),('Ngẫu nhiên','random'),('Tải lớn','stress'),('Tự chọn nhóm','custom')]:self.strategy.addItem(title,key)
        self.strategy.setCurrentIndex(max(0,self.strategy.findData(self.state.get('strategy','balanced'))));form.addRow(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.addRow.3.0')),ui_text(self.strategy))
        self.groups_button=QPushButton(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.QPushButton.5.0')));self.groups_button.clicked.connect(self.edit_groups);form.addRow(ui_text(self.groups_button))
        self.validator_button=QPushButton(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.QPushButton.6.0')));self.validator_button.clicked.connect(self.validator_requested);form.addRow(ui_text(self.validator_button))
        self.more=QToolButton();self.more.setText(ui_caption(self.more, ui_value('blockly.workbench.BlockWorkbench.__init__.setText.1.0')));self.more.setCheckable(True);self.more.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon);self.more.setArrowType(Qt.ArrowType.RightArrow);form.addRow(ui_text(self.more))
        self.advanced=QWidget();advanced=QFormLayout(self.advanced);advanced.setContentsMargins(ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.8.0'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.8.1'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.8.2'),ui_value('blockly.workbench.BlockWorkbench.__init__.setContentsMargins.8.3'));advanced.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows);advanced.setVerticalSpacing(ui_value('blockly.workbench.BlockWorkbench.__init__.setVerticalSpacing.2.0'))
        self.distribution=QComboBox()
        for title,key in [('Đều','uniform'),('Thiên biên','boundary'),('Gần 0','near_zero'),('Theo cụm','clustered')]:self.distribution.addItem(title,key)
        self.distribution.setCurrentIndex(max(0,self.distribution.findData(self.state.get('distribution','uniform'))))
        self.timeout=MathInput(1,60,self.state.get('timeout_seconds',3))
        self.trace=QCheckBox(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.QCheckBox.1.0')));self.trace.setChecked(self.state.get('trace',False));self.trace.setToolTip(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.setToolTip.7.0')))
        advanced.addRow(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.addRow.7.0')),ui_text(self.distribution));advanced.addRow(ui_text(ui_value('blockly.workbench.BlockWorkbench.__init__.addRow.8.0')),ui_text(self.timeout));advanced.addRow(ui_text(self.trace));form.addRow(ui_text(self.advanced));self.advanced.hide();self.more.toggled.connect(self.advanced.setVisible);self.more.toggled.connect(lambda checked:self.more.setArrowType(Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow))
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
            label=QLabel(ui_text('Không mở được canvas Blockly.\n'+str(error)+'\nChạy dev.cmd setup rồi mở lại ứng dụng.'));label.setWordWrap(True);self.canvas_layout.addWidget(label)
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
            self.inspector_title.setText(ui_caption(self.inspector_title, 'Cấu hình lô test'if section=='settings'else'Kết quả chạy thử'))
            if self.preview_panel.width()<310:self.splitter.setSizes([max(420,self.width()-366),360])
        self.state.update(inspector_open=visible,inspector_tab=section or self.state.get('inspector_tab','results'),preview_hidden=not visible)
        self.settings_changed.emit()
    def host_error(self,message):
        self.message.setText(ui_caption(self.message, message))
    def compile_now(self):
        self.compile_timer.stop();self.errors.clear();self.problem=None
        try:
            check_settings(self.state)
            result=compile_workspace(self.state['workspace']);previous=self.result;self.result=result
            self.readiness.setText(ui_caption(self.readiness, ui_value('blockly.workbench.BlockWorkbench.compile_now.setText.1.0')))
            self.readiness.setStyleSheet(ui_value('blockly.workbench.stylesheet.2'))
            self.readiness.setToolTip(ui_text(f'{len(result.scopes)} khối thực hiện · Chạy thử để xem Input thực'))
            changed=not previous or previous.program_hash!=result.program_hash
            if changed:
                self.code.setPlainText(result.source.split('\n# PROGRAM\n',1)[-1]);self.variables.clear()
                for variable in result.variables:QTreeWidgetItem(self.variables,[variable['name'],variable['type']])
            if self.host:self.host.set_scopes(result.scopes)
            for warning in result.warnings:self.errors.addItem(warning)
            if self.runtime_issue and self.runtime_issue['hash']==result.program_hash:self.add_error(self.runtime_issue['message'],self.runtime_issue['block_id'])
            else:self.runtime_issue=None
            if self._preview_hash and self._preview_hash!=result.program_hash:self.preview_caption.setText(ui_caption(self.preview_caption, ui_value('blockly.workbench.BlockWorkbench.compile_now.setText.2.0')))
            if not self.errors.count():self.errors.addItem('Chưa có lỗi. Xem trước để kiểm tra Input và giá trị biến.')
            if changed:self.message.clear()
        except (ValueError,TypeError,KeyError)as error:
            self.result=None;self.problem=error;self.readiness.setText(ui_caption(self.readiness, ui_value('blockly.workbench.BlockWorkbench.compile_now.setText.3.0')))
            self.readiness.setStyleSheet(ui_value('blockly.workbench.stylesheet.3'))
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
            self.plan.setText(ui_caption(self.plan, f'{total} test · {total-random} tình huống + {random} random · seed {self.seed.text()}'))
            self.plan.setToolTip(ui_text('\n'.join(PATTERN_INFO.get(g['pattern'],(g['pattern'],' '))[0]+f" ×{g['count']}"for g in groups)))
        except ValueError as error:self.plan.setText(ui_caption(self.plan, str(error)))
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
        key=self.examples.currentData();self.set_workspace(example(key));self.hint.setText(ui_caption(self.hint, next(x[2]for x in EXAMPLES if x[0]==key)))
    def restore_previous(self):
        if self.old_program:
            self.state,self.old_program=self.old_program,None;self.restore_example.hide()
            self.apply_controls(self.state)
            if self.host:self.host.load_state(self.state)
            self.compile_now();self.settings_changed.emit()
    def import_nocode(self,fields,budgets=None):
        try:
            candidate=from_nocode(fields,budgets);compile_workspace(candidate);self.set_workspace(candidate);self.hint.setText(ui_caption(self.hint, ui_value('blockly.workbench.BlockWorkbench.import_nocode.setText.1.0')))
        except ValueError as error:self.message.setText(ui_caption(self.message, str(error)))
    def edit_groups(self):
        try:
            from ..generation_ui import GroupsDialog
            dialog=GroupsDialog(self.group_plan(self.count.value()),self.feature_fields(),self.count.value(),self)
            if dialog.exec()==QDialog.DialogCode.Accepted:
                self.state['groups']=dialog.values();self.strategy.setCurrentIndex(self.strategy.findData('custom'));self.controls_changed()
        except ValueError as error:self.message.setText(ui_caption(self.message, str(error)))
    def edit_multiline(self,identity,key,text):
        dialog=QDialog(self);dialog.resize(ui_value('blockly.workbench.BlockWorkbench.edit_multiline.resize.1.0'),ui_value('blockly.workbench.BlockWorkbench.edit_multiline.resize.1.1'));dialog.setWindowTitle(ui_text('Nội dung hàm Python'if key=='CODE'else'Khuôn Input'))
        layout=QVBoxLayout(dialog);hint=QLabel(ui_text('Nhập thân hàm, dùng tên tham số đã khai báo. Hàm chạy qua core khi sinh test.'if key=='CODE'else'Dùng {tên_biến}, dấu cách và xuống dòng để bố trí Input.'));hint.setWordWrap(True);layout.addWidget(hint)
        editor=QPlainTextEdit(text);editor.setFont(QFont(ui_value('blockly.workbench.BlockWorkbench.edit_multiline.QFont.1.0'),ui_value('blockly.workbench.BlockWorkbench.edit_multiline.QFont.1.1')));layout.addWidget(editor,1);dialog_buttons(dialog,layout)
        if dialog.exec()==QDialog.DialogCode.Accepted and self.host:self.host.set_field(identity,key,editor.toPlainText())
    def open_program(self):
        path,_=QFileDialog.getOpenFileName(self,'Mở bộ sinh Blockly','','Bộ sinh Blockly (*.blockly.json);;JSON (*.json)')
        if not path:return
        try:
            if Path(path).stat().st_size>8*1024*1024:raise ValueError('Bộ sinh vượt 8 MiB.')
            value=json.loads(Path(path).read_text(encoding='utf-8'))
            if not isinstance(value,dict):raise ValueError('Tệp bộ sinh cần một đối tượng JSON.')
            value=check_settings(value.get('blockly',value))
            self.load_program(value);self.hint.setText(ui_caption(self.hint, 'Đã mở '+Path(path).name))
        except(OSError,ValueError,RecursionError)as error:self.message.setText(ui_caption(self.message, str(error)))
    def load_program(self,value):
        value=check_settings(value);self.old_program=self.snapshot();self.restore_example.show();self.state=deepcopy(value)
        self.apply_controls(value)
        if self.host:self.host.load_state(self.state)
        self.compile_now();self.settings_changed.emit()
    def apply_controls(self,value):
        widgets=(self.seed,self.count,self.strategy,self.distribution,self.timeout,self.trace)
        for widget in widgets:widget.blockSignals(True)
        self.seed.setText(ui_caption(self.seed, str(value.get('seed_expression',value.get('seed',2027)))));self.count.setText(ui_caption(self.count, str(value.get('count_expression',value.get('total_count',10)))))
        self.strategy.setCurrentIndex(max(0,self.strategy.findData(value.get('strategy','balanced'))));self.distribution.setCurrentIndex(max(0,self.distribution.findData(value.get('distribution','uniform'))))
        self.timeout.setText(ui_caption(self.timeout, str(value.get('timeout_seconds',3))));self.trace.setChecked(value.get('trace',False))
        for widget in widgets:widget.blockSignals(False)
        self.show_inspector(value.get('inspector_tab','results')if value.get('inspector_open',False)else None)
    def save_program(self):
        path,_=QFileDialog.getSaveFileName(self,'Lưu bộ sinh Blockly','generator.blockly.json','Bộ sinh Blockly (*.blockly.json)')
        if path:
            try:atomic_write(path,json.dumps(dict(format='magide.blockly',blockly=self.snapshot()),ensure_ascii=False,indent=2).encode('utf-8'));self.message.setText(ui_caption(self.message, ui_value('blockly.workbench.BlockWorkbench.save_program.setText.1.0')))
            except OSError as error:self.message.setText(ui_caption(self.message, str(error)))
    def export_python(self):
        try:self.config()
        except ValueError as error:self.message.setText(ui_caption(self.message, str(error)));return
        path,_=QFileDialog.getSaveFileName(self,'Xuất generator Python chạy độc lập','generator.py','Python (*.py)')
        if path:
            try:atomic_write(path,self.result.source.encode('utf-8'));self.message.setText(ui_caption(self.message, ui_value('blockly.workbench.BlockWorkbench.export_python.setText.2.0')))
            except OSError as error:self.message.setText(ui_caption(self.message, str(error)))
    def preview_result(self,result):
        self.show_inspector('results')
        self.runtime_issue=None;self.errors.clear();self.errors.addItem('Chương trình và Input đã được kiểm tra thành công.')
        self.preview_data=result.get('previews',[]);self._preview_hash=self.result.program_hash if self.result else None
        self.input_select.blockSignals(True);self.input_select.clear()
        for i,preview in enumerate(self.preview_data):
            provenance=preview.get('provenance',{});pattern=provenance.get('pattern','random')
            self.input_select.addItem(f"{i+1} · {PATTERN_INFO.get(pattern,(pattern,''))[0]} · {preview['bytes']} B")
        self.input_select.blockSignals(False);self.show_input(0);self.tabs.setCurrentIndex(0)
        self.preview_caption.setText(ui_caption(self.preview_caption, f"{len(self.preview_data)} Input hợp lệ · lô dự kiến {result.get('count',0)} test"))
    def show_input(self,index):
        if not 0<=index<len(self.preview_data):return
        value=self.preview_data[index];self.input.setPlainText(value['input']+(f"\n[Preview thu gọn từ {value['bytes']} byte]" if value['bytes']>4096 else ''))
        if value['bytes']==0:self.input.setPlaceholderText(ui_text(ui_value('blockly.workbench.BlockWorkbench.show_input.setPlaceholderText.1.0')))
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
            item.setToolTip(ui_text(1),ui_text(ui_value('blockly.workbench.BlockWorkbench.show_input.setToolTip.2.1')))
        self.value_root.setExpanded(True)
        self.message.setText(ui_caption(self.message, f"Input {index+1} hợp lệ · {value['bytes']} byte"))
        self.message.setToolTip(ui_text(f"{data.get('steps',0)} bước/phần tử · seed {value.get('provenance',{}).get('seed','')}"))
    def display_trace_variables(self,variables):
        self.value_root.takeChildren()
        for name,variable in variables.items():
            item=QTreeWidgetItem(self.value_root,[name,variable['preview']]);item.setToolTip(ui_text(1),ui_text(variable['type']+(f" · {variable['size']} phần tử"if variable.get('size')is not None else'')+'\n'+variable['preview']))
    def inspect_trace(self,item,*_):
        data=item.data(0,Qt.ItemDataRole.UserRole)
        if isinstance(data,dict):
            self.display_trace_variables(data['variables']);self.value_root.setText(0,ui_caption(self.value_root, ui_value('blockly.workbench.BlockWorkbench.inspect_trace.setText.1.1')));self.preview_caption.setText(ui_caption(self.preview_caption, f"Lộ trình · bước {data['step']} · bấm Input để đối chiếu dữ liệu"))
            if self.host:self.host.focus_block(data['block_id'])
    def runtime_error(self,result):
        self.show_inspector('results')
        self.errors.clear();message=result.get('message','Không chạy được chương trình khối.');block_id=''
        match=re.search(r'MAGIDE_BLOCK_ERROR:(\{[^\n]+\})',result.get('diagnostic',''))
        if match:
            try:data=json.loads(match[1]);message=data['message'];block_id=data.get('block_id','')
            except(ValueError,KeyError):pass
        self.add_error(message,block_id);self.tabs.setCurrentIndex(2);self.message.setText(ui_caption(self.message, message))
        self.runtime_issue=dict(hash=self.result.program_hash if self.result else'',message=message,block_id=block_id)
        if block_id and self.host:self.host.focus_block(block_id)
    def set_busy(self,busy):
        self.busy=busy
        for widget in(self.apply_example,self.restore_example,self.examples,self.file_button,self.seed,self.count,self.strategy,self.groups_button,self.validator_button,self.timeout,self.distribution,self.trace,self.preview_button):widget.setEnabled(not busy)
        if self.host:self.host.set_busy(busy)
    def release(self):
        self.compile_timer.stop()
        if self.host:self.host.deleteLater();self.host=None
