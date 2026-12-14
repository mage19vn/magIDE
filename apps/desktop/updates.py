"""Verified GitHub releases: Windows installer handoff and manual macOS DMG updates."""
from .ui_config import ui_caption, ui_text, ui_value
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlsplit

from PySide6.QtCore import QObject, QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton,
    QTextBrowser, QVBoxLayout,
)

from .version import APP_VERSION
from PySide6.QtGui import QDesktopServices

from .window_controls import AppDialog as QDialog


REPOSITORY = "mage19vn/magIDE"
LATEST_URL = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
MAX_METADATA = 2 * 1024 * 1024
MAX_INSTALLER = 2 * 1024 * 1024 * 1024


def version_tuple(value):
    if not isinstance(value, str) or not re.fullmatch(r"v?\d{1,5}\.\d{1,5}\.\d{1,5}", value):
        raise ValueError("Phiên bản phát hành phải có dạng v1.2.3.")
    return tuple(int(part) for part in value.removeprefix("v").split("."))


def trusted_asset_url(url, *, initial=False):
    try:
        parts = urlsplit(url)
        allowed = parts.scheme == "https" and not parts.username and not parts.password and parts.port in (None, 443)
    except (ValueError, TypeError):
        return False
    if not allowed:
        return False
    if parts.hostname == "github.com":
        return unquote(parts.path).casefold().startswith(f"/{REPOSITORY}/releases/download/".casefold())
    return not initial and parts.hostname in {"release-assets.githubusercontent.com", "objects.githubusercontent.com"}


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    name: str
    url: str
    size: int
    sha256: str


def parse_release(data, current=APP_VERSION):
    if not isinstance(data, dict):
        raise ValueError("Dữ liệu phát hành không hợp lệ.")
    if data.get("draft") or data.get("prerelease"):
        return None
    tag = data.get("tag_name")
    if version_tuple(tag) <= version_tuple(current):
        return None
    version = tag.removeprefix("v")
    name = (f"MagIDE-{version}-macos-arm64.dmg" if sys.platform == 'darwin'
            else f"MagIDE-Setup-{version}-windows-x64.exe")
    assets = data.get("assets")
    if not isinstance(assets, list):
        raise ValueError("Bản phát hành chưa có bộ cài cho nền tảng này.")
    matches = [asset for asset in assets if isinstance(asset, dict) and asset.get("name") == name]
    if len(matches) != 1:
        raise ValueError(f"Bản phát hành cần đúng một bộ cài {name}.")
    asset = matches[0]
    digest, size, url = asset.get("digest", ""), asset.get("size"), asset.get("browser_download_url", "")
    if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest):
        raise ValueError("GitHub chưa cung cấp SHA-256 của bộ cài. Hãy thử lại sau.")
    if type(size) is not int or not 0 < size < MAX_INSTALLER:
        raise ValueError("Dung lượng bộ cài không hợp lệ.")
    if not isinstance(url, str) or not trusted_asset_url(url, initial=True):
        raise ValueError("Bộ cài không thuộc kho phát hành MagIDE.")
    prefix = f"/{REPOSITORY}/releases/download/"
    if unquote(urlsplit(url).path)[len(prefix):] != f"{tag}/{name}":
        raise ValueError("Đường dẫn bộ cài không khớp phiên bản phát hành.")
    return Release(version, str(data.get("body") or "")[:100000], name, url, size, digest[7:].lower())


