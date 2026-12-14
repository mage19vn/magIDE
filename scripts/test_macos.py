"""Cross-platform port regressions plus real POSIX PTY tests on macOS/Linux."""
import copy
import hashlib
import os
from pathlib import Path
import signal
import sys
import tempfile
import time
import plistlib
import re
import subprocess
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from apps.desktop import toolchains, submission_progress, updates
from apps.desktop.terminal_backend import PtySession
from scripts import package_macos
from apps.desktop.terminal_ui import TerminalView
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

APP = QApplication.instance() or QApplication([])


class PortTests(unittest.TestCase):
    def test_mac_menu_roles_and_native_dialog_flags(self):
        from apps.desktop.main_window import MainWindow
        from apps.desktop.ui_config import ui_window_flags
        from PySide6.QtGui import QAction
        with patch.object(sys, 'platform', 'darwin'), patch.object(toolchains, 'apple_compiler', return_value='clang++'):
            flags = ui_window_flags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
            self.assertFalse(flags & Qt.WindowType.FramelessWindowHint)
            self.assertFalse(flags & Qt.WindowType.CustomizeWindowHint)
            window = MainWindow(ROOT / 'missing-core', test_mode=True)
            try:
                roles = {a.menuRole() for a in window.findChildren(QAction)}
                self.assertTrue({QAction.MenuRole.AboutRole, QAction.MenuRole.PreferencesRole,
                                 QAction.MenuRole.QuitRole}.issubset(roles))
            finally:
                window.close()
                window.deleteLater()
                APP.processEvents()

    def test_nested_signatures_precede_outer_bundle_and_use_qt_entitlements(self):
        with tempfile.TemporaryDirectory() as folder:
            app = Path(folder) / 'MagIDE.app'
            helper = app / 'Contents/Frameworks/QtWebEngineProcess.app/Contents/MacOS/QtWebEngineProcess'
            helper.parent.mkdir(parents=True)
            helper.write_bytes(b'\xcf\xfa\xed\xfe' + b'fixture')
            permissions = app / 'Contents/Resources/QtWebEngineProcess.entitlements'
            permissions.parent.mkdir(parents=True)
            permissions.write_bytes(plistlib.dumps({'com.apple.security.cs.allow-jit': True}))
            with patch.object(package_macos, 'run') as run:
                package_macos.sign_bundle(app, 'Developer ID fixture')
            calls = [list(call.args) for call in run.call_args_list]
            signing = [args for args in calls if args[0] == 'codesign' and '--sign' in args]
            self.assertEqual(signing[-1][-1], app)
            self.assertEqual(signing[0][-1], helper)
            self.assertIn('--entitlements', signing[0])
            self.assertTrue(all('--deep' not in args for args in signing))
            self.assertEqual(calls[-1][:3], ['codesign', '--verify', '--deep'])

    def test_signing_refuses_to_guess_missing_qt_entitlements(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(package_macos, 'run') as run:
            with self.assertRaises(RuntimeError):
                package_macos.sign_bundle(Path(folder), '-')
            run.assert_not_called()

    def test_frozen_runtime_does_not_use_gui_executable(self):
        with tempfile.TemporaryDirectory(prefix='Mac runtime ') as folder:
            runtime = Path(folder) / 'python/bin/python3'
            runtime.parent.mkdir(parents=True)
            runtime.touch()
            with patch.object(sys, 'platform', 'darwin'), patch.object(sys, 'frozen', True, create=True), \
                    patch.object(sys, '_MEIPASS', folder, create=True):
                self.assertEqual(toolchains.runtime_python(), str(runtime))
                self.assertNotEqual(toolchains.runtime_python(), sys.executable)

    def test_finder_compiler_and_explicit_override(self):
        with tempfile.TemporaryDirectory() as folder:
            compiler = Path(folder) / 'clang++'
            compiler.touch()
            with patch.object(sys, 'platform', 'darwin'), \
                    patch.object(toolchains.subprocess, 'run', return_value=Mock(stdout=str(compiler))), \
                    patch.object(toolchains.shutil, 'which', return_value=None):
                self.assertEqual(toolchains.resolve_tools({})['cpp'], str(compiler))
                self.assertEqual(toolchains.resolve_tools({'cpp': '/custom/g++-16'})['cpp'], '/custom/g++-16')

    def test_missing_clt_has_no_install_side_effect(self):
        with patch.object(toolchains.subprocess, 'run', side_effect=OSError('missing')) as run:
            self.assertEqual(toolchains.apple_compiler(), 'clang++')
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[0], ['/usr/bin/xcrun', '--find', 'clang++'])

    def test_bundled_progress_survives_app_relocation(self):
        with tempfile.TemporaryDirectory() as folder:
            results = []
            for name in ('Applications/MagIDE.app', 'other/MagIDE.app'):
                bundle = Path(folder) / name / 'Contents/Resources'
                source = bundle / 'examples/contests/demo/problem.mgj'
                with patch.object(sys, 'platform', 'darwin'), patch.object(sys, 'frozen', True, create=True), \
                        patch.object(sys, '_MEIPASS', str(bundle), create=True):
                    results.append(submission_progress.sidecar_path(source))
                    self.assertFalse(results[-1].is_relative_to(bundle))
            self.assertEqual(*results)

    def test_readonly_package_uses_application_data(self):
        with patch.object(sys, 'platform', 'darwin'), patch.object(submission_progress.os, 'access', return_value=False):
            target = submission_progress.sidecar_path(ROOT / 'examples/problems/DZERO27.json')
            self.assertNotEqual(target.parent, ROOT / 'examples/problems')

    def test_resources_outside_meipass_frameworks_still_belong_to_bundle(self):
        contents = ROOT / 'build/test/MagIDE.app/Contents'
        with patch.object(sys, 'platform', 'darwin'), patch.object(sys, 'frozen', True, create=True), \
                patch.object(sys, '_MEIPASS', str(contents / 'Frameworks'), create=True), \
                patch.object(submission_progress.os, 'access', return_value=True):
            path = submission_progress.sidecar_path(contents / 'Resources/examples/demo.mgj')
            self.assertFalse(path.is_relative_to(contents))

    def test_macos_shortcuts_copy_and_interrupt_are_distinct(self):
        view = TerminalView()
        self.addCleanup(view.deleteLater)
        sent = []
        view.input_ready.connect(sent.append)
        with patch.object(sys, 'platform', 'darwin'):
            view.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_C, Qt.KeyboardModifier.MetaModifier, 'c'))
            self.assertEqual(sent, ['\x03'])
            view.setPlainText('copy me')
            view.selectAll()
            view.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier, 'c'))
            self.assertEqual(APP.clipboard().text(), 'copy me')
            self.assertEqual(sent, ['\x03'])

    def release(self):
        name = 'MagIDE-9.0.0-macos-arm64.dmg'
        asset = dict(name=name, size=20, digest='sha256:' + hashlib.sha256(b'fixture').hexdigest(),
                     browser_download_url=f'https://github.com/{updates.REPOSITORY}/releases/download/v9.0.0/{name}')
        return dict(tag_name='v9.0.0', assets=[asset])

    def test_mac_update_rejects_windows_asset_and_bad_digest(self):
        with patch.object(sys, 'platform', 'darwin'):
            data = self.release()
            self.assertTrue(updates.parse_release(data).name.endswith('-macos-arm64.dmg'))
            bad = copy.deepcopy(data)
            bad['assets'][0]['name'] = 'MagIDE-Setup-9.0.0-windows-x64.exe'
            with self.assertRaises(ValueError):
                updates.parse_release(bad)
            bad = copy.deepcopy(data)
            bad['assets'][0]['digest'] = 'sha256:invalid'
            with self.assertRaises(ValueError):
                updates.parse_release(bad)

    def test_mac_update_opens_verified_dmg_without_closing_or_windows_helper(self):
        controller = Mock()
        with patch.object(sys, 'platform', 'darwin'), \
                patch.object(updates.QDesktopServices, 'openUrl', return_value=True) as open_url, \
                patch.object(updates, 'launch_installer_helper') as helper:
            updates.UpdateController._downloaded(controller, Path('/tmp/MagIDE.dmg'))
            open_url.assert_called_once()
            helper.assert_not_called()
            controller.window.close.assert_not_called()
            self.assertIn('Applications', controller.dialog.status.setText.call_args.args[0])


