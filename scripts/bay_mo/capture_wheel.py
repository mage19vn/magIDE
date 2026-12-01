"""Capture actual wheel UI with an isolated offline profile and synthetic input."""
import os
from pathlib import Path
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "windows")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from PySide6.QtCore import QSettings
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from apps.bay_mo.controller import PetController

app = QApplication([])
app.setStyle("Fusion")
app.setQuitOnLastWindowClosed(False)
out = ROOT / "docs/bay-mo"
with tempfile.TemporaryDirectory(prefix="baymo-wheel-capture-") as profile:
    c = PetController(app, settings=QSettings(str(Path(profile) / "prefs.ini"), QSettings.Format.IniFormat), test_mode=True)
    c.preferences["recipient"] = "Mây"
    c.show_wheel()
    w = c.panel
    w.low.setValue(1)
    w.high.setValue(12)
    QTest.qWait(100)
    w.grab().save(str(out / "wheel-numbers.png"))
    w.set_mode(1)
    w.editor.setPlainText("Trà sữa\nĐi dạo\nXem phim\nĂn món ngon\nỞ nhà cùng Mo\nCà phê")
    w.refresh()
    QTest.qWait(100)
    w.grab().save(str(out / "wheel-group.png"))
    w.spin()
    w.canvas.animation.setCurrentTime(w.canvas.animation.duration())
    QTest.qWait(320)
    w.grab().save(str(out / "wheel-result.png"))
    w.resize(410, 680)
    QTest.qWait(100)
    w.grab().save(str(out / "wheel-compact.png"))
    c.shutdown()
    app.processEvents()
print("Captured four native wheel screenshots (offline).")