class UpdateClient(QObject):
    checked = Signal(object)
    downloaded = Signal(object)
    failed = Signal(str)
    progress = Signal(int, int)

    def __init__(self, parent=None, *, manager=None, cache_dir=None):
        super().__init__(parent)
        self.manager = manager or QNetworkAccessManager(self)
        self.cache_dir = cache_dir
        self.reply = None
        self.folder = None
        self.file = None
        self.release = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self._fail("Kết nối cập nhật quá thời gian chờ. Hãy thử lại."))

    @property
    def busy(self):
        return self.reply is not None

    def check(self):
        if self.busy:
            return
        self.mode = "check"
        self.data = bytearray()
        self.timer.start(30000)
        self._get(LATEST_URL)

    def download(self, release):
        if self.busy:
            return
        self.release = release
        self.mode = "download"
        self.redirects = 0
        self.received = 0
        self.digest = hashlib.sha256()
        try:
            root = Path(self.cache_dir or QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation))
            root.mkdir(parents=True, exist_ok=True)
            # Every attempt owns a fresh folder; previous installers are never reused.
            self.folder = Path(tempfile.mkdtemp(prefix="update-", dir=root))
            self.file = (self.folder / "installer.part").open("xb")
            self.timer.start(30 * 60 * 1000)
            self._get(release.url)
        except OSError as error:
            self._fail(f"Không tạo được tệp cập nhật: {error}")

    def _get(self, url):
        request = QNetworkRequest(QUrl(url))
        request.setRawHeader(b"User-Agent", f"MagIDE/{APP_VERSION}".encode())
        request.setRawHeader(b"Accept", b"application/vnd.github+json" if self.mode == "check" else b"application/octet-stream")
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute, QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        request.setTransferTimeout(30000)
        reply = self.manager.get(request)
        reply.setReadBufferSize(256 * 1024)
        self.reply = reply
        reply.readyRead.connect(lambda: self._read(reply))
        reply.finished.connect(lambda: self._finished(reply))

    def _read(self, reply):
        if reply is not self.reply:
            return
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if status != 200:
            reply.readAll()
            return
        # Bound each allocation even when Qt has buffered a large download.
        while reply.bytesAvailable():
            chunk = bytes(reply.read(min(reply.bytesAvailable(), 256 * 1024)))
            if not chunk:
                break
            if self.mode == "check":
                self.data.extend(chunk)
                if len(self.data) > MAX_METADATA:
                    self._fail("Dữ liệu phát hành quá lớn.")
                    return
            else:
                self.received += len(chunk)
                if self.received > self.release.size:
                    self._fail("Dung lượng tải về vượt bộ cài đã công bố.")
                    return
                try:
                    self.file.write(chunk)
                except OSError as error:
                    self._fail(f"Không ghi được bộ cài: {error}")
                    return
                self.digest.update(chunk)
                self.progress.emit(self.received, self.release.size)

    def _finished(self, reply):
        if reply is not self.reply:
            return
        self._read(reply)
        if reply is not self.reply:
            return
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        redirect = reply.attribute(QNetworkRequest.Attribute.RedirectionTargetAttribute)
        if status in (301, 302, 303, 307, 308) and redirect is not None:
            url = reply.url().resolved(redirect).toString()
            self.reply = None
            reply.deleteLater()
            self.redirects = getattr(self, "redirects", 0) + 1
            if self.mode != "download" or self.redirects > 5 or not trusted_asset_url(url):
                self._fail("Máy chủ chuyển bộ cài tới địa chỉ không được phép.")
            else:
                self._get(url)
            return
        if status != 200 or reply.error() != QNetworkReply.NetworkError.NoError:
            if status == 404:
                message = "Chưa tìm thấy bản phát hành công khai trên GitHub."
            elif status in (403, 429):
                message = "GitHub đang giới hạn lượt kiểm tra. Hãy thử lại sau."
            else:
                message = f"Không kết nối được máy chủ cập nhật: {reply.errorString()}"
            self._fail(message)
            return
        try:
            if self.mode == "check":
                release = parse_release(json.loads(self.data))
                self._detach()
                self.checked.emit(release)
            else:
                if self.received != self.release.size or self.digest.hexdigest() != self.release.sha256:
                    raise ValueError("Bộ cài tải thiếu hoặc sai SHA-256. Hãy tải lại.")
                self.file.flush()
                os.fsync(self.file.fileno())
                self.file.close()
                self.file = None
                path = self.folder / self.release.name
                (self.folder / "installer.part").replace(path)
                self._detach()
                self.downloaded.emit(path)
        except (ValueError, OSError, TypeError, RecursionError) as error:
            self._fail(str(error))

    def _detach(self):
        self.timer.stop()
        reply, self.reply = self.reply, None
        if reply is not None:
            if not reply.isFinished():
                reply.abort()
            reply.deleteLater()

    def cancel(self):
        self._detach()
        if self.file:
            try:
                self.file.close()
            except OSError:
                pass
            self.file = None
        if self.folder:
            try:
                (self.folder / "installer.part").unlink(missing_ok=True)
            except OSError:
                pass  # Antivirus/file locks may delay cleanup. Partial files are never reused.

    def _fail(self, message):
        self.cancel()
        self.failed.emit(message)


