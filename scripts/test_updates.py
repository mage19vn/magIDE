"""Offline updater regressions: real Qt signals, release protocol and installer handoff."""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import traceback
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PySide6.QtCore import QIODevice, QSettings, QUrl
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QApplication, QMessageBox
from apps.desktop.updates import (
    APP_VERSION, LATEST_URL, MAX_METADATA, REPOSITORY, UpdateClient, UpdateController,
    launch_installer_helper, parse_release, trusted_asset_url, version_tuple,
)
from scripts.update_helper import installer_command, run_update, verify_installer, wait_for_parent

APP = QApplication.instance() or QApplication([])
APP.setQuitOnLastWindowClosed(False)
SLOT_ERRORS = []


def slot_exception(kind, value, tb):
    SLOT_ERRORS.append(value)
    traceback.print_exception(kind, value, tb)


sys.excepthook = slot_exception
PAYLOAD = b"MZ" + b"installer fixture\x00" * 200


def release_data(version="9.0.0"):
    name = (f'MagIDE-{version}-macos-arm64.dmg' if sys.platform == 'darwin'
            else f"MagIDE-Setup-{version}-windows-x64.exe")
    return dict(tag_name=f"v{version}", draft=False, prerelease=False, body="Notes <script>never HTML</script>",
                assets=[dict(name=name, size=len(PAYLOAD), digest="sha256:" + hashlib.sha256(PAYLOAD).hexdigest(),
                             browser_download_url=f"https://github.com/{REPOSITORY}/releases/download/v{version}/{name}")])


class FakeReply(QNetworkReply):
    def __init__(self, request):
        super().__init__()
        self.setUrl(request.url())
        self.setAttribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute, 200)
        self.pending = bytearray()
        self.open(QIODevice.OpenModeFlag.ReadOnly | QIODevice.OpenModeFlag.Unbuffered)

    def readData(self, size):
        chunk = bytes(self.pending[:size])
        del self.pending[:size]
        return chunk

    def bytesAvailable(self):
        return len(self.pending) + super().bytesAvailable()

    def abort(self):
        self.setFinished(True)
        self.finished.emit()

    def deliver(self, data=b"", *, status=200, redirect=None, error=None, finish=True):
        self.setAttribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute, status)
        if redirect:
            self.setAttribute(QNetworkRequest.Attribute.RedirectionTargetAttribute, QUrl(redirect))
        if error:
            self.setError(error, "fixture network error")
        self.pending.extend(data)
        self.readyRead.emit()
        if finish:
            self.setFinished(True)
            self.finished.emit()


class FakeManager:
    def __init__(self):
        self.replies = []
        self.requests = []

    def get(self, request):
        self.requests.append(request)
        reply = FakeReply(request)
        self.replies.append(reply)
        return reply


