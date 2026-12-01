"""Local-only, real HTTP smoke of source or packaged Gam; prints no credentials."""
import argparse
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import threading

from test_agent import Handler


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", type=Path)
    parser.add_argument("--brain", action="store_true")
    parser.add_argument("--report", type=Path, default=Path("build/gam-smoke.json"))
    args = parser.parse_args()
    if args.brain:
        from test_agent_brain import BrainHandler
        handler = BrainHandler
    else: handler = Handler
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    command = [str(args.exe.resolve())] if args.exe else [sys.executable, "run.py"]
    command += ["--gam-brain-smoke" if args.brain else "--gam-smoke", "--gam-fixture-url", f"http://127.0.0.1:{server.server_port}", "--smoke-report", str(args.report.resolve())]
    try:
        result = subprocess.run(command, timeout=130 if args.brain else 50, creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
        report = json.loads(args.report.read_text(encoding="utf-8")) if args.report.is_file() else {}
        print(json.dumps(dict(exit_code=result.returncode, **report), ensure_ascii=True))
        sys.exit(0 if result.returncode == 0 and report.get("status") == "ok" else 1)
    finally:
        server.shutdown(); server.server_close()