def launch_installer_helper(path, release):
    """Copy the helper outside the install directory so it holds no installed DLLs."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        raise OSError("Cập nhật tự động cần bản MagIDE đã đóng gói cho Windows.")
    source = Path(sys._MEIPASS) / "MagIDEUpdater.exe"
    helper = path.parent / "MagIDEUpdater.exe"
    shutil.copyfile(source, helper)
    args = [str(helper), "--parent-pid", str(os.getpid()), "--installer", str(path),
            "--sha256", release.sha256, "--size", str(release.size)]
    subprocess.Popen(args, cwd=path.parent, close_fds=True,
                     creationflags=subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS)


class UpdateDialog(QDialog):
    def __init__(self, controller):
        super().__init__(controller.window)
        self.controller = controller
        self.setWindowTitle(ui_text(ui_value('updates.UpdateDialog.__init__.setWindowTitle.1.0')))
        self.resize(ui_value('updates.UpdateDialog.__init__.resize.1.0'), ui_value('updates.UpdateDialog.__init__.resize.1.1'))
        layout = QVBoxLayout(self)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.notes = QTextBrowser()
        self.notes.setOpenExternalLinks(False)
        layout.addWidget(self.notes)
        self.progress = QProgressBar()
        self.progress.hide()
        layout.addWidget(self.progress)
        actions = QHBoxLayout()
        self.update_button = QPushButton(ui_text(ui_value('updates.UpdateDialog.__init__.QPushButton.1.0')))
        self.update_button.clicked.connect(controller.install)
        actions.addWidget(self.update_button)
        close = QPushButton(ui_text(ui_value('updates.UpdateDialog.__init__.QPushButton.2.0')))
        close.clicked.connect(self.reject)
        actions.addWidget(close)
        layout.addLayout(actions)

    def reject(self):
        self.controller.client.cancel()
        super().reject()

    def checking(self):
        self.status.setText(ui_caption(self.status, f"MagIDE {APP_VERSION} · Đang kiểm tra phiên bản mới…"))
        self.update_button.setEnabled(False)
        self.notes.clear()
        self.progress.hide()

    def available(self, release):
        if sys.platform == 'darwin':
            self.status.setText(f'MagIDE {release.version}: tải và kiểm tra SHA-256 của DMG, '
                                'thoát MagIDE rồi kéo app mới vào Applications để thay bản cũ.')
            self.update_button.setText('Tải và mở DMG')
            self.update_button.setEnabled(True)
            self.notes.setPlainText(release.notes)
            self.progress.hide()
            return
        packaged = sys.platform == "win32" and getattr(sys, "frozen", False)
        self.status.setText(ui_caption(self.status, f"Đã có MagIDE {release.version} (đang dùng {APP_VERSION}).\n"
                            "Nhấn Update để tải, cài đặt và mở lại MagIDE."
                            if packaged else f"Đã có MagIDE {release.version}. Cài bản Windows để dùng cập nhật tự động."))
        self.notes.setPlainText(release.notes)
        self.update_button.setEnabled(packaged)
        self.progress.hide()


class UpdateController(QObject):
    def __init__(self, window, *, settings=None, client=None):
        super().__init__(window)
        from PySide6.QtCore import QSettings
        self.window = window
        self.settings = settings if settings is not None else QSettings("Mage", "MagIDE-PySide6")
        self.client = client or UpdateClient(self)
        self.dialog = None
        self.release = None
        self.installer = None
        self.pending_install = False
        self.manual = False
        self.client.checked.connect(self._checked)
        self.client.failed.connect(self._failed)
        self.client.progress.connect(self._progress)
        self.client.downloaded.connect(self._downloaded)
        self.schedule = QTimer(self)
        self.schedule.setInterval(6 * 60 * 60 * 1000)
        self.schedule.timeout.connect(self.check_automatically)
        if not window.test_mode and sys.platform in ('win32', 'darwin') and getattr(sys, "frozen", False):
            QTimer.singleShot(8000, self, self.check_automatically)
            self.schedule.start()

    def check_automatically(self):
        enabled = self.settings.value("updates/check_automatically", True, type=bool)
        if enabled and not self.window._closing and not self.client.busy and not (self.dialog and self.dialog.isVisible()):
            self.manual = False
            self.client.check()

    def show(self):
        if self.dialog is None:
            self.dialog = UpdateDialog(self)
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()
        self.manual = True
        if self.client.busy:
            return
        if self.release:
            self.dialog.available(self.release)
        else:
            self.dialog.checking()
            self.client.check()

    def _checked(self, release):
        if release != self.release:
            self.installer = None
        self.release = release
        if release:
            if self.dialog is None:
                self.dialog = UpdateDialog(self)
            self.dialog.available(release)
            self.dialog.show()
        elif self.manual and self.dialog:
            self.dialog.status.setText(ui_caption(self.dialog.status, f"Bạn đang dùng phiên bản mới nhất: MagIDE {APP_VERSION}."))

    def _failed(self, message):
        if self.dialog and self.dialog.isVisible():
            self.dialog.status.setText(ui_caption(self.dialog.status, message))
            self.dialog.progress.hide()
            self.dialog.update_button.setEnabled(self.release is not None and
                                                (sys.platform == 'darwin' or
                                                 (sys.platform == 'win32' and getattr(sys, 'frozen', False))))
        else:
            self.window.statusBar().showMessage(message, 10000)

    def _progress(self, received, total):
        if self.dialog:
            self.dialog.progress.setValue(int(received * 100 / total))
            self.dialog.status.setText(ui_caption(self.dialog.status, f"Đang tải MagIDE {self.release.version} · {received / 1048576:.1f} / {total / 1048576:.1f} MiB"))

    def install(self):
        if self.client.busy or self.release is None:
            return
        if sys.platform != 'darwin' and (sys.platform != "win32" or not getattr(sys, "frozen", False)):
            self._failed("Cài bản Windows để dùng cập nhật tự động.")
            return
        if self.installer is not None and self.installer.is_file():
            self._downloaded(self.installer)
            return
        self.dialog.update_button.setEnabled(False)
        self.dialog.progress.setRange(0, 100)
        self.dialog.progress.setValue(0)
        self.dialog.progress.show()
        self.client.download(self.release)

    def _downloaded(self, path):
        self.installer = path
        self.dialog.progress.hide()
        if sys.platform == 'darwin':
            if QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
                self.dialog.status.setText('Đã mở DMG. Thoát MagIDE, kéo MagIDE.app vào Applications '
                                           'và chọn thay thế, sau đó mở lại ứng dụng. Dữ liệu cá nhân được giữ riêng.')
            else:
                self._failed(f'Không mở được DMG. Mở thủ công: {path}')
            self.dialog.update_button.setEnabled(True)
            return
        # Wait for active code generation, runs, judging or Gam tools to finish.
        gam = getattr(self.window, "gam", None)
        if self.window.core.active_job or (gam and (gam.engine.busy or gam.owned_job)):
            self._failed("Đã tải xong. Hãy dừng hoặc đợi tác vụ đang chạy kết thúc rồi nhấn Update.")
            return
        self.pending_install = True
        self.dialog.hide()
        if not self.window.close():
            self.pending_install = False
            self.dialog.available(self.release)
            self.dialog.status.setText(ui_caption(self.dialog.status, ui_value('updates.UpdateController._downloaded.setText.1.0')))
            self.dialog.show()

    def before_close(self):
        if self.pending_install:
            gam = getattr(self.window, "gam", None)
            if self.window.core.active_job or (gam and (gam.engine.busy or gam.owned_job)):
                self.pending_install = False
                QMessageBox.warning(self.window, "Chưa cập nhật", "Hãy dừng hoặc đợi tác vụ hiện tại kết thúc trước khi cập nhật.")
                return False
            try:
                launch_installer_helper(self.installer, self.release)
            except OSError as error:
                self.pending_install = False
                QMessageBox.warning(self.window, "Không khởi chạy được cập nhật", str(error))
                return False
        self.client.cancel()
        self.schedule.stop()
        return True
