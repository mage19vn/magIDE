"""A short runnable regression check, used by both UI-only and real-core smoke."""
from pathlib import Path
import tempfile

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox


def check_ui(window):
    from .startup import StartupSplash
    from .branding import BrandPanel
    splash = StartupSplash()
    splash.show()
    splash.stage(2, "Loading workspace")
    if splash.findChild(BrandPanel)._artwork.isNull():
        raise AssertionError("Startup logo is missing from application resources")
    splash.close()
    if window.windowIcon().isNull() or not any(size.width() == 16 for size in window.windowIcon().availableSizes()):
        raise AssertionError("The approved application icon must include a 16px frame")
    if not window.workspace.legacy:
        raise AssertionError("Expected the default floating workspace")
    window.workspace.set_preset("code")
    window.input_box.setPlainText("3\n1 2 3\n")
    window.show_panel("input")
    QApplication.processEvents()
    if not window.input_box.isVisible() or not window.output.isVisible():
        raise AssertionError("Input and Output must be visible together")
    window.show_panel("output")
    if window.workspace.run_tabs.currentWidget() is not window.workspace.io:
        raise AssertionError("Output must share the input view")
    window.workspace.set_preset("legacy")
    for key, dock in window.panels.items():
        compact, chip = window.panel_buttons[key]
        if not dock.isHidden() or not dock.isFloating():
            raise AssertionError(f"Legacy {key} must start as a collapsed floating panel")
        chip.click()
        QApplication.processEvents()
        if dock.isHidden():
            raise AssertionError(f"Legacy launcher did not open {key}")
        compact.click()
    window.show_panel("input")
    state = window.saveState(3)
    window.reset_layout()
    if not window.restore_panel_layout(state):
        raise AssertionError("Version 3 layout round-trip failed")
    if window.input_box.toPlainText() != "3\n1 2 3\n":
        raise AssertionError("Layout changes lost input")
    window.workspace.set_preset("code")
    window.reset_layout()
    with tempfile.TemporaryDirectory(prefix="magide-smoke-") as directory:
        path = Path(directory) / "mã nguồn có dấu.py"
        text = "# Tiếng Việt\nprint('hello')\n"
        window.editor.setPlainText(text)
        if not window.save_document(path) or path.read_text(encoding="utf-8") != text:
            raise AssertionError("UTF-8 atomic save failed")
        saved_index = window.tabs.currentIndex()
        window.new_document()
        window.close_tab(saved_index)
        if not window.open_document(path) or window.editor.toPlainText() != text:
            raise AssertionError("UTF-8 open round-trip failed")
    window.editor.document().setModified(False)
    window.reset_layout()
    editor = window.new_document()
    editor.set_language("python")
    editor.setPlainText("x = 1\nx = x + 1\n")
    editor.toggle_breakpoint(2)
    cursor = editor.textCursor()
    cursor.movePosition(QTextCursor.MoveOperation.Start)
    cursor.insertText("# header\n")
    if editor.breakpoints != [3]:
        raise AssertionError("Breakpoint did not follow inserted lines")
    editor.selectAll()
    editor.indent_selection(False)
    if not editor.toPlainText().startswith("\t# header\n\tx"):
        raise AssertionError("Multiline indent failed")
    editor.undo()
    window.find_text()
    window.find_dialog.query.setText("x")
    window.find_dialog.replacement.setText("value")
    window.find_dialog.replace_all()
    if editor.toPlainText() != "# header\nvalue = 1\nvalue = value + 1\n":
        raise AssertionError("Find/replace all failed")
    window.find_dialog.close()
    editor.undo()
    if editor.toPlainText() != "# header\nx = 1\nx = x + 1\n":
        raise AssertionError("Replace all must be a single undo step")
    with tempfile.TemporaryDirectory(prefix="magide-external-") as directory:
        path = Path(directory) / "source.py"
        if not window.save_document(path):
            raise AssertionError("Document save failed")
        path.write_text("# external change\n", encoding="utf-8")
        QTimer.singleShot(0, lambda: QApplication.activeModalWidget().done(QMessageBox.StandardButton.No))
        if window.save_document() or path.read_text(encoding="utf-8") != "# external change\n":
            raise AssertionError("Save overwrote an externally changed file without consent")
        raw = Path(window.session_outputs.name) / "test-stdout.bin"
        raw.write_bytes(bytes([255, 0, 195, 169, 10]))
        window.last_output_file = str(raw)
        destination = Path(directory) / "output.bin"
        if not window.save_output(destination) or destination.read_bytes() != raw.read_bytes():
            raise AssertionError("Raw output save did not preserve binary/UTF-8 bytes")
        window.last_output_file = None
    for index in range(window.tabs.count()):
        window.tabs.widget(index).document().setModified(False)
