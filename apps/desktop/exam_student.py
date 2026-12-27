"""MagIDE LAN exam student window with live countdown, drafts outbox, offline recovery, and locked close."""
from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import time
from typing import Any

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, Signal, QSaveFile, QIODevice
from PySide6.QtGui import QColor, QFont, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import exam_net
from .branding import app_icon
from .editor import CodeEditor
from .exam_drafts import Drafts
from .exam_run import RunPanel
from .icons import icon
from .statement_view import ExamplesPage, MarkdownView
from .theme_tokens import colors as theme_colors, events as theme_events, theme_name

_LANG_LABELS = {
    "cpp": "C++17",
    "python": "Python 3",
    "c": "C11",
    "java": "Java",
}

_STATUS_VI = {
    "waiting": "Đang chờ bắt đầu",
    "running": "Đang diễn ra",
    "paused": "Tạm dừng",
    "finished": "Đã kết thúc",
}

_SUB_STATUS_VI = {
    "pending": "Chờ gửi",
    "accepted": "Đã nhận",
    "late": "Nộp trễ",
    "rejected": "Từ chối",
    "error": "Lỗi gửi",
}

_CUSTOM_THEME_ORDER = ("dark", "light", "sepia", "contrast")
_CUSTOM_THEME_LABELS = {
    "dark": "Tối (MagIDE)",
    "light": "Sáng",
    "sepia": "Dịu mắt",
    "contrast": "Tương phản cao",
}
_CUSTOM_PALETTES: dict[str, dict[str, str]] = {
    "sepia": {
        "bg": "#f5efe1",
        "surface": "#ebe2ce",
        "raised": "#e2d6bc",
        "line": "#c9ba9b",
        "text": "#2f2618",
        "muted": "#6e5f46",
        "accent": "#9a5b13",
        "selection": "#e8d2ab",
        "success": "#2e6f40",
        "warning": "#9f5b00",
        "error": "#b3261e",
        "link": "#7b4300",
        "string": "#2b6b4a",
        "disabled": "#9e917a",
    },
    "contrast": {
        "bg": "#000000",
        "surface": "#0b0f14",
        "raised": "#17202a",
        "line": "#ffffff",
        "text": "#ffffff",
        "muted": "#d0d7de",
        "accent": "#00e5ff",
        "selection": "#005c70",
        "success": "#00e676",
        "warning": "#ffea00",
        "error": "#ff5252",
        "link": "#40c4ff",
        "string": "#69f0ae",
        "disabled": "#8b949e",
    },
}


def _resolve_palette(name: str) -> dict[str, str]:
    base = dict(theme_colors("light" if name == "light" else "dark"))
    if name in _CUSTOM_PALETTES:
        base.update(_CUSTOM_PALETTES[name])
    return base


def _format_duration(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def _format_ts(ts: Any) -> str:
    try:
        value = float(ts)
    except (TypeError, ValueError):
        return "--:--:--"
    if value <= 0:
        return "--:--:--"
    return datetime.fromtimestamp(value).strftime("%H:%M:%S")


def _normalize_tests(raw_tests: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_tests, list):
        return []
    result: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_tests, 1):
        if not isinstance(item, dict):
            continue
        vis = str(item.get("visibility", "sample"))
        if vis != "sample":
            continue
        result.append(
            {
                "id": str(item.get("id") or f"sample-{idx}"),
                "visibility": "sample",
                "input": str(item.get("input", "")),
                "answer": str(item.get("answer", item.get("output", item.get("expected", "")))),
                "input_truncated": bool(item.get("input_truncated", False)),
                "answer_truncated": bool(item.get("answer_truncated", False)),
            }
        )
    return result


def _build_exam_qss(p: dict[str, str]) -> str:
    bg = p.get("bg", "#1e1f22")
    surface = p.get("surface", "#2b2d30")
    raised = p.get("raised", "#35373c")
    line = p.get("line", "#43454a")
    text = p.get("text", "#dfe1e5")
    muted = p.get("muted", "#9da0a8")
    accent = p.get("accent", "#3574f0")
    selection = p.get("selection", "#2e436e")
    success = p.get("success", "#499c54")
    warning = p.get("warning", "#e5a00d")
    error = p.get("error", "#f75464")
    disabled = p.get("disabled", "#6f737a")
    return f"""
QMainWindow#examStudentWindow {{
    background: {bg};
    color: {text};
}}
QMainWindow#examStudentWindow QWidget {{
    color: {text};
}}
QFrame#examHeader {{
    background: {surface};
    border-bottom: 1px solid {line};
}}
QLabel#examTitle {{
    font-size: 15px;
    font-weight: 700;
    color: {text};
}}
QLabel#examMeta {{
    font-size: 12px;
    color: {muted};
}}
QLabel#examTimer {{
    font-family: Consolas, "Cascadia Mono", Menlo, monospace;
    font-size: 18px;
    font-weight: 700;
    padding: 4px 12px;
    border-radius: 6px;
    background: {raised};
    border: 1px solid {line};
    color: {text};
}}
QLabel#examTimer[urgency="ok"] {{
    color: {success};
    border-color: {success};
}}
QLabel#examTimer[urgency="warn"] {{
    color: {warning};
    border-color: {warning};
}}
QLabel#examTimer[urgency="critical"] {{
    color: {error};
    border-color: {error};
}}
QLabel#examBadge {{
    font-size: 11px;
    font-weight: 600;
    padding: 3px 9px;
    border-radius: 10px;
    background: {raised};
    border: 1px solid {line};
    color: {text};
}}
QLabel#examBadge[tone="ok"] {{
    color: {success};
    border-color: {success};
}}
QLabel#examBadge[tone="warn"] {{
    color: {warning};
    border-color: {warning};
}}
QLabel#examBadge[tone="error"] {{
    color: {error};
    border-color: {error};
}}
QFrame#examBanner {{
    background: {raised};
    border-bottom: 1px solid {line};
}}
QFrame#examBanner[tone="error"] {{
    border-bottom: 2px solid {error};
}}
QFrame#examBanner[tone="warn"] {{
    border-bottom: 2px solid {warning};
}}
QLabel#examBannerText {{
    font-size: 12px;
    font-weight: 600;
    color: {text};
}}
QFrame#examToolbar {{
    background: {surface};
    border-bottom: 1px solid {line};
}}
QFrame#examProblemHeader {{
    background: {surface};
    border-bottom: 1px solid {line};
}}
QListWidget#examProblemList {{
    background: {bg};
    border: 1px solid {line};
    border-radius: 4px;
    outline: 0;
}}
QListWidget#examProblemList::item {{
    padding: 8px 10px;
    border-bottom: 1px solid {line};
}}
QListWidget#examProblemList::item:selected {{
    background: {selection};
    color: {text};
}}
QTabWidget::pane {{
    border: 1px solid {line};
    background: {bg};
}}
QTabBar::tab {{
    background: {surface};
    color: {muted};
    padding: 6px 12px;
    border: 1px solid {line};
    border-bottom: none;
    margin-right: 2px;
}}
QTabBar::tab:selected {{
    background: {bg};
    color: {text};
    font-weight: 600;
}}
QPushButton, QToolButton {{
    background: {raised};
    color: {text};
    border: 1px solid {line};
    border-radius: 5px;
    padding: 5px 10px;
}}
QPushButton:hover, QToolButton:hover {{
    border-color: {accent};
}}
QPushButton:disabled, QToolButton:disabled {{
    color: {disabled};
    border-color: {line};
}}
QPushButton#examSubmitBtn {{
    background: {accent};
    color: #ffffff;
    border: 1px solid {accent};
    font-weight: 700;
    padding: 5px 14px;
}}
QPushButton#examSubmitBtn:disabled {{
    background: {raised};
    color: {disabled};
    border-color: {line};
}}
QPushButton#examExitBtn[ready="true"] {{
    background: {success};
    color: #ffffff;
    border-color: {success};
    font-weight: 700;
}}
QComboBox {{
    background: {raised};
    color: {text};
    border: 1px solid {line};
    border-radius: 5px;
    padding: 4px 8px;
}}
QTableWidget {{
    background: {bg};
    alternate-background-color: {surface};
    gridline-color: {line};
    border: none;
}}
QHeaderView::section {{
    background: {surface};
    color: {muted};
    padding: 5px 8px;
    border: none;
    border-right: 1px solid {line};
    border-bottom: 1px solid {line};
    font-weight: 600;
}}
QSplitter::handle {{
    background: {line};
}}
QStatusBar {{
    background: {surface};
    color: {muted};
    border-top: 1px solid {line};
}}
QPlainTextEdit, QTextBrowser {{
    background: {bg};
    color: {text};
    border: 1px solid {line};
}}
"""


