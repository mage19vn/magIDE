"""Giao diện giáo viên (cục bộ) cho ca thi LAN MagIDE."""
from __future__ import annotations

import csv
import io
import os
import re
import socket
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import exam_content
from .exam_net import ExamServer
from .exam_store import ExamStore

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_ACTIVE_STATUSES = {"waiting", "running", "paused"}
_STATUS_LABELS = {
    "waiting": "Chờ bắt đầu",
    "running": "Đang diễn ra",
    "paused": "Tạm dừng",
    "finished": "Đã kết thúc",
}
_SUB_STATUS_LABELS = {
    "accepted": "Hợp lệ",
    "late": "Nộp muộn",
    "rejected": "Từ chối",
}
_HEADER_SID = {"sid", "mssv", "ma_sv", "masv", "id", "student_id", "ma thi sinh"}
_HEADER_NAME = {"name", "ho_ten", "hoten", "ten", "fullname", "full_name", "ho va ten"}


def _safe_id(value: str, label: str = "mã") -> str:
    text = str(value or "").strip()
    if not text or ".." in text or "/" in text or "\\" in text or not _SAFE_ID_RE.match(text):
        raise ValueError(f"{label.capitalize()} không hợp lệ: {text!r}")
    return text


def _atomic_write_bytes(dest: Path, data: bytes) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", suffix=".mgj", dir=str(dest.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, dest)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _format_remaining(seconds: Any) -> str:
    try:
        total = max(0, int(round(float(seconds))))
    except (TypeError, ValueError):
        return "--:--:--"
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def _format_time(ts: Any) -> str:
    try:
        val = float(ts or 0)
    except (TypeError, ValueError):
        return "—"
    if val <= 0:
        return "—"
    return time.strftime("%H:%M:%S", time.localtime(val))


def _format_last_seen(ts: Any) -> str:
    try:
        val = float(ts or 0)
    except (TypeError, ValueError):
        return "Chưa kết nối"
    if val <= 0:
        return "Chưa kết nối"
    delta = max(0, int(time.time() - val))
    if delta < 5:
        return "Vừa xong"
    if delta < 60:
        return f"{delta}s trước"
    if delta < 3600:
        return f"{delta // 60}p trước"
    return _format_time(val)


def _local_ips() -> list[str]:
    found: list[str] = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            addr = info[4][0]
            if addr and not addr.startswith("127.") and addr not in found:
                found.append(addr)
    except OSError:
        pass
    if "127.0.0.1" not in found:
        found.append("127.0.0.1")
    return found


def _parse_roster_text(text: str) -> dict[str, str]:
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    if not lines:
        raise ValueError("Danh sách thí sinh đang trống.")
    sample = lines[0]
    delimiter = ","
    for cand in ("\t", ";", ","):
        if cand in sample:
            delimiter = cand
            break
    reader = csv.reader(io.StringIO("\n".join(lines)), delimiter=delimiter)
    roster: dict[str, str] = {}
    for idx, row in enumerate(reader, start=1):
        if not row or all(not c.strip() for c in row):
            continue
        if len(row) < 2:
            raise ValueError(f"Dòng {idx} thiếu cột họ tên (định dạng: MSSV, Họ tên).")
        sid = row[0].strip()
        name = row[1].strip()
        if idx == 1 and sid.lower() in _HEADER_SID and name.lower() in _HEADER_NAME:
            continue
        if not sid or not name:
            raise ValueError(f"Dòng {idx} có MSSV hoặc họ tên trống.")
        if sid in roster:
            raise ValueError(f"Trùng MSSV '{sid}' ở dòng {idx}.")
        roster[sid] = name
    if not roster:
        raise ValueError("Không tìm thấy thí sinh hợp lệ trong danh sách.")
    return roster


def _load_theme_colors() -> dict[str, str]:
    try:
        from .theme_tokens import colors

        palette = colors()
        return {
            "bg": palette.get("bg", "#14161a"),
            "surface": palette.get("surface", "#1d2026"),
            "raised": palette.get("raised", "#252932"),
            "border": palette.get("border", "#313641"),
            "text": palette.get("text", "#e6e9ef"),
            "muted": palette.get("muted", "#949ba8"),
            "accent": palette.get("accent", "#3b82f6"),
            "danger": "#ef4444",
            "ok": "#22c55e",
            "warn": "#f59e0b",
        }
    except Exception:
        return {
            "bg": "#14161a",
            "surface": "#1d2026",
            "raised": "#252932",
            "border": "#313641",
            "text": "#e6e9ef",
            "muted": "#949ba8",
            "accent": "#3b82f6",
            "danger": "#ef4444",
            "ok": "#22c55e",
            "warn": "#f59e0b",
        }


class _AsyncBridge(QObject):
    finished = Signal(object, object)  # (tag, result)
    failed = Signal(object, object)    # (tag, exception)


