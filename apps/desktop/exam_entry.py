"""LAN exam entry points. Administration is local to a provisioned OS account."""
import csv
from pathlib import Path
import subprocess
import sys

from PySide6.QtCore import QLockFile, QSettings, QStandardPaths, QThread, QTimer
from PySide6.QtWidgets import (QApplication, QDialog, QFormLayout, QInputDialog,
                               QLabel, QLineEdit, QMessageBox, QPushButton)

from .exam_session import clear_session, load_session, save_session


def open_guide(window, role):
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices

    path = Path(__file__).resolve().parents[2] / "docs" / f"thi-lan-{role}.pdf"
    if not path.is_file() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
        QMessageBox.warning(window, "Không mở được hướng dẫn", f"Hãy mở tệp bằng ứng dụng đọc PDF.\n{path}")


def exam_root():
    return Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)) / "exam"


def teacher_allowed():
    if sys.platform != "win32":
        return False
    import ctypes
    import winreg
    system = ctypes.create_unicode_buffer(32768)
    if not ctypes.windll.kernel32.GetSystemDirectoryW(system, len(system)):
        return False
    try:
        result = subprocess.check_output(
            [str(Path(system.value) / "whoami.exe"), "/user", "/fo", "csv", "/nh"],
            creationflags=subprocess.CREATE_NO_WINDOW, timeout=4)
        sid = next(csv.reader(result.decode("ascii", "replace").splitlines()))[-1]
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\MagIDE\Teachers", 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            return sid.startswith("S-1-") and winreg.QueryValueEx(key, sid) == (1, winreg.REG_DWORD)
    except (OSError, subprocess.SubprocessError, StopIteration, IndexError, csv.Error):
        return False


def _lock(root, name):
    root.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(root / name))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        raise RuntimeError("Đã có một phiên thi đang mở hoặc không thể ghi vào thư mục thi.")
    return lock


def open_teacher(window):
    if not teacher_allowed():
        QMessageBox.warning(window, "Chưa cấp quyền giáo viên",
                            "Chỉ tài khoản Windows được quản trị viên cấp quyền trên máy giáo viên "
                            "mới được tổ chức thi. Xem hướng dẫn scripts/authorize_teacher.ps1.")
        return
    root = exam_root() / "teacher"
    try:
        from .exam_store import ExamStore
        from .exam_teacher import TeacherDialog
        lock = _lock(root, "host.lock")
        with ExamStore(root) as store:
            first = not store.initialized()
            label = ("Tạo mật khẩu riêng (từ 10 ký tự, gồm chữ hoa, chữ thường và số)"
                     if first else "Mật khẩu riêng của giáo viên")
            password, ok = QInputDialog.getText(window, "Quản trị phòng thi", label, QLineEdit.Password)
            if not ok:
                return
            if first:
                again, ok = QInputDialog.getText(window, "Quản trị phòng thi",
                                                 "Nhập lại mật khẩu", QLineEdit.Password)
                if not ok:
                    return
                if again != password:
                    raise ValueError("Hai mật khẩu không khớp.")
                del again
            if not store.authenticate(password):
                raise PermissionError("Mật khẩu giáo viên không đúng.")
            del password
        dialog = TeacherDialog(root, window.core_path, window.tools, window)
        dialog.exec()
        dialog.deleteLater()
        lock.unlock()
    except Exception as error:
        QMessageBox.warning(window, "Quản trị phòng thi", str(error))


class _Join(QThread):
    def run(self):
        try:
            from .exam_net import call
            self.session = dict(call(self.host, self.port, self.pin, "join",
                                     data=dict(sid=self.sid, code=self.code)),
                                host=self.host, port=self.port, pin=self.pin)
        except Exception as error:
            self.error = str(error)
        finally:
            self.code = ""


class JoinDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Thi LAN · Vào phòng thi")
        self.resize(540, 300)
        self.worker = None
        self.session = None
        form = QFormLayout(self)
        help_text = QLabel("Dán thông tin kết nối từ giáo viên. Khi vào phòng, MagIDE lưu bản nháp "
                           "đang mở và khóa chế độ thi đến hết giờ hoặc khi giáo viên cho phép rời.")
        help_text.setWordWrap(True)
        form.addRow(help_text)
        self.address, self.pin, self.sid, self.code = (QLineEdit() for _ in range(4))
        self.address.setPlaceholderText("192.168.1.10:8443 hoặc IP:cổng#SHA256")
        self.address.textChanged.connect(self._parse_address)
        self.pin.setPlaceholderText("64 ký tự do giáo viên cung cấp")
        self.code.setEchoMode(QLineEdit.Password)
        for label, field in (("Máy giáo viên", self.address), ("SHA-256", self.pin),
                             ("Số báo danh", self.sid), ("Mã cá nhân", self.code)):
            form.addRow(label, field)
        self.message = QLabel()
        self.message.setWordWrap(True)
        form.addRow(self.message)
        self.join = QPushButton("Vào phòng thi")
        self.join.setObjectName("primaryButton")
        self.join.clicked.connect(self._start)
        form.addRow(self.join)

    def _parse_address(self, text):
        if "#" in text:
            address, pin = text.split("#", 1)
            self.address.setText(address.strip())
            self.pin.setText(pin.strip())

    def _start(self):
        if self.worker:
            return
        host, _, port = self.address.text().strip().removeprefix("https://").rpartition(":")
        if not host or not port.isdecimal() or len(port) > 5 or not self.sid.text().strip() or not self.code.text():
            self.message.setText("Cần địa chỉ IP:cổng, số báo danh và mã cá nhân.")
            return
        job = self.worker = _Join(self)
        job.host, job.port, job.pin = host.strip("[]"), int(port), self.pin.text().strip()
        job.sid, job.code = self.sid.text().strip(), self.code.text().strip()
        job.finished.connect(self._done)
        self.setEnabled(False)
        self.message.setText("Đang xác minh máy giáo viên…")
        job.start()

    def _done(self):
        job, self.worker = self.worker, None
        self.setEnabled(True)
        job.deleteLater()
        self.code.clear()
        if hasattr(job, "error"):
            self.message.setText(job.error)
            return
        self.session = job.session
        self.accept()

    def reject(self):
        if not self.worker:
            super().reject()


def _student(app, root, core, tools, session, lock):
    from .exam_student import StudentWindow
    student = StudentWindow(root, core, tools, session)
    app.exam_window = student
    student.session_lock = lock

    def finish():
        try:
            if not getattr(student, "retry_on_restart", False):
                clear_session(root)
        except OSError as error:
            QMessageBox.warning(student, "Không thể xóa dấu phiên thi", str(error))
        lock.unlock()
        QTimer.singleShot(0, app.quit)

    student.completed.connect(finish)
    student.showMaximized()


def join_exam(window):
    root = exam_root() / "student"
    app = QApplication.instance()
    try:
        lock = _lock(root, "student.lock")
        if window.core.active_job or window.contests.task or window.updates.pending_install:
            raise RuntimeError("Hãy hoàn tất tác vụ hoặc cập nhật đang chờ trước khi thi.")
        session = load_session(root)
        if not session:
            if not window.checkpoint_recovery():
                raise RuntimeError("Không lưu được bản nháp IDE. Hãy lưu tài liệu trước khi thi.")
            dialog = JoinDialog(window)
            if not dialog.exec():
                return
            session = dialog.session
            save_session(root, session)
        _student(app, root, window.core_path, window.tools, session, lock)
        window.hide()
        app.aboutToQuit.disconnect(window.shutdown_autosave)
        window.shutdown_autosave()
    except Exception as error:
        QMessageBox.warning(window, "Không thể vào phòng thi", str(error))


def resume_exam(app, core):
    root = exam_root() / "student"
    try:
        session = load_session(root)
        if not session:
            return False
        lock = _lock(root, "student.lock")
        from .dialogs import tool_defaults
        from .toolchains import resolve_tools
        settings = QSettings("Mage", "MagIDE-PySide6")
        tools = resolve_tools({k: settings.value("tools/" + k, v) for k, v in tool_defaults().items()})
        _student(app, root, core, tools, session, lock)
    except Exception as error:
        QMessageBox.warning(None, "Không thể khôi phục phòng thi", str(error))
        QTimer.singleShot(0, app.quit)
    return True
