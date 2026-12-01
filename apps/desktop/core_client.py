"""Asynchronous JSON Lines connection to Rust, with correlated job events."""
import json
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QTimer, Signal

MAX_FRAME = 16 * 1024 * 1024


class CoreClient(QObject):
    status_changed = Signal(str, bool)
    log_message = Signal(str)
    became_ready = Signal()
    pong = Signal()
    job_event = Signal(str, object)
    busy_changed = Signal(bool)
    problem_loaded = Signal(object, str)
    problem_error = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.process = QProcess(self)
        self.deadline = QTimer(self)
        self.deadline.setSingleShot(True)
        self.deadline.setInterval(5000)
        self.buffer = bytearray()
        self.ready = self.closing = self.failure = False
        self.pending_ping = self.active_job = None
        self.pending_problem = None
        self.problem_deadline = QTimer(self)
        self.problem_deadline.setSingleShot(True)
        self.problem_deadline.setInterval(15000)
        self.problem_deadline.timeout.connect(lambda: self.finish_problem_error("Core không phản hồi khi mở đề (15 giây)."))
        self.capabilities = set()
        self.sequence = 0
        self.last_seq = 0
        self.draining = False
        self.deadline.timeout.connect(lambda: self.fail("Core không phản hồi trong 5 giây."))
        self.process.started.connect(lambda: self.send("hello", "hello"))
        self.process.readyReadStandardOutput.connect(self.read_output)
        self.process.readyReadStandardError.connect(self.read_error)
        self.process.errorOccurred.connect(self.process_error)
        self.process.finished.connect(self.process_finished)

    def start(self, path: Path):
        if self.process.state() != QProcess.ProcessState.NotRunning:
            return
        self.ready = self.closing = self.failure = False
        self.buffer.clear()
        self.capabilities.clear()
        self.pending_ping = None
        if not path.is_file():
            self.status_changed.emit("Chưa build core Rust · cần dev.cmd build để chạy/debug", False)
            self.log_message.emit(f"Chưa tìm thấy {path}. Chạy dev.cmd build để tạo core.")
            return
        self.status_changed.emit("Đang kết nối core…", False)
        self.process.setProgram(str(path))
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.SeparateChannels)
        self.deadline.start()
        self.process.start()

    def send(self, method, request_id, params=None):
        request = {"protocol_version": 1, "request_id": request_id, "method": method}
        if params is not None:
            request["params"] = params
        data = json.dumps(request, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
        if len(data) > MAX_FRAME:
            raise ValueError("Yêu cầu vượt giới hạn thông điệp 16 MiB; giảm mã nguồn hoặc dữ liệu test.")
        if self.process.write(data) < 0:
            raise RuntimeError("Không gửi được yêu cầu tới core.")

    def next_id(self, prefix):
        self.sequence += 1
        return f"{prefix}-{self.sequence}"

    def ping(self):
        if self.ready and self.pending_ping is None:
            self.pending_ping = self.next_id("ping")
            self.send("ping", self.pending_ping)
            self.deadline.start()

    def load_problem(self, path):
        if not self.ready or "problem_load" not in self.capabilities:
            raise RuntimeError("Cần core M2 để mở đề. Chạy dev.cmd build rồi kết nối lại core.")
        if self.active_job or self.pending_problem:
            raise RuntimeError("Đợi chương trình hiện tại kết thúc trước khi mở đề.")
        identifier = self.next_id("problem")
        self.pending_problem = (identifier, str(Path(path).resolve()))
        try:
            self.send("problem_load", identifier, {"path": self.pending_problem[1]})
            self.problem_deadline.start()
        except Exception:
            self.pending_problem = None
            raise

    def finish_problem_error(self, message):
        if self.pending_problem:
            self.pending_problem = None
            self.problem_deadline.stop()
            self.problem_error.emit(message)

    def start_job(self, params, method="run"):
        if not self.ready or method not in self.capabilities:
            raise RuntimeError("Core chưa hỗ trợ chức năng này. Hãy chạy dev.cmd build rồi kết nối lại core.")
        if self.pending_problem:
            raise RuntimeError("Đợi mở đề xong trước khi chạy/nộp bài.")
        if self.active_job:
            raise RuntimeError("Đang có chương trình chạy.")
        self.active_job = self.next_id("job")
        self.last_seq = 0
        try:
            self.send(method, self.active_job, params)
        except Exception:
            self.active_job = None
            raise
        self.busy_changed.emit(True)
        return self.active_job

    def cancel(self):
        if self.active_job:
            self.send("cancel", self.next_id("cancel"), {"job_id": self.active_job})

    def debug_command(self, action, **fields):
        if self.active_job:
            self.send("debug_command", self.next_id("debug"),
                      {"job_id": self.active_job, "command": {"action": action, **fields}})

    def finish_job(self, result):
        if self.active_job is not None:
            self.active_job = None
            self.job_event.emit("finished", result)
            self.busy_changed.emit(False)

    def fail(self, message):
        self.deadline.stop()
        self.ready = False
        self.failure = True
        self.pending_ping = None
        self.finish_problem_error(message)
        self.finish_job({"status": "system_error", "message": message})
        self.status_changed.emit(message, False)
        self.log_message.emit(message)
        self.process.kill()

    def process_error(self, _error):
        if not self.closing and not self.failure:
            self.fail(f"Không chạy được core: {self.process.errorString()}")

    def process_finished(self, code, _status):
        self.deadline.stop()
        self.ready = False
        self.pending_ping = None
        self.finish_problem_error(f"Core đã dừng khi đang mở đề (mã {code}).")
        self.finish_job({"status": "system_error", "message": f"Core đã dừng (mã {code})."})
        if not self.closing and not self.failure:
            self.status_changed.emit(f"Core đã dừng (mã {code}). Có thể kết nối lại.", False)

    def read_error(self):
        text = bytes(self.process.readAllStandardError()).decode("utf-8", errors="replace").strip()
        if text:
            self.log_message.emit(text)

    def read_output(self):
        self.buffer.extend(bytes(self.process.readAllStandardOutput()))
        if not self.draining:
            self.drain_output()

    def drain_output(self):
        self.draining = True
        try:
            # Yield to paint/input events even when a program floods stdout.
            for _ in range(64):
                end = self.buffer.find(b"\n")
                if end < 0:
                    if len(self.buffer) >= MAX_FRAME:
                        raise ValueError("Thông điệp core quá lớn.")
                    self.draining = False
                    return
                if end + 1 > MAX_FRAME:
                    raise ValueError("Thông điệp core quá lớn.")
                line = bytes(self.buffer[:end])
                del self.buffer[:end + 1]
                response = json.loads(line)
                if not isinstance(response, dict) or type(response.get("protocol_version")) is not int or response["protocol_version"] != 1:
                    raise ValueError("Phiên bản giao tiếp core không tương thích.")
                result = response.get("result", {})
                if not isinstance(result, dict):
                    raise ValueError("Core trả result không hợp lệ.")
                request_id, event = response.get("request_id"), response.get("event")
                if self.pending_problem and request_id == self.pending_problem[0]:
                    if event == "failed":
                        self.finish_problem_error(result.get("message", "Không mở được đề JSON."))
                    elif event == "finished":
                        path = self.pending_problem[1]
                        self.pending_problem = None
                        self.problem_deadline.stop()
                        if not isinstance(result.get("problem"), dict):
                            raise ValueError("Core trả đề bài không hợp lệ.")
                        self.problem_loaded.emit(result["problem"], path)
                elif request_id == self.active_job and self.active_job is not None:
                    seq = response.get("seq")
                    if type(seq) is not int or seq <= self.last_seq:
                        raise ValueError("Thứ tự sự kiện job không hợp lệ.")
                    self.last_seq = seq
                    if event in ("finished", "failed"):
                        self.finish_job(result if event == "finished" else {"status": "system_error", **result})
                    else:
                        self.job_event.emit(event, result)
                elif event == "failed":
                    message = result.get("message", str(response.get("error", "Yêu cầu bị từ chối")))
                    if request_id == "hello":
                        raise ValueError(message)
                    self.log_message.emit(message)
                elif not self.ready and request_id == "hello" and event == "hello" and result.get("name") == "magide-core":
                    self.deadline.stop()
                    self.ready = True
                    self.capabilities = set(result.get("capabilities", []))
                    self.status_changed.emit(f"Core Rust {result.get('version', '?')} · Sẵn sàng", True)
                    self.log_message.emit("Handshake protocol 1 thành công.")
                    self.became_ready.emit()
                elif self.pending_ping is not None and request_id == self.pending_ping and event == "finished" and result.get("pong") is True:
                    self.deadline.stop()
                    self.pending_ping = None
                    self.log_message.emit("Core → pong")
                    self.pong.emit()
        except (ValueError, UnicodeError, RecursionError, TypeError) as error:
            self.draining = False
            self.fail(f"Lỗi giao thức: {error}")
            return
        QTimer.singleShot(0, self, self.drain_output)

    def close(self):
        """Bounded waits only when exiting; EOF/shutdown cancels the active process tree."""
        self.closing = True
        self.deadline.stop()
        self.problem_deadline.stop()
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.send("shutdown", "shutdown")
            self.process.closeWriteChannel()
            if not self.process.waitForFinished(1500):
                self.process.kill()
                self.process.waitForFinished(500)
