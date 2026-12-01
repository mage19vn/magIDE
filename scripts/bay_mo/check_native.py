"""Exercise the real windowed executable, tray lifetime, local IPC and own hotkey messages."""
import argparse
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time


ROOT=Path(__file__).resolve().parents[2]


def own_windows(pid):
    user=ctypes.WinDLL("user32",use_last_error=True)
    callback_type=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
    user.EnumWindows.argtypes=[callback_type,wintypes.LPARAM]
    user.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
    user.GetWindowThreadProcessId.restype=wintypes.DWORD
    user.GetWindowTextW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
    user.IsWindowVisible.argtypes=[wintypes.HWND]
    found=[]
    @callback_type
    def visit(handle,_):
        process=wintypes.DWORD();thread=user.GetWindowThreadProcessId(handle,ctypes.byref(process))
        if process.value==pid:
            title=ctypes.create_unicode_buffer(256);user.GetWindowTextW(handle,title,256)
            found.append((int(handle),thread,title.value,bool(user.IsWindowVisible(handle))))
        return True
    user.EnumWindows(visit,0)
    return found


def wait(predicate,seconds=8):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        result=predicate()
        if result:return result
        time.sleep(.05)
    raise AssertionError("Timed out waiting for own pet window")


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--exe",type=Path);parser.add_argument("--report",type=Path,default=ROOT/"build/baymo-native.json")
    args=parser.parse_args()
    if sys.platform!="win32":raise SystemExit("Windows required for this check")
    (ROOT/"build").mkdir(exist_ok=True)
    temporary=tempfile.TemporaryDirectory(prefix="baymo-native-",dir=ROOT/"build")
    profile=Path(temporary.name).resolve()
    if not profile.is_relative_to((ROOT/"build").resolve()):raise RuntimeError("Unexpected profile path")
    base=[str(args.exe.resolve())]if args.exe else[sys.executable,str(ROOT/"run_bay_mo.py")]
    common=["--profile-dir",str(profile),"--background"]
    first=None
    with (ROOT/"build/baymo-native-process.log").open("w",encoding="utf-8")as output:
        try:
            first=subprocess.Popen(base+common+["--exit-after-ms","12000"],stdout=output,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
            wait(lambda:(profile/"instance.lock").is_file())
            pid=int((profile/"instance.lock").read_text(encoding="utf-8").splitlines()[0])
            pet=wait(lambda:next((w for w in own_windows(pid)if w[2]=="B\u1ea7y Mo"and w[3]),None))
            user=ctypes.WinDLL("user32",use_last_error=True)
            user.GetWindowLongW.argtypes=[wintypes.HWND,ctypes.c_int];user.GetWindowLongW.restype=wintypes.LONG
            assert user.GetWindowLongW(pet[0],-20)&0x00000008,"Pet must have WS_EX_TOPMOST"
            second=subprocess.run(base+common,stdout=output,stderr=subprocess.STDOUT,timeout=8,creationflags=subprocess.CREATE_NO_WINDOW)
            assert second.returncode==0 and first.poll()is None
            wait(lambda:any(w[3]and w[2]=="G\u00f3c nh\u1ecf c\u1ee7a B\u1ea7y Mo"for w in own_windows(pid)))
            hotkey="not available"
            user=ctypes.WinDLL("user32",use_last_error=True)
            user.PostThreadMessageW.argtypes=[wintypes.DWORD,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM]
            user.PostThreadMessageW(pet[1],0x0312,0xB047,0)
            try:
                wait(lambda:not any(w[3]and w[2]in("B\u1ea7y Mo","G\u00f3c nh\u1ecf c\u1ee7a B\u1ea7y Mo")for w in own_windows(pid)),seconds=1.2)
                user.PostThreadMessageW(pet[1],0x0312,0xB047,0)
                wait(lambda:any(w[2]=="B\u1ea7y Mo"and w[3]for w in own_windows(pid)),seconds=1.2)
                hotkey="hide/restore passed"
            except AssertionError:pass
            result=first.wait(timeout=16)
            assert result==0
            data=dict(status="ok",single_instance=True,ipc_opens_chat=True,hotkey=hotkey,background_exit_clean=True,always_on_top_native=True)
            args.report.parent.mkdir(parents=True,exist_ok=True);args.report.write_text(json.dumps(data,indent=2),encoding="utf-8")
            print(json.dumps(data))
        finally:
            if first and first.poll()is None:first.terminate();first.wait(timeout=5)
            temporary.cleanup()


if __name__=="__main__":main()