@unittest.skipIf(os.name == 'nt', 'Real POSIX PTY requires macOS or Linux')
class PosixTerminalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='PTY tiếng Việt ')
        self.session = PtySession(['/bin/sh', '-i'], self.temp.name, columns=91, rows=29)
        self.text = ''
        self.addCleanup(self.cleanup)

    def cleanup(self):
        self.session.close()
        self.temp.cleanup()

    def wait(self, marker):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            self.text += self.session.read()
            if marker in self.text:
                return
            time.sleep(.02)
        self.fail(f'Missing {marker!r}: {self.text!r}')

    def test_controlling_tty_unicode_resize_and_ctrl_c(self):
        self.session.write("printf 'TTY_%s\\n' READY; tty; stty size\r")
        self.wait('TTY_READY')
        self.wait('29 91')
        self.assertNotIn('no job control', self.text.lower())
        self.session.resize(100, 35)
        self.session.write("stty size; printf 'Việt_%s\\n' Nam\r")
        self.wait('35 100')
        self.wait('Việt_Nam')
        self.session.write('sleep 30\r')
        time.sleep(.2)
        self.session.write('\x03')
        self.session.write("printf 'AFTER_%s\\n' INTERRUPT\r")
        self.wait('AFTER_INTERRUPT')
        self.session.close()
        self.assertFalse(self.session.isalive())

    def test_shutdown_cleans_background_job_outside_shell_group(self):
        self.session.write("sleep 30 & printf 'CHILD_PID=%s\\n' $!\r")
        self.wait('CHILD_PID=')
        deadline = time.monotonic() + 5
        match = re.search(r'CHILD_PID=(\d+)', self.text)
        while not match and time.monotonic() < deadline:
            self.text += self.session.read()
            match = re.search(r'CHILD_PID=(\d+)', self.text)
            time.sleep(.02)
        self.assertIsNotNone(match, self.text)
        pid = int(match.group(1))
        self.session.close()
        state = subprocess.run(['/bin/ps', '-p', str(pid), '-o', 'stat='], capture_output=True, text=True)
        self.assertTrue(not state.stdout.strip() or state.stdout.strip().startswith('Z'), state.stdout)


if __name__ == '__main__':
    unittest.main(verbosity=2)
