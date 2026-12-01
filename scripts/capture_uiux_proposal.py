"""Render and check the local M4.2 proposal; never opens the production application."""
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu")
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView

ROOT = Path(__file__).resolve().parents[1]
app = QApplication(sys.argv)
view = QWebEngineView()
view.resize(1440, 1050)
view.show()
loaded = []
view.loadFinished.connect(loaded.append)
view.setUrl(QUrl.fromLocalFile(str(ROOT / "docs/design/workbench-preview.html")))


def wait_until(predicate, seconds=10):
    deadline = time.monotonic() + seconds
    while not predicate() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert predicate(), "Preview timed out"


def evaluate(source):
    results = []
    view.page().runJavaScript(source, results.append)
    wait_until(lambda: bool(results))
    return results[0]


def screenshot(name):
    deadline = time.monotonic() + 0.5
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert view.grab().save(str(ROOT / "docs/screenshots" / name))


wait_until(lambda: bool(loaded))
assert loaded[-1], "Cannot load local preview"
assert evaluate("document.getElementById('reading').classList.contains('hidden')") is False
screenshot("m42-proposed-workbench.png")
evaluate("document.getElementById('theme').click(); true")
assert evaluate("document.body.classList.contains('light')") is True
screenshot("m42-proposed-light.png")
evaluate("document.querySelector('[data-mode=author]').click(); true")
assert evaluate("document.getElementById('author-editor').classList.contains('hidden')") is False
assert evaluate("document.getElementById('reading').classList.contains('hidden')") is True
evaluate("document.querySelector('[data-mode=code]').click(); true")
assert evaluate("document.getElementById('code-editor').classList.contains('hidden')") is False
evaluate("document.getElementById('focus').click(); true")
assert evaluate("document.getElementById('sidebar').classList.contains('hidden')") is True
evaluate("document.getElementById('focus').click(); true")
assert evaluate("document.getElementById('sidebar').classList.contains('hidden')") is False
evaluate("document.getElementById('files').click(); true")
assert evaluate("document.getElementById('sidebar').classList.contains('hidden')") is True
evaluate("document.getElementById('bottom').click(); true")
assert evaluate("document.getElementById('run-panel').classList.contains('hidden')") is True
print("Local HTML proposal: dark/light, 3 layouts, focus and panel toggles passed.")
view.close()