class ReleaseTests(unittest.TestCase):
    def test_numeric_version_order(self):
        self.assertGreater(version_tuple("v0.10.0"), version_tuple("0.9.10"))
        for bad in (None, "", "v1.0", "1.0.0-beta", "1.0.0/../../x", "1.0.0\n"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                version_tuple(bad)

    def test_latest_and_older_are_no_update(self):
        self.assertIsNone(parse_release(release_data(APP_VERSION)))
        self.assertIsNone(parse_release(release_data("0.7.2")))

    def test_new_stable_release(self):
        release = parse_release(release_data())
        self.assertEqual(release.version, "9.0.0")
        self.assertEqual(release.sha256, hashlib.sha256(PAYLOAD).hexdigest())

    def test_canonical_github_owner_repo_casing(self):
        data = release_data()
        data["assets"][0]["browser_download_url"] = data["assets"][0]["browser_download_url"].replace(REPOSITORY, REPOSITORY.upper())
        self.assertEqual(parse_release(data).version, "9.0.0")

    def test_skip_drafts_and_prereleases(self):
        for key in ("draft", "prerelease"):
            data = release_data()
            data[key] = True
            self.assertIsNone(parse_release(data))

    def test_invalid_metadata_fails_closed(self):
        for field, value in (("digest", None), ("digest", "sha256:bad"), ("size", -1),
                             ("size", True), ("size", 2**31), ("browser_download_url", "http://github.com/x"),
                             ("browser_download_url", "https://evil.example/setup.exe"),
                             ("name", "MagIDE.zip"), ("browser_download_url", release_data("8.0.0")["assets"][0]["browser_download_url"])):
            data = release_data()
            data["assets"][0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                parse_release(data)
        data = release_data()
        data["assets"].append(copy.deepcopy(data["assets"][0]))
        with self.assertRaises(ValueError):
            parse_release(data)

    def test_redirect_host_restrictions(self):
        self.assertTrue(trusted_asset_url("https://release-assets.githubusercontent.com/path?token=x"))
        self.assertFalse(trusted_asset_url("https://release-assets.githubusercontent.com/path", initial=True))
        for url in ("http://release-assets.githubusercontent.com/x", "file:///tmp/x", "https://github.com.evil/x",
                    "https://github.com/other/repo/releases/download/x", "https://user@github.com/x",
                    "https://release-assets.githubusercontent.com:80/x", "https://github.com:bad/x"):
            self.assertFalse(trusted_asset_url(url))


class NetworkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.manager = FakeManager()
        self.client = UpdateClient(manager=self.manager, cache_dir=self.temp.name)
        self.checked, self.downloaded, self.errors = [], [], []
        self.client.checked.connect(self.checked.append)
        self.client.downloaded.connect(self.downloaded.append)
        self.client.failed.connect(self.errors.append)
        self.release = parse_release(release_data())

    def tearDown(self):
        self.client.cancel()
        self.client.deleteLater()
        APP.processEvents()
        self.temp.cleanup()

    def test_github_check_headers_and_json(self):
        self.client.check()
        request = self.manager.requests[-1]
        self.assertEqual(request.url().toString(), LATEST_URL)
        self.assertTrue(bytes(request.rawHeader("User-Agent")).startswith(b"MagIDE/"))
        self.manager.replies[-1].deliver(json.dumps(release_data()).encode())
        self.assertEqual(self.checked, [self.release])
        self.assertFalse(self.client.busy)

    def test_bad_json_and_oversized_metadata(self):
        for body in (b"not json", b"x" * (MAX_METADATA + 1), b"[" * 2000 + b"]" * 2000):
            self.client.check()
            self.manager.replies[-1].deliver(body)
            self.assertFalse(self.client.busy)
        self.assertEqual(len(self.errors), 3)

    def test_http_and_network_errors(self):
        for status in (404, 403, 429, 500):
            self.client.check()
            self.manager.replies[-1].deliver(status=status)
        self.client.check()
        self.manager.replies[-1].deliver(status=None, error=QNetworkReply.NetworkError.HostNotFoundError)
        self.assertEqual(len(self.errors), 5)
        self.assertFalse(self.checked)

    def test_streamed_download_verified_and_renamed(self):
        self.client.download(self.release)
        reply = self.manager.replies[-1]
        reply.deliver(PAYLOAD[:70], finish=False)
        self.assertFalse(self.downloaded)
        reply.deliver(PAYLOAD[70:])
        self.assertEqual(self.downloaded[0].read_bytes(), PAYLOAD)
        self.assertFalse((self.client.folder / "installer.part").exists())

    def test_hash_mismatch_truncation_and_overflow_delete_partial(self):
        for body in (PAYLOAD[:-1], b"X" + PAYLOAD[1:], PAYLOAD + b"x"):
            self.client.download(self.release)
            self.manager.replies[-1].deliver(body)
            self.assertFalse((self.client.folder / "installer.part").exists())
        self.assertEqual(len(self.errors), 3)
        self.assertFalse(self.downloaded)

    def test_download_error_and_disk_error(self):
        self.client.download(self.release)
        self.manager.replies[-1].deliver(PAYLOAD[:40], finish=False)
        self.manager.replies[-1].deliver(status=500)
        self.assertFalse((self.client.folder / "installer.part").exists())
        self.client.download(self.release)
        with patch.object(self.client, "file", Mock(wraps=self.client.file)) as file:
            file.write.side_effect = OSError("disk full")
            self.manager.replies[-1].deliver(PAYLOAD)
        self.assertEqual(len(self.errors), 2)

    def test_cancel_does_not_emit_error_or_install(self):
        self.client.download(self.release)
        reply = self.manager.replies[-1]
        reply.deliver(PAYLOAD[:20], finish=False)
        self.client.cancel()
        reply.deliver(PAYLOAD[20:])
        self.assertFalse(self.client.busy)
        self.assertFalse(self.downloaded)
        self.assertFalse(self.errors)
        self.assertFalse((self.client.folder / "installer.part").exists())

    def test_timeout_cleans_up(self):
        self.client.download(self.release)
        self.client.timer.timeout.emit()
        self.assertEqual(len(self.errors), 1)
        self.assertFalse(self.client.busy)
        self.assertFalse((self.client.folder / "installer.part").exists())

    def test_redirect_to_github_asset_cdn(self):
        self.client.download(self.release)
        self.manager.replies[-1].deliver(status=302, redirect="https://release-assets.githubusercontent.com/file")
        self.assertEqual(len(self.manager.requests), 2)
        self.manager.replies[-1].deliver(PAYLOAD)
        self.assertEqual(len(self.downloaded), 1)

    def test_reject_redirect_to_insecure_or_foreign_host_and_loops(self):
        for url in ("http://release-assets.githubusercontent.com/x", "https://evil.example/x"):
            self.client.download(self.release)
            self.manager.replies[-1].deliver(status=302, redirect=url)
            self.assertFalse(self.client.busy)
        self.client.download(self.release)
        for _ in range(6):
            self.manager.replies[-1].deliver(status=302, redirect="https://release-assets.githubusercontent.com/x")
        self.assertFalse(self.client.busy)
        self.assertEqual(len(self.errors), 3)


class HelperTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="magide update spaces ")
        self.path = Path(self.temp.name) / release_data()["assets"][0]["name"]
        self.path.write_bytes(PAYLOAD)
        self.args = argparse.Namespace(installer=self.path, parent_pid=os.getpid(), size=len(PAYLOAD),
                                       sha256=hashlib.sha256(PAYLOAD).hexdigest())

    def tearDown(self):
        self.temp.cleanup()

    def test_wait_before_install_and_delete_only_on_success(self):
        calls = []
        def run(command, **kwargs):
            calls.append("install")
            self.assertEqual(command[0], str(self.path))
            self.assertIn("/NORESTART", command)
            self.assertIn("/MAGIDEUPDATE=1", command)
            self.assertIn("/NOCLOSEAPPLICATIONS", command)
            return subprocess.CompletedProcess(command, 0)
        run_update(self.args, wait=lambda pid: calls.append("wait"), run=run)
        self.assertEqual(calls, ["wait", "install"])
        self.assertFalse(self.path.exists())

    def test_tampered_installer_is_never_executed(self):
        self.path.write_bytes(b"X" + PAYLOAD[1:])
        run = Mock()
        with self.assertRaises(ValueError):
            run_update(self.args, wait=Mock(), run=run)
        run.assert_not_called()

    def test_tampering_while_waiting_is_caught(self):
        run = Mock()
        with self.assertRaises(ValueError):
            run_update(self.args, wait=lambda pid: self.path.write_bytes(b"MZchanged"), run=run)
        run.assert_not_called()

    def test_setup_failure_keeps_installer_and_reports_exit_code(self):
        run = Mock(return_value=subprocess.CompletedProcess([], 5))
        with self.assertRaisesRegex(RuntimeError, "5"):
            run_update(self.args, wait=Mock(), run=run)
        self.assertTrue(self.path.exists())

    @unittest.skipUnless(sys.platform == "win32", "Windows launch arguments")
    def test_handoff_copies_helper_outside_install_folder(self):
        bundle = Path(self.temp.name) / "installed" / "_internal"
        bundle.mkdir(parents=True)
        (bundle / "MagIDEUpdater.exe").write_bytes(b"helper fixture")
        with patch.object(sys, "frozen", True, create=True), patch.object(sys, "_MEIPASS", str(bundle), create=True), patch("apps.desktop.updates.subprocess.Popen") as spawn:
            launch_installer_helper(self.path, parse_release(release_data()))
        command = spawn.call_args.args[0]
        self.assertEqual(command[0], str(self.path.parent / "MagIDEUpdater.exe"))
        self.assertEqual(Path(command[0]).read_bytes(), b"helper fixture")
        self.assertEqual(spawn.call_args.kwargs["cwd"], self.path.parent)
        self.assertNotIn("shell", spawn.call_args.kwargs)

    @unittest.skipUnless(sys.platform == "win32", "Windows process handles")
    def test_real_process_wait_and_timeout(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(1)"])
        try:
            with self.assertRaises(RuntimeError):
                wait_for_parent(child.pid, timeout_ms=1)
            wait_for_parent(child.pid, timeout_ms=10000)
            self.assertEqual(child.wait(), 0)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()


@unittest.skipUnless(sys.platform == 'win32', 'Windows installer handoff; macOS DMG tested in test_macos.py')
class WindowIntegrationTests(unittest.TestCase):
    def setUp(self):
        from apps.desktop.main_window import MainWindow
        self.temp = tempfile.TemporaryDirectory()
        self.window = MainWindow(Path(self.temp.name) / "missing-core.exe", test_mode=True,
                                 recovery_dir=Path(self.temp.name) / "recovery")
        self.controller = self.window.updates
        self.controller.release = parse_release(release_data())
        self.controller.show()
        self.path = Path(self.temp.name) / self.controller.release.name
        self.path.write_bytes(PAYLOAD)

    def tearDown(self):
        self.controller.pending_install = False
        self.window.test_mode = True
        self.window.close()
        self.window.deleteLater()
        APP.processEvents()
        self.temp.cleanup()

    def test_source_build_cannot_install(self):
        with patch("apps.desktop.updates.launch_installer_helper") as launch:
            self.controller.install()
            launch.assert_not_called()
            self.assertIn("Windows", self.controller.dialog.status.text())

    def test_cancelled_close_never_starts_installer(self):
        self.window.test_mode = False
        self.window.preferences["auto_save"] = False
        with patch.object(self.window, "maybe_save", return_value=False), patch("apps.desktop.updates.launch_installer_helper") as launch:
            self.controller._downloaded(self.path)
            launch.assert_not_called()
        self.assertFalse(self.window._closing)
        self.assertFalse(self.controller.pending_install)

    def test_recovery_failure_aborts_update(self):
        with patch.object(self.window, "checkpoint_recovery", return_value=False), patch.object(QMessageBox, "warning"), patch("apps.desktop.updates.launch_installer_helper") as launch:
            self.controller._downloaded(self.path)
            launch.assert_not_called()
        self.assertFalse(self.window._closing)

    def test_running_job_defers_update(self):
        self.window.core.active_job = "running"
        with patch("apps.desktop.updates.launch_installer_helper") as launch:
            self.controller._downloaded(self.path)
            launch.assert_not_called()
        self.window.core.active_job = None
        self.assertIn("tác vụ", self.controller.dialog.status.text())

    def test_helper_spawn_failure_keeps_window_open(self):
        with patch("apps.desktop.updates.launch_installer_helper", side_effect=OSError("missing helper")), patch.object(QMessageBox, "warning"):
            self.controller._downloaded(self.path)
        self.assertFalse(self.window._closing)

    def test_successful_handoff_preserves_draft(self):
        self.window.editor.setPlainText("print('draft preserved')")
        with patch("apps.desktop.updates.launch_installer_helper") as launch:
            self.controller._downloaded(self.path)
            launch.assert_called_once_with(self.path, self.controller.release)
        self.assertTrue(self.window._closing)
        self.assertTrue(list(self.window.recovery.root.glob("*.json")))

    def test_automatic_check_can_be_disabled(self):
        self.controller.settings.setValue("updates/check_automatically", False)
        with patch.object(self.controller.client, "check") as check:
            self.controller.check_automatically()
            check.assert_not_called()


if __name__ == "__main__":
    result = unittest.main(verbosity=2, exit=False).result
    sys.exit(0 if result.wasSuccessful() and not SLOT_ERRORS else 1)
