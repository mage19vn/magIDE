"""Real process integration checks. No mocks. Run with --workers-only without Rust."""
import argparse
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "apps/desktop/debug_worker.py"
PYTHON_SOURCE = "def add(a, b):\n    c = a + b\n    return c\nx = 2\ny = 3\nz = add(x, y)\nprint(z)\n"
CPP_SOURCE = "#include <iostream>\nint add(int a, int b) {\n int c = a + b;\n return c;\n}\nint main() {\n int x = 2;\n int y = 3;\n int z = add(x, y);\n std::cout << z << std::endl;\n return 0;\n}\n"
FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


class Peer:
    def __init__(self, command):
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, encoding="utf-8", errors="replace", text=True,
                                        bufsize=1, creationflags=FLAGS)
        self.events = queue.Queue()
        self.stderr = []
        threading.Thread(target=self.read, daemon=True).start()
        threading.Thread(target=lambda: self.stderr.extend(self.process.stderr.readlines()), daemon=True).start()
        self.counter = 0

    def read(self):
        for line in self.process.stdout:
            try:
                self.events.put(json.loads(line))
            except ValueError:
                self.events.put({"invalid": line})
        self.events.put({"eof": True})

    def send(self, value):
        self.process.stdin.write(json.dumps(value) + "\n")
        self.process.stdin.flush()

    def request(self, method, params=None):
        self.counter += 1
        identifier = f"test-{self.counter}"
        self.send({"protocol_version": 1, "request_id": identifier, "method": method, "params": params or {}})
        return identifier

    def until(self, predicate, seconds=15):
        deadline = time.monotonic() + seconds
        seen = []
        while time.monotonic() < deadline:
            try:
                event = self.events.get(timeout=max(.01, deadline - time.monotonic()))
            except queue.Empty:
                break
            seen.append(event)
            if event.get("eof"):
                raise AssertionError(f"Unexpected process exit: {''.join(self.stderr)}; {seen[-3:]}")
            if predicate(event):
                return event, seen
        raise AssertionError(f"Timed out waiting for event; {seen[-3:]}; {''.join(self.stderr)}")

    def close(self):
        if self.process.poll() is None:
            try:
                self.send({"action": "stop"})
                self.process.stdin.close()
                self.process.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                self.process.kill()
                self.process.wait(timeout=3)


def workers():
    for language, source, breakpoint in [("python", PYTHON_SOURCE, 6), ("cpp", CPP_SOURCE, 9)]:
        with tempfile.TemporaryDirectory(prefix="magide debug tiếng Việt ") as directory:
            root = Path(directory)
            path = root / ("main.py" if language == "python" else "main.cpp")
            path.write_text(source, encoding="utf-8")
            (root / "stdin.txt").write_text("", encoding="utf-8")
            executable = root / "program.exe"
            if language == "cpp":
                compile_result = subprocess.run([shutil.which("g++") or "g++", "-std=c++17", "-g", "-O0", "main.cpp", "-o", "program.exe"],
                                                cwd=root, timeout=30, capture_output=True, creationflags=FLAGS)
                assert compile_result.returncode == 0, compile_result.stderr.decode("utf-8", "replace")
            config = root / "config.json"
            config.write_text(json.dumps({"language": language, "source": str(path), "executable": str(executable),
                                          "root": str(root), "breakpoints": [breakpoint], "gdb": shutil.which("gdb") or "gdb"}), encoding="utf-8")
            peer = Peer([sys.executable, "-u", str(HELPER), str(config)])
            try:
                peer.until(lambda e: e.get("kind") == "stopped")
                peer.send({"action": "continue"})
                stopped, _ = peer.until(lambda e: e.get("kind") == "stopped")
                assert stopped["line"] == breakpoint, stopped
                values = {v["name"]: v["value"] for v in stopped["variables"]}
                assert values.get("x") == "2" and values.get("y") == "3", stopped
                peer.send({"action": "step"})
                stopped, _ = peer.until(lambda e: e.get("kind") == "stopped")
                assert len(stopped["stack"]) >= 2 and "add" in stopped["stack"][0]["function"], stopped
                peer.send({"action": "next"})
                stopped, _ = peer.until(lambda e: e.get("kind") == "stopped")
                assert any(v["name"] == "c" and v["value"] == "5" for v in stopped["variables"]), stopped
                peer.send({"action": "frame", "index": 1})
                stopped, _ = peer.until(lambda e: e.get("kind") == "stopped")
                assert any(v["name"] == "x" and v["value"] == "2" for v in stopped["variables"]), stopped
                peer.send({"action": "frame", "index": 0})
                peer.until(lambda e: e.get("kind") == "stopped")
                peer.send({"action": "out"})
                peer.until(lambda e: e.get("kind") == "stopped")
                peer.send({"action": "continue"})
                peer.process.wait(timeout=10)
                assert peer.process.returncode == 0, "".join(peer.stderr)
                assert (root / "run-stdout.bin").read_text(encoding="utf-8").strip() == "5"
                print(f"PASS: {language} real debugger breakpoint/step/locals/stack/frame/out/continue, Unicode path", flush=True)
            finally:
                peer.close()


