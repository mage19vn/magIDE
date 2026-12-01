"""Run the packaged online window against the real local HTTP form fixture."""
import json
from pathlib import Path
import os
import subprocess
import sys
import threading
from test_online import FixtureHandler,ThreadingHTTPServer,ROOT

def main():
    server=ThreadingHTTPServer(('127.0.0.1',0),FixtureHandler);server.daemon_threads=True;threading.Thread(target=server.serve_forever,daemon=True).start()
    report=ROOT/'build/online-portable-smoke.json';report.unlink(missing_ok=True)
    try:
        env=dict(os.environ,QT_QPA_PLATFORM='offscreen',QTWEBENGINE_DISABLE_SANDBOX='1',QTWEBENGINE_CHROMIUM_FLAGS='--disable-gpu',PATH=str(Path(os.environ['SystemRoot'])/'System32'),PYTHONPATH='')
        command=[str(ROOT/'dist/MagIDE/MagIDE.exe'),'--online-smoke','--online-fixture-url',f'http://127.0.0.1:{server.server_port}/problem/dzero27','--smoke-report',str(report)]
        result=subprocess.run(command,env=env,cwd=os.environ['TEMP'],timeout=45,creationflags=subprocess.CREATE_NO_WINDOW)
        data=json.loads(report.read_text(encoding='utf-8'));assert result.returncode==0 and data['status']=='ok',data
        assert any(path=='/submit/dzero27'and values.get('code')for path,values in FixtureHandler.posts)
        print(json.dumps(data,ensure_ascii=True,indent=2))
    finally:server.shutdown();server.server_close()

if __name__=='__main__':main()
