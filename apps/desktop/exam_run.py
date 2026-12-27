"""Student-only exam code runner backed by the real Rust CoreClient."""
import codecs
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, Signal
from PySide6.QtGui import QFontDatabase, QTextCursor
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .core_client import CoreClient
from .toolchains import resolve_tools

MAX_SOURCE_BYTES = 5 * 1024 * 1024
MAX_INPUT_BYTES = 1024 * 1024
MAX_PREVIEW_BYTES = 256 * 1024

_STATUS_TEXT = {
    "ok": "Hoàn thành",
    "compile_error": "CE · Lỗi biên dịch",
    "runtime_error": "RE · Lỗi khi chạy",
    "timeout": "TLE · Hết thời gian",
    "output_limit": "OLE · Vượt giới hạn output",
    "cancelled": "Đã dừng",
    "system_error": "Lỗi công cụ/hệ thống",
}

_PHASE_TEXT = {
    "compile": "Đang biên dịch…",
    "run": "Đang chạy…",
}

_LANG_MAP = {
    "cpp": "cpp",
    "c++": "cpp",
    "python": "python",
    "py": "python",
    "python3": "python",
}


class RunPanel(QWidget):
    """Run student code with stdin/stdout/compile panes and a Stop control."""

    busy_changed = Signal(bool)
    finished = Signal(dict)
    status_changed = Signal(str)

    def __init__(self, core, tools=None, parent=None):
        super().__init__(parent)
        self.core_path = Path(core)
        self.tools = resolve_tools(dict(tools or {}))
        self.client = CoreClient(self)
        self._pending = None
        self._busy = False
        self._closing = False
        self._preview_bytes = 0
        self._preview_capped = False
        self._decoders = {}

        mono = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(6)

        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(4, 2, 4, 2)
        toolbar.setSpacing(8)

        self.status_label = QLabel("Sẵn sàng")
        self.status_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        toolbar.addWidget(self.status_label, 1)

        toolbar.addWidget(QLabel("Giới hạn (giây):"))
        self.wall_time = QDoubleSpinBox(self)
        self.wall_time.setRange(0.5, 30.0)
        self.wall_time.setSingleStep(0.5)
        self.wall_time.setDecimals(1)
        self.wall_time.setValue(5.0)
        self.wall_time.setToolTip("Thời gian chạy tối đa cho chương trình (0.5–30 giây).")
        toolbar.addWidget(self.wall_time)

        self.stop_button = QPushButton("Dừng", self)
        self.stop_button.setEnabled(False)
        self.stop_button.setToolTip("Dừng chương trình đang chạy.")
        self.stop_button.clicked.connect(self.stop)
        toolbar.addWidget(self.stop_button)

        root_layout.addLayout(toolbar)

        splitter = QSplitter(Qt.Orientation.Horizontal, self)

        input_box = QWidget(splitter)
        input_layout = QVBoxLayout(input_box)
        input_layout.setContentsMargins(0, 0, 0, 0)
        input_layout.setSpacing(2)
        input_layout.addWidget(QLabel("Đầu vào (stdin)"))
        self.input_edit = QPlainTextEdit(input_box)
        self.input_edit.setFont(mono)
        self.input_edit.setPlaceholderText("Nhập dữ liệu đầu vào (stdin)…")
        input_layout.addWidget(self.input_edit, 1)

        self.tabs = QTabWidget(splitter)
        self.output_edit = QPlainTextEdit(self.tabs)
        self.output_edit.setFont(mono)
        self.output_edit.setReadOnly(True)
        self.output_edit.setPlaceholderText("Kết quả stdout/stderr sẽ hiển thị ở đây.")
        self.output_tab_index = self.tabs.addTab(self.output_edit, "Kết quả (Output)")

        self.compile_edit = QPlainTextEdit(self.tabs)
        self.compile_edit.setFont(mono)
        self.compile_edit.setReadOnly(True)
        self.compile_edit.setPlaceholderText("Thông báo biên dịch (g++) sẽ hiển thị ở đây.")
        self.compile_tab_index = self.tabs.addTab(self.compile_edit, "Biên dịch (Compile)")

        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        root_layout.addWidget(splitter, 1)

        self.client.became_ready.connect(self._on_ready)
        self.client.status_changed.connect(self._on_core_status)
        self.client.job_event.connect(self._on_job_event)
        self.client.busy_changed.connect(self._on_client_busy)

        if self.core_path.is_file():
            self.client.start(self.core_path)
        else:
            self._set_status(f"Chưa tìm thấy core Rust: {self.core_path}")

    def stdin(self) -> str:
        return self.input_edit.toPlainText()

    def set_stdin(self, text: str) -> None:
        self.input_edit.setPlainText("" if text is None else str(text))

    def is_running(self) -> bool:
        return bool(self._busy or self._pending is not None or self.client.active_job)

    def run(self, language: str, source: str) -> bool:
        if self._closing:
            return False
        if self.is_running():
            self._set_status("Đang có chương trình chạy. Hãy bấm Dừng trước khi chạy lại.")
            return False

        lang = _LANG_MAP.get(str(language or "").strip().lower())
        if lang is None:
            message = f"Ngôn ngữ không được hỗ trợ: {language!r}. Chỉ hỗ trợ C++ hoặc Python."
            self._fail_without_job(message)
            return False

        code = "" if source is None else str(source)
        if not code.strip():
            self._fail_without_job("Hãy nhập mã nguồn trước khi chạy.")
            return False

        stdin_text = self.stdin()
        if len(code.encode("utf-8")) > MAX_SOURCE_BYTES:
            self._fail_without_job("Mã nguồn vượt giới hạn 5 MiB.")
            return False
        if len(stdin_text.encode("utf-8")) > MAX_INPUT_BYTES:
            self._fail_without_job("Dữ liệu đầu vào (stdin) vượt giới hạn 1 MiB.")
            return False

        if not self.core_path.is_file():
            self._fail_without_job(f"Chưa tìm thấy core Rust tại {self.core_path}.")
            return False

        self.output_edit.clear()
        self.compile_edit.clear()
        self.tabs.setCurrentIndex(self.output_tab_index)
        self._preview_bytes = 0
        self._preview_capped = False
        self._decoders = {
            ("compile", "stdout"): codecs.getincrementaldecoder("utf-8")("replace"),
            ("compile", "stderr"): codecs.getincrementaldecoder("utf-8")("replace"),
            ("run", "stdout"): codecs.getincrementaldecoder("utf-8")("replace"),
            ("run", "stderr"): codecs.getincrementaldecoder("utf-8")("replace"),
        }

        params = {
            "language": lang,
            "source": code,
            "input": stdin_text,
            "wall_ms": int(self.wall_time.value() * 1000),
            "debug": False,
            "tools": self.tools,
        }

        if self.client.ready:
            return self._launch(params)

        self._pending = params
        self._set_busy(True)
        self._set_status("Đang kết nối core để chạy…")
        if self.client.process.state() == QProcess.ProcessState.NotRunning:
            self.client.start(self.core_path)
        return True

    def stop(self) -> None:
        if self._pending is not None:
            self._pending = None
            self._set_status("Đã dừng")
            self._set_busy(False)
            self.finished.emit({"status": "cancelled"})
            return
        if self.client.active_job:
            self._set_status("Đang dừng chương trình…")
            try:
                self.client.cancel()
            except (OSError, RuntimeError) as error:
                self._set_status(f"Không gửi được lệnh dừng: {error}")

    def shutdown(self) -> None:
        if self._closing:
            return
        self._closing = True
        self._pending = None
        if self.client.active_job:
            try:
                self.client.cancel()
            except (OSError, RuntimeError):
                pass
        try:
            self.client.close()
        except (OSError, RuntimeError):
            pass
        self._set_busy(False)

    def _launch(self, params: dict) -> bool:
        try:
            self.client.start_job(params, method="run")
        except (ValueError, RuntimeError, OSError) as error:
            self._pending = None
            self._append_text(self.output_edit, str(error) + "\n")
            self._set_status(str(error))
            self._set_busy(False)
            self.finished.emit({"status": "system_error", "message": str(error)})
            return False
        self._set_status("Đang chuẩn bị chạy…")
        return True

    def _fail_without_job(self, message: str) -> None:
        self._set_status(message)
        self.finished.emit({"status": "system_error", "message": message})

    def _set_status(self, text: str) -> None:
        self.status_label.setText(text)
        self.status_changed.emit(text)

    def _set_busy(self, busy: bool) -> None:
        busy = bool(busy)
        self.stop_button.setEnabled(busy)
        if busy != self._busy:
            self._busy = busy
            self.busy_changed.emit(busy)

    def _on_ready(self) -> None:
        if self._closing:
            return
        if self._pending is not None:
            params, self._pending = self._pending, None
            self._launch(params)
        elif not self.client.active_job:
            self._set_status("Sẵn sàng")

    def _on_core_status(self, text: str, ready: bool) -> None:
        if self._closing:
            return
        if not ready and self._pending is not None and (
            self.client.failure or self.client.process.state() == QProcess.ProcessState.NotRunning
        ):
            self._pending = None
            self._append_text(self.output_edit, text + "\n")
            self._set_status(text)
            self._set_busy(False)
            self.finished.emit({"status": "system_error", "message": text})
            return
        if not self.client.active_job and self._pending is None:
            self._set_status(text)

    def _on_client_busy(self, busy: bool) -> None:
        if self._closing:
            return
        if busy or self._pending is None:
            self._set_busy(busy)

    def _on_job_event(self, event: str, result: dict) -> None:
        if self._closing:
            return
        if event == "phase":
            phase = result.get("phase", "")
            self._set_status(_PHASE_TEXT.get(phase, "Đang xử lý…"))
        elif event == "output":
            phase = "compile" if result.get("phase") == "compile" else "run"
            stream = "stderr" if result.get("stream") == "stderr" else "stdout"
            raw = bytes(result.get("bytes", []))
            decoder = self._decoders.setdefault(
                (phase, stream), codecs.getincrementaldecoder("utf-8")("replace")
            )
            text = decoder.decode(raw)
            if not text:
                return
            if phase == "compile":
                self._append_text(self.compile_edit, text)
                self.tabs.setCurrentIndex(self.compile_tab_index)
            else:
                self._append_run_output(text)
        elif event == "finished":
            self._flush_decoders()
            status = result.get("status", "system_error")
            elapsed = result.get("elapsed_ms", result.get("total_ms", 0))
            parts = [_STATUS_TEXT.get(status, str(status)), f"{elapsed} ms"]
            if result.get("compile_ms"):
                parts.append(f"compile {result['compile_ms']} ms")
            if result.get("exit_code") is not None:
                parts.append(f"exit {result['exit_code']}")
            summary = " · ".join(parts)

            message = result.get("message")
            if message:
                target = self.compile_edit if status == "compile_error" else self.output_edit
                self._append_text(target, f"\n{message}\n")
            if result.get("preview_truncated") and not self._preview_capped:
                self._append_text(
                    self.output_edit,
                    "\n[Đã giới hạn preview 256 KiB; dữ liệu gốc vượt giới hạn hiển thị.]\n",
                )
            if status == "compile_error":
                self.tabs.setCurrentIndex(self.compile_tab_index)
            self._set_status(summary)
            self.finished.emit(dict(result))

    def _flush_decoders(self) -> None:
        for (phase, _stream), decoder in self._decoders.items():
            tail = decoder.decode(b"", final=True)
            if tail:
                if phase == "compile":
                    self._append_text(self.compile_edit, tail)
                else:
                    self._append_run_output(tail)
        self._decoders.clear()

    def _append_run_output(self, text: str) -> None:
        if self._preview_capped:
            return
        encoded = text.encode("utf-8")
        remaining = MAX_PREVIEW_BYTES - self._preview_bytes
        if len(encoded) > remaining:
            chunk = encoded[:remaining].decode("utf-8", errors="ignore")
            self._append_text(self.output_edit, chunk)
            self._append_text(
                self.output_edit,
                "\n[Đã giới hạn preview 256 KiB; chương trình vẫn được giám sát tới quota 8 MiB.]\n",
            )
            self._preview_bytes = MAX_PREVIEW_BYTES
            self._preview_capped = True
        else:
            self._append_text(self.output_edit, text)
            self._preview_bytes += len(encoded)

    @staticmethod
    def _append_text(widget: QPlainTextEdit, text: str) -> None:
        cursor = widget.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(text)
        widget.setTextCursor(cursor)