def core_tests(core):
    peer = Peer([str(core)])
    try:
        peer.request("hello")
        hello, _ = peer.until(lambda e: e.get("event") == "hello")
        assert "run" in hello["result"]["capabilities"]
        def run(source, language="python", input="", **options):
            params = {"language": language, "source": source, "input": input,
                      "tools": {"python": sys.executable, "cpp": shutil.which("g++") or "g++", "gdb": shutil.which("gdb") or "gdb"},
                      "debug_helper": str(HELPER), **options}
            identifier = peer.request("run", params)
            result, events = peer.until(lambda e: e.get("request_id") == identifier and e.get("event") in ("finished", "failed"), seconds=40)
            sequence = [e["seq"] for e in events if e.get("request_id") == identifier]
            assert sequence == sorted(set(sequence))
            output = b"".join(bytes(e["result"]["bytes"]) for e in events if e.get("event") == "output" and e["result"]["stream"] == "stdout")
            return result["result"], output
        result, output = run("a,b=map(int,input().split()); print(a+b)", input="2 3\n")
        assert result["status"] == "ok" and output.replace(b"\r\n", b"\n") == b"5\n", (result, output)
        result, output = run('#include <iostream>\nint main(){long a,b; std::cin>>a>>b; std::cout<<a+b<<"\\n";}\n', "cpp", "4 7\n")
        assert result["status"] == "ok" and output.replace(b"\r\n", b"\n") == b"11\n", (result, output)
        result, _ = run("int main(){}", "cpp", tools={"cpp": "magide-missing-g++"})
        assert result["status"] == "system_error", result
        assert "magide-missing-g++" in result["message"] and "compile" in result["message"], result
        assert "MinGW" in result["message"], result
        for source, language, expected, options in [
            ("this is invalid c++", "cpp", "compile_error", {}),
            ("raise ValueError('expected')", "python", "runtime_error", {}),
            ("while True: pass", "python", "timeout", {"wall_ms": 200}),
            ("import os\nwhile True: os.write(1,b'x'*65536)", "python", "output_limit", {}),
        ]:
            result, _ = run(source, language, **options)
            assert result["status"] == expected, result
        result, output = run("import os; os.write(1,bytes([255,0,195,169]))")
        assert output == bytes([255, 0, 195, 169]), output
        result, output = run("import sys; print(len(sys.stdin.read()))", input="a" * 900000)
        assert output.strip() == b"900000", (result, output)
        result, _ = run("print('unreachable')", tools={"python": "magide-missing-interpreter"})
        assert result["status"] == "system_error", result
        result, output = run("import os; os.write(1,b'z'*300000)")
        assert result["status"] == "ok" and output == b"z" * (256 * 1024) and result["preview_truncated"], (result, len(output))
        identifier = peer.request("run", {"language":"python", "source":"while True: pass", "input":"", "tools":{"python":sys.executable}})
        peer.until(lambda e: e.get("request_id") == identifier and e.get("event") == "phase")
        peer.request("cancel", {"job_id":identifier})
        result, _ = peer.until(lambda e: e.get("request_id") == identifier and e.get("event") == "finished")
        assert result["result"]["status"] == "cancelled", result
        for language, source, line in [("python", PYTHON_SOURCE, 6), ("cpp", CPP_SOURCE, 9)]:
            identifier = peer.request("run", {"language": language, "source": source, "input": "", "debug": True,
                                               "breakpoints": [line], "debug_helper": str(HELPER),
                                               "tools": {"python": sys.executable, "cpp": shutil.which("g++") or "g++", "gdb": shutil.which("gdb") or "gdb"}})
            peer.until(lambda e: e.get("request_id") == identifier and e.get("event") == "debug" and e["result"].get("kind") == "stopped", seconds=40)
            peer.request("debug_command", {"job_id": identifier, "command": {"action": "continue"}})
            stopped, _ = peer.until(lambda e: e.get("request_id") == identifier and e.get("event") == "debug" and e["result"].get("kind") == "stopped")
            assert stopped["result"]["line"] == line, stopped
            peer.request("debug_command", {"job_id": identifier, "command": {"action": "continue"}})
            done, events = peer.until(lambda e: e.get("request_id") == identifier and e.get("event") == "finished")
            assert done["result"]["status"] == "ok", done
        # Confirm cancellation terminates a spawned child, not only the interpreter.
        identifier = peer.request("run", {"language": "python", "input": "", "tools": {"python": sys.executable},
                                           "source": "import subprocess,sys,time\np=subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)'])\nprint(p.pid,flush=True)\ntime.sleep(30)\n"})
        output, _ = peer.until(lambda e: e.get("request_id") == identifier and e.get("event") == "output")
        child_pid = int(bytes(output["result"]["bytes"]).strip())
        peer.request("cancel", {"job_id": identifier})
        peer.until(lambda e: e.get("request_id") == identifier and e.get("event") == "finished")
        if os.name == "nt":
            import ctypes
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.OpenProcess.restype = ctypes.c_void_p
            kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            kernel.CloseHandle.argtypes = [ctypes.c_void_p]
            handle = kernel.OpenProcess(0x100000, False, child_pid)
            if handle:
                try:
                    assert kernel.WaitForSingleObject(handle, 1000) == 0, "Child survived job cancellation"
                finally:
                    kernel.CloseHandle(handle)
        print("PASS: Rust C++/Python run, stdin, CE/RE/TLE/OLE, raw bytes, large input, cancel, sequence", flush=True)
        peer.request("shutdown")
        peer.process.wait(timeout=5)
    finally:
        peer.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers-only", action="store_true")
    parser.add_argument("--core", type=Path, default=ROOT / "target/debug/magide-core.exe")
    args = parser.parse_args()
    workers()
    if not args.workers_only:
        if not args.core.is_file():
            raise SystemExit("Rust core missing: build it before the full M1 test.")
        core_tests(args.core)
