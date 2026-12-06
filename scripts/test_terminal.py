"""Real ConPTY input, VT rendering, persistent shell and process-tree cleanup."""
import ctypes
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from test_m2 import APP, CORE, wait_for
from apps.desktop.main_window import MainWindow
from apps.desktop.terminal_ui import TerminalWidget
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


def exited(pid):
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.OpenProcess.argtypes=[ctypes.c_uint32,ctypes.c_int,ctypes.c_uint32]
    kernel.OpenProcess.restype=ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes=[ctypes.c_void_p,ctypes.c_uint32]
    kernel.CloseHandle.argtypes=[ctypes.c_void_p]
    handle=kernel.OpenProcess(0x100000,False,pid)
    if not handle:return True
    try:return kernel.WaitForSingleObject(handle,1000)==0
    finally:kernel.CloseHandle(handle)


@unittest.skipUnless(os.name=="nt","Windows ConPTY regression")
class TerminalTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="magide-terminal-")
        # Windows CI can supply an 8.3 TEMP alias; the shell reports its resolved path.
        self.root=(Path(self.temp.name)/"thư mục có dấu").resolve()
        self.root.mkdir()
        self.widget=TerminalWidget(lambda:self.root)
        self.raw=[]
        self.widget.output_received.connect(self.raw.append)
        self.addCleanup(self.cleanup)
        self.widget.resize(950,500);self.widget.show();self.widget.activateWindow()
        self.wait(lambda:self.widget.session is not None)
        self.wait(lambda:"PS " in self.widget.view.toPlainText())
        self.widget.send_input("Set-PSReadLineOption -HistorySaveStyle SaveNothing\r")

    def cleanup(self):
        self.widget.shutdown();self.widget.close();self.widget.deleteLater();APP.processEvents()
        for attempt in range(20):
            try:self.temp.cleanup();break
            except PermissionError:
                if attempt==19:raise
                QTest.qWait(50)

    def wait(self,predicate,seconds=12):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            APP.processEvents();QTest.qWait(15)
            if predicate():return
        self.fail("Terminal timeout: "+self.widget.status.text()+"\n"+self.widget.view.toPlainText()[-500:]+"\nRAW: "+repr("".join(self.raw)[-3000:]))

    def output(self,token):
        self.wait(lambda:token in self.widget.view.toPlainText())

    def python(self,source):
        executable=sys.executable.replace("'","''")
        self.widget.send_input("& '"+executable+"' -c "+'"'+source.replace('"','`"')+'"'+"\r")

    def test_persistent_shell_unicode_stdin_interrupt_and_resize(self):
        self.widget.send_input("Write-Output ('CWD_'+(Get-Location).Path)\r")
        self.output("CWD_"+str(self.root))
        self.widget.send_input("$terminal_value=21\r")
        self.widget.send_input("Write-Output ('VALUE_'+($terminal_value*2))\r")
        self.output("VALUE_42")
        self.python("name=input('ASK'+'_NAME> '); print('RESULT_'+name)")
        self.output("ASK_NAME> ")
        self.widget.send_input("Tiếng Việt\r")
        self.output("RESULT_Tiếng Việt")
        self.python("import time; print('BUSY_'+'START',flush=True); time.sleep(30)")
        self.output("BUSY_START")
        self.widget.view.setFocus()
        QTest.keyClick(self.widget.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        self.output("KeyboardInterrupt")
        self.wait(lambda:next((line for line in reversed(self.widget.view.toPlainText().splitlines()) if line.strip()),"").strip().startswith("PS "))
        self.widget.send_input("Write-Output ('AFTER_'+'INTERRUPT')\r")
        self.output("AFTER_INTERRUPT")
        self.widget.resize(650,360)
        self.wait(lambda:self.widget._last_size==self.widget.dimensions())
        columns=self.widget.screen.columns
        self.widget.send_input("Write-Output ('COLS_'+[Console]::WindowWidth)\r")
        self.output("COLS_"+str(columns))
        self.widget.grab().save(str(ROOT/"build/terminal-preview.png"))

    def test_shell_exit_keeps_final_output_and_does_not_restart(self):
        self.widget.send_input("Write-Output ('EXIT_'+'LAST'); exit\r")
        self.output("EXIT_LAST")
        self.wait(lambda:self.widget.session is None)
        self.widget.hide();self.widget.show();APP.processEvents()
        self.assertIsNone(self.widget.session)
        self.assertIn("EXIT_LAST",self.widget.view.toPlainText())

    def test_cmd_switch_and_keyboard_paste(self):
        old=self.widget.session.pid
        self.widget.shell.setCurrentIndex(1)
        self.wait(lambda:self.widget.session is not None and self.widget.session.pid!=old)
        self.assertTrue(exited(old))
        self.widget.send_input('set "marker=CMD_"\r')
        self.widget.send_input("echo %marker%READY\r")
        self.output("CMD_READY")
        QApplication.clipboard().setText("echo %marker%PASTE")
        self.widget.view.setFocus()
        QTest.keyClick(self.widget.view,Qt.Key.Key_V,Qt.KeyboardModifier.ControlModifier)
        QTest.keyClick(self.widget.view,Qt.Key.Key_Return)
        self.output("CMD_PASTE")

    def test_shutdown_kills_shell_and_children(self):
        shell_pid=self.widget.session.pid
        self.python("import subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); print('CHILD_'+str(p.pid),flush=True); time.sleep(60)")
        self.wait(lambda:re.search(r"CHILD_(\d+)",self.widget.view.toPlainText()) is not None)
        child_pid=int(re.search(r"CHILD_(\d+)",self.widget.view.toPlainText())[1])
        self.widget.shutdown()
        self.assertTrue(exited(shell_pid))
        self.assertTrue(exited(child_pid))
        self.assertIsNone(self.widget.session)


class TerminalIntegrationTests(unittest.TestCase):
    def test_lazy_start_log_isolation_workspace_layout_and_close(self):
        with tempfile.TemporaryDirectory(prefix="terminal-window-") as temporary:
            root=Path(temporary)
            window=MainWindow(CORE,test_mode=True,recovery_dir=root/"recovery")
            window.show();APP.processEvents()
            try:
                self.assertIsNone(window.shell_terminal.session)
                self.assertEqual(window.shell_terminal.cwd_provider(),Path.home())
                window.terminal.appendPlainText("Application log is not a shell command")
                self.assertIsNone(window.shell_terminal.session)
                with patch('apps.desktop.main_window.QFileDialog.getExistingDirectory',return_value=str(root)):
                    window.choose_folder()
                window.workspace.set_preset("code")
                window.show_panel("terminal")
                window.terminal_tabs.setCurrentIndex(0)
                wait_for(lambda:window.shell_terminal.session is not None,seconds=15)
                wait_for(lambda:"PS " in window.shell_terminal.view.toPlainText(),seconds=15)
                pid=window.shell_terminal.session.pid
                self.assertNotIn("Application log",window.shell_terminal.view.toPlainText())
                window.shell_terminal.send_input("Write-Output ('WINDOW_'+'TERMINAL')\r")
                wait_for(lambda:"WINDOW_TERMINAL" in window.shell_terminal.view.toPlainText(),seconds=15)
                window.workspace.set_preset("legacy");window.show_panel("terminal")
                APP.processEvents()
                self.assertEqual(window.shell_terminal.session.pid,pid)
                window.show_terminal_log()
                self.assertEqual(window.terminal_tabs.currentWidget(),window.terminal)
                window.close();APP.processEvents()
                self.assertIsNone(window.shell_terminal.session)
                if os.name=="nt":self.assertTrue(exited(pid))
            finally:
                window.close();window.deleteLater();APP.processEvents()


if __name__=="__main__":
    unittest.main(verbosity=2)
