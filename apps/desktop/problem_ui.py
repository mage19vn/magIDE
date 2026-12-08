"""Offline statement, reference solutions and streamed judging results."""
from copy import deepcopy
import json
from pathlib import Path
import sys

from PySide6.QtCore import QAbstractTableModel, QIODevice, QModelIndex, QSaveFile, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDockWidget, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
    QLabel, QMenu, QPlainTextEdit, QProgressBar, QPushButton, QSizePolicy, QSplitter, QStackedWidget, QTabWidget,
    QTableView, QToolButton, QVBoxLayout, QWidget,
)

from .editor import CodeEditor
from .icons import icon
from .difficulty import stars_text
from .theme_tokens import colors
from .statement_view import ExamplesPage, MarkdownView, NoticeLabel, ReaderPage


from .window_controls import AppDialog as QDialog


def sample_problem_path():
    root = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
    encoded = root / "examples" / "problems" / "DZERO27-teacher.mgj"
    return encoded if encoded.is_file() else root / "examples" / "problems" / "DZERO27.json"


def write_json(path, value):
    data = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    atomic_write(path, data)


def atomic_write(path, data):
    file = QSaveFile(str(path))
    if not file.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(file.errorString())
    if file.write(data) != len(data) or not file.commit():
        message = file.errorString()
        file.cancelWriting()
        raise OSError(message)


def public_problem(document):
    """Allowlist public fields so seed/provenance/custom private data stays out."""
    result = {key: deepcopy(document[key]) for key in
              ("format", "schema_version", "id", "title", "statement_md", "languages", "limits", "checker", "io")}
    if "difficulty_stars" in document:
        result["difficulty_stars"] = document["difficulty_stars"]
    result.update(kind="statement", solutions=[], tests=[])
    for test in document["tests"]:
        if test["visibility"] == "sample":
            result["tests"].append({key: test[key] for key in ("id", "input", "answer", "visibility")})
    return result


def student_preview_document(document):
    samples = []
    for test in document["tests"]:
        if test["visibility"] == "sample":
            samples.append({key: test.get(key, "") for key in ("id", "input", "answer", "visibility")})
    public = public_problem(dict(document, tests=samples))
    for test in public["tests"]:
        for key in ("input", "answer"):
            data = test[key].encode("utf-8")
            if len(data) > 4096:
                test[key] = data[:4096].decode("utf-8", "replace")
                test[key + "_truncated"] = True
    return public