class TeacherDialog(QDialog):
    """Bảng điều khiển giáo viên cho ca thi LAN cục bộ."""

    def __init__(self, root: Path | str, core: Any, tools: dict[str, Any] | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.core = core
        self.tools = dict(tools or {})
        self.store = ExamStore(self.root)
        self.server = ExamServer(self.store, self.root)

        self._closing = False
        self._server_port: int | None = None
        self._server_host: str = ""
        self._busy_tags: set[str] = set()
        self._judge_queue = []
        self._judge_total = 0
        self._judge_errors = []
        self._judge_stopped = False
        self._prepared_problems: list[dict[str, Any]] = []
        self._prepared_packages: dict[str, bytes] = {}
        self._codes: dict[str, str] = {}
        self._dashboard: dict[str, Any] = {}
        self._submissions: list[dict[str, Any]] = []
        self._submissions_by_id: dict[str, dict[str, Any]] = {}
        self._current_exam_id: str = ""

        self._bridge = _AsyncBridge(self)
        self._bridge.finished.connect(self._on_async_finished)
        self._bridge.failed.connect(self._on_async_failed)

        self.setObjectName("ExamTeacherDialog")
        self.setWindowTitle("MagIDE — Giáo viên quản lý ca thi LAN")
        area = self.screen().availableGeometry()
        self.resize(min(1060, area.width() - 24), min(700, area.height() - 48))
        self.setMinimumSize(min(860, self.width()), min(560, self.height()))

        self._palette = _load_theme_colors()
        self._build_ui()
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        for label in (self.lbl_exam_title, self.lbl_sub_meta, self.status_bar_label):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._apply_style()

        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self.refresh_data)
        self._timer.start()

        self.refresh_data(silent=True)
        if self._current_exam_id:
            self.tabs.setCurrentIndex(1)

    # ------------------------------------------------------------------ UI setup

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 10)
        outer.setSpacing(8)

        outer.addWidget(self._build_header())

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_setup_tab(), "Thiết lập ca thi")
        self.tabs.addTab(self._build_scoreboard_tab(), "Thí sinh && Bảng điểm")
        self.tabs.addTab(self._build_submissions_tab(), "Bài nộp && Chấm điểm")
        outer.addWidget(self.tabs, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.status_bar_label = QLabel("Sẵn sàng.")
        self.status_bar_label.setObjectName("MutedText")
        footer.addWidget(self.status_bar_label, 1)

        self.btn_export_sources = QPushButton("Mã nguồn ZIP")
        self.btn_export_sources.clicked.connect(self._export_sources)
        footer.addWidget(self.btn_export_sources)

        self.btn_export_scores = QPushButton("Xuất bảng điểm CSV")
        self.btn_export_scores.clicked.connect(self._export_scoreboard_csv)
        footer.addWidget(self.btn_export_scores)

        self.btn_export_subs = QPushButton("Xuất bài nộp CSV")
        self.btn_export_subs.clicked.connect(self._export_submissions_csv)
        footer.addWidget(self.btn_export_subs)

        self.btn_export_codes = QPushButton("Xuất mã thi CSV")
        self.btn_export_codes.clicked.connect(self._export_codes_csv)
        footer.addWidget(self.btn_export_codes)

        btn_refresh = QPushButton("Làm mới")
        btn_refresh.clicked.connect(lambda: self.refresh_data(silent=False))
        footer.addWidget(btn_refresh)
        outer.addLayout(footer)

    def _build_header(self) -> QFrame:
        card = QFrame()
        card.setObjectName("HeaderCard")
        grid = QGridLayout(card)
        grid.setContentsMargins(12, 8, 12, 8)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(4)

        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        self.lbl_exam_title = QLabel("Chưa có ca thi đang mở")
        self.lbl_exam_title.setObjectName("ExamTitle")
        title_row.addWidget(self.lbl_exam_title, 1)

        self.lbl_status_pill = QLabel("Chưa tạo")
        self.lbl_status_pill.setObjectName("StatusPill")
        title_row.addWidget(self.lbl_status_pill)
        grid.addLayout(title_row, 0, 0, 1, 2)

        self.lbl_remaining = QLabel("--:--:--")
        self.lbl_remaining.setObjectName("TimerLabel")
        self.lbl_remaining.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        grid.addWidget(self.lbl_remaining, 0, 2, 2, 1)

        info_row = QHBoxLayout()
        info_row.setSpacing(10)
        self.lbl_server_info = QLabel("Máy chủ LAN: Chưa chạy")
        self.lbl_server_info.setObjectName("MutedText")
        info_row.addWidget(self.lbl_server_info)

        self.btn_copy_conn = QPushButton("Chép kết nối")
        self.btn_copy_conn.setEnabled(False)
        self.btn_copy_conn.clicked.connect(self._copy_connection_info)
        info_row.addWidget(self.btn_copy_conn)

        self.btn_toggle_server = QPushButton("Bật máy chủ")
        self.btn_toggle_server.clicked.connect(self._toggle_server)
        info_row.addWidget(self.btn_toggle_server)

        info_row.addStretch(1)
        self.lbl_metrics = QLabel("Thí sinh: 0 · Bài nộp: 0")
        self.lbl_metrics.setObjectName("MutedText")
        info_row.addWidget(self.lbl_metrics)
        grid.addLayout(info_row, 1, 0, 1, 2)

        controls = QHBoxLayout()
        controls.setSpacing(6)
        self.btn_start = QPushButton("Bắt đầu")
        self.btn_start.setObjectName("PrimaryButton")
        self.btn_start.clicked.connect(lambda: self._control("start"))
        controls.addWidget(self.btn_start)

        self.btn_pause = QPushButton("Tạm dừng")
        self.btn_pause.clicked.connect(lambda: self._control("pause"))
        controls.addWidget(self.btn_pause)

        self.btn_resume = QPushButton("Tiếp tục")
        self.btn_resume.clicked.connect(lambda: self._control("resume"))
        controls.addWidget(self.btn_resume)

        self.spin_extend = QSpinBox()
        self.spin_extend.setRange(1, 240)
        self.spin_extend.setValue(10)
        self.spin_extend.setSuffix(" phút")
        self.spin_extend.setMinimumWidth(94)
        controls.addWidget(self.spin_extend)

        self.btn_extend = QPushButton("Gia hạn")
        self.btn_extend.clicked.connect(self._extend_exam)
        controls.addWidget(self.btn_extend)

        controls.addStretch(1)

        self.btn_finish = QPushButton("Kết thúc")
        self.btn_finish.setObjectName("DangerButton")
        self.btn_finish.clicked.connect(self._finish_exam)
        controls.addWidget(self.btn_finish)

        grid.addLayout(controls, 2, 0, 1, 3)
        return card

    def _build_setup_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        left = QGroupBox("1. Đề thi && Mạng LAN")
        lform = QFormLayout(left)
        lform.setContentsMargins(10, 12, 10, 10)
        lform.setSpacing(8)

        pkg_row = QHBoxLayout()
        self.edit_package_path = QLineEdit()
        self.edit_package_path.setPlaceholderText("Chọn .mgc, .mgj hoặc .json")
        self.edit_package_path.textChanged.connect(self._invalidate_package)
        pkg_row.addWidget(self.edit_package_path, 1)
        btn_browse = QPushButton("Chọn tệp...")
        btn_browse.clicked.connect(self._choose_package)
        pkg_row.addWidget(btn_browse)
        btn_sample = QPushButton("Đề mẫu")
        btn_sample.clicked.connect(self._load_sample_package)
        pkg_row.addWidget(btn_sample)
        lform.addRow("Gói đề:", pkg_row)

        self.btn_prepare = QPushButton("Nạp && Kiểm tra đề")
        self.btn_prepare.clicked.connect(self._prepare_package)
        lform.addRow("", self.btn_prepare)

        self.edit_title = QLineEdit()
        self.edit_title.setPlaceholderText("Tên ca thi...")
        lform.addRow("Tên ca thi:", self.edit_title)

        self.spin_minutes = QSpinBox()
        self.spin_minutes.setRange(1, 720)
        self.spin_minutes.setValue(90)
        self.spin_minutes.setSuffix(" phút")
        lform.addRow("Thời lượng:", self.spin_minutes)

        net_row = QHBoxLayout()
        self.edit_host = QLineEdit(_local_ips()[0])
        self.edit_host.setPlaceholderText("Địa chỉ IPv4 của máy giáo viên")
        net_row.addWidget(self.edit_host, 1)
        self.spin_port = QSpinBox()
        self.spin_port.setRange(0, 65535)
        self.spin_port.setValue(8443)
        self.spin_port.setToolTip("0 = tự chọn cổng trống")
        self.spin_port.setPrefix("Cổng: ")
        self.spin_port.setMinimumWidth(125)
        net_row.addWidget(self.spin_port)
        lform.addRow("Host/Port:", net_row)

        self.lbl_lan_hints = QLabel("IP gợi ý: " + ", ".join(_local_ips()))
        self.lbl_lan_hints.setObjectName("MutedText")
        self.lbl_lan_hints.setWordWrap(True)
        lform.addRow("", self.lbl_lan_hints)

        self.table_problems = QTableWidget(0, 3)
        self.table_problems.setHorizontalHeaderLabels(["Mã bài", "Tên bài", "Ngôn ngữ"])
        self.table_problems.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table_problems.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table_problems.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table_problems.verticalHeader().setVisible(False)
        self.table_problems.setMaximumHeight(160)
        lform.addRow("Bài thi:", self.table_problems)

        right = QGroupBox("2. Danh sách thí sinh (CSV)")
        rlayout = QVBoxLayout(right)
        rlayout.setContentsMargins(10, 12, 10, 10)
        rlayout.setSpacing(6)

        csv_bar = QHBoxLayout()
        btn_import_csv = QPushButton("Nhập CSV...")
        btn_import_csv.clicked.connect(self._import_roster_csv)
        csv_bar.addWidget(btn_import_csv)
        self.lbl_roster_count = QLabel("0 thí sinh")
        self.lbl_roster_count.setObjectName("MutedText")
        csv_bar.addWidget(self.lbl_roster_count)
        csv_bar.addStretch(1)
        rlayout.addLayout(csv_bar)

        self.edit_roster = QPlainTextEdit()
        self.edit_roster.setPlaceholderText("Mỗi dòng: MSSV, Họ tên\nVí dụ:\n22520001, Nguyễn Văn A\n22520002, Trần Thị B")
        self.edit_roster.textChanged.connect(self._update_roster_preview_count)
        rlayout.addWidget(self.edit_roster, 1)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 5)
        splitter.setStretchFactor(1, 4)
        layout.addWidget(splitter, 1)

        action_bar = QHBoxLayout()
        self.lbl_setup_hint = QLabel("Gói đề riêng tư (.mgj) sẽ được lưu an toàn dưới thư mục ca thi.")
        self.lbl_setup_hint.setObjectName("MutedText")
        action_bar.addWidget(self.lbl_setup_hint, 1)

        self.btn_create_exam = QPushButton("Tạo ca thi && Mở máy chủ")
        self.btn_create_exam.setObjectName("PrimaryButton")
        self.btn_create_exam.setMinimumHeight(34)
        self.btn_create_exam.clicked.connect(self._create_exam)
        action_bar.addWidget(self.btn_create_exam)
        layout.addLayout(action_bar)
        return widget

    def _build_scoreboard_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        bar = QHBoxLayout()
        self.edit_student_filter = QLineEdit()
        self.edit_student_filter.setPlaceholderText("Lọc theo MSSV hoặc họ tên...")
        self.edit_student_filter.textChanged.connect(self._render_scoreboard)
        bar.addWidget(self.edit_student_filter, 1)

        self.btn_reissue = QPushButton("Cấp lại mã")
        self.btn_reissue.clicked.connect(self._reissue_selected)
        bar.addWidget(self.btn_reissue)

        self.btn_release = QPushButton("Cho phép thoát")
        self.btn_release.clicked.connect(self._release_selected)
        bar.addWidget(self.btn_release)

        self.btn_show_codes = QPushButton("Xem mã thi")
        self.btn_show_codes.clicked.connect(self._show_codes_dialog)
        bar.addWidget(self.btn_show_codes)
        layout.addLayout(bar)

        self.table_students = QTableWidget(0, 5)
        self.table_students.setHorizontalHeaderLabels(
            ["MSSV", "Họ tên", "Hoạt động gần nhất", "Số bài nộp", "Điểm"]
        )
        hdr = self.table_students.horizontalHeader()
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table_students.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table_students.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table_students.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table_students.verticalHeader().setVisible(False)
        self.table_students.setSortingEnabled(True)
        layout.addWidget(self.table_students, 1)
        return widget

    def _build_submissions_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        filter_row = QHBoxLayout()
        self.edit_sub_filter = QLineEdit()
        self.edit_sub_filter.setPlaceholderText("Lọc MSSV, mã bài, nhận xét...")
        self.edit_sub_filter.textChanged.connect(self._render_submissions)
        filter_row.addWidget(self.edit_sub_filter, 1)

        self.combo_sub_problem = QComboBox()
        self.combo_sub_problem.setMaximumWidth(300)
        self.combo_sub_problem.addItem("Tất cả bài", "")
        self.combo_sub_problem.currentIndexChanged.connect(self._render_submissions)
        filter_row.addWidget(self.combo_sub_problem)

        self.combo_sub_status = QComboBox()
        self.combo_sub_status.addItem("Tất cả trạng thái", "")
        for key, label in _SUB_STATUS_LABELS.items():
            self.combo_sub_status.addItem(label, key)
        self.combo_sub_status.currentIndexChanged.connect(self._render_submissions)
        filter_row.addWidget(self.combo_sub_status)
        self.btn_judge_all = QPushButton("Chấm tất cả")
        self.btn_judge_all.setToolTip("Chấm mọi bài hợp lệ chưa có điểm trong ca, kể cả bài ngoài bộ lọc.")
        self.btn_judge_all.clicked.connect(self._judge_all)
        filter_row.addWidget(self.btn_judge_all)
        layout.addLayout(filter_row)

        splitter = QSplitter(Qt.Orientation.Vertical)

        self.table_subs = QTableWidget(0, 8)
        self.table_subs.setHorizontalHeaderLabels(
            ["Mã nộp", "MSSV", "Bài", "Ngôn ngữ", "Lúc nộp", "Trạng thái", "Điểm", "Kết quả"]
        )
        shdr = self.table_subs.horizontalHeader()
        shdr.setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        self.table_subs.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table_subs.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table_subs.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table_subs.verticalHeader().setVisible(False)
        self.table_subs.itemSelectionChanged.connect(self._on_submission_selected)
        splitter.addWidget(self.table_subs)

        detail = QFrame()
        detail.setObjectName("DetailCard")
        dlayout = QVBoxLayout(detail)
        dlayout.setContentsMargins(8, 8, 8, 8)
        dlayout.setSpacing(6)

        self.lbl_sub_meta = QLabel("Chọn một bài nộp để xem mã nguồn và chấm điểm.")
        self.lbl_sub_meta.setObjectName("MutedText")
        dlayout.addWidget(self.lbl_sub_meta)

        self.edit_source_view = QPlainTextEdit()
        self.edit_source_view.setReadOnly(True)
        mono = QFont("Consolas")
        mono.setStyleHint(QFont.StyleHint.Monospace)
        mono.setPointSize(10)
        self.edit_source_view.setFont(mono)
        dlayout.addWidget(self.edit_source_view, 1)

        grade_row = QHBoxLayout()
        grade_row.setSpacing(6)

        grade_row.addWidget(QLabel("Điểm:"))
        self.spin_score = QDoubleSpinBox()
        self.spin_score.setRange(0.0, 100.0)
        self.spin_score.setDecimals(2)
        self.spin_score.setSingleStep(5.0)
        self.spin_score.setMinimumWidth(90)
        grade_row.addWidget(self.spin_score)

        self.edit_verdict = QLineEdit()
        self.edit_verdict.setPlaceholderText("Kết quả / nhận xét (vd: AC, WA, Điểm tay)...")
        grade_row.addWidget(self.edit_verdict, 1)

        self.btn_save_grade = QPushButton("Lưu điểm")
        self.btn_save_grade.setObjectName("PrimaryButton")
        self.btn_save_grade.clicked.connect(self._save_manual_grade)
        grade_row.addWidget(self.btn_save_grade)

        self.btn_run_judge = QPushButton("Chấm thực (Rust)")
        self.btn_run_judge.clicked.connect(self._run_real_judge)
        grade_row.addWidget(self.btn_run_judge)

        self.btn_accept_sub = QPushButton("Chấp nhận")
        self.btn_accept_sub.clicked.connect(lambda: self._review_selected(True))
        grade_row.addWidget(self.btn_accept_sub)

        self.btn_reject_sub = QPushButton("Từ chối")
        self.btn_reject_sub.setObjectName("DangerButton")
        self.btn_reject_sub.clicked.connect(lambda: self._review_selected(False))
        grade_row.addWidget(self.btn_reject_sub)

        dlayout.addLayout(grade_row)
        splitter.addWidget(detail)
        splitter.setStretchFactor(0, 5)
        splitter.setStretchFactor(1, 4)
        layout.addWidget(splitter, 1)
        return widget

    def _apply_style(self) -> None:
        c = self._palette
        self.setStyleSheet(
            f"""
            QDialog#ExamTeacherDialog {{
                background: {c['bg']};
                color: {c['text']};
            }}
            QFrame#HeaderCard, QFrame#DetailCard {{
                background: {c['surface']};
                border: 1px solid {c['border']};
                border-radius: 6px;
            }}
            QLabel#ExamTitle {{
                font-size: 15px;
                font-weight: 700;
                color: {c['text']};
            }}
            QLabel#TimerLabel {{
                font-size: 20px;
                font-weight: 700;
                font-family: Consolas, monospace;
                color: {c['text']};
                padding: 0 4px;
            }}
            QLabel#StatusPill {{
                background: {c['raised']};
                border: 1px solid {c['border']};
                border-radius: 10px;
                padding: 2px 9px;
                font-size: 11px;
                font-weight: 600;
            }}
            QLabel#MutedText {{
                color: {c['muted']};
                font-size: 12px;
            }}
            QPushButton#PrimaryButton {{
                background: {c['accent']};
                color: #ffffff;
                border: 1px solid {c['accent']};
                border-radius: 4px;
                padding: 4px 12px;
                font-weight: 600;
            }}
            QPushButton#PrimaryButton:disabled {{
                background: {c['raised']};
                color: {c['muted']};
                border-color: {c['border']};
            }}
            QPushButton#DangerButton {{
                border: 1px solid {c['danger']};
                color: {c['danger']};
                border-radius: 4px;
                padding: 4px 10px;
            }}
            """
        )

    # ------------------------------------------------------------------ Async helper

    def _run_async(self, tag: str, fn: Callable[[], Any]) -> bool:
        if tag in self._busy_tags:
            return False
        self._busy_tags.add(tag)

        def worker() -> None:
            try:
                result = fn()
            except Exception as exc:
                if not self._closing:
                    try:
                        self._bridge.failed.emit(tag, exc)
                    except RuntimeError:
                        pass
            else:
                if not self._closing:
                    try:
                        self._bridge.finished.emit(tag, result)
                    except RuntimeError:
                        pass

        threading.Thread(target=worker, daemon=True, name=f"exam-teacher-{tag}").start()
        return True

    def _on_async_finished(self, tag: str, result: Any) -> None:
        self._busy_tags.discard(tag)
        if self._closing:
            return
        if tag == "prepare":
            self._handle_prepare_done(result)
        elif tag.startswith("judge:"):
            self._finish_judge(tag.split(":", 1)[1], result)

    def _on_async_failed(self, tag: str, exc: Exception) -> None:
        self._busy_tags.discard(tag)
        if self._closing:
            return
        if tag == "prepare":
            self.btn_prepare.setEnabled(True)
            self._set_status(f"Lỗi nạp đề: {exc}", error=True)
            QMessageBox.warning(self, "Lỗi nạp đề", str(exc))
        elif tag.startswith("judge:"):
            self._finish_judge(tag.split(":", 1)[1], error=exc)

    # ------------------------------------------------------------------ Helpers

    def _set_status(self, message: str, error: bool = False) -> None:
        color = self._palette["danger"] if error else self._palette["muted"]
        self.status_bar_label.setStyleSheet(f"color: {color}; font-size: 12px;")
        self.status_bar_label.setText(message)
        self.status_bar_label.setToolTip(message)

    def _server_running(self) -> bool:
        return self._server_port is not None

    def _update_server_label(self) -> None:
        self.edit_host.setEnabled(self._server_port is None)
        self.spin_port.setEnabled(self._server_port is None)
        if self._server_port is None:
            self.lbl_server_info.setText("Máy chủ LAN: Chưa chạy")
            self.btn_toggle_server.setText("Bật máy chủ")
            self.btn_copy_conn.setEnabled(False)
            return
        pin = getattr(self.server, "pin", "") or ""
        short_pin = (pin[:12] + "…") if len(pin) > 12 else pin
        host_hint = self._server_host if self._server_host not in ("", "0.0.0.0") else (_local_ips()[0])
        self.lbl_server_info.setText(f"LAN: {host_hint}:{self._server_port} · PIN: {short_pin}")
        self.lbl_server_info.setToolTip(pin)
        self.btn_toggle_server.setText("Dừng máy chủ")
        self.btn_copy_conn.setEnabled(True)

    def _start_server(self) -> None:
        host = self.edit_host.text().strip()
        if not host:
            raise ValueError("Chọn địa chỉ IPv4 của máy giáo viên.")
        port = int(self.spin_port.value())
        actual_port = self.server.start(host, port)
        self._server_host = host
        self._server_port = int(actual_port)
        self._update_server_label()
        self._set_status(f"Đã bật máy chủ LAN tại {host}:{self._server_port}.")

    def _stop_server(self) -> None:
        try:
            self.server.stop()
        except Exception:
            pass
        self._server_port = None
        self._server_host = ""
        self._update_server_label()

    def _toggle_server(self) -> None:
        if self._server_running():
            if self._dashboard.get("status") in _ACTIVE_STATUSES and QMessageBox.question(
                self, "Dừng máy chủ", "Các máy đang thi sẽ mất kết nối. Dừng máy chủ?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            ) != QMessageBox.Yes:
                return
            self._stop_server()
            self._render_header()
            self._set_status("Đã dừng máy chủ LAN.")
            return
        try:
            self._start_server()
            self._render_header()
        except Exception as exc:
            self._set_status(f"Không thể bật máy chủ: {exc}", error=True)
            QMessageBox.critical(self, "Lỗi máy chủ LAN", str(exc))

    def _copy_connection_info(self) -> None:
        if self._server_port is None:
            return
        hosts = _local_ips() if self._server_host in ("", "0.0.0.0") else [self._server_host]
        pin = getattr(self.server, "pin", "") or ""
        text = f"{hosts[0]}:{self._server_port}#{pin}"
        QGuiApplication.clipboard().setText(text)
        self._set_status("Đã sao chép thông tin kết nối LAN vào bộ nhớ tạm.")

    def _save_private_packages(self, exam_id: str, packages: dict[str, bytes]) -> None:
        safe_exam = _safe_id(exam_id, "mã ca thi")
        root_resolved = self.root.resolve()
        exam_dir = (self.root / safe_exam).resolve()
        if not exam_dir.is_relative_to(root_resolved):
            raise ValueError("Thư mục ca thi không hợp lệ.")
        exam_dir.mkdir(parents=True, exist_ok=True)
        for problem_id, blob in packages.items():
            safe_pid = _safe_id(problem_id, "mã bài")
            if not isinstance(blob, (bytes, bytearray)):
                raise ValueError(f"Gói đề '{safe_pid}' không hợp lệ.")
            dest = (exam_dir / f"{safe_pid}.mgj").resolve()
            if dest.parent != exam_dir:
                raise ValueError(f"Đường dẫn lưu gói đề '{safe_pid}' không hợp lệ.")
            _atomic_write_bytes(dest, bytes(blob))

    def _load_private_package(self, exam_id: str, problem_id: str) -> bytes:
        safe_exam = _safe_id(exam_id, "mã ca thi")
        safe_pid = _safe_id(problem_id, "mã bài")
        exam_dir = (self.root / safe_exam).resolve()
        root_resolved = self.root.resolve()
        if not exam_dir.is_relative_to(root_resolved):
            raise ValueError("Thư mục ca thi không hợp lệ.")
        path = (exam_dir / f"{safe_pid}.mgj").resolve()
        if path.parent != exam_dir or not path.is_file():
            raise ValueError(f"Không tìm thấy gói đề riêng tư cho bài '{safe_pid}'.")
        return path.read_bytes()

    # ------------------------------------------------------------------ Setup actions

    def _choose_package(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Chọn gói đề thi",
            self.edit_package_path.text().strip() or str(self.root),
            "Gói đề thi (*.mgc *.mgj *.json);;Tất cả tệp (*.*)",
        )
        if path:
            self.edit_package_path.setText(path)
            self._prepare_package()

    def _load_sample_package(self) -> None:
        try:
            sample = Path(exam_content.sample_path())
        except Exception as exc:
            QMessageBox.warning(self, "Lỗi đề mẫu", f"Không thể tạo/mở đề mẫu: {exc}")
            return
        self.edit_package_path.setText(str(sample))
        self._prepare_package()

    def _invalidate_package(self) -> None:
        self._prepared_problems.clear()
        self._prepared_packages.clear()
        self.table_problems.setRowCount(0)

    def _prepare_package(self) -> None:
        if "prepare" in self._busy_tags:
            return
        self._invalidate_package()
        raw = self.edit_package_path.text().strip()
        if not raw:
            QMessageBox.information(self, "Thiếu đường dẫn", "Vui lòng chọn gói đề hoặc bấm 'Đề mẫu'.")
            return
        pkg_path = Path(raw)
        if not pkg_path.exists():
            QMessageBox.warning(self, "Không tìm thấy tệp", f"Đường dẫn không tồn tại:\n{pkg_path}")
            return
        self.btn_prepare.setEnabled(False)
        self._loading_path = raw
        self._set_status("Đang nạp và kiểm tra gói đề...")
        self._run_async("prepare", lambda: exam_content.prepare(pkg_path, self.core))

    def _handle_prepare_done(self, result: Any) -> None:
        self.btn_prepare.setEnabled(True)
        if self.edit_package_path.text().strip() != self._loading_path:
            self._set_status("Đường dẫn đã đổi. Bấm Nạp để kiểm tra lại.")
            return
        try:
            title, seconds, problems, packages = result
            if not isinstance(problems, list) or not isinstance(packages, dict) or not problems:
                raise ValueError("Gói đề không chứa bài thi hợp lệ.")
            for prob in problems:
                pid = _safe_id(str(prob.get("id", "")), "mã bài")
                if pid not in packages:
                    raise ValueError(f"Thiếu gói chấm riêng tư cho bài '{pid}'.")
            if len({p["id"].casefold() for p in problems}) != len(problems):
                raise ValueError("Các mã bài trùng nhau khi lưu trên Windows.")
            self._prepared_problems = list(problems)
            self._prepared_packages = dict(packages)
        except Exception as exc:
            self._prepared_problems = []
            self._prepared_packages = {}
            self._set_status(f"Gói đề không hợp lệ: {exc}", error=True)
            QMessageBox.warning(self, "Gói đề không hợp lệ", str(exc))
            return

        if title:
            self.edit_title.setText(str(title))
        if seconds:
            self.spin_minutes.setValue(max(1, int(round(float(seconds) / 60.0))))

        self.table_problems.setRowCount(len(self._prepared_problems))
        for row, prob in enumerate(self._prepared_problems):
            langs = ", ".join(str(x) for x in (prob.get("languages") or []))
            self.table_problems.setItem(row, 0, QTableWidgetItem(str(prob.get("id", ""))))
            self.table_problems.setItem(row, 1, QTableWidgetItem(str(prob.get("title", ""))))
            self.table_problems.setItem(row, 2, QTableWidgetItem(langs))
        self._set_status(f"Đã nạp {len(self._prepared_problems)} bài thi. Sẵn sàng tạo ca thi.")

    def _import_roster_csv(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Nhập danh sách thí sinh CSV",
            str(self.root),
            "CSV/Text (*.csv *.tsv *.txt);;Tất cả tệp (*.*)",
        )
        if not path:
            return
        try:
            content = Path(path).read_text(encoding="utf-8-sig")
            roster = _parse_roster_text(content)
        except Exception as exc:
            QMessageBox.warning(self, "Lỗi đọc danh sách CSV", str(exc))
            return
        self.edit_roster.setPlainText("\n".join(f"{sid}, {name}" for sid, name in roster.items()))
        self._set_status(f"Đã nhập {len(roster)} thí sinh từ {Path(path).name}.")

    def _update_roster_preview_count(self) -> None:
        text = self.edit_roster.toPlainText().strip()
        if not text:
            self.lbl_roster_count.setText("0 thí sinh")
            return
        try:
            roster = _parse_roster_text(text)
            self.lbl_roster_count.setText(f"{len(roster)} thí sinh hợp lệ")
        except ValueError as exc:
            self.lbl_roster_count.setText(f"Chưa hợp lệ: {exc}")

    def _create_exam(self) -> None:
        if not self._prepared_problems or not self._prepared_packages:
            QMessageBox.warning(self, "Chưa có đề thi", "Vui lòng nạp gói đề hợp lệ trước khi tạo ca thi.")
            return
        title = self.edit_title.text().strip()
        if not title:
            QMessageBox.warning(self, "Thiếu tên ca thi", "Vui lòng nhập tên ca thi.")
            return
        try:
            roster = _parse_roster_text(self.edit_roster.toPlainText())
        except ValueError as exc:
            QMessageBox.warning(self, "Danh sách thí sinh lỗi", str(exc))
            return

        if self._dashboard.get("status") in _ACTIVE_STATUSES:
            QMessageBox.warning(self, "Ca thi đang mở", "Hãy kết thúc ca hiện tại và xuất bài trước khi tạo ca mới.")
            return

        seconds = int(self.spin_minutes.value()) * 60
        try:
            if not self._server_running():
                self._start_server()
            codes = self.store.create(
                title, seconds, self._prepared_problems, roster,
                save_packages=lambda eid: self._save_private_packages(eid, self._prepared_packages),
            )
            self._codes = dict(codes or {})
        except Exception as exc:
            self._set_status(f"Không thể tạo ca thi: {exc}", error=True)
            QMessageBox.critical(self, "Lỗi tạo ca thi", str(exc))
            return

        self.refresh_data(silent=True)
        self.tabs.setCurrentIndex(1)
        self._set_status(f"Đã tạo ca thi cho {len(roster)} thí sinh. Bấm Xem mã thi để phát mã riêng.")

    # ------------------------------------------------------------------ Admin controls

    def _control(self, action: str, sid: str = "", seconds: int = 0) -> Any:
        try:
            res = self.store.control(action, sid=sid, seconds=seconds)
        except Exception as exc:
            self._set_status(f"Lỗi điều khiển ({action}): {exc}", error=True)
            QMessageBox.warning(self, "Không thể thực hiện", str(exc))
            return None
        self.refresh_data(silent=True)
        return res

    def _extend_exam(self) -> None:
        secs = int(self.spin_extend.value()) * 60
        if self._control("extend", seconds=secs) is not None:
            self._set_status(f"Đã gia hạn thêm {self.spin_extend.value()} phút.")

    def _finish_exam(self) -> None:
        answer = QMessageBox.question(
            self,
            "Kết thúc ca thi",
            "Bạn chắc chắn muốn kết thúc ca thi ngay bây giờ? Thí sinh sẽ không thể nộp bài hợp lệ nữa.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        if self._control("finish") is not None:
            self._set_status("Đã kết thúc ca thi.")

    def _selected_student_sid(self) -> str:
        row = self.table_students.currentRow()
        if row < 0:
            return ""
        item = self.table_students.item(row, 0)
        return item.text().strip() if item else ""

    def _release_selected(self):
        sid = self._selected_student_sid()
        if not sid:
            QMessageBox.information(self, "Chọn thí sinh", "Hãy chọn thí sinh được phép thoát.")
            return
        if QMessageBox.question(self, "Cho phép thoát", f"Cho phép {sid} rời ca thi?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            if self._control("release", sid=sid) is not None:
                self._set_status(f"Đã cho phép {sid} thoát.")

    def _reissue_selected(self) -> None:
        sid = self._selected_student_sid()
        if not sid:
            QMessageBox.information(self, "Chưa chọn thí sinh", "Hãy chọn một thí sinh trong bảng điểm.")
            return
        if QMessageBox.question(self, "Cấp lại mã", f"Thu hồi phiên hiện tại của {sid} và cấp mã mới?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        new_code = self._control("reissue", sid=sid)
        if new_code is None:
            return
        code_text = str(new_code)
        self._codes[sid] = code_text
        self._render_scoreboard()
        QInputDialog.getText(
            self,
            "Mã vào thi mới",
            f"Mã cũ của {sid} đã bị thu hồi. Mã mới (sao chép gửi thí sinh):",
            text=code_text,
        )
        self._set_status(f"Đã cấp lại mã vào thi cho {sid}.")

    def _show_codes_dialog(self) -> None:
        if not self._codes:
            QMessageBox.information(
                self,
                "Không có mã trong phiên",
                "Chưa có mã một lần nào được giữ trong phiên hiện tại. Hãy chọn thí sinh và bấm 'Cấp lại mã' nếu cần.",
            )
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Mã vào thi một lần")
        dlg.resize(460, 400)
        v = QVBoxLayout(dlg)
        info = QLabel("Gửi mã riêng cho từng thí sinh. Mã không được lưu lại dạng rõ sau khi đóng cửa sổ.")
        info.setWordWrap(True)
        v.addWidget(info)

        roster_names = {str(s.get("sid")): str(s.get("name", "")) for s in self._dashboard.get("students", [])}
        text = QPlainTextEdit()
        text.setReadOnly(True)
        lines = ["MSSV,Họ tên,Mã vào thi"]
        for sid, code in self._codes.items():
            lines.append(f"{sid},{roster_names.get(sid, '')},{code}")
        text.setPlainText("\n".join(lines))
        v.addWidget(text, 1)

        btns = QHBoxLayout()
        btn_copy = QPushButton("Sao chép tất cả")
        btn_copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(text.toPlainText()))
        btns.addWidget(btn_copy)
        btn_csv = QPushButton("Xuất CSV...")
        btn_csv.clicked.connect(self._export_codes_csv)
        btns.addWidget(btn_csv)
        btns.addStretch(1)
        btn_close = QPushButton("Đóng")
        btn_close.clicked.connect(dlg.accept)
        btns.addWidget(btn_close)
        v.addLayout(btns)
        dlg.exec()

    # ------------------------------------------------------------------ Refresh & Render

    def refresh_data(self, silent: bool = False) -> None:
        try:
            dash = self.store.dashboard()
            subs = self.store.submissions()
        except ValueError:
            self._dashboard = {}
            self._submissions = []
            self._submissions_by_id = {}
            self._current_exam_id = ""
            self._render_header()
            self._render_scoreboard()
            self._render_submissions()
            return
        except Exception as exc:
            if not silent:
                self._set_status(f"Lỗi làm mới dữ liệu: {exc}", error=True)
            return

        self._dashboard = dict(dash or {})
        self._current_exam_id = str(self._dashboard.get("exam_id", ""))
        self._submissions = list(subs or [])
        self._submissions_by_id = {str(s.get("submission_id", "")): s for s in self._submissions}

        self._sync_problem_filter()
        self._render_header()
        self._render_scoreboard()
        self._render_submissions()

    def _sync_problem_filter(self) -> None:
        current = self.combo_sub_problem.currentData()
        problems = self._dashboard.get("problems") or []
        ids = [str(p.get("id", "")) for p in problems]
        existing = [self.combo_sub_problem.itemData(i) for i in range(1, self.combo_sub_problem.count())]
        if ids == existing:
            return
        self.combo_sub_problem.blockSignals(True)
        self.combo_sub_problem.clear()
        self.combo_sub_problem.addItem("Tất cả bài", "")
        for p in problems:
            pid = str(p.get("id", ""))
            ptitle = str(p.get("title", pid))
            self.combo_sub_problem.addItem(f"{pid} — {ptitle}", pid)
        idx = self.combo_sub_problem.findData(current)
        if idx >= 0:
            self.combo_sub_problem.setCurrentIndex(idx)
        self.combo_sub_problem.blockSignals(False)

    def _render_header(self) -> None:
        dash = self._dashboard
        has_exam = bool(dash.get("exam_id"))
        status = str(dash.get("status", ""))
        c = self._palette

        if not has_exam:
            self.lbl_exam_title.setText("Chưa có ca thi đang mở")
            self.lbl_status_pill.setText("Chưa tạo")
            self.lbl_status_pill.setStyleSheet("")
            self.lbl_remaining.setText("--:--:--")
            self.lbl_metrics.setText("Thí sinh: 0 · Bài nộp: 0")
        else:
            self.lbl_exam_title.setText(str(dash.get("title", "Ca thi LAN")))
            self.lbl_status_pill.setText(_STATUS_LABELS.get(status, status))
            pill_color = {
                "waiting": c["warn"],
                "running": c["ok"],
                "paused": c["warn"],
                "finished": c["muted"],
            }.get(status, c["muted"])
            self.lbl_status_pill.setStyleSheet(
                f"color: {pill_color}; border: 1px solid {pill_color}; border-radius: 10px; "
                f"padding: 2px 9px; font-size: 11px; font-weight: 600;"
            )
            self.lbl_remaining.setText(_format_remaining(dash.get("remaining")))
            students = dash.get("students") or []
            online = sum(1 for s in students if float(s.get("last_seen") or 0) > 0 and time.time() - float(s["last_seen"]) < 30)
            self.lbl_metrics.setText(f"Thí sinh: {online}/{len(students)} trực tuyến · Bài nộp: {len(self._submissions)}")

        self.btn_start.setEnabled(has_exam and status == "waiting" and self._server_running())
        self.btn_pause.setEnabled(has_exam and status == "running")
        self.btn_resume.setEnabled(has_exam and status == "paused")
        self.btn_extend.setEnabled(has_exam and status in _ACTIVE_STATUSES)
        self.btn_release.setEnabled(status in _ACTIVE_STATUSES)
        self.btn_finish.setEnabled(has_exam and status in _ACTIVE_STATUSES)
        self.btn_reissue.setEnabled(status in _ACTIVE_STATUSES)
        self.btn_export_scores.setEnabled(has_exam)
        self.btn_export_subs.setEnabled(bool(self._submissions))
        self.btn_export_sources.setEnabled(bool(self._submissions))
        self.btn_export_codes.setEnabled(bool(self._codes))
        self._update_server_label()

    def _render_scoreboard(self) -> None:
        query = self.edit_student_filter.text().strip().lower()
        students = self._dashboard.get("students") or []
        selected_sid = self._selected_student_sid()

        filtered = []
        for s in students:
            sid = str(s.get("sid", ""))
            name = str(s.get("name", ""))
            if query and query not in sid.lower() and query not in name.lower():
                continue
            filtered.append(s)

        self.table_students.setSortingEnabled(False)
        self.table_students.setRowCount(len(filtered))
        restore_row = -1
        for row, s in enumerate(filtered):
            sid = str(s.get("sid", ""))
            if sid == selected_sid:
                restore_row = row
            score_val = s.get("score")
            score_text = "—" if score_val is None else f"{float(score_val):.2f}"
            last_seen = float(s.get("last_seen") or 0)
            seen_item = QTableWidgetItem(_format_last_seen(last_seen))
            if last_seen > 0 and time.time() - last_seen < 30:
                seen_item.setForeground(QColor(self._palette["ok"]))

            self.table_students.setItem(row, 0, QTableWidgetItem(sid))
            self.table_students.setItem(row, 1, QTableWidgetItem(str(s.get("name", ""))))
            self.table_students.setItem(row, 2, seen_item)

            count_item = QTableWidgetItem(str(int(s.get("count") or 0)))
            count_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table_students.setItem(row, 3, count_item)

            score_item = QTableWidgetItem(score_text)
            score_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table_students.setItem(row, 4, score_item)

        if restore_row >= 0:
            self.table_students.selectRow(restore_row)
        else:
            self.table_students.setCurrentCell(-1,-1)
        self.table_students.setSortingEnabled(True)

    def _selected_submission(self) -> dict[str, Any] | None:
        row = self.table_subs.currentRow()
        if row < 0:
            return None
        item = self.table_subs.item(row, 0)
        if not item:
            return None
        sub_id = str(item.data(Qt.ItemDataRole.UserRole) or "")
        return self._submissions_by_id.get(sub_id)

    def _render_submissions(self) -> None:
        query = self.edit_sub_filter.text().strip().lower()
        prob_filter = str(self.combo_sub_problem.currentData() or "")
        status_filter = str(self.combo_sub_status.currentData() or "")
        selected = self._selected_submission()
        selected_id = str(selected.get("submission_id", "")) if selected else ""

        filtered = []
        for s in self._submissions:
            if prob_filter and str(s.get("problem_id", "")) != prob_filter:
                continue
            if status_filter and str(s.get("status", "")) != status_filter:
                continue
            hay = f"{s.get('sid', '')} {s.get('problem_id', '')} {s.get('verdict', '')} {s.get('submission_id', '')}".lower()
            if query and query not in hay:
                continue
            filtered.append(s)

        filtered.sort(key=lambda x: float(x.get("received") or 0), reverse=True)

        self.table_subs.blockSignals(True)
        self.table_subs.setRowCount(len(filtered))
        restore_row = -1
        c = self._palette
        for row, s in enumerate(filtered):
            sub_id = str(s.get("submission_id", ""))
            if sub_id == selected_id:
                restore_row = row
            id_item = QTableWidgetItem(sub_id[:10])
            id_item.setData(Qt.ItemDataRole.UserRole, sub_id)
            id_item.setToolTip(sub_id)

            raw_status = str(s.get("status", ""))
            st_item = QTableWidgetItem(_SUB_STATUS_LABELS.get(raw_status, raw_status))
            if raw_status == "accepted":
                st_item.setForeground(QColor(c["ok"]))
            elif raw_status == "late":
                st_item.setForeground(QColor(c["warn"]))
            elif raw_status == "rejected":
                st_item.setForeground(QColor(c["danger"]))

            score = s.get("score")
            score_text = "—" if score is None else f"{float(score):.2f}"
            score_item = QTableWidgetItem(score_text)
            score_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            self.table_subs.setItem(row, 0, id_item)
            self.table_subs.setItem(row, 1, QTableWidgetItem(str(s.get("sid", ""))))
            self.table_subs.setItem(row, 2, QTableWidgetItem(str(s.get("problem_id", ""))))
            self.table_subs.setItem(row, 3, QTableWidgetItem(str(s.get("language", ""))))
            self.table_subs.setItem(row, 4, QTableWidgetItem(_format_time(s.get("received"))))
            self.table_subs.setItem(row, 5, st_item)
            self.table_subs.setItem(row, 6, score_item)
            self.table_subs.setItem(row, 7, QTableWidgetItem(str(s.get("verdict") or "")))

        if restore_row >= 0:
            self.table_subs.selectRow(restore_row)
        else:
            self.table_subs.setCurrentCell(-1,-1)
        self.table_subs.blockSignals(False)

        if restore_row < 0:
            self._on_submission_selected()

    def _on_submission_selected(self) -> None:
        sub = self._selected_submission()
        for button in (self.btn_accept_sub, self.btn_reject_sub):
            button.setEnabled(bool(sub and sub["status"] == "late"))
        self.btn_save_grade.setEnabled(bool(sub and sub["status"] == "accepted" and not self._judge_total))
        self.btn_run_judge.setEnabled(self.btn_save_grade.isEnabled() and not self._busy_tags)
        if not sub:
            self.edit_source_view.clear()
            self.lbl_sub_meta.setText("Chọn một bài nộp để xem mã nguồn và chấm điểm.")
            return
        self.lbl_sub_meta.setText(
            f"MSSV: {sub.get('sid')} · Bài: {sub.get('problem_id')} · Ngôn ngữ: {sub.get('language')} · "
            f"Trạng thái: {_SUB_STATUS_LABELS.get(str(sub.get('status', '')), sub.get('status'))}"
        )
        self.edit_source_view.setPlainText(str(sub.get("source") or ""))
        if sub.get("score") is not None:
            self.spin_score.setValue(float(sub["score"]))
        else:
            self.spin_score.setValue(0.0)
        self.edit_verdict.setText(str(sub.get("verdict") or ""))

    # ------------------------------------------------------------------ Grading

    def _save_manual_grade(self) -> None:
        sub = self._selected_submission()
        if sub and f"judge:{sub['submission_id']}" in self._busy_tags:
            self._set_status("Đang chấm bài này. Đợi kết quả trước khi lưu điểm tay.", error=True)
            return
        if not sub:
            QMessageBox.information(self, "Chưa chọn bài nộp", "Vui lòng chọn một bài nộp trước.")
            return
        sub_id = str(sub.get("submission_id", ""))
        score = float(self.spin_score.value())
        verdict = self.edit_verdict.text().strip() or "Đã chấm tay"
        try:
            self.store.grade(sub_id, score, verdict)
        except Exception as exc:
            QMessageBox.warning(self, "Lỗi lưu điểm", str(exc))
            return
        self.refresh_data(silent=True)
        self._set_status(f"Đã lưu điểm {score:.2f} ({verdict}) cho bài {sub_id[:10]}.")

    def _review_selected(self, accept: bool) -> None:
        sub = self._selected_submission()
        if not sub:
            QMessageBox.information(self, "Chưa chọn bài nộp", "Vui lòng chọn một bài nộp trước.")
            return
        sub_id = str(sub.get("submission_id", ""))
        try:
            self.store.review(sub_id, bool(accept))
        except Exception as exc:
            QMessageBox.warning(self, "Lỗi duyệt bài", str(exc))
            return
        self.refresh_data(silent=True)
        self._on_submission_selected()
        label = "chấp nhận" if accept else "từ chối"
        self._set_status(f"Đã {label} bài nộp {sub_id[:10]}.")

    def _run_real_judge(self) -> None:
        sub = self._selected_submission()
        if not sub:
            QMessageBox.information(self, "Chưa chọn bài nộp", "Vui lòng chọn một bài nộp để chấm.")
            return
        self._start_grading([sub], batch=False)

    def _judge_all(self) -> None:
        if self._judge_total:
            self._judge_stopped = True
            self.btn_judge_all.setEnabled(False)
            self.btn_judge_all.setText("Đang dừng…")
            return
        self.refresh_data(silent=True)
        pending = [s for s in self._submissions if s["status"] == "accepted" and s["score"] is None]
        if not pending:
            self._set_status("Không còn bài hợp lệ chưa có điểm trong ca này.")
            return
        self._start_grading(pending, batch=True)

    def _start_grading(self, submissions, *, batch: bool) -> None:
        if self._judge_total:
            return
        first = submissions[0]
        scope = (f"Chấm {len(submissions)} bài hợp lệ chưa có điểm của toàn ca, kể cả ngoài bộ lọc?"
                 if batch else f"Chấm bài {first['problem_id']} của {first['sid']} ({first['language']})?")
        confirm = QMessageBox.warning(
            self, "Xác nhận chạy mã thí sinh",
            scope + "\n\nMã thí sinh sẽ được biên dịch và chạy trực tiếp trên máy giáo viên, "
            "không có sandbox bảo mật. Chỉ tiếp tục với mã tin cậy hoặc trên máy chấm cô lập.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        self._judge_queue = list(reversed(submissions))
        self._judge_total = len(submissions)
        self._judge_errors.clear()
        self._judge_stopped = False
        self.btn_create_exam.setEnabled(False)
        self.btn_save_grade.setEnabled(False)
        self.btn_run_judge.setEnabled(False)
        self.btn_judge_all.setEnabled(batch)
        self.btn_judge_all.setText("Dừng sau bài này" if batch else "Đang chấm…")
        self._next_judge()

    def _next_judge(self) -> None:
        done = self._judge_total - len(self._judge_queue)
        if self._judge_stopped or not self._judge_queue:
            failed = len(self._judge_errors)
            summary = f"Đã lưu điểm {done - failed}/{self._judge_total} bài · {failed} lỗi"
            if self._judge_queue:
                summary += f" · {len(self._judge_queue)} bài chưa chạy"
            self._judge_queue.clear()
            self._judge_total = 0
            self.btn_create_exam.setEnabled(True)
            self.btn_judge_all.setEnabled(True)
            self.btn_judge_all.setText("Chấm tất cả")
            self._on_submission_selected()
            self._set_status(summary, error=bool(failed))
            if failed:
                details = "\n".join(self._judge_errors[:8])
                QMessageBox.warning(self, "Lỗi chấm bài", summary + "\n" + details)
            return

        sub = self._judge_queue.pop()
        exam_id = self._current_exam_id
        self._set_status(f"Đang chấm {done + 1}/{self._judge_total} · {sub['sid']} · {sub['problem_id']}")

        def run():
            package = self._load_private_package(exam_id, sub["problem_id"])
            return exam_content.judge(package, self.core, sub["language"], sub["source"], self.tools)

        self._run_async(f"judge:{sub['submission_id']}", run)

    def _finish_judge(self, sub_id: str, result=None, error=None) -> None:
        if error is None:
            try:
                score, verdict = result
                self.store.grade(sub_id, float(score), str(verdict))
            except Exception as exc:
                error = exc
        if error is not None:
            sub = self._submissions_by_id.get(sub_id, {})
            self._judge_errors.append(f"{sub.get('sid')} · {sub.get('problem_id')} · {sub_id[:10]} — {error}")
        self.refresh_data(silent=True)
        self._next_judge()

    # ------------------------------------------------------------------ Export CSV

    def _export_sources(self) -> None:
        submissions = list(self._submissions)
        path, _ = QFileDialog.getSaveFileName(self, "Xuất mã nguồn",
            str(self.root / f"bai-nop-{self._current_exam_id}.zip"), "ZIP (*.zip)")
        if not path:
            return
        try:
            output = io.BytesIO()
            with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
                for sub in submissions:
                    ext = "py" if sub["language"] == "python" else "cpp"
                    sid = quote(sub["sid"], safe="").replace(".", "%2E")
                    name = "/".join((sid, _safe_id(sub["problem_id"]), _safe_id(sub["submission_id"])))
                    archive.writestr(f"{name}.{ext}", sub["source"].encode("utf-8"))
            _atomic_write_bytes(Path(path), output.getvalue())
        except Exception as exc:
            QMessageBox.warning(self, "Lỗi xuất mã nguồn", str(exc))
            return
        self._set_status(f"Đã lưu {len(submissions)} bài nộp vào {Path(path).name}.")

    def _write_csv_dialog(self, default_name: str, headers: list[str], rows: list[list[Any]]) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Xuất tệp CSV",
            str(self.root / default_name),
            "CSV (*.csv)",
        )
        if not path:
            return
        try:
            with io.StringIO(newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(headers)
                for row in rows:
                    writer.writerow(["'" + cell if isinstance(cell, str) and cell.lstrip().startswith(("=", "+", "-", "@"))
                                     else cell for cell in row])
                _atomic_write_bytes(Path(path), handle.getvalue().encode("utf-8-sig"))
        except Exception as exc:
            QMessageBox.warning(self, "Lỗi xuất CSV", str(exc))
            return
        self._set_status(f"Đã xuất {len(rows)} dòng ra {Path(path).name}.")

    def _export_scoreboard_csv(self) -> None:
        students = self._dashboard.get("students") or []
        if not students:
            QMessageBox.information(self, "Không có dữ liệu", "Chưa có dữ liệu bảng điểm để xuất.")
            return
        name = f"bang-diem-{self._current_exam_id or 'exam'}.csv"
        rows = [
            [
                s.get("sid", ""),
                s.get("name", ""),
                _format_time(s.get("last_seen")),
                int(s.get("count") or 0),
                "" if s.get("score") is None else f"{float(s['score']):.2f}",
            ]
            for s in students
        ]
        self._write_csv_dialog(name, ["MSSV", "Họ tên", "Hoạt động gần nhất", "Số bài nộp", "Điểm"], rows)

    def _export_submissions_csv(self) -> None:
        if not self._submissions:
            QMessageBox.information(self, "Không có dữ liệu", "Chưa có bài nộp để xuất.")
            return
        name = f"bai-nop-{self._current_exam_id or 'exam'}.csv"
        rows = [
            [
                s.get("submission_id", ""),
                s.get("sid", ""),
                s.get("problem_id", ""),
                s.get("language", ""),
                _format_time(s.get("received")),
                s.get("status", ""),
                "" if s.get("score") is None else f"{float(s['score']):.2f}",
                s.get("verdict") or "",
            ]
            for s in self._submissions
        ]
        self._write_csv_dialog(
            name,
            ["Mã nộp", "MSSV", "Mã bài", "Ngôn ngữ", "Lúc nộp", "Trạng thái", "Điểm", "Kết quả"],
            rows,
        )

    def _export_codes_csv(self) -> None:
        if not self._codes:
            QMessageBox.information(self, "Không có mã", "Chưa có mã một lần trong phiên hiện tại.")
            return
        roster_names = {str(s.get("sid")): str(s.get("name", "")) for s in self._dashboard.get("students", [])}
        name = f"ma-thi-{self._current_exam_id or 'exam'}.csv"
        rows = [[sid, roster_names.get(sid, ""), code] for sid, code in self._codes.items()]
        self._write_csv_dialog(name, ["MSSV", "Họ tên", "Mã vào thi"], rows)

    # ------------------------------------------------------------------ Lifecycle

    def _confirm_close(self) -> bool:
        if any(tag.startswith("judge:") for tag in self._busy_tags):
            QMessageBox.information(self, "Đang chấm", "Hãy chờ chấm xong trước khi đóng.")
            return False
        active = self._dashboard.get("status") in _ACTIVE_STATUSES
        if active or self._server_running():
            msg = "Ca thi đang hoạt động hoặc máy chủ LAN đang chạy.\nĐóng cửa sổ sẽ dừng máy chủ LAN ngay lập tức. Bạn chắc chắn muốn đóng?"
            answer = QMessageBox.question(
                self,
                "Xác nhận đóng cửa sổ giáo viên",
                msg,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            return answer == QMessageBox.StandardButton.Yes
        return True

    def _shutdown(self) -> None:
        if self._closing:
            return
        self._closing = True
        self._timer.stop()
        self._stop_server()
        self._codes.clear()
        self.store.close()

    def closeEvent(self, event) -> None:  # noqa: N802
        if not self._closing and not self._confirm_close():
            event.ignore()
            return
        self._shutdown()
        super().closeEvent(event)

    def reject(self) -> None:
        if not self._closing and not self._confirm_close():
            return
        self._shutdown()
        super().reject()
