"""NoCode workspace, coverage plan and author job controls."""
from .ui_config import ui_caption, ui_text, ui_value
from copy import deepcopy
import json
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QFrame,
    QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QProgressBar, QPushButton,
    QScrollArea, QSpinBox, QSplitter, QStackedWidget, QTabWidget, QToolButton, QVBoxLayout, QWidget)

from .author_dialogs import dialog_buttons, load_source
from .editor import CodeEditor
from .generation_model import (PATTERN_INFO, RECIPES, compatible_patterns, coverage, defaults, infer,
                               apply_input_template, input_template, recipe_fields, structured, walk)
from .math_input import HELP, MathInput, bounded_math
from .icons import icon
from .input_builder import InputBuilder, restore
from .input_model import InputBuilderModel
from .input_preview import InputPreview
from .statement_view import NoticeLabel


from .window_controls import AppDialog as QDialog


class SourceDialog(QDialog):
    def __init__(self, title, source, preferences, parent=None, read_only=False):
        super().__init__(parent)
        self.setWindowTitle(ui_text(title)); self.resize(ui_value('generation_ui.SourceDialog.__init__.resize.1.0'), ui_value('generation_ui.SourceDialog.__init__.resize.1.1')); self.source = deepcopy(source)
        layout=QVBoxLayout(self); heading=QLabel(ui_text(title)); heading.setObjectName("dialogHeading"); layout.addWidget(heading)
        row=QHBoxLayout(); self.language=QComboBox()
        self.language.addItem("Python", "python"); self.language.addItem("C++17", "cpp")
        self.language.setCurrentIndex(max(0,self.language.findData(source.get("language","python"))))
        self.language.setEnabled(not read_only); row.addWidget(self.language)
        load=QPushButton(ui_text(ui_value('generation_ui.SourceDialog.__init__.QPushButton.1.0'))); load.clicked.connect(self.load); load.setVisible(not read_only); row.addWidget(load); row.addStretch(); layout.addLayout(row)
        note=QLabel(ui_text(ui_value('generation_ui.SourceDialog.__init__.QLabel.2.0')))
        note.setWordWrap(True); note.setVisible(not read_only); layout.addWidget(note)
        self.code=CodeEditor(); self.code.apply_preferences(preferences); self.code.set_language(self.language.currentData()); self.code.setPlainText(source.get("source","")); self.code.setReadOnly(read_only)
        self.language.currentIndexChanged.connect(lambda:self.code.set_language(self.language.currentData())); layout.addWidget(self.code,1)
        self.message=NoticeLabel(); layout.addWidget(self.message)
        if read_only:
            close=QPushButton(ui_text(ui_value('generation_ui.SourceDialog.__init__.QPushButton.2.0'))); close.clicked.connect(self.accept); layout.addWidget(close,alignment=Qt.AlignmentFlag.AlignRight)
        else: dialog_buttons(self,layout)

    def load(self):
        path,_=QFileDialog.getOpenFileName(self,"Nạp mã nguồn","","Python/C++ (*.py *.cpp *.cc *.cxx)")
        if path:
            try:
                self.code.setPlainText(load_source(path)); self.language.setCurrentIndex(self.language.findData("python" if Path(path).suffix.lower()==".py" else "cpp")); self.source.update(path=path,name=Path(path).name)
            except (OSError,ValueError) as error:self.message.setText(ui_caption(self.message, str(error)))

    def accept(self):
        if len(self.code.toPlainText().encode("utf-8"))>5*1024*1024:self.message.setText(ui_caption(self.message, ui_value('generation_ui.SourceDialog.accept.setText.1.0')));return
        self.source.update(language=self.language.currentData(),source=self.code.toPlainText());super().accept()


class GroupsDialog(QDialog):
    def __init__(self, groups, fields, total, parent=None):
        super().__init__(parent)
        self.setWindowTitle(ui_text(ui_value('generation_ui.GroupsDialog.__init__.setWindowTitle.1.0')));self.resize(ui_value('generation_ui.GroupsDialog.__init__.resize.1.0'),ui_value('generation_ui.GroupsDialog.__init__.resize.1.1'));self.total=total;self.rows=[]
        self.allowed=compatible_patterns(fields)
        random=next((g for g in groups if g["pattern"]=="random"),{})
        self.random_id=random.get("id","random")
        layout=QVBoxLayout(self);title=QLabel(ui_text(ui_value('generation_ui.GroupsDialog.__init__.QLabel.1.0')));title.setObjectName("dialogHeading");layout.addWidget(title)
        note=QLabel(ui_text(ui_value('generation_ui.GroupsDialog.__init__.QLabel.2.0')));note.setWordWrap(True);layout.addWidget(note)
        area=QScrollArea();area.setWidgetResizable(True);area.setFrameShape(QFrame.Shape.NoFrame)
        self.host=QWidget();self.grid=QGridLayout(self.host);area.setWidget(self.host);layout.addWidget(area,1)
        for group in groups:
            if group["pattern"]!="random":self.add_row(group)
        add=QPushButton(ui_text(ui_value('generation_ui.GroupsDialog.__init__.QPushButton.1.0')));add.clicked.connect(lambda:self.add_row());layout.addWidget(add)
        row=QHBoxLayout();row.addWidget(QLabel(ui_text(ui_value('generation_ui.GroupsDialog.__init__.QLabel.3.0'))));self.random_size=QComboBox()
        for label,key in [("Tự chọn trong miền","auto"),("Nhỏ nhất","min"),("Lớn nhất","max"),("Ngẫu nhiên","random")]:self.random_size.addItem(label,key)
        self.random_size.setCurrentIndex(max(0,self.random_size.findData(random.get("size_mode","auto"))));row.addWidget(self.random_size,1);layout.addLayout(row)
        self.message=NoticeLabel();layout.addWidget(self.message);dialog_buttons(self,layout)

    def add_row(self,group=None):
        group=group or dict(pattern=self.allowed[0] if self.allowed else "min",count=1,size_mode="auto")
        row=len(self.rows);pattern=QComboBox()
        keys=list(dict.fromkeys(self.allowed+[group["pattern"]]))
        for key in keys:pattern.addItem(PATTERN_INFO.get(key,(key,""))[0],key)
        pattern.setCurrentIndex(pattern.findData(group["pattern"]));count=MathInput(1,500,group["count"])
        sizes=QComboBox()
        for label,key in [("Theo nhóm","auto"),("Nhỏ nhất","min"),("Lớn nhất","max"),("Ngẫu nhiên","random")]:sizes.addItem(label,key)
        sizes.setCurrentIndex(max(0,sizes.findData(group.get("size_mode","auto"))));remove=QPushButton(ui_text(ui_value('generation_ui.GroupsDialog.add_row.QPushButton.1.0')))
        widgets=[pattern,count,sizes,remove];entry=dict(widgets=widgets,active=True,id=group.get("id"))
        remove.clicked.connect(lambda:self.remove_row(entry))
        for col,widget in enumerate(widgets):self.grid.addWidget(widget,row,col)
        self.rows.append(entry)

    def remove_row(self,entry):
        entry["active"]=False
        for widget in entry["widgets"]:widget.hide()

    def values(self):
        groups=[];ids=set()
        for row,entry in enumerate(self.rows):
            if not entry["active"]:continue
            pattern,count,sizes,_=entry["widgets"];key=pattern.currentData();identity=entry["id"] or key
            if identity in ids:identity=f"{key}_{row+1}"
            ids.add(identity);groups.append(dict(id=identity,pattern=key,count=count.value(),size_mode=sizes.currentData()))
        fixed=sum(g["count"] for g in groups)
        if fixed>self.total:raise ValueError(f"Các nhóm dùng {fixed} test nhưng tổng chỉ {self.total}. Giảm nhóm hoặc tăng tổng.")
        if fixed<self.total:groups.append(dict(id=self.random_id if self.random_id not in ids else "random_rest",pattern="random",count=self.total-fixed,size_mode=self.random_size.currentData()))
        return groups

    def accept(self):
        try:self.values()
        except ValueError as error:self.message.setText(ui_caption(self.message, str(error)));return
        super().accept()