class JudgeModel(QAbstractTableModel):
    HEADERS = ["Test", "Loại", "Kết quả", "Thời gian", "Exit code"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []
        self.indices = {}

    def reset_tests(self, tests):
        self.beginResetModel()
        self.rows = [dict(id=t["id"], visibility=t["visibility"], verdict="NOT_RUN") for t in tests]
        self.indices = {row["id"]: i for i, row in enumerate(self.rows)}
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.HEADERS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self.HEADERS[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row = self.rows[index.row()]
        if role == Qt.ItemDataRole.ForegroundRole and index.column() == 2:
            return QColor(colors()["success" if row["verdict"] == "AC" else "error" if row["verdict"] == "ERROR" else "warning" if row["verdict"] in ("WA", "CE", "RE", "TLE", "OLE") else "muted"])
        if role == Qt.ItemDataRole.DisplayRole:
            return [row["id"], "Mẫu" if row["visibility"] == "sample" else "Ẩn",
                    {"NOT_RUN": "Chưa chạy", "RUNNING": "Đang chạy", "CANCELLED": "Đã hủy", "ERROR": "Lỗi hệ thống"}.get(row["verdict"], row["verdict"]),
                    f"{row['elapsed_ms']} ms" if "elapsed_ms" in row else "—", str(row.get("exit_code", "—"))][index.column()]
        return None

    def update_test(self, result):
        index = self.indices.get(result.get("id"))
        if index is None:
            return
        row = self.rows[index]
        safe = dict(result)
        if row["visibility"] == "private":
            safe = {key: value for key, value in safe.items() if key in
                    ("id", "verdict", "elapsed_ms", "exit_code", "output_bytes", "message")}
        row.update(safe)
        self.dataChanged.emit(self.index(index, 0), self.index(index, self.columnCount() - 1))

    def finish(self, result):
        for row in result.get("tests", []):
            self.update_test(row)
        for row in self.rows:
            if row["verdict"] == "RUNNING":
                self.update_test(dict(id=row["id"], verdict="CANCELLED" if result.get("status") == "cancelled" else "ERROR"))


class ProblemPanel(QWidget):
    open_requested = Signal()
    sample_requested = Signal()
    library_requested = Signal()
    submit_requested = Signal()
    online_requested = Signal()
    solution_requested = Signal()
    sample_input_requested = Signal(str)
    results_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.problem = None
        self.result = None
        self.stale = False
        self.base_summary = "Chưa có bài nộp"
        self.setObjectName("problemPanel")
        self.setMinimumSize(300, 240)
        self.results_external = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        header = QWidget()
        header.setObjectName("problemHeading")
        heading = QVBoxLayout(header)
        heading.setContentsMargins(12, 8, 12, 8)
        heading.setSpacing(6)
        row = QHBoxLayout()
        self.eyebrow = QLabel("BÀI TOÁN OFFLINE")
        self.eyebrow.setObjectName("readerCaption")
        row.addWidget(self.eyebrow)
        self.problem_code = QLabel()
        self.problem_code.setObjectName("problemCode")
        self.problem_code.hide()
        row.addWidget(self.problem_code)
        self.difficulty_label = QLabel()
        self.difficulty_label.setObjectName("difficultyStars")
        self.difficulty_label.setAccessibleName("Độ khó bài toán")
        self.difficulty_label.hide()
        self.audience_label = QLabel()
        self.audience_label.setObjectName("readerCaption")
        row.addWidget(self.audience_label)
        row.addStretch()
        self.online_button=QPushButton('Mở online');self.online_button.setIcon(icon('globe'));self.online_button.setToolTip('Mở DZERO27 trên UniEdu và sao chép code để tự nộp');self.online_button.clicked.connect(self.online_requested);self.online_button.hide();row.addWidget(self.online_button)
        self.open_button = QToolButton()
        self.open_button.setObjectName("openProblemButton")
        self.open_button.setText("Mở đề")
        self.open_button.setIcon(icon("folder"))
        self.open_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.open_button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.open_button.clicked.connect(self.open_requested)
        menu = QMenu(self.open_button)
        choose = menu.addAction(icon("folder"), "Mở đề MGJ / JSON…")
        choose.triggered.connect(self.open_requested)
        self.library_button = menu.addAction(icon("folder"), "Thư viện đề / Contest…")
        self.library_button.triggered.connect(self.library_requested)
        self.sample_button = menu.addAction(icon("statement"), "Mở đề mẫu DZERO27")
        self.sample_button.triggered.connect(self.sample_requested)
        self.open_button.setMenu(menu)
        row.addWidget(self.open_button)
        self.focus_button = QToolButton()
        self.focus_button.setObjectName("readerFocusButton")
        self.focus_button.setIcon(icon("expand"))
        self.focus_button.setToolTip("Mở rộng khung đọc đề")
        self.focus_button.setAccessibleName(self.focus_button.toolTip())
        self.focus_button.setCheckable(True)
        self.focus_button.setEnabled(False)
        self.focus_button.clicked.connect(self.toggle_focus)
        row.addWidget(self.focus_button)
        self.escape_focus = QShortcut(QKeySequence("Escape"), self)
        self.escape_focus.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.escape_focus.activated.connect(self.leave_focus)
        heading.addLayout(row)
        self.title = QLabel("Bài toán offline")
        self.title.setObjectName("problemTitle")
        self.title.setWordWrap(True)
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setMaximumHeight(90)
        heading.addWidget(self.title)
        heading.addWidget(self.difficulty_label)
        self.limits_line = QLabel()
        self.limits_line.setObjectName("readerCaption")
        self.limits_line.setWordWrap(True)
        heading.addWidget(self.limits_line)
        self.stats = QFrame()
        self.stats.setObjectName("problemStats")
        self.stats_grid = QGridLayout(self.stats)
        self.stats_grid.setContentsMargins(16, 12, 16, 12)
        self.stats_grid.setHorizontalSpacing(18)
        self.stats_grid.setVerticalSpacing(14)
        self.stat_widgets = []
        values = []
        for index, caption in enumerate(("THỜI GIAN", "BỘ NHỚ THEO ĐỀ", "BỘ TEST", "NGÔN NGỮ")):
            item = QWidget()
            item.setObjectName("problemStat")
            item.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            item_layout = QVBoxLayout(item)
            item_layout.setContentsMargins(0, 0, 0, 0)
            item_layout.setSpacing(4)
            label = QLabel(caption)
            label.setObjectName("statCaption")
            item_layout.addWidget(label)
            value = QLabel("—")
            value.setObjectName("statValue")
            value.setTextFormat(Qt.TextFormat.PlainText)
            item_layout.addWidget(value)
            values.append(value)
            self.stat_widgets.append(item)
            self.stats_grid.addWidget(item, 0, index)
        self.time_value, self.memory_value, self.tests_value, self.languages_value = values
        self._stat_columns = 4
        self.stats.hide()
        heading.addWidget(self.stats)
        self.message = NoticeLabel()
        heading.addWidget(self.message)
        layout.addWidget(header)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("problemTabs")
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setDrawBase(False)
        layout.addWidget(self.tabs, 1)
        self.statement_stack = QStackedWidget()
        empty = QWidget()
        empty.setObjectName("problemEmptyState")
        empty_layout = QVBoxLayout(empty)
        empty_layout.setContentsMargins(32, 26, 32, 26)
        empty_layout.setSpacing(16)
        empty_layout.addStretch()
        mark = QLabel()
        mark.setPixmap(icon("statement", "#7cd6bd").pixmap(46, 46))
        empty_layout.addWidget(mark, alignment=Qt.AlignmentFlag.AlignHCenter)
        empty_title = QLabel("Mở đề bạn muốn giải")
        empty_title.setObjectName("emptyProblemTitle")
        empty_layout.addWidget(empty_title, alignment=Qt.AlignmentFlag.AlignHCenter)
        hint = QLabel("Chọn gói đề trên máy hoặc mở thư viện đi kèm.\nĐọc đề, thử ví dụ và nộp code trong cùng một khung.")
        hint.setObjectName("readerCaption")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        empty_layout.addWidget(hint)
        empty_actions = QHBoxLayout()
        empty_actions.addStretch()
        self.empty_open = QPushButton("Chọn đề MGJ / JSON…")
        self.empty_open.clicked.connect(self.open_requested)
        empty_actions.addWidget(self.empty_open)
        self.empty_sample = QPushButton("Thư viện đề / Contest")
        self.empty_sample.setObjectName("primaryButton")
        self.empty_sample.clicked.connect(self.library_requested)
        empty_actions.addWidget(self.empty_sample)
        empty_actions.addStretch()
        empty_layout.addLayout(empty_actions)
        empty_layout.addStretch()
        self.statement_stack.addWidget(empty)
        self.reader_page = ReaderPage()
        self.statement = self.reader_page.view
        self.statement_stack.addWidget(self.reader_page)
        self.tabs.addTab(self.statement_stack, "Đề bài")
        self.samples = ExamplesPage()
        self.samples.use_requested.connect(self.sample_input_requested)
        self.tabs.addTab(self.samples, "Ví dụ")
        results = QWidget()
        self.results_page = results
        area = QVBoxLayout(results)
        area.setContentsMargins(8, 6, 8, 6)
        self.summary = QLabel(self.base_summary)
        self.summary.setWordWrap(True)
        area.addWidget(self.summary)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        area.addWidget(self.progress)
        split = QSplitter(Qt.Orientation.Vertical)
        self.table = QTableView()
        self.model = JudgeModel(self)
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.selectionModel().currentRowChanged.connect(lambda *_: self.show_detail())
        split.addWidget(self.table)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setPlaceholderText("Chọn test mẫu để xem output. Test ẩn chỉ hiện trạng thái và thời gian.")
        split.addWidget(self.detail)
        split.setSizes([300, 150])
        area.addWidget(split, 1)
        self.export_button = QPushButton("Lưu kết quả JSON…")
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self.export_result)
        area.addWidget(self.export_button, alignment=Qt.AlignmentFlag.AlignRight)
        self.tabs.addTab(results, "Bài nộp")
        footer = QWidget()
        footer.setObjectName("problemFooter")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(8, 6, 8, 6)
        self.solution_button = QPushButton("Lời giải mẫu")
        self.solution_button.setObjectName("solutionButton")
        self.solution_button.setIcon(icon("code"))
        self.solution_button.clicked.connect(self.solution_requested)
        footer_layout.addWidget(self.solution_button)
        footer_layout.addStretch()
        self.submit_hint = QLabel("Nộp code ở tab đang chọn\nCtrl+Alt+Enter")
        self.submit_hint.setObjectName("readerCaption")
        self.submit_hint.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        footer_layout.addWidget(self.submit_hint)
        self.submit_button = QPushButton("Nộp offline")
        self.submit_button.setObjectName("primaryButton")
        self.submit_button.setIcon(icon("play", "#b9f6e8"))
        self.submit_button.setToolTip("Chấm code ở tab đang chọn · Ctrl+Alt+Enter")
        self.submit_button.clicked.connect(self.submit_requested)
        footer_layout.addWidget(self.submit_button)
        self.footer = footer
        layout.addWidget(footer)
        self.set_actions(False, False, False)

    def set_results_external(self, external):
        self.results_external = external
        index = self.tabs.indexOf(self.results_page)
        if external and index >= 0:
            self.tabs.removeTab(index)
        elif not external and index < 0:
            self.tabs.addTab(self.results_page, "Bài nộp")

    def set_actions(self, can_open, can_submit, has_solution):
        self.open_button.setEnabled(can_open)
        self.sample_button.setEnabled(can_open)
        self.empty_open.setEnabled(can_open)
        self.empty_sample.setEnabled(can_open)
        self.library_button.setEnabled(can_open)
        self.submit_button.setEnabled(can_submit)
        self.solution_button.setEnabled(has_solution)

    def load_problem(self, problem, path):
        self.problem = deepcopy(problem)
        self.difficulty_label.setText(stars_text(problem.get("difficulty_stars")))
        self.difficulty_label.show()
        self.online_button.setVisible(not self.property('previewOnly') and problem['id'].casefold()=='dzero27')
        self.audience_label.setText("Đề luyện tập" if problem.get("audience") == "contest" else "Bản học sinh" if problem["kind"] == "statement" else "Bản giáo viên")
        self.solution_button.setVisible(bool(problem["solutions"]))
        self.submit_button.setVisible(problem["kind"] == "judge")
        self.footer.setVisible(problem["kind"] == "judge")
        self.title.setText(problem["title"])
        self.title.setToolTip(problem["title"] + "\n" + path)
        self.problem_code.setText(problem["id"] if len(problem["id"]) <= 20 else problem["id"][:19] + "…")
        self.problem_code.setToolTip(problem["id"])
        self.problem_code.show()
        self.focus_button.setEnabled(True)
        limits = problem["limits"]
        languages = " / ".join("C++17" if language == "cpp" else "Python" for language in problem["languages"])
        checker = {"tokens": "So token", "exact": "So byte chính xác", "float": "So số thực theo sai số"}[problem["checker"]["type"]]
        if problem["checker"]["type"] == "float":
            checker += f" · abs {problem['checker']['absolute_tolerance']:g} · rel {problem['checker']['relative_tolerance']:g}"
        self.time_value.setText(f"{limits['wall_ms'] / 1000:g} giây / test")
        self.time_value.setToolTip("Thời gian tính cả khởi động chương trình.")
        self.memory_value.setText(f"{limits['memory_mib']} MiB")
        self.memory_value.setToolTip("Giới hạn theo đề gốc; hiện chưa thực thi giới hạn bộ nhớ / MLE.")
        samples = sum(test["visibility"] == "sample" for test in problem["tests"])
        self.tests_value.setText(f"{len(problem['tests'])} test · {samples} mẫu")
        self.tests_value.setToolTip(f"{checker}. Output tối đa {limits['output_bytes']} byte / test.")
        self.languages_value.setText(languages)
        self.languages_value.setToolTip(f"Chế độ Input / Output: {problem['io']['mode']}")
        self.stats.hide()
        info = f"{limits['wall_ms'] / 1000:g} giây · {limits['memory_mib']} MiB · {languages} · {samples} ví dụ"
        if problem["io"]["mode"] != "stdio":
            info += f"\nInput: {problem['io']['input_file']} → Output: {problem['io']['output_file']}"
            if problem["io"]["mode"] == "auto":
                info += " (hoặc stdin/stdout)"
        self.limits_line.setText(info)
        self.limits_line.setToolTip(f"{languages}\n{len(problem['tests'])} test · {checker}\nBộ nhớ theo đề; xem khả năng thực thi của core.")
        self.message.setText("Đề công khai chỉ để đọc; cần gói đầy đủ có test để chấm." if problem["kind"] == "statement" else "")
        self.statement.show_markdown(problem["statement_md"], hide_title=problem["title"])
        self.statement_stack.setCurrentIndex(1)
        self.samples.set_tests(problem["tests"])
        self.tabs.setTabText(1, f"Ví dụ ({samples})")
        self.submit_hint.setText("Chỉ đọc đề" if problem["kind"] == "statement" else "Nộp code ở tab đang chọn\nCtrl+Alt+Enter")
        self.model.reset_tests(problem["tests"])
        self.result = None
        self.export_button.setEnabled(False)
        self.detail.clear()
        self.progress.setRange(0, max(1, len(problem["tests"])))
        self.progress.setValue(0)
        self.base_summary = "Chưa có bài nộp"
        self.mark_stale(False)
        self.tabs.setCurrentIndex(0)

    def toggle_focus(self):
        host = self.parentWidget()
        while host is not None and not isinstance(host, QDockWidget):
            host = host.parentWidget()
        if host is None:
            host = self.window()
        if host.isMaximized():
            self.leave_focus()
        else:
            self._focus_was_docked = isinstance(host, QDockWidget) and not host.isFloating()
            if self._focus_was_docked:
                host.setFloating(True)
            host.showMaximized()
            host.raise_()
            host.activateWindow()
            self.statement.setFocus()
            self.focus_button.setChecked(True)
            self.focus_button.setIcon(icon("collapse"))
            self.focus_button.setToolTip("Thu về kích thước trước · Esc")

    def leave_focus(self):
        host = self.parentWidget()
        while host is not None and not isinstance(host, QDockWidget):
            host = host.parentWidget()
        if host is None:
            host = self.window()
        if host.isMaximized():
            host.showNormal()
        if getattr(self, "_focus_was_docked", False):
            host.setFloating(False)
            self._focus_was_docked = False
        self.focus_button.setChecked(False)
        self.focus_button.setIcon(icon("expand"))
        self.focus_button.setToolTip("Mở rộng khung đọc đề")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.eyebrow.hide()
        self.submit_hint.setVisible(self.width() >= 520)
        self.online_button.setText("Online" if self.width() >= 520 else "")
        self.online_button.setAccessibleName("Mở DZERO27 trên UniEdu")
        self.online_button.setVisible(not self.property('previewOnly') and self.problem is not None and self.problem['id'].casefold() == 'dzero27')
        columns = 4 if self.width() >= 700 else 2
        if columns != self._stat_columns:
            self._stat_columns = columns
            for index, item in enumerate(self.stat_widgets):
                self.stats_grid.removeWidget(item)
                row, column = divmod(index, columns)
                self.stats_grid.addWidget(item, row, column)
            for column in range(4):
                self.stats_grid.setColumnStretch(column, 1 if column < columns else 0)

    def start_submission(self, source_hash):
        self.model.reset_tests(self.problem["tests"])
        self.detail.clear()
        self.result = None
        self.stale = False
        self.export_button.setEnabled(False)
        self.progress.setRange(0, len(self.model.rows))
        self.progress.setValue(0)
        self.base_summary = f"Đang chuẩn bị bài nộp · snapshot {source_hash[:12]}"
        self.summary.setText(self.base_summary)
        self.message.clear()
        if self.results_external:
            self.results_requested.emit()
        else:
            self.tabs.setCurrentWidget(self.results_page)

    def handle_judge_event(self, event, result):
        if event == "judge_started":
            self.base_summary = f"Đang chấm {result.get('total', 0)} test · snapshot {result.get('source_hash', '')[:12]}"
        elif event == "phase":
            self.base_summary = "Đang biên dịch bài nộp…"
        elif event == "test_started":
            self.model.update_test(dict(id=result["id"], verdict="RUNNING"))
            self.base_summary = f"Đang chấm {result['index'] + 1}/{result['total']} · {result['id']}"
        elif event == "test_finished":
            self.model.update_test(result)
            completed = sum(row["verdict"] not in ("RUNNING", "NOT_RUN") for row in self.model.rows)
            self.progress.setValue(completed)
            self.show_detail()
        elif event == "finished":
            self.model.finish(result)
            self.result = deepcopy(result)
            status = result.get("status", "system_error")
            verdict = result.get("verdict")
            title = {"completed": verdict or "Hoàn thành", "cancelled": "Đã hủy",
                     "data_error": "Lỗi gói đề", "system_error": "Lỗi hệ thống/công cụ"}.get(status, status)
            total = result.get("total", len(self.model.rows))
            self.base_summary = (f"{title} · {result.get('passed', 0)}/{total} test đạt · "
                                 f"đã chấm {result.get('completed', 0)} · compile {result.get('compile_ms', 0)} ms\n"
                                 f"Snapshot {result.get('source_hash', '')[:12]} · gói {result.get('package_hash', '')[:12]}")
            self.progress.setValue(result.get("completed", 0))
            self.message.setText(result.get("message", "") if status != "completed" else "")
            if result.get("diagnostic"):
                self.detail.setPlainText(result["diagnostic"])
            else:
                self.show_detail()
            self.export_button.setEnabled(True)
        self.mark_stale(self.stale)

    def mark_stale(self, stale):
        self.stale = stale
        self.summary.setText(self.base_summary + ("\nMã đã thay đổi sau snapshot của bài nộp này." if stale else ""))

    def show_detail(self):
        index = self.table.currentIndex()
        if not index.isValid() or index.row() >= len(self.model.rows):
            return
        row = self.model.rows[index.row()]
        if row["visibility"] == "private":
            self.detail.setPlainText("Test ẩn: chỉ hiển thị kết quả, thời gian và mã thoát.")
            return
        test = self.problem["tests"][index.row()]
        output = (f"Input{' (đã thu gọn)' if test.get('input_truncated') else ''}:\n{test.get('input', '')}\n"
                  f"Kỳ vọng{' (đã thu gọn)' if test.get('answer_truncated') else ''}:\n{test.get('answer', '')}\n"
                  f"Thực tế{' (đã thu gọn)' if row.get('actual_truncated') else ''}:\n{row.get('actual_preview', '(chưa có)')}\n")
        if row.get("stderr_preview"):
            output += "\nStderr:\n" + row["stderr_preview"]
        if row.get("message"):
            output += "\n" + row["message"]
        self.detail.setPlainText(output)

    def export_result(self):
        if self.result is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Lưu kết quả bài nộp", "submission.json", "JSON (*.json)")
        if path:
            try:
                write_json(path, dict(self.result, tests=self.model.rows, source_changed=self.stale))
                self.message.setText("Đã lưu kết quả bài nộp.")
            except OSError as error:
                self.message.setText(f"Không lưu được kết quả: {error}")


class SolutionDialog(QDialog):
    use_solution = Signal(dict)

    def __init__(self, problem, preferences, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Lời giải mẫu · " + problem["id"])
        self.resize(880, 650)
        self.solutions = problem["solutions"]
        layout = QVBoxLayout(self)
        self.language = QComboBox()
        for solution in self.solutions:
            self.language.addItem("C++17" if solution["language"] == "cpp" else "Python")
        layout.addWidget(self.language)
        splitter = QSplitter(Qt.Orientation.Vertical)
        self.explanation = MarkdownView()
        self.code = CodeEditor()
        self.code.apply_preferences(preferences)
        self.code.setReadOnly(True)
        splitter.addWidget(self.explanation)
        splitter.addWidget(self.code)
        splitter.setSizes([220, 370])
        layout.addWidget(splitter, 1)
        row = QHBoxLayout()
        row.addStretch()
        use = QPushButton("Mở lời giải trong tab mới")
        use.clicked.connect(self.open_solution)
        row.addWidget(use)
        close = QPushButton("Đóng")
        close.clicked.connect(self.reject)
        row.addWidget(close)
        layout.addLayout(row)
        self.language.currentIndexChanged.connect(self.select)
        self.select(0)

    def select(self, index):
        if not 0 <= index < len(self.solutions):
            return
        solution = self.solutions[index]
        self.explanation.show_markdown(solution.get("explanation_md", "Không có phần giải thích."))
        self.code.set_language(solution["language"])
        self.code.setPlainText(solution["source"])

    def open_solution(self):
        solution = self.solutions[self.language.currentIndex()]
        self.use_solution.emit(dict(name="Lời giải mẫu", language=solution["language"], source=solution["source"]))
        self.accept()
