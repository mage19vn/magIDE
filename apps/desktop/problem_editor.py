"""A teacher problem document hosted beside ordinary code files."""
from .ui_config import ui_caption, ui_format, ui_text, ui_value
from copy import deepcopy
import json
from .package_io import MAX_MGJ
from pathlib import Path

from PySide6.QtCore import QTimer, Signal, Slot, Qt
from shiboken6 import isValid
from PySide6.QtGui import QFont, QFontMetricsF, QTextDocument
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame,
    QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QPlainTextEdit, QProgressBar,
    QPushButton, QSizePolicy, QSpinBox, QSplitter, QToolBar, QVBoxLayout, QWidget,
)

from .author_dialogs import ReferenceDialog, SamplesDialog
from .generation_ui import GenerationDialog
from .author_model import MAX_JSON, ProblemDraft
from .author_tests import TestManager
from .icons import icon
from .problem_ui import ProblemPanel, atomic_write, student_preview_document
from .difficulty import add_star_options, stars_text
from .markdown_source import MarkdownHighlighter
from .statement_view import ReaderPage, NoticeLabel


from .window_controls import AppDialog as QDialog


class ProblemEditor(QWidget):
    changed = Signal()
    save_requested = Signal()
    job_requested = Signal(object, object)
    cancel_requested = Signal()
    is_problem_editor = True
    line_ending = "LF"

    def __init__(self, preferences, parent=None, draft=None):
        super().__init__(parent)
        self.setObjectName("problemAuthor")
        self.draft = draft or ProblemDraft()
        self.preferences = preferences
        self.revision = 0
        self.state_document = QTextDocument(self)
        self.busy = False
        self.pending_revision = None
        self.pending_request = None
        self.generation_dialog = self.test_manager = None
        self.student_preview_dialog = None
        self.loading = True
        layout = QVBoxLayout(self)
        layout.setContentsMargins(ui_value('problem_editor.ProblemEditor.__init__.setContentsMargins.1.0'), ui_value('problem_editor.ProblemEditor.__init__.setContentsMargins.1.1'), ui_value('problem_editor.ProblemEditor.__init__.setContentsMargins.1.2'), ui_value('problem_editor.ProblemEditor.__init__.setContentsMargins.1.3'))
        layout.setSpacing(ui_value('problem_editor.ProblemEditor.__init__.setSpacing.1.0'))
        row = QHBoxLayout()
        title = QLabel(ui_text(ui_value('problem_editor.ProblemEditor.__init__.QLabel.1.0')))
        title.setObjectName("authorEyebrow")
        row.addWidget(title)
        self.readiness = QLabel()
        self.readiness.setObjectName("authorReadiness")
        self.readiness.setWordWrap(True)
        self.readiness.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.readiness, 1)
        self.save_button = QPushButton(ui_text(ui_value('problem_editor.ProblemEditor.__init__.QPushButton.1.0')))
        self.save_button.setIcon(icon("save"))
        self.save_button.setToolTip(ui_text(ui_value('problem_editor.ProblemEditor.__init__.setToolTip.1.0')))
        self.save_button.clicked.connect(self.save_requested)
        row.addWidget(self.save_button)
        layout.addLayout(row)
        self.metadata = QFrame()
        self.metadata.setObjectName("authorMetadata")
        grid = QGridLayout(self.metadata)
        grid.setContentsMargins(ui_value('problem_editor.ProblemEditor.__init__.setContentsMargins.2.0'), ui_value('problem_editor.ProblemEditor.__init__.setContentsMargins.2.1'), ui_value('problem_editor.ProblemEditor.__init__.setContentsMargins.2.2'), ui_value('problem_editor.ProblemEditor.__init__.setContentsMargins.2.3'))
        grid.setHorizontalSpacing(ui_value('problem_editor.ProblemEditor.__init__.setHorizontalSpacing.1.0'))
        grid.setVerticalSpacing(ui_value('problem_editor.ProblemEditor.__init__.setVerticalSpacing.1.0'))
        self.identity = QLineEdit(self.draft.document["id"])
        self.identity.setMaxLength(64)
        self.identity.setPlaceholderText(ui_text(ui_value('problem_editor.ProblemEditor.__init__.setPlaceholderText.1.0')))
        self.identity.setAccessibleName(ui_text(ui_value('problem_editor.ProblemEditor.__init__.setAccessibleName.1.0')))
        self.title = QLineEdit(self.draft.document["title"])
        self.title.setPlaceholderText(ui_text(ui_value('problem_editor.ProblemEditor.__init__.setPlaceholderText.2.0')))
        self.title.setAccessibleName(ui_text(ui_value('problem_editor.ProblemEditor.__init__.setAccessibleName.2.0')))
        grid.addWidget(QLabel(ui_text(ui_value('problem_editor.ProblemEditor.__init__.QLabel.7.0'))), 0, 0)
        grid.addWidget(self.identity, 0, 1)
        grid.addWidget(QLabel(ui_text(ui_value('problem_editor.ProblemEditor.__init__.QLabel.8.0'))), 0, 2)
        grid.addWidget(self.title, 0, 3, 1, 3)
        self.wall_time = QDoubleSpinBox(); self.wall_time.setRange(.1, 60); self.wall_time.setSuffix(" s")
        self.wall_time.setValue(self.draft.document["limits"]["wall_ms"] / 1000)
        self.memory = QSpinBox(); self.memory.setRange(1, 65536); self.memory.setSuffix(" MiB")
        self.memory.setValue(self.draft.document["limits"]["memory_mib"])
        self.memory.setToolTip(ui_text(ui_value('problem_editor.ProblemEditor.__init__.setToolTip.2.0')))
        self.difficulty = QComboBox()
        add_star_options(self.difficulty)
        self.difficulty.setCurrentIndex(self.difficulty.findData(self.draft.document.get("difficulty_stars")))
        self.abs_tolerance = QDoubleSpinBox()
        self.rel_tolerance = QDoubleSpinBox()
        for tolerance in (self.abs_tolerance, self.rel_tolerance):
            tolerance.setRange(0, 1)
            tolerance.setDecimals(10)
            tolerance.setSingleStep(0.00001)
        self.abs_tolerance.setValue(self.draft.document["checker"].get("absolute_tolerance", 0.00001))
        self.rel_tolerance.setValue(self.draft.document["checker"].get("relative_tolerance", 0))
        self.checker = QComboBox(); self.checker.addItem("So token", "tokens"); self.checker.addItem("So byte chính xác", "exact"); self.checker.addItem("Số thực · theo sai số", "float")
        self.checker.setCurrentIndex(self.checker.findData(self.draft.document["checker"]["type"]))
        self.io_mode = QComboBox()
        for label, key in [("stdin / stdout", "stdio"), ("Tệp hoặc stdin/stdout", "auto"), ("Bắt buộc tệp INP/OUT", "files")]:
            self.io_mode.addItem(label, key)
        self.io_mode.setCurrentIndex(self.io_mode.findData(self.draft.document["io"]["mode"]))
        self.io_input = QLineEdit(self.draft.document["io"].get("input_file", "TASK.INP"))
        self.io_output = QLineEdit(self.draft.document["io"].get("output_file", "TASK.OUT"))
        self.io_input.setAccessibleName(ui_text(ui_value('problem_editor.ProblemEditor.__init__.setAccessibleName.3.0'))); self.io_output.setAccessibleName(ui_text(ui_value('problem_editor.ProblemEditor.__init__.setAccessibleName.4.0')))
        self.cpp = QCheckBox(ui_text(ui_value('problem_editor.ProblemEditor.__init__.QCheckBox.1.0'))); self.cpp.setChecked("cpp" in self.draft.document["languages"])
        self.python = QCheckBox(ui_text(ui_value('problem_editor.ProblemEditor.__init__.QCheckBox.2.0'))); self.python.setChecked("python" in self.draft.document["languages"])
        languages = QHBoxLayout(); languages.setSpacing(ui_value('problem_editor.ProblemEditor.__init__.setSpacing.2.0')); languages.addWidget(self.cpp); languages.addWidget(self.python); languages.addStretch()
        self.options_panel = QWidget(self)
        options = QFormLayout(self.options_panel)
        options.setVerticalSpacing(ui_value('problem_editor.ProblemEditor.__init__.setVerticalSpacing.2.0'))
        options.addRow(ui_text(ui_value('problem_editor.ProblemEditor.__init__.addRow.1.0')), ui_text(self.wall_time))
        options.addRow(ui_text(ui_value('problem_editor.ProblemEditor.__init__.addRow.2.0')), ui_text(self.memory))
        options.addRow(ui_text(ui_value('problem_editor.ProblemEditor.__init__.addRow.3.0')), ui_text(self.difficulty))
        options.addRow(ui_text(ui_value('problem_editor.ProblemEditor.__init__.addRow.4.0')), ui_text(self.checker))
        options.addRow(ui_text(ui_value('problem_editor.ProblemEditor.__init__.addRow.5.0')), ui_text(self.abs_tolerance))
        options.addRow(ui_text(ui_value('problem_editor.ProblemEditor.__init__.addRow.6.0')), ui_text(self.rel_tolerance))
        options.addRow(ui_text(ui_value('problem_editor.ProblemEditor.__init__.addRow.7.0')), ui_text(self.io_mode))
        options.addRow(ui_text(ui_value('problem_editor.ProblemEditor.__init__.addRow.8.0')), ui_text(self.io_input))
        options.addRow(ui_text(ui_value('problem_editor.ProblemEditor.__init__.addRow.9.0')), ui_text(self.io_output))
        options.addRow(ui_text(ui_value('problem_editor.ProblemEditor.__init__.addRow.10.0')), ui_text(languages))
        self.options_panel.hide()
        self.options_summary = QLabel()
        self.options_summary.setObjectName("readerCaption")
        self.options_summary.setWordWrap(True)
        self.options_summary.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        grid.addWidget(self.options_summary, 1, 0, 1, 4)
        self.options_button = QPushButton(ui_text(ui_value('problem_editor.ProblemEditor.__init__.QPushButton.2.0')))
        self.options_button.setIcon(icon("settings"))
        self.options_button.clicked.connect(self.show_options)
        grid.addWidget(self.options_button, 1, 4, 1, 2)
        grid.setColumnStretch(3, 1)
        layout.addWidget(self.metadata)
        tools = QToolBar()
        tools.setObjectName("authorToolbar")
        tools.setMovable(False)
        tools.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        tools.addAction(ui_text(icon("folder")), ui_text(ui_value('problem_editor.ProblemEditor.__init__.addAction.1.1')), ui_text(self.import_markdown))
        tools.addAction(ui_text(icon("code")), ui_text(ui_value('problem_editor.ProblemEditor.__init__.addAction.2.1')), ui_text(self.show_reference))
        self.student_preview_action = tools.addAction(ui_text(icon("statement")), ui_text(ui_value('problem_editor.ProblemEditor.__init__.addAction.3.1')), ui_text(self.show_student_preview))
        self.samples_action = tools.addAction(ui_text(icon("statement")), ui_text(ui_value('problem_editor.ProblemEditor.__init__.addAction.4.1')), ui_text(self.show_samples))
        self.tests_action = tools.addAction(ui_text(icon("template")), ui_text(ui_value('problem_editor.ProblemEditor.__init__.addAction.5.1')), ui_text(self.show_tests))
        self.generate_action = tools.addAction(ui_text(icon("plus", "#83dcc0")), ui_text(ui_value('problem_editor.ProblemEditor.__init__.addAction.6.1')), ui_text(self.show_generation))
        self.tools = tools
        layout.addWidget(tools)
        self.message = NoticeLabel(); layout.addWidget(self.message)
        self.splitter = QSplitter()
        source_host = QWidget(); left = QVBoxLayout(source_host)
        left.setContentsMargins(ui_value('problem_editor.ProblemEditor.__init__.setContentsMargins.3.0'), ui_value('problem_editor.ProblemEditor.__init__.setContentsMargins.3.1'), ui_value('problem_editor.ProblemEditor.__init__.setContentsMargins.3.2'), ui_value('problem_editor.ProblemEditor.__init__.setContentsMargins.3.3'))
        source_title = QLabel(ui_text(ui_value('problem_editor.ProblemEditor.__init__.QLabel.4.0'))); source_title.setObjectName("readerCaption")
        left.addWidget(source_title)
        self.statement_editor = QPlainTextEdit()
        self.statement_editor.setObjectName("authorMarkdown")
        self.statement_editor.setAccessibleName(ui_text(ui_value('problem_editor.ProblemEditor.__init__.setAccessibleName.5.0')))
        self.statement_editor.setPlaceholderText(ui_text(ui_value('problem_editor.ProblemEditor.__init__.setPlaceholderText.3.0')))
        self.statement_editor.setPlainText(self.draft.document["statement_md"])
        self.markdown_highlighter = MarkdownHighlighter(self.statement_editor.document())
        left.addWidget(self.statement_editor, 1)
        self.splitter.addWidget(source_host)
        preview_host = QWidget(); right = QVBoxLayout(preview_host)
        right.setContentsMargins(ui_value('problem_editor.ProblemEditor.__init__.setContentsMargins.4.0'), ui_value('problem_editor.ProblemEditor.__init__.setContentsMargins.4.1'), ui_value('problem_editor.ProblemEditor.__init__.setContentsMargins.4.2'), ui_value('problem_editor.ProblemEditor.__init__.setContentsMargins.4.3'))
        preview_title = QLabel(ui_text(ui_value('problem_editor.ProblemEditor.__init__.QLabel.5.0'))); preview_title.setObjectName("readerCaption")
        right.addWidget(preview_title)
        self.preview_reader = ReaderPage()
        self.preview = self.preview_reader.view
        right.addWidget(self.preview_reader, 1)
        self.splitter.addWidget(preview_host)
        self.splitter.setStretchFactor(0, 2)
        self.splitter.setStretchFactor(1, 3)
        self.splitter.setSizes(ui_value('problem_editor.ProblemEditor.__init__.setSizes.1.0'))
        layout.addWidget(self.splitter, 1)
        self.log = QPlainTextEdit(); self.log.setReadOnly(True); self.log.setMaximumHeight(ui_value('problem_editor.ProblemEditor.__init__.setMaximumHeight.1.0')); self.log.hide()
        layout.addWidget(self.log)
        self.progress = QProgressBar(); self.progress.setRange(0, 1); self.progress.hide()
        layout.addWidget(self.progress)
        footer = QHBoxLayout()
        self.test_summary = QLabel(); self.test_summary.setObjectName("readerCaption"); self.test_summary.setWordWrap(True)
        footer.addWidget(self.test_summary, 1)
        self.export_button = QPushButton(ui_text(ui_value('problem_editor.ProblemEditor.__init__.QPushButton.3.0')))
        self.export_button.setObjectName("primaryButton")
        menu = QMenu(ui_text(self.export_button))
        menu.addAction(ui_text(ui_value('problem_editor.ProblemEditor.__init__.addAction.7.0')), ui_text(lambda: self.request_export("student")))
        menu.addAction(ui_text(ui_value('problem_editor.ProblemEditor.__init__.addAction.8.0')), ui_text(lambda: self.request_export("teacher")))
        menu.addAction(ui_text(ui_value('problem_editor.ProblemEditor.__init__.addAction.9.0')), ui_text(lambda: self.request_export("contest")))
        self.export_button.setMenu(menu)
        footer.addWidget(self.export_button)
        layout.addLayout(footer)
        self.preview_timer = QTimer(self); self.preview_timer.setSingleShot(True); self.preview_timer.setInterval(250)
        self.preview_timer.timeout.connect(self.update_preview)
        self.statement_editor.textChanged.connect(self.markdown_changed)
        for widget in (self.identity, self.title, self.io_input, self.io_output):
            widget.textChanged.connect(self.metadata_changed)
        for widget in (self.wall_time, self.memory, self.abs_tolerance, self.rel_tolerance):
            widget.valueChanged.connect(self.metadata_changed)
        for widget in (self.io_mode, self.checker, self.difficulty):
            widget.currentIndexChanged.connect(self.metadata_changed)
        for widget in (self.cpp, self.python):
            widget.toggled.connect(self.metadata_changed)
        self.apply_preferences(preferences)
        self.loading = False
        self.update_preview()
        self.update_counts()
        self.show_io_names()
        self.update_options_summary()

    @property
    def language(self):
        return self.draft.payload.get("reference_language", "python")

    def document(self):
        return self.state_document

    def toPlainText(self):
        return self.draft.serialize()

    def serialized_text(self):
        return self.toPlainText() + "\n"

    def textCursor(self):
        return self.statement_editor.textCursor()

    def setTextCursor(self, cursor):
        self.statement_editor.setTextCursor(cursor)

    def isReadOnly(self):
        return False

    def apply_preferences(self, preferences):
        self.preferences = preferences
        font = QFont(preferences["font_family"], preferences["font_size"])
        self.statement_editor.setFont(font)
        family = preferences["font_family"].replace("\\", "\\\\").replace("'", "\\'")
        self.statement_editor.setStyleSheet(ui_format('problem_editor.stylesheet.1', v0=family, v1=preferences['font_size']))
        self.statement_editor.setTabStopDistance(QFontMetricsF(font).horizontalAdvance(" ") * preferences["tab_size"])

    def mark_modified(self, refresh_counts=True):
        if self.loading:
            return
        self.revision += 1
        self.state_document.setModified(True)
        if refresh_counts:
            self.update_counts()
        self.changed.emit()

    def markdown_changed(self):
        value = self.statement_editor.toPlainText()
        if value != self.draft.document["statement_md"]:
            self.draft.document["statement_md"] = value
            self.mark_modified(refresh_counts=False); self.preview_timer.start()

    def update_preview(self):
        self.preview.show_markdown(self.draft.document["statement_md"], hide_title=self.draft.document["title"], preserve_position=True)
        self.update_counts()

    def show_student_preview(self):
        if self.student_preview_dialog is not None:
            self.student_preview_dialog.close()
        dialog = QDialog(self)
        dialog.setWindowTitle(ui_text(ui_value('problem_editor.ProblemEditor.show_student_preview.setWindowTitle.1.0')))
        dialog.resize(ui_value('problem_editor.ProblemEditor.show_student_preview.resize.1.0'), ui_value('problem_editor.ProblemEditor.show_student_preview.resize.1.1'))
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        layout = QVBoxLayout(dialog)
        panel = ProblemPanel(dialog)
        panel.setProperty("previewOnly", True)
        panel.set_results_external(True)
        panel.load_problem(student_preview_document(self.draft.document), "Bản soạn hiện tại")
        panel.set_actions(False, False, False)
        pending = sum(not self.draft.ready(test) for test in self.draft.tests if test["visibility"] == "sample")
        if pending:
            panel.message.setText(ui_caption(panel.message, f"{pending} ví dụ thiếu Output hoặc Output cũ. Tạo lại Output trước khi xuất."))
        for widget in (panel.open_button, panel.online_button, panel.submit_button, panel.solution_button):
            widget.hide()
        for card in panel.samples.cards:
            card.use_button.hide()
        panel.submit_hint.setText(ui_caption(panel.submit_hint, ui_value('problem_editor.ProblemEditor.show_student_preview.setText.1.0')))
        layout.addWidget(panel, 1)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.button(QDialogButtonBox.StandardButton.Close).setText(ui_value('problem_editor.ProblemEditor.show_student_preview.setText.2.0'))
        close.rejected.connect(dialog.close)
        layout.addWidget(close)
        dialog.reader = panel
        self.student_preview_dialog = dialog
        dialog.finished.connect(lambda _: setattr(self, "student_preview_dialog", None))
        dialog.open()

    def show_io_names(self):
        show = self.io_mode.currentData() != "stdio"
        form = self.options_panel.layout()
        form.setRowVisible(self.io_input, show)
        form.setRowVisible(self.io_output, show)
        for tolerance in (self.abs_tolerance, self.rel_tolerance):
            form.setRowVisible(tolerance, self.checker.currentData() == "float")

    def update_options_summary(self):
        d = self.draft.document
        io = "stdin/stdout" if d["io"]["mode"] == "stdio" else "tệp INP/OUT" if d["io"]["mode"] == "files" else "tệp hoặc stdin/stdout"
        self.options_summary.setText(ui_caption(self.options_summary, stars_text(d.get("difficulty_stars")) + " · " + f"{d['limits']['wall_ms']/1000:g} s/test · {d['limits']['memory_mib']} MiB theo đề · {io}"))

    def show_options(self):
        dialog = QDialog(self)
        dialog.allows_autosave = True
        dialog.setWindowTitle(ui_text(ui_value('problem_editor.ProblemEditor.show_options.setWindowTitle.1.0')))
        dialog.resize(ui_value('problem_editor.ProblemEditor.show_options.resize.1.0'), ui_value('problem_editor.ProblemEditor.show_options.resize.1.1'))
        layout = QVBoxLayout(dialog)
        heading = QLabel(ui_text(ui_value('problem_editor.ProblemEditor.show_options.QLabel.1.0'))); heading.setObjectName("dialogHeading"); layout.addWidget(heading)
        note = QLabel(ui_text(ui_value('problem_editor.ProblemEditor.show_options.QLabel.2.0'))); layout.addWidget(note)
        layout.addWidget(self.options_panel)
        self.options_panel.show()
        close = QPushButton(ui_text(ui_value('problem_editor.ProblemEditor.show_options.QPushButton.1.0'))); close.clicked.connect(dialog.accept); layout.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)
        dialog.exec()
        layout.removeWidget(self.options_panel)
        self.options_panel.setParent(self)
        self.options_panel.hide()

    def metadata_changed(self, *_):
        if self.loading:
            return
        d = self.draft.document
        d.update(id=self.identity.text(), title=self.title.text(), languages=(["cpp"] if self.cpp.isChecked() else []) + (["python"] if self.python.isChecked() else []))
        d["limits"]["wall_ms"] = round(self.wall_time.value() * 1000)
        d["limits"]["memory_mib"] = self.memory.value()
        d["difficulty_stars"] = self.difficulty.currentData()
        d["checker"] = dict(type=self.checker.currentData(), version=1)
        if self.checker.currentData() == "float":
            d["checker"].update(absolute_tolerance=self.abs_tolerance.value(), relative_tolerance=self.rel_tolerance.value())
        d["io"] = dict(mode=self.io_mode.currentData())
        if d["io"]["mode"] != "stdio":
            d["io"].update(input_file=self.io_input.text(), output_file=self.io_output.text())
        self.show_io_names()
        self.update_options_summary()
        self.mark_modified()
        self.preview_timer.start()

    def update_counts(self):
        tests = self.draft.tests
        statuses = [self.draft.status(test) for test in tests]
        ready, missing, stale = (statuses.count(key) for key in ("ready", "missing", "stale"))
        samples = sum(t["visibility"] == "sample" for t in tests)
        issues = self.draft.export_issues()
        self.readiness.setText(ui_caption(self.readiness, "Sẵn sàng xuất MGJ" if not issues else f"Còn {len(issues)} mục cần kiểm tra"))
        self.readiness.setToolTip(ui_text("\n".join(issues)))
        self.export_button.setToolTip(ui_text("\n".join(issues) if issues else "Xuất bản học sinh hoặc giáo viên định dạng MGJ"))
        self.test_summary.setText(ui_caption(self.test_summary, f"{len(tests)} test · {ready} sẵn sàng · {samples}/3 ví dụ" + (f" · {missing} thiếu Output" if missing else "") + (f" · {stale} Output cũ" if stale else "")))
        self.tests_action.setText(ui_caption(self.tests_action, f"Bộ test ({len(tests)})…"))
        self.samples_action.setText(ui_caption(self.samples_action, f"Test mẫu ({samples}/3)…"))
        if self.test_manager:
            self.test_manager.summary.setText(ui_caption(self.test_manager.summary, self.test_summary.text()))

    def notify(self, message):
        self.message.setText(ui_caption(self.message, message))
        if self.test_manager and self.test_manager.isVisible():
            self.test_manager.message.setText(ui_caption(self.test_manager.message, message))

    def import_markdown(self):
        path, _ = QFileDialog.getOpenFileName(self, "Nạp nội dung Markdown", "", "Markdown (*.md *.markdown);;Text (*.txt)")
        if path:
            try:
                with Path(path).open("rb") as source:
                    data = source.read(2 * 1024 * 1024 + 1)
                if len(data) > 2 * 1024 * 1024:
                    raise ValueError("Markdown vượt 2 MiB.")
                self.statement_editor.setPlainText(data.decode("utf-8-sig"))
            except (OSError, ValueError) as error:
                self.notify(str(error))

    def show_reference(self):
        dialog = ReferenceDialog(self.draft, self.preferences, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            for language, solution in dialog.pending.items():
                self.draft.set_reference(language, solution["source"], solution.get("explanation_md", ""))
            self.draft.payload["reference_language"] = dialog.active
            self.mark_modified()
            if self.test_manager:
                self.test_manager.refresh()

    def show_tests(self):
        if self.test_manager is None:
            self.test_manager = TestManager(self)
        self.test_manager.refresh()
        self.test_manager.exec()

    def show_samples(self):
        dialog = SamplesDialog(self.draft, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.apply_samples(dialog.updates)

    def apply_samples(self, updates):
        try:
            by_id = {test["id"]: deepcopy(test) for test in updates}
            candidate = deepcopy(self.draft.payload)
            tests = candidate["document"]["tests"]
            for index, test in enumerate(tests):
                if test["id"] in by_id:
                    tests[index] = by_id.pop(test["id"])
                elif test["visibility"] == "sample":
                    test["visibility"] = "private"
            tests.extend(by_id.values())
            restored = ProblemDraft(candidate)
            restored.serialize()
            self.draft = restored
            self.mark_modified()
            self.notify("Đã lưu test mẫu vào bản soạn. Test sinh tự động nằm riêng trong bộ chấm.")
            if self.test_manager:
                self.test_manager.refresh()
            return True
        except ValueError as error:
            self.notify(str(error)); return False

    @Slot(object)
    def remember_settings(self, settings):
        # A webview can finish flushing its settings during parent teardown.
        if not isValid(self) or not isValid(self.tests_action):
            return
        if settings != self.draft.payload["generator_settings"]:
            self.draft.payload["generator_settings"] = deepcopy(settings)
            self.mark_modified()

    def show_generation(self):
        dialog = GenerationDialog(self.draft.payload["generator_settings"], self.preferences, self)
        self.generation_dialog = dialog
        dialog.requested.connect(self.begin_job)
        dialog.reference_requested.connect(self.show_reference)
        dialog.settings_saved.connect(self.remember_settings)
        dialog.cancel_requested.connect(self.cancel_requested)
        dialog.exec()

    def add_manual_test(self, test):
        try:
            if test["visibility"] == "sample" and sum(t["visibility"] == "sample" for t in self.draft.tests) >= 3:
                raise ValueError("Đã có 3 ví dụ; bỏ chọn một ví dụ trước.")
            self.draft.add_tests([test], auto_samples=False)
            if test["visibility"] == "sample":
                self.draft.tests[-1]["visibility"] = "sample"
            self.mark_modified()
        except ValueError as error:
            self.notify(str(error))

    def replace_test(self, test):
        try:
            self.draft._check_tests([test])
            others = [t for t in self.draft.tests if t["id"] != test["id"]]
            if test["visibility"] == "sample" and sum(t["visibility"] == "sample" for t in others) >= 3:
                raise ValueError("Đã có 3 ví dụ; bỏ chọn một ví dụ trước.")
            self.draft.document["tests"] = [deepcopy(test) if t["id"] == test["id"] else t for t in self.draft.tests]
            self.mark_modified()
        except ValueError as error:
            self.notify(str(error))

    def request_answers(self, ids):
        if not ids:
            self.notify("Chọn test cần tạo lại Output hoặc thêm test thiếu/cũ trước."); return
        tests = [deepcopy(t) for t in self.draft.tests if t["id"] in ids]
        self.begin_job(dict(mode="answers", tests=tests))

    def request_export(self, audience, path=None):
        issues = self.draft.export_issues()
        if issues:
            self.notify("\n".join(issues)); return False
        if not path:
            titles = {"student": "Xuất bản học sinh", "teacher": "Xuất bản giáo viên", "contest": "Xuất bản luyện tập"}
            path, _ = QFileDialog.getSaveFileName(self, titles[audience],
                                                 self.draft.document["id"] + "-" + audience + ".mgj", "MagIDE (*.mgj);;JSON (*.json)")
        if not path:
            return False
        if Path(path).suffix.lower() not in (".mgj", ".json"):
            path = str(path) + ".mgj"
        if self.property("filePath") and Path(path).resolve() == Path(self.property("filePath")).resolve():
            self.notify("Chọn tệp khác với bản soạn để giữ lại khả năng chỉnh sửa."); return False
        return self.begin_job(dict(mode="export", document=self.draft.package(), audience=audience, destination=str(path)))

    def export_raw_tests(self):
        issues = self.draft.export_issues()
        if issues:
            self.notify("\n".join(issues)); return
        folder = QFileDialog.getExistingDirectory(self, "Chọn nơi tạo thư mục .in/.out mới")
        if folder:
            self.begin_job(dict(mode="export_tests", document=self.draft.package(), directory=folder))

    def begin_job(self, request):
        if self.busy:
            self.notify("Đợi tác vụ hiện tại kết thúc."); return False
        request = deepcopy(request)
        generator_settings=self.draft.payload["generator_settings"]
        validator=generator_settings.get("validator",{})
        if validator.get("enabled"):
            if not validator.get("source", "").strip():
                self.notify("Bộ kiểm tra Input thiếu mã nguồn. Mở Sinh test → Tùy chọn nâng cao để sửa.");return False
            request.setdefault("validator",{k:validator[k] for k in ("language","source")})
        needs_reference = request["mode"] in ("nocode", "blockly", "answers") or request["mode"] == "file" and request.get("file_mode") == "stdout"
        if needs_reference and not self.draft.reference()["source"].strip():
            self.notify("Thêm lời giải mẫu để tạo Output trước.")
            if self.generation_dialog:
                self.generation_dialog.message.setText(ui_caption(self.generation_dialog.message, ui_value('problem_editor.ProblemEditor.begin_job.setText.1.0')))
            return False
        count = sum(g["count"] for g in request.get("config", {}).get("groups", [])) if request["mode"] in ("nocode","blockly") else request.get("count", 0) if request.get("file_mode") == "stdout" else 0
        if len(self.draft.tests) + count > 500:
            self.notify("Lô mới làm tổng số test vượt 500; giảm số test hoặc xóa bớt test cũ.")
            if self.generation_dialog:
                self.generation_dialog.message.setText(ui_caption(self.generation_dialog.message, self.message.text()))
            return False
        if request["mode"] not in ("export", "export_tests"):
            request.setdefault("reference", self.draft.reference())
            request.setdefault("io", deepcopy(self.draft.document["io"]))
        request.setdefault("wall_ms", generator_settings.get("wall_ms",3000))
        request["batch_id"] = f"b{self.draft.payload['batch_number'] + 1:04}"
        self.pending_revision = self.revision
        self.pending_request = request
        self.set_busy(True)
        self.job_requested.emit(self, request)
        return True

    def set_busy(self, busy):
        self.busy = busy
        self.tools.setEnabled(not busy)
        self.export_button.setEnabled(not busy)
        self.progress.setVisible(busy)
        self.progress.setRange(0, 0)
        if self.test_manager:
            self.test_manager.set_busy(busy)
        if self.generation_dialog and self.generation_dialog.isVisible():
            self.generation_dialog.set_busy(busy)

    def handle_job_event(self, event, result):
        if event == "author_progress":
            if result.get("total"):
                self.progress.setRange(0, result["total"]); self.progress.setValue(result.get("completed", 0))
        if event == "finished":
            result = dict(result)
            request = self.pending_request or {}
            mode = request.get("mode")
            if result.get("status") == "ok":
                try:
                    if self.pending_revision != self.revision and mode != "preview":
                        raise ValueError("Bản soạn đã đổi trong lúc xử lý. Kết quả staging được giữ; sinh/xuất lại để dùng phiên bản mới.")
                    limit = MAX_MGJ if mode == "export" and Path(request["destination"]).suffix.lower() == ".mgj" else MAX_JSON
                    with Path(result["artifact_file"]).open("rb") as source:
                        data = source.read(limit + 1)
                    if len(data) > limit:
                        raise ValueError("Kết quả vượt 16 MiB.")
                    artifact = None if mode == "export" else json.loads(data.decode("utf-8"))
                    if mode in ("nocode", "blockly", "file", "answers"):
                        previous = deepcopy(self.draft.payload)
                        try:
                            if mode == "answers":
                                self.draft.apply_answers(artifact["tests"])
                            else:
                                self.draft.add_tests(artifact["tests"], auto_samples=False)
                                self.draft.payload["batch_number"] += 1
                            self.draft.serialize()
                        except ValueError:
                            self.draft = ProblemDraft(previous)
                            raise
                        self.mark_modified()
                        self.notify(f"Đã {'cập nhật Output' if mode == 'answers' else 'thêm và lưu nháp'} {result['count']} test.")
                    elif mode == "export":
                        atomic_write(request["destination"], data)
                        descriptions = {"student": "bản học sinh với đúng 3 ví dụ.", "teacher": "bản giáo viên với đầy đủ test và lời giải.", "contest": "bản luyện tập có test chấm offline, không kèm lời giải."}
                        self.notify("Đã xuất " + descriptions[request["audience"]])
                    elif mode == "export_tests":
                        self.notify("Đã lưu bộ .in/.out tại " + artifact["directory"])
                except (OSError, ValueError, KeyError) as error:
                    result.update(status="data_error", message=str(error))
            if result.get("status") != "ok":
                self.notify(result.get("message", "Tác vụ không hoàn thành; bộ test cũ được giữ nguyên."))
                self.log.setPlainText(result.get("diagnostic", ""))
                self.log.setVisible(bool(result.get("diagnostic")))
            self.set_busy(False)
            if self.test_manager:
                self.test_manager.refresh()
            self.pending_request = None
        if self.generation_dialog and self.generation_dialog.isVisible():
            self.generation_dialog.job_event(event, result)
