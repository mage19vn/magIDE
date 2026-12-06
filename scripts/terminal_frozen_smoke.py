"""Small local packaging fixture for Qt + ConPTY + pyte, not an app release."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from apps.desktop.terminal_ui import TerminalWidget


def main():
    report=Path(sys.argv[1])
    app=QApplication([])
    with tempfile.TemporaryDirectory(prefix="terminal-frozen-") as folder:
        widget=TerminalWidget(lambda:Path(folder))
        widget.shell.setCurrentIndex(1)
        widget.resize(800,400);widget.show()
        started=time.monotonic();sent=False;result={"status":"failed"}
        def poll():
            nonlocal sent
            if widget.session is not None and not sent:
                widget.send_input('set "marker=FROZEN_"\r')
                widget.send_input("echo %marker%TERMINAL_OK\r")
                sent=True
            if "FROZEN_TERMINAL_OK" in widget.view.toPlainText():
                import pyte,winpty
                result.update(status="ok",frozen=bool(getattr(sys,"frozen",False)),pyte_source=pyte.__file__,winpty_module=winpty.__file__)
                widget.shutdown();app.quit()
            elif time.monotonic()-started>20:
                result.update(message=widget.status.text(),output=widget.view.toPlainText())
                widget.shutdown();app.exit(1)
        timer=QTimer();timer.timeout.connect(poll);timer.start(25)
        app.aboutToQuit.connect(widget.shutdown)
        code=app.exec()
        widget.shutdown()
        report.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
        return code


if __name__=="__main__":
    raise SystemExit(main())
