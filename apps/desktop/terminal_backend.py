"""Local pseudoterminals with process-tree cleanup; no shell command interpolation."""
import codecs
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time


def shell_choices():
    if os.name == "nt":
        system=Path(os.environ.get("SystemRoot",r"C:\Windows"))/"System32"
        powershell=shutil.which("pwsh") or str(system/"WindowsPowerShell/v1.0/powershell.exe")
        return [("PowerShell",[powershell,"-NoLogo","-NoProfile"]),("Command Prompt",[str(system/"cmd.exe"),"/Q"])]
    shell = os.environ.get('SHELL')
    if not shell:
        try:
            import pwd
            shell = pwd.getpwuid(os.getuid()).pw_shell
        except (ImportError, KeyError, OSError):
            pass
    return [("Shell",[shell or "/bin/sh","-i"])]


def posix_descendants(parent):
    """Include interactive jobs that have moved out of the shell's process group."""
    try:
        result = subprocess.run(['/bin/ps', '-axo', 'pid=,ppid='],
                                capture_output=True, text=True, check=True, timeout=2)
        pairs = [tuple(map(int, line.split())) for line in result.stdout.splitlines() if line.strip()]
        descendants, pending = [], [parent]
        while pending:
            current = pending.pop()
            children = [pid for pid, ppid in pairs if ppid == current and pid != parent]
            descendants.extend(children)
            pending.extend(children)
        return descendants
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


class WindowsJob:
    def __init__(self,pid):
        import ctypes as c
        from ctypes import wintypes as w
        class Basic(c.Structure):
            _fields_=[("process_time",c.c_int64),("job_time",c.c_int64),("flags",w.DWORD),("min_ws",c.c_size_t),("max_ws",c.c_size_t),("active",w.DWORD),("affinity",c.c_size_t),("priority",w.DWORD),("scheduling",w.DWORD)]
        class Limits(c.Structure):
            _fields_=[("basic",Basic),("io",c.c_uint64*6),("process_memory",c.c_size_t),("job_memory",c.c_size_t),("peak_process",c.c_size_t),("peak_job",c.c_size_t)]
        kernel=c.WinDLL("kernel32",use_last_error=True)
        kernel.CreateJobObjectW.argtypes=[c.c_void_p,w.LPCWSTR];kernel.CreateJobObjectW.restype=w.HANDLE
        kernel.SetInformationJobObject.argtypes=[w.HANDLE,c.c_int,c.c_void_p,w.DWORD];kernel.SetInformationJobObject.restype=w.BOOL
        kernel.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];kernel.OpenProcess.restype=w.HANDLE
        kernel.AssignProcessToJobObject.argtypes=[w.HANDLE,w.HANDLE];kernel.AssignProcessToJobObject.restype=w.BOOL
        kernel.TerminateJobObject.argtypes=[w.HANDLE,w.UINT];kernel.TerminateJobObject.restype=w.BOOL
        kernel.CloseHandle.argtypes=[w.HANDLE];kernel.CloseHandle.restype=w.BOOL
        kernel.QueryInformationJobObject.argtypes=[w.HANDLE,c.c_int,c.c_void_p,w.DWORD,c.c_void_p];kernel.QueryInformationJobObject.restype=w.BOOL
        self.kernel=kernel
        self.handle=kernel.CreateJobObjectW(None,None)
        if not self.handle:raise c.WinError(c.get_last_error())
        try:
            limits=Limits();limits.basic.flags=0x2000
            if not kernel.SetInformationJobObject(self.handle,9,c.byref(limits),c.sizeof(limits)):
                raise c.WinError(c.get_last_error())
            process=kernel.OpenProcess(0x0101,False,pid)
            if not process:raise c.WinError(c.get_last_error())
            try:
                if not kernel.AssignProcessToJobObject(self.handle,process):raise c.WinError(c.get_last_error())
            finally:kernel.CloseHandle(process)
        except BaseException:
            self.close();raise

    def close(self):
        if self.handle:
            import ctypes
            self.kernel.TerminateJobObject(self.handle,1)
            deadline=time.monotonic()+1.0
            while time.monotonic()<deadline:
                accounting=(ctypes.c_uint64*6)()
                if not self.kernel.QueryInformationJobObject(self.handle,1,accounting,48,None) or accounting[5]&0xffffffff==0:
                    break
                time.sleep(.005)
            self.kernel.CloseHandle(self.handle)
            self.handle=None


