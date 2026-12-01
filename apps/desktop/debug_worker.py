"""External-runtime debugger bridge. JSON controls/events; target I/O uses separate files."""
import ast
import bdb
import json
import os
from pathlib import Path
import queue
import re
import reprlib
import subprocess
import sys
import threading
import time
import traceback

CONTROL = sys.stdin
EVENTS = sys.stdout


def emit(kind, **fields):
    EVENTS.write(json.dumps({"kind": kind, **fields}, ensure_ascii=True) + "\n")
    EVENTS.flush()


def tool_cwd(path):
    """Use the existing 8.3 alias for Windows tools with ANSI-only path handling."""
    if os.name == "nt":
        import ctypes
        buffer = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, len(buffer)):
            return buffer.value
    return str(path)


class PythonDebugger(bdb.Bdb):
    def __init__(self, config):
        super().__init__()
        self.source = str(Path(config["source"]).resolve())
        for line in config.get("breakpoints") or []:
            error = self.set_break(self.source, int(line))
            if error:
                emit("warning", message=error)

    def user_line(self, frame):
        if self.canonic(frame.f_code.co_filename) == self.canonic(self.source):
            self.pause(frame, "breakpoint" if self.break_here(frame) else "step")

    def user_return(self, frame, value):
        if self.canonic(frame.f_code.co_filename) == self.canonic(self.source):
            self.pause(frame, "return")

    def user_exception(self, frame, info):
        if self.canonic(frame.f_code.co_filename) == self.canonic(self.source):
            self.pause(frame, "exception", f"{info[0].__name__}: {reprlib.repr(info[1])}")

    def pause(self, frame, reason, message=""):
        frames = []
        cursor = frame
        while cursor:
            if self.canonic(cursor.f_code.co_filename) == self.canonic(self.source):
                frames.append(cursor)
            cursor = cursor.f_back
        selected = 0
        while True:
            current = frames[selected]
            variables = []
            for name, value in list(current.f_locals.items())[:200]:
                if name.startswith("__"):
                    continue
                try:
                    rendered = reprlib.repr(value)[:500]
                except Exception:
                    rendered = "<repr failed>"
                variables.append({"name": name, "value": rendered, "type": type(value).__name__})
            emit("stopped", reason=reason, message=message, line=current.f_lineno,
                 source=self.source, frame=selected, variables=variables,
                 stack=[{"level": i, "function": f.f_code.co_name, "line": f.f_lineno,
                         "file": f.f_code.co_filename} for i, f in enumerate(frames)])
            line = CONTROL.readline()
            if not line:
                self.set_quit()
                return
            command = json.loads(line)
            action = command.get("action")
            if action == "frame":
                selected = max(0, min(int(command.get("index", 0)), len(frames) - 1))
                continue
            if action == "continue":
                self.set_continue()
            elif action == "next":
                self.set_next(frame)
            elif action == "step":
                self.set_step()
            elif action == "out":
                self.set_return(frame)
            elif action == "stop":
                self.set_quit()
            else:
                continue
            emit("running")
            return


class MIParser:
    """Parse GDB/MI tuples/lists/C strings without evaluating debugger text."""
    def __init__(self, text):
        self.text, self.pos = text, 0

    def results(self, end=""):
        result = {}
        while self.pos < len(self.text) and self.text[self.pos] != end:
            match = re.match(r"[\w-]+=", self.text[self.pos:])
            if not match:
                break
            name = match[0][:-1]
            self.pos += len(match[0])
            result[name] = self.value()
            if self.pos >= len(self.text) or self.text[self.pos] != ",":
                break
            self.pos += 1
        return result

    def value(self):
        char = self.text[self.pos]
        if char == '"':
            start = self.pos
            self.pos += 1
            while self.pos < len(self.text):
                char = self.text[self.pos]
                self.pos += 1
                if char == "\\":
                    self.pos += 1
                elif char == '"':
                    break
            value = ast.literal_eval(self.text[start:self.pos])
            try:
                return value.encode("latin1").decode("utf-8")
            except (UnicodeError, ValueError):
                return value
        self.pos += 1
        if char == "{":
            value = self.results("}")
            self.pos += 1
            return value
        if char == "[":
            values = []
            while self.pos < len(self.text) and self.text[self.pos] != "]":
                match = re.match(r"[\w-]+=", self.text[self.pos:])
                if match:
                    self.pos += len(match[0])
                    values.append({match[0][:-1]: self.value()})
                else:
                    values.append(self.value())
                if self.pos < len(self.text) and self.text[self.pos] == ",":
                    self.pos += 1
                else:
                    break
            self.pos += 1
            return values
        raise ValueError("Unsupported GDB/MI value")


def mi_record(line):
    match = re.match(r"(\d*)([\^*=~@&])(.*)", line.strip())
    if not match:
        return None
    token, marker, content = match.groups()
    if marker in "~@&":
        return token, marker, "", MIParser(content).value()
    name, _, fields = content.partition(",")
    return token, marker, name, MIParser(fields).results()


