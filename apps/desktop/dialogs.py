"""Small native dialogs for toolchains and document search."""
from .ui_config import ui_caption, ui_text, ui_value
import os
import sys

from .toolchains import resolve_tools, runtime_python

from PySide6.QtCore import QProcess, QSettings, QTimer
from PySide6.QtGui import QTextCursor, QTextDocument
from PySide6.QtWidgets import QCheckBox, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout


from .window_controls import AppDialog as QDialog


def tool_defaults():
    python = runtime_python()
    return resolve_tools({"cpp": os.environ.get("MAGIDE_CPP", "g++"),
            "python": os.environ.get("MAGIDE_RUN_PYTHON", python),
            "gdb": os.environ.get("MAGIDE_GDB", "gdb")})


class ToolchainDialog(QDialog):
    def __init__(self, tools, parent=None):
        super().__init__(parent)
        self.setWindowTitle(ui_text(ui_value('dialogs.ToolchainDialog.__init__.setWindowTitle.1.0')))
        self.resize(ui_value('dialogs.ToolchainDialog.__init__.resize.1.0'), ui_value('dialogs.ToolchainDialog.__init__.resize.1.1'))
        self.fields = {}
        self.probes = []
        layout = QVBoxLayout(self)
        if sys.platform == 'darwin':
            hint = QLabel('C++: cài Xcode Command Line Tools bằng xcode-select --install. '
                          'Apple Clang hỗ trợ C++17; bits/stdc++.h/PBDS cần GNU GCC riêng. '
                          'Preview chưa hỗ trợ debug C++ qua LLDB; debug Python vẫn dùng được.')
            hint.setWordWrap(True)
            layout.addWidget(hint)
        form = QFormLayout()
        layout.addLayout(form)
        for key, title in [("cpp", "C++ compiler"), ("python", "Python interpreter"), ("gdb", "GDB debugger")]:
            row = QHBoxLayout()
            field = QLineEdit(tools[key])
            self.fields[key] = field
            row.addWidget(field)
            choose = QPushButton(ui_text(ui_value('dialogs.ToolchainDialog.__init__.QPushButton.1.0')))
            choose.clicked.connect(lambda _=False, target=field: self.choose(target))
            row.addWidget(choose)
            probe = QPushButton(ui_text(ui_value('dialogs.ToolchainDialog.__init__.QPushButton.2.0')))
            label = QLabel(ui_text(ui_value('dialogs.ToolchainDialog.__init__.QLabel.1.0')))
            label.setWordWrap(True)
            probe.clicked.connect(lambda _=False, target=field, result=label: self.probe(target.text(), result))
            row.addWidget(probe)
            form.addRow(ui_text(title), ui_text(row))
            form.addRow(ui_text(""), ui_text(label))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def choose(self, field):
        value, _ = QFileDialog.getOpenFileName(self, "Chọn chương trình", field.text())
        if value:
            field.setText(ui_caption(field, value))

    def probe(self, program, label):
        process = QProcess(self)
        self.probes.append(process)
        timer = QTimer(process)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: (process.kill(), label.setText(ui_caption(label, ui_value('dialogs.ToolchainDialog.probe.setText.2.0')))))
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        process.errorOccurred.connect(lambda _: (timer.stop(), label.setText(ui_caption(label, process.errorString()))))
        def finish(code, _):
            timer.stop()
            text = bytes(process.readAllStandardOutput()).decode("utf-8", "replace")[:500].strip()
            label.setText(ui_caption(label, text or f"Mã thoát {code}"))
        process.finished.connect(finish)
        label.setText(ui_caption(label, ui_value('dialogs.ToolchainDialog.probe.setText.1.0')))
        timer.start(3000)
        process.start(program.strip(), ["--version"])

    def values(self):
        return {key: field.text().strip() for key, field in self.fields.items()}

    def done(self, result):
        for process in self.probes:
            process.kill()
        super().done(result)


class FindDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.setWindowTitle(ui_text(ui_value('dialogs.FindDialog.__init__.setWindowTitle.1.0')))
        layout = QFormLayout(self)
        self.query = QLineEdit()
        self.replacement = QLineEdit()
        self.message = QLabel()
        layout.addRow(ui_text(ui_value('dialogs.FindDialog.__init__.addRow.1.0')), ui_text(self.query))
        layout.addRow(ui_text(ui_value('dialogs.FindDialog.__init__.addRow.2.0')), ui_text(self.replacement))
        options = QHBoxLayout()
        self.case_sensitive = QCheckBox(ui_text(ui_value('dialogs.FindDialog.__init__.QCheckBox.1.0')))
        self.whole_words = QCheckBox(ui_text(ui_value('dialogs.FindDialog.__init__.QCheckBox.2.0')))
        options.addWidget(self.case_sensitive)
        options.addWidget(self.whole_words)
        layout.addRow(ui_text(options))
        row = QHBoxLayout()
        for title, callback in [("Trước", lambda: self.find(True)), ("Tiếp", self.find),
                                ("Thay", self.replace), ("Thay tất cả", self.replace_all)]:
            button = QPushButton(ui_text(title))
            button.clicked.connect(lambda _=False, f=callback: f())
            row.addWidget(button)
        layout.addRow(ui_text(row))
        layout.addRow(ui_text(self.message))
        self.query.returnPressed.connect(self.find)

    def flags(self, backwards=False):
        flags = QTextDocument.FindFlag(0)
        if backwards:
            flags |= QTextDocument.FindFlag.FindBackward
        if self.case_sensitive.isChecked():
            flags |= QTextDocument.FindFlag.FindCaseSensitively
        if self.whole_words.isChecked():
            flags |= QTextDocument.FindFlag.FindWholeWords
        return flags

    def find(self, backwards=False):
        if not self.query.text():
            return False
        editor = self.window.text_editor
        flags = self.flags(backwards)
        if editor.find(self.query.text(), flags):
            self.message.clear()
            return True
        cursor = editor.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End if backwards else QTextCursor.MoveOperation.Start)
        editor.setTextCursor(cursor)
        found = editor.find(self.query.text(), flags)
        self.message.setText(ui_caption(self.message, "Đã tìm từ đầu/cuối tệp" if found else "Không tìm thấy"))
        return found

    def replace(self):
        editor = self.window.text_editor
        if editor.isReadOnly():
            return
        cursor = editor.textCursor()
        # Verify the selected range with the same flags used by find/replace-all.
        start = QTextCursor(editor.document())
        start.setPosition(cursor.selectionStart())
        match = editor.document().find(self.query.text(), start, self.flags()) if self.query.text() else QTextCursor()
        if cursor.hasSelection() and not match.isNull() and (match.selectionStart(), match.selectionEnd()) == (cursor.selectionStart(), cursor.selectionEnd()):
            cursor.insertText(self.replacement.text())
        self.find()

    def replace_all(self):
        editor = self.window.text_editor
        query = self.query.text()
        if editor.isReadOnly() or not query:
            return
        cursor = editor.textCursor()
        cursor.beginEditBlock()
        cursor.movePosition(QTextCursor.MoveOperation.Start)
        count = 0
        while True:
            found = editor.document().find(query, cursor, self.flags())
            if found.isNull():
                break
            found.insertText(self.replacement.text())
            cursor.setPosition(found.position())
            count += 1
        cursor.endEditBlock()
        self.message.setText(ui_caption(self.message, f"Đã thay {count} vị trí"))