class PtySession:
    def __init__(self,argv,cwd,columns=80,rows=24,env=None):
        self.closed=False
        self.job=None
        self.pty=None
        self.process=None
        self.master=None
        self.decoder=codecs.getincrementaldecoder("utf-8")("replace")
        env=dict(env or os.environ)
        env.update(TERM="xterm-256color",COLORTERM="truecolor",PYTHONUTF8="1",PYTHONIOENCODING="utf-8")
        if os.name=="nt":
            from winpty import PTY,Backend
            import ctypes
            # Build hosts can inherit Windows' ignore-Ctrl+C flag. Clear it
            # before spawning so the shell and its children can receive ETX.
            ctypes.windll.kernel32.SetConsoleCtrlHandler(None, False)
            self.pty=PTY(columns,rows,backend=Backend.ConPTY)
            environment="\0".join(f"{key}={value}" for key,value in sorted(env.items(),key=lambda item:item[0].casefold()))+"\0"
            self.pty.spawn(str(argv[0]),cmdline=" "+subprocess.list2cmdline(argv[1:]),cwd=str(cwd),env=environment)
            self.pid=self.pty.pid
            try:self.job=WindowsJob(self.pid)
            except BaseException:
                # The process was just created by us; never leave an unmanaged shell behind.
                import ctypes
                kernel=ctypes.WinDLL("kernel32",use_last_error=True)
                kernel.OpenProcess.restype=ctypes.c_void_p
                handle=kernel.OpenProcess(1,False,self.pid)
                if handle:
                    kernel.TerminateProcess.argtypes=[ctypes.c_void_p,ctypes.c_uint]
                    kernel.CloseHandle.argtypes=[ctypes.c_void_p]
                    kernel.TerminateProcess(handle,1);kernel.CloseHandle(handle)
                self.pty=None
                raise
        else:
            import pty
            from .toolchains import runtime_python
            self.master,slave=pty.openpty()
            command = [runtime_python(), '-I', '-B', str(Path(__file__).with_name('pty_shell.py')), *argv]
            try:self.process=subprocess.Popen(command,cwd=str(cwd),env=env,stdin=slave,stdout=slave,stderr=slave,start_new_session=True)
            except BaseException:
                os.close(self.master);self.master=None
                raise
            finally:os.close(slave)
            self.pid=self.process.pid
            os.set_blocking(self.master,False)
            self.resize(columns,rows)

    def read(self):
        if self.closed:return ""
        if os.name=="nt":return self.pty.read(blocking=False)
        try:return self.decoder.decode(os.read(self.master,16384))
        except BlockingIOError:return ""
        except OSError:return ""

    def write(self,text):
        if self.closed:return
        if os.name=="nt":self.pty.write(text)
        else:os.write(self.master,text.encode("utf-8"))


    def resize(self,columns,rows):
        if self.closed:return
        if os.name=="nt":self.pty.set_size(columns,rows)
        else:
            import fcntl,struct,termios
            fcntl.ioctl(self.master,termios.TIOCSWINSZ,struct.pack("HHHH",rows,columns,0,0))

    def isalive(self):
        if self.closed:return False
        return self.pty.isalive() if os.name=="nt" else self.process.poll() is None

    def close(self):
        if self.closed:return
        self.closed=True
        if os.name=="nt":
            if self.job:self.job.close()
            if self.pty:
                try:self.pty.cancel_io()
                except Exception:pass
                self.pty=None
        else:
            descendants = posix_descendants(self.pid)
            # The foreground group can differ from the shell group with job control.
            try:
                foreground = os.tcgetpgrp(self.master)
                if foreground > 0 and foreground != os.getpgrp():
                    os.killpg(foreground, signal.SIGKILL)
            except OSError:
                pass
            for pid in reversed(descendants):
                try:os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:pass
            try:os.killpg(self.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            if self.master is not None:os.close(self.master)
            try:self.process.wait(timeout=.5)
            except subprocess.TimeoutExpired:pass