class GDBDebugger:
    def __init__(self, config):
        self.config = config
        self.token = 0
        self.records = queue.Queue(maxsize=1024)
        self.controls = queue.Queue(maxsize=128)
        self.pending = []
        self.process = subprocess.Popen(
            [config["gdb"], "--nx", "--quiet", "--interpreter=mi2"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        threading.Thread(target=self.read_gdb, daemon=True).start()
        threading.Thread(target=self.read_controls, daemon=True).start()

    def read_gdb(self):
        try:
            for line in self.process.stdout:
                self.records.put(mi_record(line))
        except Exception as error:
            self.records.put(("", "error", str(error), {}))
        self.records.put(("", "eof", "", {}))

    def read_controls(self):
        for line in CONTROL:
            self.controls.put(json.loads(line))
        self.controls.put({"action": "stop"})

    def request(self, command):
        self.token += 1
        token = str(self.token)
        self.process.stdin.write(token + command + "\n")
        self.process.stdin.flush()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                record = self.records.get(timeout=max(0.01, deadline - time.monotonic()))
            except queue.Empty:
                raise TimeoutError("GDB command timed out: " + command) from None
            if record is None:
                continue
            current, marker, name, fields = record
            if current == token and marker == "^":
                if name == "error":
                    raise RuntimeError(fields.get("msg", "GDB command failed"))
                return fields
            if marker == "*" and name == "stopped":
                self.pending.append(record)
            elif marker in ("eof", "error"):
                raise RuntimeError("GDB disconnected: " + name)
        raise TimeoutError("GDB command timed out")

    def snapshot(self, reason="step", selected=0):
        self.request(f"-stack-select-frame {selected}")
        stack = self.request("-stack-list-frames 0 50").get("stack", [])
        frames = [item.get("frame", item) for item in stack]
        current = self.request("-stack-info-frame").get("frame", {})
        variables = self.request("-stack-list-variables --simple-values").get("variables", [])
        emit("stopped", reason=reason, source=current.get("fullname", current.get("file", "")),
             line=int(current.get("line", 0)), frame=selected,
             stack=[{"level": int(f.get("level", 0)), "function": f.get("func", "?"),
                     "line": int(f.get("line", 0)), "file": f.get("fullname", f.get("file", ""))} for f in frames],
             variables=[{"name": v.get("name", ""), "type": v.get("type", ""),
                         "value": v.get("value", "<complex value>")[:500]} for v in variables[:200]])

    def run(self):
        quote = lambda value: json.dumps(str(value).replace("\\", "/"))
        root = Path(self.config["root"])
        try:
            for command in ["-gdb-set pagination off", "-gdb-set confirm off", "-gdb-set auto-load off",
                            "-gdb-set print elements 100", "-gdb-set print repeats 10"]:
                self.request(command)
            self.request("-file-exec-and-symbols " + quote(Path(self.config["executable"]).name))
            self.request("-break-insert -t main")
            for line in self.config.get("breakpoints") or []:
                self.request("-break-insert " + quote(f'{Path(self.config["source"]).name}:{int(line)}'))
            run = 'run < stdin.txt > run-stdout.bin 2> run-stderr.bin'
            self.request("-interpreter-exec console " + json.dumps(run))
            paused = False
            while True:
                if self.pending:
                    record = self.pending.pop(0)
                else:
                    try:
                        record = self.records.get(timeout=0.02)
                    except queue.Empty:
                        record = None
                if record:
                    _, marker, name, fields = record
                    if marker == "*" and name == "stopped":
                        reason = fields.get("reason", "step")
                        if reason.startswith("exited"):
                            code = fields.get("exit-code", "0")
                            return int(code, 8) if code.isdigit() else 1
                        self.snapshot(reason)
                        paused = True
                    elif marker in ("eof", "error"):
                        raise RuntimeError("GDB disconnected: " + name)
                try:
                    control = self.controls.get_nowait()
                except queue.Empty:
                    continue
                action = control.get("action")
                if action == "stop":
                    return 0
                if not paused:
                    continue
                try:
                    if action == "frame":
                        self.snapshot(selected=max(0, int(control.get("index", 0))))
                    elif action in ("continue", "next", "step", "out"):
                        command = {"continue": "-exec-continue", "next": "-exec-next", "step": "-exec-step", "out": "-exec-finish"}[action]
                        self.request(command)
                        paused = False
                        emit("running")
                except RuntimeError as error:
                    emit("warning", message=str(error))
                    self.snapshot()
        finally:
            if self.process.poll() is None:
                self.process.kill()
            self.process.wait(timeout=5)


def main():
    config = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    os.chdir(tool_cwd(config["root"]))
    if config["language"] == "cpp":
        return GDBDebugger(config).run()
    root = Path(config["root"])
    sys.stdin = (root / "stdin.txt").open(encoding="utf-8")
    sys.stdout = (root / "run-stdout.bin").open("w", encoding="utf-8", buffering=1)
    sys.stderr = (root / "run-stderr.bin").open("w", encoding="utf-8", buffering=1)
    namespace = {"__name__": "__main__", "__file__": config["source"], "__builtins__": __builtins__}
    debugger = PythonDebugger(config)
    try:
        code = compile(Path(config["source"]).read_bytes(), config["source"], "exec")
        debugger.run(code, namespace, namespace)
        return 0
    except bdb.BdbQuit:
        return 0
    except SystemExit as error:
        return error.code if isinstance(error.code, int) else (0 if error.code is None else 1)
    except BaseException:
        traceback.print_exc()
        return 1
    finally:
        sys.stdout.flush()
        sys.stderr.flush()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        emit("warning", message=f"Debugger: {error}")
        traceback.print_exc()
        raise SystemExit(1)