class GenerationDialog(QDialog):
    allows_autosave=True
    requested=Signal(object)
    settings_saved=Signal(object)
    reference_requested=Signal()
    cancel_requested=Signal()

    def __init__(self,settings,preferences,parent=None):
        super().__init__(parent)
        self.setObjectName("generationDialog");self.setWindowTitle(ui_text(ui_value('generation_ui.GenerationDialog.__init__.setWindowTitle.1.0')))
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint,True)
        self.setMinimumSize(ui_value('generation_ui.GenerationDialog.__init__.setMinimumSize.1.0'),ui_value('generation_ui.GenerationDialog.__init__.setMinimumSize.1.1'))
        self.settings=deepcopy(settings);self.preferences=preferences;self.busy=False;self.close_when_done=False;self.loading=True
        draft=settings.get("input_draft")
        if draft:
            settings=dict(settings,nocode=draft)
        saved = settings["nocode"]
        self.doc = InputBuilderModel(saved["fields"], saved.get("budgets"), saved.get("ui",{}).get("field_ids",[]))
        self.builder = InputBuilder(self.doc)
        self._preset_dirty = bool(draft and saved.get("ui",{}).get("pending_parameters"))
        self._layout_base = None
        area = self.screen().availableGeometry()
        self.resize(min(1300,area.width()-32),min(870,area.height()-50))
        self.template_source=settings["nocode"].get("ui",{}).get("input_template")
        if self.template_source is not None:
            original=saved.get("ui",{}).get("automatic_template")
            if original:
                try:self._layout_base=apply_input_template(self.doc.fields,original)
                except ValueError:pass
        self._automatic_template=""
        self.blockly_workbench=None;self._closing_after_flush=False
        self.custom_groups=deepcopy(settings["nocode"].get("groups",[]));self.parameters={};self.widgets={}
        self.validator=deepcopy(settings.get("validator",dict(enabled=False,language="python",source="")))
        self.file=deepcopy(settings["file"]);self.preview_key=None;self.pending_key=None;self._auto_request=None
        self._last_mode=0;self._no_count=settings["nocode"].get("total_count",sum(g["count"] for g in self.custom_groups) or 10)
        self._no_seed=str(settings["nocode"].get("ui",{}).get("seed_expression",settings["nocode"].get("seed",2027)));self._file_count=self.file.get("count",10);self._file_seed=str(self.file.get("seed_expression",self.file.get("seed",2027)))
        recipe,parameters=infer(settings["nocode"]);self.parameters=parameters
        layout=QVBoxLayout(self);layout.setContentsMargins(ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.1.0'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.1.1'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.1.2'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.1.3'));layout.setSpacing(ui_value('generation_ui.GenerationDialog.__init__.setSpacing.1.0'))
        heading=QHBoxLayout();self.heading_title=QLabel(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QLabel.1.0')));self.heading_title.setObjectName("dialogHeading");heading.addWidget(self.heading_title,1)
        self.mode_selector=QComboBox()
        for label,key in [('NoCode',0),('Blockly · Ghép khối',2),('Dùng file sinh',1)]:self.mode_selector.addItem(label,key)
        self.mode_selector.setMinimumWidth(ui_value('generation_ui.GenerationDialog.__init__.setMinimumWidth.1.0'));heading.addWidget(self.mode_selector)
        self.reference_button=QPushButton(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QPushButton.1.0')));self.reference_button.setIcon(icon("code"));self.reference_button.clicked.connect(self.reference_requested);heading.addWidget(self.reference_button);layout.addLayout(heading)
        self.popup_toolbar_layout=heading
        self.heading_caption=QLabel(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QLabel.2.0')));self.heading_caption.setObjectName("readerCaption");self.heading_caption.setWordWrap(True);layout.addWidget(self.heading_caption)
        self.content_stack=QStackedWidget();layout.addWidget(self.content_stack,1)
        self.splitter=QSplitter();self.content_stack.addWidget(self.splitter)
        self.controls=QWidget();left=QVBoxLayout(self.controls);left.setContentsMargins(ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.2.0'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.2.1'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.2.2'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.2.3'));left.setSpacing(ui_value('generation_ui.GenerationDialog.__init__.setSpacing.2.0'))
        self.modes=QTabWidget();left.addWidget(self.modes,1)
        page=QWidget();no=QVBoxLayout(page);no.setContentsMargins(ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.3.0'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.3.1'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.3.2'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.3.3'))
        row=QHBoxLayout();self.recipe=QComboBox()
        self.recipe.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.recipe.setMinimumContentsLength(8)
        row.addWidget(QLabel("Khởi tạo từ mẫu"))
        for key,label,_ in RECIPES:self.recipe.addItem(label,key)
        self.recipe.setCurrentIndex(self.recipe.findData(recipe));row.addWidget(self.recipe,1)
        self.preset_button=QToolButton()
        self.preset_button.setText("Thông số mẫu")
        self.preset_button.setCheckable(True)
        row.addWidget(self.preset_button)
        self.fix=QToolButton()
        self.fix.setText("Tới lỗi")
        self.fix.clicked.connect(self.goto_error)
        row.addWidget(self.fix)
        no.addLayout(row)
        self.recipe_hint=QLabel();self.recipe_hint.setObjectName("readerCaption");self.recipe_hint.setWordWrap(True);no.addWidget(self.recipe_hint)
        self.parameter_scroll=QScrollArea();self.parameter_scroll.setFrameShape(QFrame.Shape.NoFrame);self.parameter_scroll.setWidgetResizable(True)
        self.parameter_host=QWidget();self.parameter_form=QFormLayout(self.parameter_host);self.parameter_form.setContentsMargins(ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.4.0'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.4.1'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.4.2'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.4.3'));self.parameter_form.setVerticalSpacing(ui_value('generation_ui.GenerationDialog.__init__.setVerticalSpacing.1.0'));self.parameter_scroll.setWidget(self.parameter_host);no.addWidget(self.parameter_scroll,1)
        self.preset_button.toggled.connect(self.parameter_scroll.setVisible)
        self.preset_button.toggled.connect(self.recipe_hint.setVisible)
        self.parameter_scroll.hide()
        self.recipe_hint.hide()
        self.parameter_scroll.setMaximumHeight(180)
        no.addWidget(self.builder,3)
        self.modes.addTab(ui_text(page),ui_text(ui_value('generation_ui.GenerationDialog.__init__.addTab.1.1')))
        file_page=QWidget();file_layout=QVBoxLayout(file_page)
        self.file_label=QLabel();self.file_label.setTextFormat(Qt.TextFormat.PlainText);self.file_label.setWordWrap(True);file_layout.addWidget(self.file_label)
        row=QHBoxLayout();choose=QPushButton(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QPushButton.3.0')));choose.clicked.connect(self.choose_generator);row.addWidget(choose)
        self.file_source=QPushButton(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QPushButton.4.0')));self.file_source.clicked.connect(self.show_file_source);row.addWidget(self.file_source);file_layout.addLayout(row)
        self.file_mode=QComboBox();self.file_mode.addItem("stdout → một Input mỗi lần chạy","stdout");self.file_mode.addItem("Chạy một lần → các file .in/.out","folder")
        self.file_mode.setCurrentIndex(max(0,self.file_mode.findData(self.file.get("file_mode","stdout"))));file_layout.addWidget(QLabel(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QLabel.13.0'))));file_layout.addWidget(self.file_mode)
        hint=QLabel(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QLabel.5.0')));hint.setWordWrap(True);file_layout.addWidget(hint);file_layout.addStretch();self.modes.addTab(ui_text(file_page),ui_text(ui_value('generation_ui.GenerationDialog.__init__.addTab.2.1')))
        plan=QFormLayout();plan.setVerticalSpacing(ui_value('generation_ui.GenerationDialog.__init__.setVerticalSpacing.2.0'))
        row=QWidget();numbers=QHBoxLayout(row);numbers.setContentsMargins(ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.5.0'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.5.1'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.5.2'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.5.3'))
        self.total_count=MathInput();remaining=max(0,500-len(parent.draft.tests)) if parent and hasattr(parent,"draft") else 500
        self.remaining=remaining;self.total_count.setRange(1,max(1,remaining));self.total_count.setValue(settings["nocode"].get("total_count",sum(g["count"] for g in self.custom_groups) or 10));numbers.addWidget(self.total_count)
        numbers.addWidget(QLabel(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QLabel.14.0'))));self.seed=QLineEdit(self._no_seed);self.seed.setToolTip(ui_text(HELP));numbers.addWidget(self.seed,1)
        self.count_label=QLabel(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QLabel.6.0')));plan.addRow(ui_text(self.count_label),ui_text(row))
        self.strategy=QComboBox()
        for label,key in [("Cân bằng · biên + cấu trúc + random","balanced"),("Phủ biên mở rộng","edge"),("Ngẫu nhiên","random"),("Tải lớn · kích thước tối đa","stress"),("Tự chọn nhóm…","custom")]:self.strategy.addItem(label,key)
        self.strategy.setToolTip("Phủ biên mở rộng thử cực trị, sát biên, tổ hợp min/max, dạng đặc biệt và hạn chế trùng. Tăng số test để phủ thêm.")
        self.strategy.setCurrentIndex(self.strategy.findData(settings["nocode"].get("ui",{}).get("strategy","custom")))
        self.strategy_label=QLabel(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QLabel.7.0')));plan.addRow(ui_text(self.strategy_label),ui_text(self.strategy));left.addLayout(plan)
        self.plan_summary=QLabel();self.plan_summary.setObjectName("generationPlan");self.plan_summary.setWordWrap(True);self.plan_summary.hide()
        self.edit_groups=QPushButton(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QPushButton.5.0')));self.edit_groups.clicked.connect(self.customize_groups);extras=QHBoxLayout();extras.addWidget(self.edit_groups)
        self.more=QToolButton();self.more.setText(ui_caption(self.more, ui_value('generation_ui.GenerationDialog.__init__.setText.1.0')));self.more.setCheckable(True);self.more.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon);self.more.setArrowType(Qt.ArrowType.RightArrow);extras.addWidget(self.more)
        self.advanced=QWidget();advanced=QFormLayout(self.advanced);advanced.setContentsMargins(ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.6.0'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.6.1'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.6.2'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.6.3'))
        self.distribution=QComboBox()
        for label,key in [("Đều","uniform"),("Thiên biên","boundary"),("Gần 0","near_zero"),("Theo cụm","clustered")]:self.distribution.addItem(label,key)
        self.distribution.setCurrentIndex(max(0,self.distribution.findData(settings["nocode"].get("distribution","uniform"))));advanced.addRow(ui_text(ui_value('generation_ui.GenerationDialog.__init__.addRow.3.0')),ui_text(self.distribution))
        self.timeout=MathInput(1,60,max(1,settings.get("wall_ms",3000)//1000));advanced.addRow(ui_text(ui_value('generation_ui.GenerationDialog.__init__.addRow.4.0')),ui_text(self.timeout))
        validator_row=QWidget();validator_layout=QHBoxLayout(validator_row);validator_layout.setContentsMargins(ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.7.0'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.7.1'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.7.2'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.7.3'))
        self.validator_enabled=QCheckBox(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QCheckBox.1.0')));self.validator_enabled.setChecked(self.validator.get("enabled",False));validator_layout.addWidget(self.validator_enabled)
        edit_validator=QPushButton(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QPushButton.6.0')));edit_validator.clicked.connect(self.edit_validator);validator_layout.addWidget(edit_validator);advanced.addRow(ui_text(validator_row))
        self.validator_caption=QLabel();self.validator_caption.setObjectName("readerCaption");self.validator_caption.setWordWrap(True);advanced.addRow(ui_text(self.validator_caption))
        self.advanced.hide();left.addWidget(self.advanced);advanced.addRow(self.plan_summary)
        self.more.toggled.connect(self.toggle_advanced)
        self.splitter.addWidget(self.controls)
        right_host=QWidget();right=QVBoxLayout(right_host);right.setContentsMargins(ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.8.0'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.8.1'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.8.2'),ui_value('generation_ui.GenerationDialog.__init__.setContentsMargins.8.3'))
        row=QHBoxLayout();label=QLabel(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QLabel.10.0')));label.setObjectName("authorEyebrow");row.addWidget(label,1)
        self.preview_button=QPushButton(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QPushButton.7.0')));self.preview_button.clicked.connect(self.request_preview);row.addWidget(self.preview_button);right.addLayout(row)
        self.preview_caption=QLabel(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QLabel.11.0')));self.preview_caption.setObjectName("readerCaption");self.preview_caption.setWordWrap(True);right.addWidget(self.preview_caption)
        self.preview_tabs=QTabWidget();self.preview_tabs.setObjectName("generatorInputTabs");right.addWidget(self.preview_tabs,1)
        self.layout_view=QPlainTextEdit();self.layout_view.setFont(QFont(ui_value('generation_ui.GenerationDialog.__init__.QFont.1.0'),ui_value('generation_ui.GenerationDialog.__init__.QFont.1.1')));self.layout_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap);self.preview_tabs.addTab(ui_text(self.layout_view),ui_text(ui_value('generation_ui.GenerationDialog.__init__.addTab.3.1')))
        if self.template_source is not None:self.layout_view.setPlainText(self.template_source)
        self.template_hint=QLabel(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QLabel.12.0')));self.template_hint.setWordWrap(True);right.addWidget(self.template_hint)
        self.reset_template=QPushButton(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QPushButton.8.0')));self.reset_template.clicked.connect(self.use_automatic_template);right.addWidget(self.reset_template,alignment=Qt.AlignmentFlag.AlignLeft)
        self.splitter.addWidget(right_host);self.splitter.setSizes(ui_value('generation_ui.GenerationDialog.__init__.setSizes.1.0'));self.splitter.setStretchFactor(0,1);self.splitter.setStretchFactor(1,1)
        self.preview_tabs.setMinimumWidth(265)
        restore(self.splitter,"workspace",[855,360])
        self.heading_caption.hide()
        layout.setSpacing(6)
        left.setSpacing(5)
        self.preview_caption.hide()
        self.preview_tabs.setTabText(0,"Khuôn Input")
        self.preview_button.setText("Xem trước lô")
        self.return_live=QToolButton()
        self.return_live.setText("Mẫu trực tiếp")
        self.return_live.hide()
        self.return_live.clicked.connect(self.show_live)
        row.insertWidget(1,self.return_live)
        self.template_hint.setText("Mỗi dòng ghi tên các biến cách nhau bằng dấu cách.")
        self.template_hint.hide()
        self.reset_template.setText("Khôi phục khuôn tự động")
        self.reset_template.hide()
        from .main import default_core_path
        core = getattr(parent.window(),"core_path",None) if parent else None
        self.live=InputPreview(self.doc,core or default_core_path(),self.layout_view.font())
        self.finished.connect(self.live.stop)
        self.preview_tabs.currentChanged.connect(self.tab_changed)
        self.message=NoticeLabel();layout.addWidget(self.message)
        self.doc.warning.connect(self.message.setText)
        self.doc.changed.connect(self.edited)
        self.log=QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumHeight(ui_value('generation_ui.GenerationDialog.__init__.setMaximumHeight.1.0'));self.log.hide();layout.addWidget(self.log)
        self.progress=QProgressBar();self.progress.hide();layout.addWidget(self.progress)
        footer=QHBoxLayout();self.create_button=QPushButton(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QPushButton.9.0')));self.create_button.setObjectName("primaryButton");self.create_button.clicked.connect(self.request_create);footer.addWidget(self.create_button)
        self.stop_button=QPushButton(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QPushButton.10.0')));self.stop_button.clicked.connect(self.cancel_requested);self.stop_button.setEnabled(False);footer.addWidget(self.stop_button);footer.addStretch();footer.addLayout(extras);footer.addStretch()
        close=QPushButton(ui_text(ui_value('generation_ui.GenerationDialog.__init__.QPushButton.11.0')));close.clicked.connect(self.reject);footer.addWidget(close);layout.addLayout(footer)
        self.modes.addTab(ui_text(QWidget()),ui_text(ui_value('generation_ui.GenerationDialog.__init__.addTab.4.1')));self.modes.tabBar().hide()
        self.mode_selector.currentIndexChanged.connect(lambda:self.modes.setCurrentIndex(self.mode_selector.currentData()))
        self.finished.connect(self.release_blockly)
        self.recipe.currentIndexChanged.connect(self.choose_recipe);self.strategy.currentIndexChanged.connect(self.refresh)
        self.total_count.valueChanged.connect(self.refresh);self.seed.textChanged.connect(self.refresh);self.distribution.currentIndexChanged.connect(self.refresh)
        self.timeout.valueChanged.connect(self.refresh);self.validator_enabled.toggled.connect(self.refresh)
        self.file_mode.currentIndexChanged.connect(self.mode_changed);self.modes.currentChanged.connect(self.mode_changed)
        self.layout_view.textChanged.connect(self.template_changed)
        self.build_parameters();self.loading=False;self.refresh();self.update_source_labels()

        if draft:
            self.total_count.setText(str(draft.get("count_text",self._no_count)))
            self.preset_button.setChecked(self._preset_dirty)
        self.create_button.setEnabled(self.remaining>0)
        for button in self.findChildren(QPushButton):button.setAutoDefault(False)
        if settings.get('active_mode')in('blockly','file'):self.modes.setCurrentIndex(2 if settings['active_mode']=='blockly'else 1)

    def toggle_advanced(self,shown):
        self.plan_summary.setVisible(shown);self.advanced.setVisible(shown);self.more.setArrowType(Qt.ArrowType.DownArrow if shown else Qt.ArrowType.RightArrow)

    def add_range(self,name,label,minimum=0,maximum=100000):
        host=QWidget();row=QHBoxLayout(host);row.setContentsMargins(ui_value('generation_ui.GenerationDialog.add_range.setContentsMargins.1.0'),ui_value('generation_ui.GenerationDialog.add_range.setContentsMargins.1.1'),ui_value('generation_ui.GenerationDialog.add_range.setContentsMargins.1.2'),ui_value('generation_ui.GenerationDialog.add_range.setContentsMargins.1.3'))
        low=MathInput(minimum,maximum,self.parameters[name+"_min"])
        high=MathInput(minimum,maximum,self.parameters[name+"_max"])
        row.addWidget(low,1);between=QLabel(ui_text(ui_value('generation_ui.GenerationDialog.add_range.QLabel.1.0')));between.setFixedWidth(ui_value('generation_ui.GenerationDialog.add_range.setFixedWidth.1.0'));row.addWidget(between);row.addWidget(high,1);self.parameter_form.addRow(ui_text(label),ui_text(host))
        self.widgets[name+"_min"]=low;self.widgets[name+"_max"]=high
        low.valueChanged.connect(self.refresh);high.valueChanged.connect(self.refresh)

    def add_value(self,name,label,kind="line",choices=None):
        value=self.parameters[name]
        if kind=="bool":widget=QCheckBox(ui_text(label));widget.setChecked(value);self.parameter_form.addRow(ui_text(widget));widget.toggled.connect(self.refresh)
        elif kind=="spin":widget=MathInput(0,1000000,value);self.parameter_form.addRow(ui_text(label),ui_text(widget));widget.valueChanged.connect(self.refresh)
        elif kind=="combo":
            widget=QComboBox()
            for title,key in choices:widget.addItem(title,key)
            widget.setCurrentIndex(max(0,widget.findData(value)));self.parameter_form.addRow(ui_text(label),ui_text(widget));widget.currentIndexChanged.connect(self.refresh)
        else:widget=QLineEdit(str(value));widget.setMaxLength(1024*1024);self.parameter_form.addRow(ui_text(label),ui_text(widget));widget.textChanged.connect(self.refresh)
        self.widgets[name]=widget

    def add_bounds(self,label):
        host=QWidget();row=QHBoxLayout(host);row.setContentsMargins(ui_value('generation_ui.GenerationDialog.add_bounds.setContentsMargins.1.0'),ui_value('generation_ui.GenerationDialog.add_bounds.setContentsMargins.1.1'),ui_value('generation_ui.GenerationDialog.add_bounds.setContentsMargins.1.2'),ui_value('generation_ui.GenerationDialog.add_bounds.setContentsMargins.1.3'))
        for index,key in enumerate(("value_min","value_max")):
            widget=QLineEdit(str(self.parameters[key]));widget.setMaxLength(1024*1024);widget.setPlaceholderText(ui_text("Min" if index==0 else "Ví dụ: 2^64-1"));widget.setToolTip(ui_text(HELP))
            if index:between=QLabel(ui_text(ui_value('generation_ui.GenerationDialog.add_bounds.QLabel.1.0')));between.setFixedWidth(ui_value('generation_ui.GenerationDialog.add_bounds.setFixedWidth.1.0'));row.addWidget(between)
            row.addWidget(widget,1);self.widgets[key]=widget;widget.textChanged.connect(self.refresh)
        self.parameter_form.addRow(ui_text(label),ui_text(host))

    def build_parameters(self):
        while self.parameter_form.rowCount():self.parameter_form.removeRow(0)
        self.widgets={};kind=self.recipe.currentData()
        self.preset_button.setVisible(kind!="custom")
        if kind=="custom": self.preset_button.setChecked(False)
        self.recipe_hint.setText(ui_caption(self.recipe_hint, next(h for k,_,h in RECIPES if k==kind)))
        if kind=="custom":
            label=QLabel(ui_text(ui_value('generation_ui.GenerationDialog.build_parameters.QLabel.1.0')));label.setWordWrap(True);self.parameter_form.addRow(ui_text(label));return
        if kind=="matrix":self.add_range("r","Hàng");self.add_range("c","Cột")
        elif kind!="scalar":self.add_range("n","Số phần tử / đỉnh",1 if kind in ("tree","graph","dag","queries","intervals","tree_queries") else 0)
        if kind in ("queries","intervals","tree_queries"):self.add_range("q","Số truy vấn")
        if kind in ("graph","dag"):self.add_value("edges_max","Tối đa số cạnh","spin")
        if kind=="graph":self.add_value("directed","Có hướng","bool");self.add_value("connected","Liên thông (yếu nếu có hướng)","bool")
        if kind in ("tree","graph","dag","tree_queries"):self.add_value("weighted","Có trọng số","bool")
        if kind not in ("string","permutation","intervals"):
            self.add_bounds("Trọng số" if kind in ("tree","graph","dag","tree_queries") else "Giá trị")
        if kind=="string":self.add_value("alphabet","Ký tự cho phép")
        if kind=="array":self.add_value("unique","Không trùng phần tử","bool");self.add_value("order","Thứ tự","combo",[("Bất kỳ","any"),("Tăng","ascending"),("Giảm","descending")])
        if kind=="permutation":self.add_value("start","Bắt đầu từ","combo",[("1",1),("0",0)])
        self.add_value("repeat","Nhiều case trong một Input (T)","bool");self.add_range("t","Số case T",1)
        if kind not in ("scalar","matrix"):
            self.add_value("sum_n","Tổng n tối đa","spin")
        if kind in ("queries","intervals","tree_queries"):self.add_value("sum_q","Tổng q tối đa","spin")

    def read_parameters(self):
        p=dict(self.parameters)
        for key,w in self.widgets.items():
            p[key]=w.isChecked() if isinstance(w,QCheckBox) else w.value() if isinstance(w,QSpinBox) else w.currentData() if isinstance(w,QComboBox) else w.text()
        return p

    def choose_recipe(self):
        if self.loading:return
        kind=self.recipe.currentData()
        self.parameters=defaults()
        if kind in ("tree","graph","dag","tree_queries"):self.parameters.update(n_max=100,q_max=300)
        if kind=="scalar":self.parameters.update(value_min="-10^100",value_max="10^100")
        self.loading=True
        self.build_parameters()
        self.loading=False
        if kind!="custom":
            self.apply_preset()
        self.refresh()

    def apply_preset(self):
        fields,budgets=recipe_fields(self.recipe.currentData(),self.read_parameters())
        self.loading=True
        self.template_source=None
        self._layout_base=None
        # Parameter edits keep identities for matching fields in the same preset.
        if self._preset_dirty:
            for new,old in zip(walk(fields),self.doc.rows):
                if (new["type"],new["name"])==(old["type"],old["name"]):
                    new["_id"]=old["_id"]
        self.doc.replace(fields,budgets)
        self.loading=False
        self._preset_dirty=False

    def edited(self):
        if self.loading:return
        self.loading=True
        self.template_source=None
        self._layout_base=None
        self._preset_dirty=False
        if self.recipe.currentData()!="custom":
            self.recipe.setCurrentIndex(self.recipe.findData("custom"))
            self.build_parameters()
        self.loading=False
        self.refresh()

    def current_fields(self):
        if self._preset_dirty:
            self.apply_preset()
        return self.doc.export()

    def goto_error(self):
        uid=next(iter(self.doc.errors),None)
        if uid:
            self.doc.select(uid)
            self.builder.highlight()
            self.builder.details.setFocus()

    def tab_changed(self,index):
        template=index==0 and self.modes.currentIndex()==0
        self.template_hint.setVisible(template)
        self.reset_template.setVisible(template)

    def live_sample(self,config):
        fields = deepcopy(config["fields"])
        for field,row in zip(walk(fields),self.doc.rows):
            field["_id"]=row["_id"]
        if self.live.schedule(dict(config,fields=fields)):
            self.show_live()

    def show_live(self):
        self.preview_caption.hide()
        self.clear_previews()
        self.preview_tabs.addTab(self.live,"Mẫu trực tiếp")
        if not self.layout_view.hasFocus():
            self.preview_tabs.setCurrentWidget(self.live)

    def clear_previews(self):
        self.return_live.hide()
        while self.preview_tabs.count()>1:
            page=self.preview_tabs.widget(1)
            self.preview_tabs.removeTab(1)
            if page is not self.live:page.deleteLater()

    def config(self):
        fields,budgets=self.current_fields();total=self.total_count.value() if self.modes.currentIndex()==0 else self._no_count
        seed_text=self.seed.text() if self.modes.currentIndex()==0 else self._no_seed
        seed=bounded_math(seed_text,0,2**64-1)
        if self.template_source is not None:
            base=self._layout_base or self.doc.fields
            ordered=apply_input_template(base,self.template_source)
            if ordered!=self.doc.fields:
                self.doc.replace(ordered,budgets,remember=False)
                self.builder.rebuild()
                fields,budgets=self.doc.export()
        strategy=self.strategy.currentData()
        if strategy=="custom":
            groups=[deepcopy(g) for g in self.custom_groups if g["pattern"]!="random"];fixed=sum(g["count"] for g in groups)
            if fixed>total:raise ValueError(f"Nhóm tình huống dùng {fixed} test, vượt tổng {total}.")
            old=next((g for g in self.custom_groups if g["pattern"]=="random"),{})
            if fixed<total:groups.append(dict(id=old.get("id","random"),pattern="random",count=total-fixed,size_mode=old.get("size_mode","auto")))
        else:groups=coverage(fields,strategy,total)
        config=dict(seed=seed,fields=fields,groups=groups,total_count=total,distribution=self.distribution.currentData(),
                    ui=dict(preset=self.recipe.currentData(),parameters=self.read_parameters(),strategy=strategy,seed_expression=seed_text))
        config["ui"]["field_ids"]=[f["_id"] for f in self.doc.rows]
        if self.template_source is not None:
            config["ui"]["input_template"]=self.template_source
            if self._layout_base:config["ui"]["automatic_template"]=input_template(self._layout_base)
        if (any(g["pattern"]=="edge" for g in groups) or structured(fields,budgets) or len(fields)>32 or
                any(f["type"]=="matrix" and (f.get("unique") or f.get("order","any")!="any") for f in fields)
                or self.settings["nocode"].get("engine")=="structured-v1"):
            config["engine"]="structured-v1"
        if budgets:config["budgets"]=budgets
        return config

    def refresh(self,*_):
        if self.loading:return
        if self.modes.currentIndex()==2:
            if self.blockly_workbench:self.blockly_workbench.update_plan()
            return
        try:
            if self.widgets:
                if self.sender() in self.widgets.values():
                    self._preset_dirty=True
                repeated=self.widgets["repeat"].isChecked()
                for key in ("t_min","t_max"):
                    self.parameter_form.setRowVisible(self.widgets[key].parentWidget(),repeated)
                for key in ("sum_n","sum_q"):
                    if key in self.widgets:self.parameter_form.setRowVisible(self.widgets[key],repeated)
                if "weighted" in self.widgets:
                    self.parameter_form.setRowVisible(self.widgets["value_min"].parentWidget(),self.widgets["weighted"].isChecked())
            if self.modes.currentIndex()==0:
                config=self.config();groups=config["groups"];random=sum(g["count"] for g in groups if g["pattern"]=="random");fixed=self.total_count.value()-random
                labels=[PATTERN_INFO.get(g["pattern"],(g["pattern"],""))[0]+f" ×{g['count']}" for g in groups if g["pattern"]!="random"]
                self.plan_summary.setToolTip(ui_text("\n".join(labels)))
                self.plan_summary.setText(ui_caption(self.plan_summary, f"{fixed} test tình huống + {random} random · còn {self.remaining} chỗ\n"+" · ".join(labels[:3])+(f" · +{len(labels)-3} nhóm" if len(labels)>3 else "")))
                if self.template_source is None:
                    self._automatic_template=input_template(config["fields"])
                    self.layout_view.blockSignals(True);self.layout_view.setPlainText(self._automatic_template);self.layout_view.blockSignals(False)
                self.message.clear()
                self.fix.hide()
                self.edit_groups.setToolTip(self.plan_summary.text())
                self.live_sample(config)
                if self.preview_key and self.preview_key!=self.signature(config):self.preview_caption.setText(ui_caption(self.preview_caption, ui_value('generation_ui.GenerationDialog.refresh.setText.4.0')))
            else:
                self.plan_summary.setText(ui_caption(self.plan_summary, ("Tạo tối đa " if self.file_mode.currentData()=="folder" else "Tạo ")+str(self.total_count.value())+" Input từ file sinh."))
        except (ValueError,KeyError,TypeError) as error:
            self.message.setText(ui_caption(self.message, str(error)))
            self.fix.setVisible(bool(self.doc.errors))
            self.live.invalid(str(error))
            if self.template_source is None:
                self.layout_view.blockSignals(True)
                self.layout_view.setPlainText(input_template(self.doc.fields))
                self.layout_view.blockSignals(False)
            if self.modes.currentIndex()==0 and self.preview_tabs.indexOf(self.live)<0:
                self.show_live()
        self.update_source_labels()

    def mode_changed(self):
        index=self.modes.currentIndex()
        blockly=index==2;self.heading_caption.setVisible(index==1)
        self.heading_title.setText(ui_caption(self.heading_title, 'Sinh test · Blockly'if blockly else'Sinh bộ test'))
        self.heading_title.setStyleSheet('font-size:14pt;padding:0;'if blockly else'')
        # AppDialog wraps the form in a scroll area after first show. Change the
        # form padding, not the outer chrome, to avoid applying both margins.
        body_layout = self.popup_controls.content.layout() if self.popup_controls else self.layout()
        body_layout.setContentsMargins(12 if blockly else 18,10 if blockly else 16,12 if blockly else 18,10 if blockly else 16)
        body_layout.setSpacing(6)
        self.more.setVisible(not blockly)
        self.edit_groups.setVisible(index==0)
        self.mode_selector.setCurrentIndex(self.mode_selector.findData(index))
        if index==2:
            if self._last_mode in (0,1):
                try:count=self.total_count.value()
                except ValueError as error:
                    self.message.setText(ui_caption(self.message, str(error)));self.modes.setCurrentIndex(self._last_mode);return
                if self._last_mode==0:self._no_count,self._no_seed=count,self.seed.text()
                else:self._file_count,self._file_seed=count,self.seed.text()
            self._last_mode=2;self.ensure_blockly();self.content_stack.setCurrentWidget(self.blockly_workbench);self.preview_key=None;self.message.clear();return
        self.content_stack.setCurrentWidget(self.splitter)
        nocode=self.modes.currentIndex()==0
        if self._last_mode!=self.modes.currentIndex():
            try:count=self.total_count.value()
            except ValueError as error:
                self.message.setText(ui_caption(self.message, str(error)));self.modes.blockSignals(True);self.modes.setCurrentIndex(self._last_mode);self.modes.blockSignals(False);return
            if self._last_mode==0:self._no_count,self._no_seed=count,self.seed.text()
            elif self._last_mode==1:self._file_count,self._file_seed=count,self.seed.text()
            self.loading=True;self.total_count.setValue(self._no_count if nocode else self._file_count);self.seed.setText(ui_caption(self.seed, self._no_seed if nocode else self._file_seed));self.loading=False;self._last_mode=self.modes.currentIndex()
            self.live.stop()
            self.clear_previews()
            self.preview_key=None
            self.preview_caption.setText(ui_caption(self.preview_caption, "Khuôn Input được hiển thị trước khi sinh." if nocode else "Input theo mã sinh đã chọn; kiểm tra ràng buộc trước khi lưu."))
        for widget in (self.strategy,self.strategy_label,self.edit_groups,self.preview_button):widget.setVisible(nocode)
        self.count_label.setText(ui_caption(self.count_label, "Test mới" if nocode or self.file_mode.currentData()=="stdout" else "Trần số Input"))
        self.advanced.layout().setRowVisible(self.distribution,nocode)
        self.layout_view.setReadOnly(not nocode);self.tab_changed(self.preview_tabs.currentIndex())
        self.layout_view.blockSignals(True)
        self.layout_view.setPlainText((self.template_source if self.template_source is not None else self._automatic_template) if nocode else "File sinh tạo Input theo source đã chọn.\nThiếu Output sẽ chạy lời giải mẫu.\nValidator được áp dụng trước khi lưu cả lô.")
        self.layout_view.blockSignals(False)
        self.refresh()

    def ensure_blockly(self):
        if self.blockly_workbench:return
        available=self.screen().availableGeometry()
        self.resize(max(self.width(),min(1500,available.width()-60)),max(self.height(),min(940,available.height()-60)))
        from .blockly.workbench import BlockWorkbench
        from .blockly.model import defaults as blockly_defaults
        self.blockly_workbench=BlockWorkbench(self.settings.get('blockly')or blockly_defaults(),self.preferences,self.remaining,self)
        self.content_stack.addWidget(self.blockly_workbench)
        self.blockly_workbench.preview_requested.connect(self.request_preview)
        self.blockly_workbench.validator_requested.connect(self.edit_validator)
        self.blockly_workbench.import_nocode_requested.connect(self.import_nocode_blocks)
        self.blockly_workbench.settings_changed.connect(self.save_blockly_settings)

    def save_blockly_settings(self):
        if self.busy:return
        try:self.settings_saved.emit(self.settings_snapshot())
        except ValueError:pass

    def import_nocode_blocks(self):
        try:fields,budgets=self.current_fields();self.blockly_workbench.import_nocode(fields,budgets)
        except ValueError as error:self.blockly_workbench.message.setText(ui_caption(self.blockly_workbench.message, str(error)))

    def release_blockly(self,*_):
        if self.blockly_workbench:self.blockly_workbench.release()

    def template_changed(self):
        if self.loading or self.modes.currentIndex()!=0:return
        if self._layout_base is None:self._layout_base=deepcopy(self.doc.fields)
        self.template_source=self.layout_view.toPlainText();self.refresh()

    def use_automatic_template(self):
        if self._layout_base is not None:
            self.doc.replace(self._layout_base,self.doc.budgets,remember=False)
            self.builder.rebuild()
        self._layout_base=None
        self.template_source=None
        self.refresh()

    def customize_groups(self):
        try:fields,_=self.current_fields()
        except ValueError as error:self.message.setText(ui_caption(self.message, str(error)));return
        groups=self.custom_groups if self.strategy.currentData()=="custom" else coverage(fields,self.strategy.currentData(),self.total_count.value())
        dialog=GroupsDialog(groups,fields,self.total_count.value(),self)
        if dialog.exec()==QDialog.DialogCode.Accepted:self.custom_groups=dialog.values();self.strategy.setCurrentIndex(self.strategy.findData("custom"));self.refresh()

    def edit_validator(self):
        dialog=SourceDialog("Kiểm tra ràng buộc Input",self.validator,self.preferences,self)
        if dialog.exec()==QDialog.DialogCode.Accepted:self.validator=dialog.source;self.validator_enabled.setChecked(bool(self.validator["source"].strip()));self.refresh()

    def choose_generator(self):
        path,_=QFileDialog.getOpenFileName(self,"Chọn file sinh","","Python/C++ (*.py *.cpp *.cc *.cxx)")
        if path:
            try:self.file.update(path=path,name=Path(path).name,language="python" if Path(path).suffix.lower()==".py" else "cpp",source=load_source(path));self.update_source_labels()
            except (OSError,ValueError) as error:self.message.setText(ui_caption(self.message, str(error)))

    def show_file_source(self):SourceDialog("Mã sinh test",self.file,self.preferences,self,read_only=True).exec()

    def update_source_labels(self):
        self.file_label.setText(ui_caption(self.file_label, self.file.get("name") or self.file.get("path") or ("Đã có mã sinh" if self.file.get("source") else "Chọn file Python/C++ đã viết cho bài toán.")))
        self.file_source.setEnabled(bool(self.file.get("source")))
        self.validator_caption.setText((ui_caption(self.validator_caption, "Có validator "+("C++17" if self.validator.get("language")=="cpp" else "Python") if self.validator.get("source","").strip() else "Chưa có validator. Dùng cho ràng buộc riêng ngoài khuôn NoCode.")))

    def incomplete_input(self):
        # Preserve unfinished text separately. Legacy readers can still use the
        # last valid NoCode plan and file / Blockly jobs remain independent.
        editing=self.modes.currentIndex()==0
        return dict(fields=deepcopy(self.doc.fields),budgets=deepcopy(self.doc.budgets),
                    groups=deepcopy(self.custom_groups),total_count=self._no_count,
                    count_text=self.total_count.text() if editing else str(self._no_count),
                    distribution=self.distribution.currentData(),
                    ui=dict(preset=self.recipe.currentData(),parameters=self.read_parameters(),
                            pending_parameters=self._preset_dirty,strategy=self.strategy.currentData(),
                            seed_expression=self.seed.text() if editing else self._no_seed,
                            input_template=self.template_source))

    def settings_snapshot(self,closing=False):
        value=deepcopy(self.settings)
        try:
            value["nocode"]=self.config()
            value.pop("input_draft",None)
        except ValueError:
            if self.modes.currentIndex()==0 and not closing:raise
            value["input_draft"]=self.incomplete_input()
        value["wall_ms"]=self.timeout.value()*1000;value["validator"]=dict(self.validator,enabled=self.validator_enabled.isChecked())
        seed_text=self.seed.text() if self.modes.currentIndex()==1 else self._file_seed
        value["file"]=dict(self.file,file_mode=self.file_mode.currentData(),count=self.total_count.value() if self.modes.currentIndex()==1 else self._file_count,seed=bounded_math(seed_text,0,2**64-1),seed_expression=seed_text)
        if self.blockly_workbench:value['blockly']=self.blockly_workbench.snapshot()
        value['active_mode']={0:'nocode',1:'file',2:'blockly'}[self.modes.currentIndex()]
        return value

    def validator_spec(self):
        if not self.validator_enabled.isChecked():return None
        if not self.validator.get("source","").strip():raise ValueError("Thêm mã validator hoặc tắt Kiểm tra Input.")
        return {key:self.validator[key] for key in ("language","source")}

    def signature(self,config):return json.dumps(dict(config=config,validator=self.validator_spec(),wall_ms=self.timeout.value()*1000),sort_keys=True,ensure_ascii=False)

    def request_preview(self):
        if self.busy:return
        if self.modes.currentIndex()==2:
            self.blockly_workbench.flush(lambda:self.request_blockly(True));return
        try:
            config=self.config();self.pending_key=self.signature(config);request=dict(mode="preview",config=config,wall_ms=self.timeout.value()*1000)
            validator=self.validator_spec()
            if validator:request["validator"]=validator
            self.settings_saved.emit(self.settings_snapshot());self.log.hide();self.requested.emit(request)
        except ValueError as error:self.message.setText(ui_caption(self.message, str(error)));self._auto_request=None

    def request_create(self):
        if self.busy:return
        if self.remaining==0:self.message.setText(ui_caption(self.message, ui_value('generation_ui.GenerationDialog.request_create.setText.1.0')));return
        if self.modes.currentIndex()==2:
            self.blockly_workbench.flush(lambda:self.request_blockly(False));return
        try:
            settings=self.settings_snapshot();validator=self.validator_spec()
            if self.modes.currentIndex()==0:
                config=self.config();request=dict(mode="nocode",config=config)
                if self.preview_key!=self.signature(config):self._auto_request=request;self.request_preview();return
            else:
                if not self.file.get("source","").strip():raise ValueError("Chọn file sinh trước.")
                seed=bounded_math(self.seed.text(),0,2**64-1)
                request=dict(mode="file",file_mode=self.file_mode.currentData(),generator={k:self.file[k] for k in ("language","source")},seed=seed,count=self.total_count.value())
            if validator:request["validator"]=validator
            request["wall_ms"]=self.timeout.value()*1000;self.settings_saved.emit(settings);self.log.hide();self.requested.emit(request)
        except ValueError as error:self.message.setText(ui_caption(self.message, str(error)))

    def request_blockly(self,preview):
        if self.busy:return
        try:
            editor=self.blockly_workbench;config=editor.config();self.timeout.setValue(editor.timeout.value())
            self.pending_key=self.signature(config);request=dict(mode='preview'if preview else'blockly',config=config,generator=editor.generator(),wall_ms=editor.timeout.value()*1000)
            validator=self.validator_spec()
            if validator:request['validator']=validator
            if not preview and self.preview_key!=self.pending_key:
                self._auto_request=request;self.request_blockly(True);return
            self.settings_saved.emit(self.settings_snapshot());self.log.hide();self.requested.emit(request)
        except ValueError as error:
            self._auto_request=None;self.message.setText(ui_caption(self.message, str(error)));self.blockly_workbench.errors.clear();self.blockly_workbench.add_error(str(error),getattr(error,'block_id',''));self.blockly_workbench.show_inspector('results');self.blockly_workbench.tabs.setCurrentIndex(2)
            if getattr(error,'block_id','')and self.blockly_workbench.host:self.blockly_workbench.host.focus_block(error.block_id)

    def set_busy(self,busy):
        self.busy=busy;self.controls.setEnabled(not busy);self.reference_button.setEnabled(not busy);self.preview_button.setEnabled(not busy);self.create_button.setEnabled(not busy and self.remaining>0);self.stop_button.setEnabled(busy)
        self.progress.setVisible(busy)
        self.mode_selector.setEnabled(not busy)
        self.edit_groups.setEnabled(not busy)
        self.more.setEnabled(not busy)
        self.layout_view.setEnabled(not busy)
        self.reset_template.setEnabled(not busy)
        if self.blockly_workbench:self.blockly_workbench.set_busy(busy)
        if busy:self.progress.setRange(0,0);self.message.setText(ui_caption(self.message, ui_value('generation_ui.GenerationDialog.set_busy.setText.1.0')))

    def job_event(self,event,result):
        if event=="author_progress":
            total=result.get("total")
            if total:self.progress.setRange(0,total);self.progress.setValue(result.get("completed",0))
            phase=result.get("phase")
            self.message.setText(ui_caption(self.message, "Đang biên dịch "+result.get("label","") if phase=="compile" else {"generate":"Sinh Input","validate":"Kiểm tra ràng buộc","answers":"Tạo Output","done":"Hoàn thành"}.get(phase,"Đang xử lý")+f" · {result.get('completed',0)}/{total or '?'}"))
        elif event=="finished":
            self.set_busy(False)
            if result.get("status")=="ok" and result.get("mode")=="preview":
                if self.modes.currentIndex()==2 and self.blockly_workbench:
                    self.blockly_workbench.preview_result(result);self.preview_key=self.pending_key;self.message.clear()
                    if self._auto_request:self._auto_request=None;QTimer.singleShot(0,self,lambda:self.request_create()if self.isVisible()and not self.close_when_done else None)
                    if self.close_when_done:self.reject()
                    return
                self.clear_previews()
                for index,preview in enumerate(result["previews"]):
                    view=QPlainTextEdit();view.setReadOnly(True);view.setFont(QFont(ui_value('generation_ui.GenerationDialog.job_event.QFont.1.0'),ui_value('generation_ui.GenerationDialog.job_event.QFont.1.1')));view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
                    view.setPlainText(preview["input"]+(f"\n[Thu gọn từ {preview['bytes']} byte]" if preview["bytes"]>4096 else ""))
                    self.preview_tabs.addTab(ui_text(view),ui_text(f"Input {index+1}"))
                    trace=preview.get("provenance") or {}
                    pattern=trace.get("scenario",trace.get("pattern","random"))
                    self.preview_tabs.setTabToolTip(self.preview_tabs.count()-1, f"{PATTERN_INFO.get(pattern,(pattern,''))[0]} · {preview['bytes']:,} byte · {preview['id']}")
                self.preview_key=self.pending_key
                self.preview_tabs.setCurrentIndex(1 if result["previews"] else 0);self.preview_caption.show();self.return_live.show()
                shown=result.get("preview_count",len(result["previews"]))
                self.preview_caption.setText(ui_caption(self.preview_caption, f"Xem thử {shown} Input / lô {result['count']} test. Bấm Tạo để sinh đủ Input và Output."))
                duplicates=result.get("duplicate_inputs",0)
                self.message.setText(ui_caption(self.message, f"{duplicates} Input xem thử bị trùng. Kiểm tra khoảng giá trị hoặc nhóm sinh nếu cần đa dạng test." if duplicates else ""))
                if self._auto_request:
                    self._auto_request=None;QTimer.singleShot(0,self,lambda:self.request_create() if self.isVisible() and not self.close_when_done else None)
            elif result.get("status")=="ok":self.message.setText(ui_caption(self.message, f"Đã lưu {result.get('count',0)} test."));self.accept()
            else:
                self._auto_request=None;self.message.setText(ui_caption(self.message, result.get("message","Không thể hoàn thành lô test.")));self.log.setPlainText(result.get("diagnostic",""));self.log.setVisible(bool(result.get("diagnostic")))
                if self.modes.currentIndex()==2 and self.blockly_workbench:self.blockly_workbench.runtime_error(result)
            if self.close_when_done:self.reject()

    def reject(self):
        self._auto_request=None
        if self.busy:self.close_when_done=True;self.cancel_requested.emit();return
        if self.modes.currentIndex()==2 and self.blockly_workbench and not self._closing_after_flush:
            self._closing_after_flush=True;self.blockly_workbench.flush(self.reject);return
        try:self.settings_saved.emit(self.settings_snapshot(closing=True))
        except ValueError as exc:
            self.message.setText(str(exc))
            return
        super().reject()
