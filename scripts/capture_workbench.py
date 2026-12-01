"""Capture the real workbench, splash and author view without user settings."""
import json
import os
from pathlib import Path
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from test_m2 import APP, CORE, SAMPLE, wait_for
from PySide6.QtTest import QTest
from apps.desktop.main_window import MainWindow
from apps.desktop.startup import StartupSplash
from apps.desktop.theme import apply_theme

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/screenshots"
w = MainWindow(CORE, test_mode=True)
w.resize(1366, 768)
w.show()
wait_for(lambda: w.core.ready)
metrics = {}
try:
    w.editor.set_language("python")
    w.editor.setPlainText("import sys\n\n\ndef solve():\n    n = int(sys.stdin.buffer.readline())\n    answer = 0\n\n    while n:\n        n //= 5\n        answer = (answer + n) % 1000000007\n\n    print(answer)\n\n\nif __name__ == '__main__':\n    solve()\n")
    w.save_document(ROOT / "build/m42-demo.py")
    for width, height in [(1280, 720), (800, 520), (1920, 1080)]:
        w.resize(width, height)
        QTest.qWait(40)
        metrics[f"{width}x{height}"] = dict(editor_width=w.editor.viewport().width(), visible_lines=round(w.editor.viewport().height()/w.editor.fontMetrics().lineSpacing(), 1))
    w.resize(1366, 768)
    QTest.qWait(60)
    w.grab().save(str(OUT / "m42-code-runtime.png"))
    w.workspace.set_preset("solve")
    w.open_problem(SAMPLE)
    wait_for(lambda: w.problem is not None)
    w.input_box.setPlainText("10\n")
    w.tools['python'] = sys.executable
    w.run_code()
    wait_for(lambda: w.core.active_job is None)
    QTest.qWait(100)
    assert w.output.toPlainText().strip() == '2', w.result_label.text()
    w.grab().save(str(OUT / "m42-solve-runtime.png"))
    apply_theme(APP, "light")
    QTest.qWait(80)
    w.grab().save(str(OUT / "m42-light-runtime.png"))
    apply_theme(APP, "dark")
    author = w.new_problem_editor()
    author.title.setText("DZERO27 — chữ số 0 cuối giai thừa")
    author.statement_editor.setPlainText(w.problem['statement_md'])
    QTest.qWait(350)
    w.grab().save(str(OUT / "m42-author-runtime.png"))
    splash = StartupSplash()
    splash.show()
    splash.stage(3, "Đang kết nối bộ chạy và chấm bài…")
    QTest.qWait(40)
    splash.grab().save(str(OUT / "m42-splash-runtime.png"))
    splash.close()
    (ROOT / "build/m42-layout-metrics.json").write_text(json.dumps(metrics, indent=2), encoding='utf-8')
    print(json.dumps(metrics))
finally:
    w.close()
