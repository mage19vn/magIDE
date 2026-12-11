"""Capture the theme picker without changing account configuration."""
import os
from pathlib import Path
import sys
import tempfile

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from apps.desktop.ui_config import initialize_ui
from apps.desktop.theme import apply_theme
from apps.desktop.editor_dialogs import EditorSettingsDialog
from apps.desktop.main_window import MainWindow

app = QApplication.instance() or QApplication([])
app.setStyle('Fusion')
for name in ('segoeui.ttf', 'segoeuib.ttf', 'consola.ttf', 'consolab.ttf'):
    path = Path('C:/Windows/Fonts')/name
    if path.is_file(): QFontDatabase.addApplicationFont(str(path))
with tempfile.TemporaryDirectory(prefix='magide-theme-preview-') as folder:
    initialize_ui(app, Path(folder)/'ui.json')
    app.setFont(QFont('Segoe UI', 10))
    apply_theme(app, 'dark')
    window = MainWindow(Path('missing-test-core'), test_mode=True)
    dialog = EditorSettingsDialog(window.preferences, window)
    dialog.resize(720, 660)
    dialog.pages.setCurrentWidget(dialog.theme_page)
    dialog.theme_page.refresh_samples('ocean')
    dialog.show()
    QTest.qWait(100)
    target = ROOT/'docs/screenshots/theme-settings.png'
    target.parent.mkdir(parents=True, exist_ok=True)
    dialog.grab().save(str(target))
    dialog.reject()
    window.close()
    window.deleteLater()
    app.processEvents()
    print('Captured docs/screenshots/theme-settings.png')
