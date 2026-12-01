"""Optional Windows integration: one hotkey and user-controlled startup."""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import sys

from PySide6.QtCore import QAbstractNativeEventFilter


def keep_above(widget):
    """Reassert the desktop overlay without taking focus or overriding explicit Hide."""
    if sys.platform != "win32" or not widget.isVisible():return
    user=ctypes.WinDLL("user32",use_last_error=True)
    user.SetWindowPos.argtypes=[wintypes.HWND,wintypes.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,wintypes.UINT]
    user.SetWindowPos(wintypes.HWND(int(widget.winId())),wintypes.HWND(-1),0,0,0,0,0x0001|0x0002|0x0010|0x0040)


def startup_command():
    executable = str(Path(sys.executable).resolve())
    if getattr(sys, "frozen", False): return '"'+executable+'" --background'
    script = Path(__file__).resolve().parents[2] / "run_bay_mo.py"
    return '"'+executable+'" "'+str(script)+'" --background'


def set_startup(enabled):
    if sys.platform != "win32":
        if enabled: raise OSError("Khởi động cùng máy hiện hỗ trợ Windows.")
        return
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as key:
        if enabled: winreg.SetValueEx(key, "BayMoDesktopPet", 0, winreg.REG_SZ, startup_command())
        else:
            try: winreg.DeleteValue(key, "BayMoDesktopPet")
            except FileNotFoundError: pass


def foreground_fullscreen():
    if sys.platform != "win32": return False
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetForegroundWindow.restype = wintypes.HWND
    user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]; user.MonitorFromWindow.restype = wintypes.HANDLE
    class Info(ctypes.Structure):
        _fields_ = [("size",wintypes.DWORD),("monitor",wintypes.RECT),("work",wintypes.RECT),("flags",wintypes.DWORD)]
    user.GetMonitorInfoW.argtypes = [wintypes.HANDLE,ctypes.POINTER(Info)]
    window = user.GetForegroundWindow()
    if not window: return False
    process = wintypes.DWORD(); user.GetWindowThreadProcessId(window,ctypes.byref(process))
    if process.value == os.getpid(): return False
    rect = wintypes.RECT(); info = Info(); info.size = ctypes.sizeof(info)
    if not user.GetWindowRect(window,ctypes.byref(rect)) or not user.GetMonitorInfoW(user.MonitorFromWindow(window,2),ctypes.byref(info)): return False
    return rect.left <= info.monitor.left+1 and rect.top <= info.monitor.top+1 and rect.right >= info.monitor.right-1 and rect.bottom >= info.monitor.bottom-1


class Hotkey(QAbstractNativeEventFilter):
    ID = 0xB047
    def __init__(self, callback):
        super().__init__(); self.callback = callback; self.registered = False
        if sys.platform == "win32":
            self.user = ctypes.WinDLL("user32", use_last_error=True)
            self.user.RegisterHotKey.argtypes = [wintypes.HWND,ctypes.c_int,wintypes.UINT,wintypes.UINT]
            self.user.UnregisterHotKey.argtypes = [wintypes.HWND,ctypes.c_int]
            self.registered = bool(self.user.RegisterHotKey(None,self.ID,0x4000|0x0001|0x0002,ord("M")))

    def nativeEventFilter(self, event_type, message):
        if self.registered and event_type in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            native = wintypes.MSG.from_address(int(message))
            if native.message == 0x0312 and native.wParam == self.ID:
                self.callback(); return True, 0
        return False, 0

    def close(self):
        if self.registered: self.user.UnregisterHotKey(None,self.ID); self.registered = False