class _WorkerSignals(QObject):
    succeeded = Signal(str, object)
    failed = Signal(str, object)


class _NetWorker(QRunnable):
    def __init__(self, key: str, func):
        super().__init__()
        self.key = key
        self.func = func
        self.signals = _WorkerSignals()

    def run(self):
        try:
            result = self.func()
        except Exception as exc:
            self.signals.failed.emit(self.key, exc)
        else:
            self.signals.succeeded.emit(self.key, result)


class StudentWindow(QMainWindow):
    completed = Signal()

    def __init__(self, root: Path | str, core: Any, tools: dict, session: dict, parent=None):
        super().__init__(parent)
        self.setObjectName("examStudentWindow")
        self.setWindowIcon(app_icon())
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.Window
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
        )

        self.root = Path(root)
        self.core = core
        self.tools = dict(tools or {})
        self.session = dict(session)

        for key in ("host", "port", "pin", "token", "exam_id", "sid"):
            if key not in self.session:
                raise ValueError(f"Thiếu thông tin phiên thi bắt buộc: {key}")

        self._host = str(self.session["host"])
        self._port = int(self.session["port"])
        self._pin = str(self.session["pin"])
        self._token = str(self.session["token"])
        self._exam_id = str(self.session["exam_id"])
        self._sid = str(self.session["sid"])
        self._student_name = str(self.session.get("name") or self._sid)
        self._exam_title = str(self.session.get("title") or "Kỳ thi MagIDE")

        self.setWindowTitle(f"{self._exam_title} — {self._student_name} ({self._sid})")
        self.resize(1340, 820)
        self.setMinimumSize(790, 430)

        self._drafts = Drafts(self.root, dict(self.session))
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(4)
        self._active_ops: set[str] = set()
        self._in_flight_workers: list[_NetWorker] = []

        self._problems: list[dict[str, Any]] = []
        self._problem_map: dict[str, dict[str, Any]] = {}
        self._current_pid: str | None = None
        self._local_drafts: dict[str, dict[str, Any]] = {}
        self._dirty_checkpoints: dict[str, int] = {}
        self._server_history: list[dict[str, Any]] = []
        self._grade_version = ""
        self._outbox_errors: dict[str, str] = {}
        self._rejected_outbox: set[str] = set()

        self.retry_on_restart = False
        self._expired = self._drafts.expired()
        self._exam_status = "finished" if self._expired else "waiting"
        self._can_exit = False
        self._server_remaining: float | None = 0 if self._expired else None
        self._server_sync_mono = 0.0
        self._online = not self._expired
        self._auth_revoked = False
        self._needs_restore = True
        self._manifest_loaded = False
        self._loading_editor = False
        self._exit_verified = False
        self._exiting = False
        self._completed_emitted = False
        self._font_size = 12
        self._current_theme = theme_name()
        self._last_zero_poll_mono = 0.0

        self._build_ui()
        self._bind_shortcuts()
        self._load_local_drafts()
        self._server_history = self._drafts.receipts()
        self._dirty_checkpoints = {pid: entry["revision"] for pid, entry in self._local_drafts.items()}
        self._apply_exam_theme(self._current_theme)
        self._refresh_header_state()
        self._refresh_history_table()

        theme_events.changed.connect(self._on_global_theme_changed)

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(1000)
        self._tick_timer.timeout.connect(self._on_tick)
        self._tick_timer.start()

        self._state_timer = QTimer(self)
        self._state_timer.setInterval(1000)
        self._state_timer.timeout.connect(self._poll_state)
        self._state_timer.start()

        self._history_timer = QTimer(self)
        self._history_timer.setInterval(15000)
        self._history_timer.timeout.connect(self._poll_history)
        self._history_timer.start()

        self._sync_timer = QTimer(self)
        self._sync_timer.setInterval(5000)
        self._sync_timer.timeout.connect(self._sync_tick)
        self._sync_timer.start()

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(300)
        self._save_timer.timeout.connect(self._save_current_draft)

        # Initial asynchronous sync right after entering the event loop.
        QTimer.singleShot(0, self, self._initial_sync)

    # ------------------------------------------------------------------ UI setup

    def _build_ui(self) -> None:
        central = QWidget(self)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Header bar
        header = QFrame(central)
        header.setObjectName("examHeader")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(14, 8, 14, 8)
        h_layout.setSpacing(5)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self._title_label = QLabel(self._exam_title, header)
        self._title_label.setObjectName("examTitle")
        self._meta_label = QLabel(
            f"{self._sid} · {self._student_name}",
            header,
        )
        self._meta_label.setObjectName("examMeta")
        for label in (self._title_label, self._meta_label):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setToolTip(label.text())
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        title_col.addWidget(self._title_label)
        title_col.addWidget(self._meta_label)
        h_layout.addLayout(title_col, 1)

        self._timer_label = QLabel("--:--:--", header)
        self._timer_label.setObjectName("examTimer")
        self._timer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._timer_label.setToolTip("Thời gian còn lại do máy chủ quyết định")
        h_layout.addWidget(self._timer_label)

        self._status_badge = QLabel(_STATUS_VI["waiting"], header)
        self._status_badge.setObjectName("examBadge")
        h_layout.addWidget(self._status_badge)

        self._conn_badge = QLabel("Đang kết nối...", header)
        self._conn_badge.setObjectName("examBadge")
        h_layout.addWidget(self._conn_badge)

        self._theme_combo = QComboBox(header)
        self._theme_combo.setToolTip("Chọn giao diện làm bài")
        for key in _CUSTOM_THEME_ORDER:
            self._theme_combo.addItem(_CUSTOM_THEME_LABELS[key], key)
        self._theme_combo.setCurrentIndex(self._theme_combo.findData(self._current_theme))
        self._theme_combo.currentIndexChanged.connect(self._on_theme_selected)
        h_layout.addWidget(self._theme_combo)

        zoom_out_btn = QToolButton(header)
        zoom_out_btn.setText("A-")
        zoom_out_btn.setToolTip("Giảm cỡ chữ")
        zoom_out_btn.clicked.connect(lambda: self._adjust_font(-1))
        h_layout.addWidget(zoom_out_btn)

        zoom_in_btn = QToolButton(header)
        zoom_in_btn.setText("A+")
        zoom_in_btn.setToolTip("Tăng cỡ chữ")
        zoom_in_btn.clicked.connect(lambda: self._adjust_font(1))
        h_layout.addWidget(zoom_in_btn)

        self._sync_btn = QPushButton("Đồng bộ", header)
        self._sync_btn.setIcon(icon("refresh"))
        self._sync_btn.setToolTip("Kiểm tra kết nối, khôi phục bản nháp và gửi hàng đợi nộp bài")
        self._sync_btn.clicked.connect(self._manual_sync)
        h_layout.addWidget(self._sync_btn)

        self._min_btn = QPushButton("Thu nhỏ", header)
        self._min_btn.setObjectName("examMinBtn")
        self._min_btn.setIcon(icon("minus"))
        self._min_btn.setToolTip("Thu nhỏ cửa sổ thi")
        self._min_btn.clicked.connect(self.showMinimized)
        h_layout.addWidget(self._min_btn)

        self._exit_btn = QPushButton("Thoát kỳ thi", header)
        self._exit_btn.setObjectName("examExitBtn")
        self._exit_btn.setToolTip("Chỉ thoát được khi kỳ thi kết thúc hoặc giáo viên mở thoát")
        self._exit_btn.clicked.connect(self._on_exit_clicked)
        h_layout.addWidget(self._exit_btn)

        root_layout.addWidget(header)

        # Notification banner
        self._banner = QFrame(central)
        self._banner.setObjectName("examBanner")
        b_layout = QHBoxLayout(self._banner)
        b_layout.setContentsMargins(14, 6, 14, 6)
        b_layout.setSpacing(10)
        self._banner_label = QLabel("", self._banner)
        self._banner_label.setObjectName("examBannerText")
        self._banner_label.setWordWrap(True)
        b_layout.addWidget(self._banner_label, 1)
        self._banner_retry_btn = QPushButton("Thử lại ngay", self._banner)
        self._banner_retry_btn.clicked.connect(self._manual_sync)
        b_layout.addWidget(self._banner_retry_btn)
        self._banner.setVisible(False)
        root_layout.addWidget(self._banner)

        # Main workspace splitter
        main_split = QSplitter(Qt.Orientation.Horizontal, central)
        main_split.setChildrenCollapsible(False)

        # Left pane: problem list + statement/samples
        left_widget = QWidget(main_split)
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(8, 8, 4, 8)
        left_layout.setSpacing(6)

        list_header = QHBoxLayout()
        list_title = QLabel("Danh sách bài thi", left_widget)
        list_title.setStyleSheet("font-weight: 700;")
        list_header.addWidget(list_title, 1)
        self._problem_count_label = QLabel("0 bài", left_widget)
        self._problem_count_label.setObjectName("examMeta")
        list_header.addWidget(self._problem_count_label)
        left_layout.addLayout(list_header)

        self._problem_list = QListWidget(left_widget)
        self._problem_list.setObjectName("examProblemList")
        self._problem_list.setMaximumHeight(110)
        self._problem_list.currentItemChanged.connect(self._on_problem_selected)
        left_layout.addWidget(self._problem_list)

        self._left_stack = QStackedWidget(left_widget)

        # Page 0: waiting / empty state
        waiting_page = QWidget(self._left_stack)
        w_layout = QVBoxLayout(waiting_page)
        w_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        w_layout.setSpacing(10)
        self._waiting_title = QLabel("Đang chờ giáo viên bắt đầu kỳ thi", waiting_page)
        self._waiting_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._waiting_title.setWordWrap(True)
        self._waiting_title.setStyleSheet("font-size: 16px; font-weight: 700;")
        self._waiting_desc = QLabel(
            "Đề bài sẽ tự động tải về khi kỳ thi bắt đầu.\n"
            "Mọi bản nháp bạn đã gõ sẽ được lưu an toàn trên máy.",
            waiting_page,
        )
        self._waiting_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._waiting_desc.setObjectName("examMeta")
        self._waiting_desc.setWordWrap(True)
        w_layout.addWidget(self._waiting_title)
        w_layout.addWidget(self._waiting_desc)
        self._left_stack.addWidget(waiting_page)

        # Page 1: problem statement & samples tabs
        self._problem_tabs = QTabWidget(self._left_stack)
        self._statement_view = MarkdownView(self._problem_tabs)
        self._examples_page = ExamplesPage(self._problem_tabs)
        self._examples_page.use_requested.connect(self._use_sample_input)
        self._problem_tabs.addTab(self._statement_view, "Đề bài")
        self._problem_tabs.addTab(self._examples_page, "Ví dụ")
        self._left_stack.addWidget(self._problem_tabs)

        left_layout.addWidget(self._left_stack, 1)
        main_split.addWidget(left_widget)

        # Right pane: editor toolbar + editor + runner/history tabs
        right_widget = QWidget(main_split)
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(4, 8, 8, 8)
        right_layout.setSpacing(0)

        right_split = QSplitter(Qt.Orientation.Vertical, right_widget)
        right_split.setChildrenCollapsible(False)

        editor_container = QWidget(right_split)
        ed_layout = QVBoxLayout(editor_container)
        ed_layout.setContentsMargins(0, 0, 0, 0)
        ed_layout.setSpacing(0)

        toolbar = QFrame(editor_container)
        toolbar.setObjectName("examToolbar")
        tb_layout = QHBoxLayout(toolbar)
        tb_layout.setContentsMargins(8, 6, 8, 6)
        tb_layout.setSpacing(8)

        self._active_problem_label = QLabel("Chưa chọn bài", toolbar)
        self._active_problem_label.setStyleSheet("font-weight: 700;")
        self._active_problem_label.setTextFormat(Qt.TextFormat.PlainText)
        self._active_problem_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        tb_layout.addWidget(self._active_problem_label, 1)

        self._lang_combo = QComboBox(toolbar)
        self._lang_combo.addItem(_LANG_LABELS["cpp"], "cpp")
        self._lang_combo.addItem(_LANG_LABELS["python"], "python")
        self._lang_combo.currentIndexChanged.connect(self._on_language_changed)
        tb_layout.addWidget(self._lang_combo)

        self._draft_state_label = QLabel("Đã lưu cục bộ", toolbar)
        self._draft_state_label.setObjectName("examMeta")
        self.statusBar().addPermanentWidget(self._draft_state_label)

        self._save_btn = QPushButton("Lưu nháp", toolbar)
        self._save_btn.setIcon(icon("save"))
        self._save_btn.setToolTip("Lưu nháp cục bộ và đồng bộ lên máy chủ (Ctrl+S)")
        self._save_btn.clicked.connect(self._manual_save_draft)
        tb_layout.addWidget(self._save_btn)

        self._run_btn = QPushButton("Chạy thử", toolbar)
        self._run_btn.setIcon(icon("play"))
        self._run_btn.setToolTip("Chạy thử mã nguồn với Input (F5)")
        self._run_btn.clicked.connect(self._run_code)
        tb_layout.addWidget(self._run_btn)

        self._submit_btn = QPushButton("Nộp bài", toolbar)
        self._submit_btn.setObjectName("examSubmitBtn")
        self._submit_btn.setToolTip("Lưu vào hàng đợi và gửi bài nộp tới máy chủ")
        self._submit_btn.clicked.connect(self._submit_current)
        tb_layout.addWidget(self._submit_btn)

        ed_layout.addWidget(toolbar)

        self._editor = CodeEditor(editor_container)
        self._editor.textChanged.connect(self._on_editor_changed)
        self._editor.cursorPositionChanged.connect(self._schedule_draft_save)
        ed_layout.addWidget(self._editor, 1)
        right_split.addWidget(editor_container)

        # Bottom tabs: RunPanel + History/Outbox
        self._bottom_tabs = QTabWidget(right_split)

        self._run_panel = RunPanel(self.core, self.tools, self._bottom_tabs)
        self._run_panel.input_edit.textChanged.connect(self._schedule_draft_save)
        self._bottom_tabs.addTab(self._run_panel, "Chạy thử và Input")

        history_page = QWidget(self._bottom_tabs)
        hist_layout = QVBoxLayout(history_page)
        hist_layout.setContentsMargins(6, 6, 6, 6)
        hist_layout.setSpacing(6)

        hist_bar = QHBoxLayout()
        self._outbox_summary_label = QLabel("Hàng đợi chờ gửi: 0", history_page)
        self._outbox_summary_label.setObjectName("examMeta")
        hist_bar.addWidget(self._outbox_summary_label, 1)

        self._retry_outbox_btn = QPushButton("Gửi lại hàng đợi", history_page)
        self._retry_outbox_btn.clicked.connect(self._retry_outbox_now)
        hist_bar.addWidget(self._retry_outbox_btn)
        self._export_btn = QPushButton("Xuất bài chờ gửi", history_page)
        self._export_btn.clicked.connect(self._export_pending)
        hist_bar.addWidget(self._export_btn)

        self._refresh_hist_btn = QPushButton("Làm mới lịch sử", history_page)
        self._refresh_hist_btn.clicked.connect(self._poll_history)
        hist_bar.addWidget(self._refresh_hist_btn)
        hist_layout.addLayout(hist_bar)

        self._history_table = QTableWidget(0, 7, history_page)
        self._history_table.setAlternatingRowColors(True)
        self._history_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._history_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._history_table.setHorizontalHeaderLabels(
            ["Thời gian", "Bài", "Ngôn ngữ", "Trạng thái", "Điểm", "Kết quả", "Mã bài nộp"]
        )
        hdr = self._history_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        hist_layout.addWidget(self._history_table, 1)

        self._history_tab_index = self._bottom_tabs.addTab(history_page, "Lịch sử nộp bài")

        right_split.addWidget(self._bottom_tabs)
        right_split.setSizes([520, 240])
        right_layout.addWidget(right_split)

        main_split.addWidget(right_widget)
        main_split.setStretchFactor(0, 1)
        main_split.setStretchFactor(1, 2)
        main_split.setSizes([460, 880])
        root_layout.addWidget(main_split, 1)

        self.setCentralWidget(central)
        self.statusBar().showMessage("Sẵn sàng kết nối tới máy chủ kỳ thi...")

    def _bind_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+S"), self, self._manual_save_draft)
        QShortcut(QKeySequence("F5"), self, self._run_code)
        QShortcut(QKeySequence("Ctrl+Return"), self, self._run_code)
        QShortcut(QKeySequence("Ctrl+Shift+Return"), self, self._submit_current)
        QShortcut(QKeySequence("Ctrl+="), self, lambda: self._adjust_font(1))
        QShortcut(QKeySequence("Ctrl+-"), self, lambda: self._adjust_font(-1))

    # ------------------------------------------------------------------ Theme & font

    def _on_theme_selected(self) -> None:
        name = self._theme_combo.currentData()
        if isinstance(name, str) and name in _CUSTOM_THEME_ORDER:
            self._apply_exam_theme(name)

    def _on_global_theme_changed(self, name: str) -> None:
        if self._exiting:
            return
        if self._current_theme in ("dark", "light") and name in ("dark", "light"):
            self._current_theme = name
            idx = self._theme_combo.findData(name)
            if idx >= 0 and self._theme_combo.currentIndex() != idx:
                self._theme_combo.blockSignals(True)
                self._theme_combo.setCurrentIndex(idx)
                self._theme_combo.blockSignals(False)
            self._apply_exam_theme(name)

    def _apply_exam_theme(self, name: str) -> None:
        self._current_theme = name if name in _CUSTOM_THEME_ORDER else "dark"
        p = _resolve_palette(self._current_theme)
        pal = QPalette()
        mapping = [
            ("Window", "surface"),
            ("WindowText", "text"),
            ("Base", "bg"),
            ("AlternateBase", "surface"),
            ("Text", "text"),
            ("Button", "raised"),
            ("ButtonText", "text"),
            ("Highlight", "selection"),
            ("HighlightedText", "text"),
            ("ToolTipBase", "raised"),
            ("ToolTipText", "text"),
            ("Link", "link"),
            ("PlaceholderText", "muted"),
        ]
        for role_name, token in mapping:
            if token in p:
                pal.setColor(getattr(QPalette.ColorRole, role_name), QColor(p[token]))
        self.setPalette(pal)
        self.setStyleSheet(_build_exam_qss(p))
        self._editor.refresh_theme()
        self._statement_view.refresh_theme()

    def _adjust_font(self, delta: int) -> None:
        self._font_size = max(9, min(26, self._font_size + delta))
        font = QFont(self._editor.font())
        font.setPointSize(self._font_size)
        self._editor.setFont(font)
        self._editor.update_margin()
        self._statement_view.text_size = max(10, min(26, self._font_size + 1))
        if self._current_pid and self._current_pid in self._problem_map:
            prob = self._problem_map[self._current_pid]
            self._statement_view.show_markdown(
                str(prob.get("statement_md", "")),
                hide_title=None,
                preserve_position=True,
            )

    # ------------------------------------------------------------------ Helpers

    def _current_language(self) -> str:
        lang = self._lang_combo.currentData()
        return str(lang) if lang else "cpp"

    def _set_language_options(self, languages: list[str] | None, preferred: str | None = None) -> None:
        langs = [str(l).lower() for l in (languages or []) if str(l).strip()]
        if not langs:
            langs = ["cpp", "python"]
        self._lang_combo.blockSignals(True)
        self._lang_combo.clear()
        for lang in langs:
            self._lang_combo.addItem(_LANG_LABELS.get(lang, lang), lang)
        target = preferred if preferred in langs else langs[0]
        idx = self._lang_combo.findData(target)
        self._lang_combo.setCurrentIndex(max(0, idx))
        self._lang_combo.blockSignals(False)
        self._editor.set_language(self._current_language())

    def _repolish(self, widget: QWidget) -> None:
        style = widget.style()
        if style is not None:
            style.unpolish(widget)
            style.polish(widget)
        widget.update()

    def _display_remaining(self) -> float | None:
        if self._server_remaining is None:
            return None
        if self._exam_status == "running":
            elapsed = max(0.0, time.monotonic() - self._server_sync_mono)
            return max(0.0, self._server_remaining - elapsed)
        return max(0.0, self._server_remaining)

    def _pending_count(self) -> int:
        try:
            return len(self._drafts.pending())
        except Exception:
            return 0

    def _can_work(self):
        return (bool(self._current_pid) and not self._auth_revoked and not self._exiting
                and self._exam_status == "running" and (self._display_remaining() or 0) > 0)

    def _may_leave(self):
        return (self._auth_revoked or self._can_exit or self._exam_status == "finished"
                or (not self._online and self._exam_status == "running" and self._display_remaining() == 0))

    def _refresh_header_state(self) -> None:
        rem = self._display_remaining()
        if rem is None:
            self._timer_label.setText("--:--:--")
            self._timer_label.setProperty("urgency", "normal")
        else:
            self._timer_label.setText(_format_duration(rem))
            if self._exam_status == "finished":
                urgency = "ok"
            elif self._exam_status == "paused":
                urgency = "warn"
            elif self._exam_status == "running" and rem <= 60:
                urgency = "critical"
            elif self._exam_status == "running" and rem <= 300:
                urgency = "warn"
            else:
                urgency = "ok" if self._exam_status == "running" else "normal"
            self._timer_label.setProperty("urgency", urgency)
        self._repolish(self._timer_label)

        self._status_badge.setText(_STATUS_VI.get(self._exam_status, self._exam_status))
        status_tone = {
            "running": "ok",
            "paused": "warn",
            "finished": "ok",
            "waiting": "normal",
        }.get(self._exam_status, "normal")
        self._status_badge.setProperty("tone", status_tone)
        self._repolish(self._status_badge)

        if self._auth_revoked:
            self._conn_badge.setText("Phiên bị thu hồi")
            self._conn_badge.setProperty("tone", "error")
        elif self._online:
            self._conn_badge.setText("Trực tuyến")
            self._conn_badge.setProperty("tone", "ok")
        else:
            self._conn_badge.setText("Ngoại tuyến")
            self._conn_badge.setProperty("tone", "warn")
        self._repolish(self._conn_badge)

        can_leave = self._may_leave()
        self._exit_btn.setProperty("ready", "true" if can_leave else "false")
        self._exit_btn.setText("Thoát kỳ thi" if can_leave else "Khóa thoát")
        self._repolish(self._exit_btn)

        # Submit button stays available offline so submissions queue durably in outbox.
        editable = self._can_work()
        if not editable and not self._editor.isReadOnly() and self._current_pid:
            self._save_current_draft()
            self._stop_run()
        self._editor.setReadOnly(not editable)
        self._editor.setEnabled(editable)
        self._run_panel.input_edit.setReadOnly(not editable)
        self._lang_combo.setEnabled(editable)
        self._submit_btn.setEnabled(editable)
        self._run_btn.setEnabled(editable)
        self._save_btn.setEnabled(editable)
        self._problem_tabs.setEnabled(editable)

        pending = self._pending_count()
        self._export_btn.setVisible(can_leave and bool(pending))
        self._outbox_summary_label.setText(f"Hàng đợi chờ gửi: {pending}")
        self._bottom_tabs.setTabText(
            self._history_tab_index,
            f"Lịch sử nộp bài ({pending} chờ)" if pending else "Lịch sử nộp bài",
        )

        # Banner priority: auth revoked > offline > paused > finished/exit > waiting
        if self._auth_revoked:
            self._show_banner(
                "Mã truy cập đã bị thu hồi hoặc không còn hợp lệ. "
                "Bài làm và hàng đợi nộp bài vẫn được giữ an toàn trên máy; hãy báo giám thị cấp mã mới.",
                "error",
                show_retry=False,
            )
        elif not self._online:
            extra = f" Có {pending} bài nộp đang nằm trong hàng đợi." if pending else ""
            self._show_banner(
                f"Mất kết nối tới máy chủ kỳ thi. Mọi chỉnh sửa vẫn được lưu cục bộ.{extra} "
                "Ứng dụng sẽ tự động đồng bộ khi có mạng trở lại.",
                "warn",
                show_retry=True,
            )
        elif self._exam_status == "paused":
            self._show_banner(
                "Giáo viên đã tạm dừng kỳ thi. Đồng hồ và trình soạn thảo đang tạm khóa.",
                "warn",
                show_retry=False,
            )
        elif self._exam_status == "finished":
            msg = "Kỳ thi đã kết thúc."
            if pending:
                msg += f" Đang chờ gửi nốt {pending} bài nộp trong hàng đợi..."
            else:
                msg += " Bạn có thể nhấn 'Thoát kỳ thi' để rời phòng thi."
            self._show_banner(msg, "ok", show_retry=bool(pending))
        elif self._can_exit:
            self._show_banner(
                "Giáo viên đã cho phép thoát kỳ thi. Bạn có thể nhấn 'Thoát kỳ thi' khi đã hoàn tất.",
                "ok",
                show_retry=False,
            )
        elif self._outbox_errors:
            self._show_banner(
                f"Có {len(self._outbox_errors)} bài nộp gặp lỗi khi gửi lên máy chủ. "
                "Mở tab 'Lịch sử nộp bài' để xem chi tiết hoặc gửi lại.",
                "warn",
                show_retry=True,
            )
        else:
            self._banner.setVisible(False)

    def _show_banner(self, text: str, tone: str, *, show_retry: bool) -> None:
        self._banner_label.setText(text)
        self._banner.setProperty("tone", tone)
        self._banner_retry_btn.setVisible(show_retry)
        self._banner.setVisible(True)
        self._repolish(self._banner)

    # ------------------------------------------------------------------ Drafts & editor

    def _load_local_drafts(self) -> None:
        try:
            loaded = self._drafts.load()
        except Exception as exc:
            self.statusBar().showMessage(f"Không thể đọc bản nháp cục bộ: {exc}", 8000)
            loaded = []
        self._local_drafts = {str(d["problem_id"]): dict(d) for d in loaded if isinstance(d, dict) and d.get("problem_id")}

    def _safe_get_stdin(self) -> str:
        try:
            val = self._run_panel.stdin()
            return str(val) if val is not None else ""
        except Exception:
            return ""

    def _safe_set_stdin(self, text: str) -> None:
        try:
            self._run_panel.set_stdin(text)
        except Exception:
            pass

    def _schedule_draft_save(self) -> None:
        if self._loading_editor or not self._current_pid or self._exiting:
            return
        self._draft_state_label.setText("Chưa lưu...")
        if not self._save_timer.isActive():
            self._save_timer.start()

    def _on_editor_changed(self) -> None:
        self._schedule_draft_save()

    def _on_language_changed(self) -> None:
        lang = self._current_language()
        self._editor.set_language(lang)
        self._schedule_draft_save()

    def _save_current_draft(self, *, mark_dirty: bool = True) -> dict[str, Any] | None:
        if not self._current_pid or self._exiting:
            return None
        pid = self._current_pid
        lang = self._current_language()
        source = self._editor.toPlainText()
        cursor = self._editor.textCursor().position()
        stdin_text = self._safe_get_stdin()

        prev = self._local_drafts.get(pid)
        if (
            prev is not None
            and prev.get("language") == lang
            and prev.get("source") == source
            and int(prev.get("cursor", 0) or 0) == cursor
            and str(prev.get("stdin", "")) == stdin_text
        ):
            self._draft_state_label.setText("Đã lưu cục bộ")
            return prev

        try:
            rev = int(self._drafts.save(pid, lang, source, cursor=cursor, stdin=stdin_text))
        except Exception as exc:
            self._draft_state_label.setText("Lỗi lưu cục bộ")
            self.statusBar().showMessage(f"Không lưu được bản nháp: {exc}", 8000)
            return None

        entry = {
            "problem_id": pid,
            "language": lang,
            "source": source,
            "revision": rev,
            "cursor": cursor,
            "stdin": stdin_text,
        }
        self._local_drafts[pid] = entry
        if mark_dirty:
            self._dirty_checkpoints[pid] = rev
        self._draft_state_label.setText(f"Đã lưu cục bộ (r{rev})")
        return entry

    def _manual_save_draft(self) -> None:
        entry = self._save_current_draft(mark_dirty=True)
        if entry is not None:
            self._dirty_checkpoints[entry["problem_id"]] = int(entry["revision"])
            self.statusBar().showMessage(f"Đã lưu nháp bài {entry['problem_id']} (r{entry['revision']}).", 3000)
            self._push_next_checkpoint()

    def _use_sample_input(self, sample_input: str) -> None:
        if not self._can_work():
            return
        self._safe_set_stdin(sample_input)
        self._bottom_tabs.setCurrentWidget(self._run_panel)
        self._schedule_draft_save()
        self.statusBar().showMessage("Đã nạp Input ví dụ vào khung chạy thử.", 3000)

    def _on_problem_selected(self, current: QListWidgetItem | None, previous: QListWidgetItem | None) -> None:
        if self._exiting:
            return
        if self._current_pid:
            self._save_timer.stop()
            if not self._save_current_draft(mark_dirty=True):
                self._problem_list.blockSignals(True)
                self._problem_list.setCurrentItem(previous)
                self._problem_list.blockSignals(False)
                return
            self._stop_run()
        if current is None:
            self._current_pid = None
            self._active_problem_label.setText("Chưa chọn bài")
            self._left_stack.setCurrentIndex(0)
            self._refresh_header_state()
            return
        pid = str(current.data(Qt.ItemDataRole.UserRole) or "")
        prob = self._problem_map.get(pid)
        if prob is None:
            return
        self._load_problem_into_ui(prob)
        self._push_next_checkpoint()

    def _load_problem_into_ui(self, prob: dict[str, Any], *, keep_editor_if_same: bool = False) -> None:
        pid = str(prob["id"])
        title = str(prob.get("title") or pid)
        self._current_pid = pid
        self._active_problem_label.setText(f"{pid} — {title}")
        self._active_problem_label.setToolTip(self._active_problem_label.text())
        self._statement_view.show_markdown(str(prob.get("statement_md", "")), hide_title=None)
        self._examples_page.set_tests(_normalize_tests(prob.get("tests")))
        self._left_stack.setCurrentIndex(1)

        if keep_editor_if_same:
            self._refresh_header_state()
            return

        draft = self._local_drafts.get(pid) or {}
        langs = prob.get("languages") or ["cpp", "python"]
        self._loading_editor = True
        try:
            self._set_language_options(list(langs), preferred=draft.get("language"))
            self._editor.setPlainText(str(draft.get("source", "")))
            cursor_pos = int(draft.get("cursor", 0) or 0)
            cur = self._editor.textCursor()
            cur.setPosition(max(0, min(cursor_pos, len(self._editor.toPlainText()))))
            self._editor.setTextCursor(cur)
            self._safe_set_stdin(str(draft.get("stdin", "")))
            rev = int(draft.get("revision", 0) or 0)
            self._draft_state_label.setText(f"Đã lưu cục bộ (r{rev})" if rev else "Chưa có nháp")
        finally:
            self._loading_editor = False
        self._refresh_header_state()

    def _populate_problems(self, problems: list[dict[str, Any]]) -> None:
        self._problems = [dict(p) for p in problems if isinstance(p, dict) and p.get("id")]
        self._problem_map = {str(p["id"]): p for p in self._problems}
        self._problem_count_label.setText(f"{len(self._problems)} bài")

        prev_pid = self._current_pid
        self._problem_list.blockSignals(True)
        self._problem_list.clear()
        select_row = 0 if self._problems else -1
        for idx, prob in enumerate(self._problems):
            pid = str(prob["id"])
            title = str(prob.get("title") or pid)
            item = QListWidgetItem(f"{idx + 1}. {title} ({pid})")
            item.setData(Qt.ItemDataRole.UserRole, pid)
            self._problem_list.addItem(item)
            if pid == prev_pid:
                select_row = idx
        self._problem_list.blockSignals(False)

        if select_row >= 0:
            self._problem_list.blockSignals(True)
            self._problem_list.setCurrentRow(select_row)
            self._problem_list.blockSignals(False)
            chosen_pid = str(self._problems[select_row]["id"])
            self._load_problem_into_ui(
                self._problem_map[chosen_pid],
                keep_editor_if_same=(chosen_pid == prev_pid),
            )
        else:
            self._left_stack.setCurrentIndex(0)
        self._refresh_problem_badges()

    def _refresh_problem_badges(self) -> None:
        counts: dict[str, int] = {}
        accepted: set[str] = set()
        for sub in self._server_history:
            pid = str(sub.get("problem_id", ""))
            if not pid:
                continue
            counts[pid] = counts.get(pid, 0) + 1
            if sub.get("status") == "accepted":
                accepted.add(pid)
        pending_pids: set[str] = set()
        try:
            for item in self._drafts.pending():
                pending_pids.add(str(item.get("problem_id", "")))
        except Exception:
            pass

        for idx in range(self._problem_list.count()):
            item = self._problem_list.item(idx)
            pid = str(item.data(Qt.ItemDataRole.UserRole) or "")
            prob = self._problem_map.get(pid)
            if not prob:
                continue
            title = str(prob.get("title") or pid)
            suffix = ""
            if pid in pending_pids:
                suffix = " · chờ gửi"
            elif pid in accepted:
                suffix = f" · đã nộp ({counts.get(pid, 0)})"
            elif counts.get(pid):
                suffix = f" · {counts[pid]} lần"
            item.setText(f"{idx + 1}. {title} ({pid}){suffix}")

    # ------------------------------------------------------------------ Run & Submit

    def _run_code(self) -> None:
        if not self._can_work():
            return
        self._save_current_draft(mark_dirty=True)
        self._bottom_tabs.setCurrentWidget(self._run_panel)
        try:
            self._run_panel.run(self._current_language(), self._editor.toPlainText())
        except Exception as exc:
            QMessageBox.warning(self, "Không thể chạy thử", f"Lỗi chạy thử mã nguồn:\n{exc}")

    def _stop_run(self) -> None:
        try:
            self._run_panel.stop()
        except Exception:
            pass

    def _submit_current(self) -> None:
        if not self._can_work():
            return
        source = self._editor.toPlainText()
        if not source.strip():
            QMessageBox.warning(self, "Mã nguồn trống", "Không thể nộp bài khi mã nguồn đang trống.")
            return
        if len(source.encode("utf-8")) > 512_000:
            QMessageBox.warning(self, "Mã nguồn quá lớn", "Bài nộp tối đa 512.000 byte. Bản nháp vẫn được giữ.")
            return

        self._save_timer.stop()
        self._save_current_draft(mark_dirty=True)
        lang = self._current_language()
        pid = self._current_pid
        try:
            sub_id = str(self._drafts.enqueue(pid, lang, source))
        except Exception as exc:
            QMessageBox.critical(self, "Lỗi hàng đợi", f"Không thể lưu bài nộp vào hàng đợi cục bộ:\n{exc}")
            return

        self._outbox_errors.pop(sub_id, None)
        self._rejected_outbox.discard(sub_id)
        self._bottom_tabs.setCurrentIndex(self._history_tab_index)
        self._refresh_history_table()
        self._refresh_problem_badges()
        self._refresh_header_state()
        self.statusBar().showMessage(f"Đã xếp bài nộp {sub_id[:8]} vào hàng đợi...", 4000)

        self._push_next_checkpoint()
        self._flush_outbox()

    def _retry_outbox_now(self) -> None:
        self._rejected_outbox.clear()
        self._outbox_errors.clear()
        self._flush_outbox()
        self._refresh_history_table()
        self._refresh_header_state()

    def _refresh_history_table(self) -> None:
        rows: list[dict[str, Any]] = []
        pending_items: list[dict[str, Any]] = []
        try:
            pending_items = list(self._drafts.pending())
        except Exception:
            pending_items = []
        pending_ids = {str(x.get("submission_id", "")) for x in pending_items}

        for item in pending_items:
            sid = str(item.get("submission_id", ""))
            err = self._outbox_errors.get(sid)
            rows.append(
                {
                    "received": 0,
                    "time_text": "Chờ gửi",
                    "problem_id": str(item.get("problem_id", "")),
                    "language": str(item.get("language", "")),
                    "status": "error" if err else "pending",
                    "score": None,
                    "verdict": err or ("Sẽ gửi khi có mạng" if not self._online else "Đang gửi lên máy chủ..."),
                    "submission_id": sid,
                }
            )

        for sub in sorted(
            self._server_history,
            key=lambda s: float(s.get("received", 0) or 0),
            reverse=True,
        ):
            sid = str(sub.get("submission_id", ""))
            if sid in pending_ids:
                continue
            rows.append(
                {
                    "received": float(sub.get("received", 0) or 0),
                    "time_text": _format_ts(sub.get("received")),
                    "problem_id": str(sub.get("problem_id", "")),
                    "language": str(sub.get("language", "")),
                    "status": str(sub.get("status", "")),
                    "score": sub.get("score"),
                    "verdict": str(sub.get("verdict") or ""),
                    "submission_id": sid,
                }
            )

        self._history_table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            status_key = row["status"]
            score = row["score"]
            score_text = "--" if score is None else f"{score:g}"
            sid_short = row["submission_id"][:10] if row["submission_id"] else ""
            values = [
                row["time_text"],
                row["problem_id"],
                _LANG_LABELS.get(row["language"], row["language"]),
                _SUB_STATUS_VI.get(status_key, status_key),
                score_text,
                row["verdict"],
                sid_short,
            ]
            for c, val in enumerate(values):
                cell = QTableWidgetItem(str(val))
                if c == 6 and row["submission_id"]:
                    cell.setToolTip(row["submission_id"])
                if c == 3:
                    p = _resolve_palette(self._current_theme)
                    if status_key == "accepted":
                        cell.setForeground(QColor(p["success"]))
                    elif status_key in ("pending", "late"):
                        cell.setForeground(QColor(p["warning"]))
                    elif status_key in ("rejected", "error"):
                        cell.setForeground(QColor(p["error"]))
                self._history_table.setItem(r, c, cell)

    # ------------------------------------------------------------------ Async network workers

    def _dispatch(self, key: str, func, on_ok, on_err=None) -> bool:
        if self._exiting or key in self._active_ops:
            return False
        self._active_ops.add(key)
        worker = _NetWorker(key, func)
        self._in_flight_workers.append(worker)

        def _cleanup_ref():
            self._active_ops.discard(key)
            if worker in self._in_flight_workers:
                self._in_flight_workers.remove(worker)

        def _ok(op_key: str, result: object) -> None:
            _cleanup_ref()
            if self._exiting:
                return
            on_ok(result)

        def _fail(op_key: str, exc: object) -> None:
            _cleanup_ref()
            if self._exiting:
                return
            if on_err is not None:
                on_err(exc)
            else:
                self._handle_net_error(op_key, exc)

        worker.signals.succeeded.connect(_ok)
        worker.signals.failed.connect(_fail)
        self._pool.start(worker)
        return True

    def _call_server(self, action: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
        return exam_net.call(self._host, self._port, self._pin, action, token=self._token, data=data or {})

    def _mark_online(self) -> None:
        was_offline = not self._online
        self._online = True
        if was_offline:
            self._needs_restore = True
            self.statusBar().showMessage("Đã kết nối lại máy chủ kỳ thi — đang đồng bộ...", 5000)
            self._rejected_outbox.clear()
            self._outbox_errors.clear()
            self._trigger_recovery()

    def _handle_net_error(self, op_key: str, exc: object) -> None:
        if isinstance(exc, PermissionError):
            if op_key == "state" and isinstance(exc, exam_net.SessionRevoked):
                self._auth_revoked = True
            else:
                self._online = False
            self.statusBar().showMessage(f"Lỗi xác thực ({op_key}): {exc}", 8000)
        elif isinstance(exc, OSError):
            self._online = False
            self.statusBar().showMessage(f"Mất kết nối máy chủ: {exc}", 5000)
        elif isinstance(exc, ValueError):
            self.statusBar().showMessage(str(exc), 6000)
        else:
            self.statusBar().showMessage(f"Lỗi không mong muốn ({op_key}): {exc}", 6000)
        self._refresh_header_state()

    def _initial_sync(self) -> None:
        # Restore a previously authenticated session even if the LAN is still down.
        saved = self._drafts.cached("clock")
        problems = self._drafts.cached("manifest")
        if saved and problems and not self._expired:
            self._online = False
            self._exam_status = saved["status"]
            elapsed = max(0, time.time() - saved["wall"], time.monotonic() - saved["mono"])
            self._server_remaining = max(0, saved["remaining"] - elapsed
                                         if self._exam_status == "running" else saved["remaining"])
            self._server_sync_mono = time.monotonic()
            self._manifest_loaded = True
            self._populate_problems(problems)
            self._refresh_header_state()
        self._poll_state()
        self._poll_restore()
        self._poll_history()
        self._flush_outbox()

    def _manual_sync(self) -> None:
        self._save_current_draft(mark_dirty=True)
        self._rejected_outbox.clear()
        self._outbox_errors.clear()
        self._needs_restore = True
        self._poll_state()
        self._poll_restore()
        if not self._manifest_loaded and self._exam_status != "waiting":
            self._poll_manifest()
        self._poll_history()
        self._push_next_checkpoint()
        self._flush_outbox()
        self.statusBar().showMessage("Đang đồng bộ với máy chủ kỳ thi...", 3000)

    def _trigger_recovery(self) -> None:
        if self._needs_restore:
            self._poll_restore()
        if not self._manifest_loaded and self._exam_status != "waiting":
            self._poll_manifest()
        self._poll_history()
        self._push_next_checkpoint()
        self._flush_outbox()

    def _on_tick(self) -> None:
        if self._exiting:
            return
        self._refresh_header_state()
        rem = self._display_remaining()
        if self._exam_status == "running" and rem is not None and rem <= 0:
            if not self._expired:
                self._save_current_draft()
                self._run_panel.stop()
                self._drafts.mark_expired(True)
                self._expired = True
            now = time.monotonic()
            if now - self._last_zero_poll_mono >= 2.0:
                self._last_zero_poll_mono = now
                self._poll_state()

    def _sync_tick(self) -> None:
        if self._exiting or self._auth_revoked:
            return
        self._push_next_checkpoint()
        self._flush_outbox()

    def _poll_state(self) -> None:
        if self._exiting or self._auth_revoked:
            return
        data = {"grade_version": self._grade_version}
        self._dispatch("state", lambda: self._call_server("state", data), self._on_state_ok)

    def _on_state_ok(self, res: dict[str, Any]) -> None:
        if not isinstance(res, dict):
            return
        server_exam_id = str(res.get("exam_id") or self._exam_id)
        if server_exam_id != self._exam_id:
            self._auth_revoked = True
            self._show_banner(
                f"Máy chủ đang chạy kỳ thi khác ({server_exam_id}). Dữ liệu cục bộ được giữ nguyên.",
                "error",
                show_retry=False,
            )
            return

        if "submissions" in res:
            self._on_history_ok(res)
        prev_status = self._exam_status
        self._exam_status = str(res.get("status") or self._exam_status)
        self._can_exit = bool(res.get("can_exit", False))
        try:
            self._server_remaining = float(res.get("remaining", 0))
            self._server_sync_mono = time.monotonic()
        except (TypeError, ValueError):
            pass

        self._mark_online()
        try:
            self._drafts.cache("clock", dict(status=self._exam_status, remaining=self._server_remaining,
                                             wall=time.time(), mono=self._server_sync_mono))
        except Exception as exc:
            self.statusBar().showMessage(f"Không lưu được đồng hồ thi: {exc}", 5000)
        if prev_status == "running" and self._exam_status != "running":
            self._save_current_draft()
            self._run_panel.stop()
        if self._expired and self._exam_status == "running" and self._server_remaining > 0:
            self._drafts.mark_expired(False)
            self._expired = False
        if prev_status != "running" and self._exam_status == "running":
            self._rejected_outbox.clear()
            self._outbox_errors.clear()

        if self._exam_status != "waiting" and not self._manifest_loaded:
            self._poll_manifest()
        if self._needs_restore:
            self._poll_restore()
        if self._exam_status == "waiting" and not self._problems:
            self._waiting_title.setText("Đang chờ giáo viên bắt đầu kỳ thi")
            self._left_stack.setCurrentIndex(0)

        self._refresh_header_state()

    def _poll_manifest(self) -> None:
        if self._exiting or self._auth_revoked:
            return

        def _err(exc: object) -> None:
            # Manifest returns ValueError before exam start — ignore quietly while waiting.
            if isinstance(exc, ValueError) and self._exam_status == "waiting":
                return
            self._handle_net_error("manifest", exc)

        self._dispatch("manifest", lambda: self._call_server("manifest", {}), self._on_manifest_ok, _err)

    def _on_manifest_ok(self, res: dict[str, Any]) -> None:
        if not isinstance(res, dict):
            return
        problems = res.get("problems")
        if isinstance(problems, list):
            try:
                self._drafts.cache("manifest", problems)
            except Exception as exc:
                self.statusBar().showMessage(f"Không lưu được đề ngoại tuyến: {exc}", 5000)
            self._manifest_loaded = True
            self._populate_problems(problems)
            self.statusBar().showMessage(f"Đã tải đề thi ({len(self._problems)} bài).", 4000)

    def _poll_restore(self) -> None:
        if self._exiting or self._auth_revoked:
            return
        self._dispatch("restore", lambda: self._call_server("restore", {}), self._on_restore_ok)

    def _on_restore_ok(self, res: dict[str, Any]) -> None:
        if not isinstance(res, dict):
            return
        self._needs_restore = False
        remote_drafts = res.get("drafts")
        if not isinstance(remote_drafts, list):
            return

        if self._save_timer.isActive() and self._current_pid:
            if not self._save_current_draft():
                return
        old_rev = int((self._local_drafts.get(self._current_pid or "") or {}).get("revision", 0) or 0)
        try:
            self._drafts.merge(remote_drafts)
        except Exception as exc:
            self.statusBar().showMessage(f"Lỗi gộp bản nháp từ máy chủ: {exc}", 6000)
            return

        self._load_local_drafts()
        if self._current_pid and self._current_pid in self._local_drafts:
            new_entry = self._local_drafts[self._current_pid]
            new_rev = int(new_entry.get("revision", 0) or 0)
            if new_rev > old_rev:
                self._loading_editor = True
                try:
                    prob = self._problem_map.get(self._current_pid)
                    langs = (prob.get("languages") if prob else None) or ["cpp", "python"]
                    self._set_language_options(list(langs), preferred=new_entry.get("language"))
                    self._editor.setPlainText(str(new_entry.get("source", "")))
                    self._draft_state_label.setText(f"Đã khôi phục (r{new_rev})")
                finally:
                    self._loading_editor = False
                self.statusBar().showMessage("Đã khôi phục bản nháp mới hơn từ máy chủ.", 4000)

    def _push_next_checkpoint(self) -> None:
        if self._exiting or self._auth_revoked or not self._dirty_checkpoints:
            return
        if "checkpoint" in self._active_ops:
            return
        pid, rev = next(iter(self._dirty_checkpoints.items()))
        entry = self._local_drafts.get(pid)
        if not entry:
            self._dirty_checkpoints.pop(pid, None)
            return
        payload = {
            "problem_id": pid,
            "language": str(entry.get("language", "cpp")),
            "source": str(entry.get("source", "")),
            "revision": int(entry.get("revision", rev)),
        }

        def _ok(_res: object) -> None:
            self._mark_online()
            if self._dirty_checkpoints.get(pid) == payload["revision"]:
                self._dirty_checkpoints.pop(pid, None)
            if pid == self._current_pid and pid not in self._dirty_checkpoints and not self._save_timer.isActive():
                self._draft_state_label.setText(f"Đã đồng bộ (r{payload['revision']})")

        def _err(exc: object) -> None:
            if isinstance(exc, ValueError):
                # Do not loop endlessly on invalid checkpoint payload; wait for next edit.
                if self._dirty_checkpoints.get(pid) == payload["revision"]:
                    self._dirty_checkpoints.pop(pid, None)
            self._handle_net_error("checkpoint", exc)

        self._dispatch("checkpoint", lambda: self._call_server("checkpoint", payload), _ok, _err)

    def _flush_outbox(self) -> None:
        if self._exiting or self._auth_revoked or "outbox" in self._active_ops:
            return
        try:
            pending = self._drafts.pending()
        except Exception as exc:
            self.statusBar().showMessage(f"Không đọc được hàng đợi nộp bài: {exc}", 6000)
            return

        target = None
        for item in pending:
            sid = str(item.get("submission_id", ""))
            if sid and sid not in self._rejected_outbox:
                target = dict(item)
                break
        if target is None:
            return

        sid = str(target["submission_id"])

        def _ok(receipt: object) -> None:
            self._mark_online()
            if isinstance(receipt, dict):
                try:
                    self._drafts.ack(receipt)
                except Exception as exc:
                    self.statusBar().showMessage(f"Không thể xác nhận biên nhận bài nộp: {exc}", 6000)
                self._outbox_errors.pop(sid, None)
                self._rejected_outbox.discard(sid)
                status_text = _SUB_STATUS_VI.get(str(receipt.get("status", "")), str(receipt.get("status", "")))
                self.statusBar().showMessage(f"Máy chủ đã phản hồi bài nộp {sid[:8]}: {status_text}", 5000)
            self._refresh_history_table()
            self._refresh_problem_badges()
            self._refresh_header_state()
            self._poll_history()
            # Continue draining remaining items in outbox.
            QTimer.singleShot(150, self, self._flush_outbox)

        def _err(exc: object) -> None:
            if isinstance(exc, ValueError):
                self._outbox_errors[sid] = str(exc)
                self._rejected_outbox.add(sid)
            self._handle_net_error("submit", exc)
            self._refresh_history_table()
            self._refresh_header_state()

        self._dispatch("outbox", lambda: self._call_server("submit", target), _ok, _err)

    def _poll_history(self) -> None:
        if self._exiting or self._auth_revoked:
            return
        version = self._grade_version

        def received(res):
            if version == self._grade_version:
                self._on_history_ok(res)

        self._dispatch("history", lambda: self._call_server("history", {}), received)

    def _on_history_ok(self, res: dict[str, Any]) -> None:
        if not isinstance(res, dict):
            return
        subs = res.get("submissions")
        if isinstance(subs, list):
            previous = {s["submission_id"]: (s.get("score"), s.get("verdict")) for s in self._server_history}
            self._grade_version = str(res.get("grade_version", ""))
            self._server_history = [dict(s) for s in subs if isinstance(s, dict)]
            for sub in self._server_history:
                grade = (sub.get("score"), sub.get("verdict"))
                if grade[0] is not None and previous.get(sub.get("submission_id")) != grade:
                    self.statusBar().showMessage(
                        f"{sub['problem_id']} · {grade[0]:g} điểm · {grade[1]} — Xem Lịch sử nộp bài", 8000)
                    break
            self._refresh_history_table()
            self._refresh_problem_badges()
            self._refresh_header_state()

    # ------------------------------------------------------------------ Locked exit & cleanup

    def _export_pending(self):
        if not self._may_leave():
            return
        destination, _ = QFileDialog.getSaveFileName(self, "Bàn giao bài chưa gửi", "pending.json", "JSON (*.json)")
        if not destination:
            return
        data = dict(exam_id=self._exam_id, sid=self._sid, pending=self._drafts.pending())
        encoded = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        out = QSaveFile(destination)
        if not out.open(QIODevice.WriteOnly) or out.write(encoded) != len(encoded) or not out.commit():
            QMessageBox.warning(self, "Không xuất được", out.errorString())
        else:
            QMessageBox.information(self, "Đã lưu bài chờ gửi", "Giao tệp này cho giáo viên để xét. Đây chưa phải biên nhận nộp bài.")

    def _on_exit_clicked(self) -> None:
        if not self._may_leave():
            QMessageBox.information(
                self,
                "Cửa sổ đang bị khóa",
                "Kỳ thi chưa kết thúc và giáo viên chưa mở quyền thoát.\n"
                "Bạn có thể nhấn 'Thu nhỏ' nếu cần tạm ẩn cửa sổ.",
            )
            return

        pending = self._pending_count()
        extra = f"\n\nCẢNH BÁO: Vẫn còn {pending} bài nộp chưa gửi xong trong hàng đợi!" if pending else ""
        ans = QMessageBox.question(
            self,
            "Xác nhận thoát kỳ thi",
            f"Bạn có chắc chắn muốn rời khỏi kỳ thi '{self._exam_title}'?{extra}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._request_exit()

    def _request_exit(self) -> None:
        if not self._may_leave():
            return
        self._save_timer.stop()
        if self._current_pid and not self._save_current_draft(mark_dirty=True):
            QMessageBox.warning(self, "Chưa lưu được", "Không thể lưu nháp. Hãy báo giám thị trước khi thoát.")
            return
        self._exit_btn.setEnabled(False)
        self.statusBar().showMessage("Đang xác nhận thoát với máy chủ kỳ thi...", 5000)

        def _ok(_res: object) -> None:
            self.retry_on_restart = not self._auth_revoked and bool(self._pending_count())
            if self.retry_on_restart:
                self._drafts.mark_expired(True)
            self._exit_verified = True
            self._cleanup_before_close()
            if not self._completed_emitted:
                self._completed_emitted = True
                self.completed.emit()
            self.close()

        def _err(exc: object) -> None:
            self._exit_btn.setEnabled(True)
            QMessageBox.warning(
                self,
                "Chưa thể thoát kỳ thi",
                f"Máy chủ chưa cho phép thoát hoặc mất kết nối:\n{exc}",
            )
            self._handle_net_error("exit", exc)

        if self._auth_revoked or (self._display_remaining() == 0 and
                                  (not self._online or self._exam_status == "finished")):
            QTimer.singleShot(0, self, lambda: _ok({}))
        else:
            self._dispatch("exit", lambda: self._call_server("exit", {}), _ok, _err)

    def _cleanup_before_close(self) -> None:
        if self._exiting:
            return
        self._exiting = True
        for timer in (self._tick_timer, self._state_timer, self._history_timer, self._sync_timer, self._save_timer):
            timer.stop()
        try:
            theme_events.changed.disconnect(self._on_global_theme_changed)
        except (TypeError, RuntimeError):
            pass
        try:
            self._run_panel.shutdown()
        except Exception:
            pass
        try:
            self._drafts.close()
        except Exception:
            pass
        # Drain bounded network calls before QObject destruction. On Windows a
        # refused connection can outlive a 1.5 s wait and deadlock Qt teardown.
        self._pool.clear()
        self._pool.waitForDone()

    def closeEvent(self, event) -> None:
        if self._exit_verified:
            self._cleanup_before_close()
            event.accept()
            return

        event.ignore()
        if self._may_leave():
            self._on_exit_clicked()
        else:
            self.statusBar().showMessage(
                "Cửa sổ thi đang bị khóa — chỉ thoát được khi giáo viên kết thúc hoặc mở thoát.",
                5000,
            )
            QMessageBox.information(
                self,
                "Không thể đóng cửa sổ",
                "Cửa sổ thi đang bị khóa cho đến khi giáo viên kết thúc hoặc cho phép thoát.\n"
                "Nhấn 'Thu nhỏ' nếu bạn cần tạm ẩn cửa sổ.",
            )
