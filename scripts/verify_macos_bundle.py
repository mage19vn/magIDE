"""Exercise a relocated signed app with an empty cwd and minimal Finder-like PATH."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.test_m1 import Peer


class OnlineFixture(BaseHTTPRequestHandler):
    """Offline WebEngine form fixture, using no real account or external website."""
    def log_message(self, *args):
        pass

    def do_GET(self):
        redirect = None
        if self.path == '/login':
            body = '<button id="login" onclick="location.href=\'/logged-in\'">Login</button>'
        elif self.path == '/logged-in':
            redirect = '/problem/dzero27'
            body = ''
        elif self.path == '/submit/dzero27':
            if 'fixture=1' not in self.headers.get('Cookie', ''):
                redirect = '/login'
                body = ''
            else:
                body = '<form method="post"><textarea name="code" id="code"></textarea><button id="submit">Submit</button></form>'
        else:
            body = '<h1>Offline fixture</h1><a href="/submit/dzero27">Nộp bài</a>'
        self.send_response(302 if redirect else 200)
        if redirect:
            self.send_header('Location', redirect)
        if self.path == '/logged-in':
            self.send_header('Set-Cookie', 'fixture=1; HttpOnly; SameSite=Lax; Path=/')
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(body.encode('utf-8'))

    def do_POST(self):
        data = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        assert b'code=' in data and len(data) > 5
        self.send_response(303)
        self.send_header('Location', '/submission/42')
        self.end_headers()


def verify_core(base):
    python = base / 'Contents/Resources/python/bin/python3'
    resources = base / 'Contents/Resources'
    core = base / 'Contents/Frameworks/magide-core'
    helper = resources / 'apps/desktop/debug_worker.py'
    if not helper.is_file():
        helper = base / 'Contents/Frameworks/apps/desktop/debug_worker.py'
    for path in (python, core, helper):
        assert path.is_file(), path
    subprocess.run([str(python), '-I', '-B', '-c',
                    'import ssl,sqlite3,ctypes,bdb,platform; assert platform.machine()=="arm64"'],
                   check=True, timeout=30)
    compiler = subprocess.check_output(['/usr/bin/xcrun', '--find', 'clang++'], text=True).strip()
    peer = Peer([str(core)])
    try:
        peer.request('hello')
        peer.until(lambda e: e.get('event') == 'hello')
        tools = dict(python=str(python), cpp=compiler)
        for language, source in [('python', 'print(sum(map(int,input().split())))'),
                                 ('cpp', '#include <iostream>\nint main(){int a,b;std::cin>>a>>b;std::cout<<a+b<<"\\n";}')]:
            identifier = peer.request('run', dict(language=language, source=source, input='19 23\n', tools=tools))
            done, events = peer.until(lambda e: e.get('request_id') == identifier and
                                      e.get('event') in ('finished', 'failed'), seconds=45)
            assert done['result']['status'] == 'ok', done
            output = b''.join(bytes(e['result']['bytes']) for e in events
                              if e.get('event') == 'output' and e['result']['stream'] == 'stdout')
            assert output.strip() == b'42', output
        identifier = peer.request('run', dict(language='python', source='while True: pass',
                                              input='', wall_ms=200, tools=tools))
        done, _ = peer.until(lambda e: e.get('request_id') == identifier and e.get('event') == 'finished')
        assert done['result']['status'] == 'timeout', done
        identifier = peer.request('run', dict(language='python', source='x=42\nprint(x)\n',
                                              input='', debug=True, breakpoints=[2],
                                              debug_helper=str(helper), tools=tools))
        # Worker initially pauses before execution, then at the requested breakpoint.
        for _ in range(2):
            stopped, _ = peer.until(lambda e: e.get('request_id') == identifier and
                                    e.get('event') == 'debug' and e['result'].get('kind') == 'stopped')
            peer.request('debug_command', dict(job_id=identifier, command={'action': 'continue'}))
        assert stopped['result']['line'] == 2, stopped
        done, _ = peer.until(lambda e: e.get('request_id') == identifier and e.get('event') == 'finished')
        assert done['result']['status'] == 'ok', done
        identifier = peer.request('run', dict(language='python', source='while True: pass', input='', tools=tools))
        peer.until(lambda e: e.get('request_id') == identifier and e.get('event') == 'phase')
        peer.request('cancel', dict(job_id=identifier))
        done, _ = peer.until(lambda e: e.get('request_id') == identifier and e.get('event') == 'finished')
        assert done['result']['status'] == 'cancelled', done
    finally:
        peer.close()
        for stream in (peer.process.stdin, peer.process.stdout, peer.process.stderr):
            stream.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, required=True)
    options = parser.parse_args()
    if sys.platform != 'darwin' or platform.machine() != 'arm64':
        parser.error('Requires native arm64 macOS.')
    evidence = ROOT / 'build/macos/evidence'
    evidence.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='MagIDE thử di chuyển ') as folder:
        app = Path(folder) / 'MagIDE.app'
        subprocess.run(['ditto', str(options.app.resolve()), str(app)], check=True)
        os.environ['PATH'] = '/usr/bin:/bin:/usr/sbin:/sbin'
        os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
        os.environ.pop('MAGIDE_CORE_PATH', None)
        os.environ.pop('MAGIDE_RUN_PYTHON', None)
        verify_core(app)
        executable = app / 'Contents/MacOS/MagIDE'
        # Cocoa is intentional: offscreen alone cannot prove the native app works.
        server = ThreadingHTTPServer(('127.0.0.1', 0), OnlineFixture)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            for mode in ('smoke-test', 'release-smoke', 'blockly-smoke', 'online-smoke'):
                report = evidence / (mode + '.json')
                command = [str(executable), '--' + mode, '--smoke-report', str(report)]
                if mode == 'online-smoke':
                    command += ['--online-fixture-url', f'http://127.0.0.1:{server.server_port}/problem/dzero27']
                subprocess.run(command, cwd=folder, check=True, timeout=150)
                data = json.loads(report.read_text())
                assert data.get('status') == 'ok', data
        finally:
            server.shutdown()
            server.server_close()
        subprocess.run(['codesign', '--verify', '--deep', '--strict', str(app)], check=True)
    (evidence / 'bundle.json').write_text(json.dumps(dict(status='ok', architecture='arm64',
        relocated=True, python=True, cpp17=True, python_debug=True, timeout=True, cancel=True), indent=2))


if __name__ == '__main__':
    main()
