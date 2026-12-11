"""Capture the new layouts using temporary demo files and isolated test settings."""
import os
from pathlib import Path
import sys
import tempfile

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PySide6.QtTest import QTest
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication
from apps.desktop.main_window import MainWindow
from apps.desktop.theme import apply_theme

app = QApplication.instance() or QApplication([])
app.setStyle('Fusion')
for name in ('segoeui.ttf', 'segoeuib.ttf', 'consola.ttf', 'consolab.ttf'):
    path = Path('C:/Windows/Fonts') / name
    if path.is_file(): QFontDatabase.addApplicationFont(str(path))
app.setFont(QFont('Segoe UI', 10))
apply_theme(app, 'dark')
out = ROOT / 'docs/screenshots'
out.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(prefix='magide-layout-preview-') as directory:
    root = Path(directory)
    samples = {
        'main.cpp': '#include <bits/stdc++.h>\nusing namespace std;\n\nint main() {\n    ios::sync_with_stdio(false);\n    cin.tie(nullptr);\n\n    int n;\n    cin >> n;\n    long long total = 0;\n    for (int i = 0; i < n; ++i) {\n        int value;\n        cin >> value;\n        total += value;\n    }\n    cout << total << "\\n";\n}\n',
        'main.inp': '5\n1 2 3 4 5\n',
        'main.out': '15\n',
    }
    w = MainWindow(ROOT/'target/debug/magide-core.exe', test_mode=True)
    try:
        w.workspace.set_preset('sublime')
        w.resize(1440, 900)
        w.show()
        for name, text in samples.items():
            path = root/name
            path.write_text(text, encoding='utf-8')
            w.open_document(path)
        w.tabs.setCurrentIndex(0)
        QTest.qWait(150)
        w.grab().save(str(out/'workspace-sublime.png'))
        w.workspace.set_preset('free')
        QTest.qWait(100)
        w.grab().save(str(out/'workspace-free.png'))
        print('Captured workspace-sublime.png and workspace-free.png')
    finally:
        w.close()
        w.deleteLater()
        app.processEvents()
