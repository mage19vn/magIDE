"""Capture shared settings UI without changing the user's configuration."""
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
from apps.desktop.editor_dialogs import EditorSettingsDialog
from apps.desktop.main_window import MainWindow
from apps.desktop.theme import apply_theme
from apps.desktop.ui_config import initialize_ui


def main():
    app = QApplication.instance() or QApplication([])
    app.setStyle('Fusion')
    for name in ('segoeui.ttf', 'segoeuib.ttf', 'consola.ttf', 'consolab.ttf'):
        font = Path('C:/Windows/Fonts') / name
        if font.is_file():
            QFontDatabase.addApplicationFont(str(font))
    output = ROOT / 'docs/screenshots'
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='MagIDE settings capture ') as folder:
        initialize_ui(app, Path(folder) / 'ui.json')
        if 'Segoe UI' in QFontDatabase.families():
            app.setFont(QFont('Segoe UI', 10))
        window = MainWindow(Path('missing-core'), test_mode=True)
        for theme in ('dark', 'light'):
            apply_theme(app, theme)
            dialog = EditorSettingsDialog(window.preferences, window,
                                          workspace=dict(mode='docked', preset='sublime'), gam=window.gam)
            dialog.show()
            QTest.qWait(80)
            # The offscreen backend's virtual screen is smaller than this capture.
            dialog.resize(920, 740)
            for index, page in enumerate(('editor', 'layout', 'colors')):
                dialog.pages.setCurrentIndex(index)
                QTest.qWait(30)
                dialog.grab().save(str(output / f'settings-{page}-{theme}.png'))
            if theme == 'dark':
                dialog.pages.setCurrentIndex(1)
                dialog.floating_layout.click()
                QTest.qWait(30)
                dialog.grab().save(str(output / 'settings-floating.png'))
            if theme == 'dark':
                dialog.pages.setCurrentIndex(0)
                dialog.resize(540, 620)
                QTest.qWait(30)
                dialog.grab().save(str(output / 'settings-narrow.png'))
            dialog.reject()
            dialog.deleteLater()
            app.processEvents()
        window.workspace.set_preset('legacy')
        window.editor.setPlainText('// Code chiếm toàn bộ vùng làm việc\n#include <iostream>\n\nint main() {\n\tstd::cout << 42;\n}\n')
        window.show()
        QTest.qWait(50)
        window.resize(1200, 760)
        QTest.qWait(30)
        window.grab().save(str(output / 'editor-full-width.png'))
        window.close()
        window.deleteLater()
        app.processEvents()
    print('Captured settings editor/layout/colors in dark/light and narrow layouts.')


if __name__ == '__main__':
    main()
