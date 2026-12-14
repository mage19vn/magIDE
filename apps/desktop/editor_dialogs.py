"""Editor settings, searchable commands and editable local template library."""
from .ui_config import ui_caption, ui_text, ui_value
from copy import deepcopy
import uuid

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QPushButton, QSplitter, QVBoxLayout, QWidget,
)

from .editor import CodeEditor
from .icons import icon
from .preferences import BUILTIN_TEMPLATES


from .window_controls import AppDialog as QDialog


from .settings_dialog import EditorSettingsDialog


class CommandDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle(ui_text(ui_value('editor_dialogs.CommandDialog.__init__.setWindowTitle.1.0')))
        self.resize(ui_value('editor_dialogs.CommandDialog.__init__.resize.1.0'), ui_value('editor_dialogs.CommandDialog.__init__.resize.1.1'))
        layout = QVBoxLayout(self)
        self.query = QLineEdit()
        self.query.setPlaceholderText(ui_text(ui_value('editor_dialogs.CommandDialog.__init__.setPlaceholderText.1.0')))
        self.query.setClearButtonEnabled(True)
        self.query.installEventFilter(self)
        layout.addWidget(self.query)
        self.list = QListWidget()
        layout.addWidget(self.list)
        self.actions = [a for a in window.findChildren(type(window.run_action))
                        if a.text() and not a.isSeparator() and a.menu() is None
                        and a.parent() is window]
        self.query.textChanged.connect(self.populate)
        self.query.returnPressed.connect(self.execute)
        self.list.itemActivated.connect(self.execute)
        layout.addWidget(QLabel(ui_text(ui_value('editor_dialogs.CommandDialog.__init__.QLabel.1.0'))))
        self.populate()

    def eventFilter(self, watched, event):
        if watched is self.query and event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            step = -1 if event.key() == Qt.Key.Key_Up else 1
            row = self.list.currentRow() + step
            while 0 <= row < self.list.count():
                if self.list.item(row).flags() & Qt.ItemFlag.ItemIsEnabled:
                    self.list.setCurrentRow(row)
                    break
                row += step
            return True
        return super().eventFilter(watched, event)

    def populate(self):
        self.list.clear()
        query = self.query.text().casefold()
        for index, action in enumerate(self.actions):
            label = action.text().replace("&", "")
            shortcuts = ", ".join(s.toString() for s in action.shortcuts())
            text = label + ("     " + shortcuts if shortcuts else "")
            if query not in text.casefold():
                continue
            item = QListWidgetItem(action.icon(), text)
            item.setData(Qt.ItemDataRole.UserRole, index)
            if not action.isEnabled():
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            self.list.addItem(item)
        for row in range(self.list.count()):
            if self.list.item(row).flags() & Qt.ItemFlag.ItemIsEnabled:
                self.list.setCurrentRow(row)
                break

    def execute(self, *_):
        item = self.list.currentItem()
        if item and item.flags() & Qt.ItemFlag.ItemIsEnabled:
            action = self.actions[item.data(Qt.ItemDataRole.UserRole)]
            self.accept()
            action.trigger()


class TemplateDialog(QDialog):
    templates_saved = Signal(list)
    template_opened = Signal(dict)

    def __init__(self, custom, preferences, parent=None, source=None):
        super().__init__(parent)
        self.setWindowTitle(ui_text(ui_value('editor_dialogs.TemplateDialog.__init__.setWindowTitle.1.0')))
        self.resize(ui_value('editor_dialogs.TemplateDialog.__init__.resize.1.0'), ui_value('editor_dialogs.TemplateDialog.__init__.resize.1.1'))
        self.custom = deepcopy(custom)
        self.saved = deepcopy(custom)
        self.current = None
        self.loading = False
        self.preferences = preferences
        layout = QVBoxLayout(self)
        heading = QLabel(ui_text(ui_value('editor_dialogs.TemplateDialog.__init__.QLabel.1.0')))
        heading.setObjectName("dialogHeading")
        layout.addWidget(heading)
        layout.addWidget(QLabel(ui_text(ui_value('editor_dialogs.TemplateDialog.__init__.QLabel.4.0'))))
        splitter = QSplitter()
        layout.addWidget(splitter, 1)
        sidebar = QWidget()
        left = QVBoxLayout(sidebar)
        left.setContentsMargins(ui_value('editor_dialogs.TemplateDialog.__init__.setContentsMargins.1.0'), ui_value('editor_dialogs.TemplateDialog.__init__.setContentsMargins.1.1'), ui_value('editor_dialogs.TemplateDialog.__init__.setContentsMargins.1.2'), ui_value('editor_dialogs.TemplateDialog.__init__.setContentsMargins.1.3'))
        self.search = QLineEdit()
        self.search.setPlaceholderText(ui_text(ui_value('editor_dialogs.TemplateDialog.__init__.setPlaceholderText.1.0')))
        self.search.setClearButtonEnabled(True)
        left.addWidget(self.search)
        self.list = QListWidget()
        left.addWidget(self.list)
        row = QHBoxLayout()
        for label, callback in [("Tạo mới", self.create), ("Nhân bản", self.clone), ("Xóa", self.delete)]:
            button = QPushButton(ui_text(label))
            button.clicked.connect(lambda _=False, cb=callback: cb())
            row.addWidget(button)
            if label == "Xóa":
                self.delete_button = button
        left.addLayout(row)
        splitter.addWidget(sidebar)
        right = QWidget()
        form = QVBoxLayout(right)
        form.setContentsMargins(ui_value('editor_dialogs.TemplateDialog.__init__.setContentsMargins.2.0'), ui_value('editor_dialogs.TemplateDialog.__init__.setContentsMargins.2.1'), ui_value('editor_dialogs.TemplateDialog.__init__.setContentsMargins.2.2'), ui_value('editor_dialogs.TemplateDialog.__init__.setContentsMargins.2.3'))
        self.name = QLineEdit()
        self.name.setPlaceholderText(ui_text(ui_value('editor_dialogs.TemplateDialog.__init__.setPlaceholderText.2.0')))
        self.language = QComboBox()
        self.language.addItem("C++17", "cpp")
        self.language.addItem("Python", "python")
        row = QHBoxLayout()
        row.addWidget(self.name, 1)
        row.addWidget(self.language)
        form.addLayout(row)
        self.note = QLabel()
        form.addWidget(self.note)
        self.preview = CodeEditor()
        self.preview.apply_preferences(preferences)
        form.addWidget(self.preview, 1)
        splitter.addWidget(right)
        splitter.setSizes(ui_value('editor_dialogs.TemplateDialog.__init__.setSizes.1.0'))
        row = QHBoxLayout()
        self.message = QLabel()
        row.addWidget(self.message, 1)
        save = QPushButton(ui_text(ui_value('editor_dialogs.TemplateDialog.__init__.QPushButton.1.0')))
        save.setIcon(icon("save"))
        save.clicked.connect(self.save)
        row.addWidget(save)
        self.open_button = QPushButton(ui_text(ui_value('editor_dialogs.TemplateDialog.__init__.QPushButton.2.0')))
        self.open_button.setObjectName("primaryButton")
        self.open_button.clicked.connect(self.open_template)
        row.addWidget(self.open_button)
        close = QPushButton(ui_text(ui_value('editor_dialogs.TemplateDialog.__init__.QPushButton.3.0')))
        close.clicked.connect(self.reject)
        row.addWidget(close)
        layout.addLayout(row)
        self.search.textChanged.connect(self.populate)
        self.list.currentItemChanged.connect(self.select)
        self.name.textChanged.connect(self.edit)
        self.language.currentIndexChanged.connect(self.edit)
        self.preview.textChanged.connect(self.edit)
        self.populate()
        if source:
            self.create(source)

    def populate(self):
        current_id = self.current["id"] if self.current else None
        self.list.blockSignals(True)
        self.list.clear()
        selected = None
        for template in BUILTIN_TEMPLATES + self.custom:
            if self.search.text().casefold() not in template["name"].casefold():
                continue
            item = QListWidgetItem(icon("template"), template["name"])
            item.setData(Qt.ItemDataRole.UserRole, template["id"])
            self.list.addItem(item)
            if template["id"] == current_id:
                selected = item
        self.list.blockSignals(False)
        self.list.setCurrentItem(selected or self.list.item(0))
        if not self.list.count():
            self.select(None)

    def select(self, item, *_):
        self.loading = True
        identity = item.data(Qt.ItemDataRole.UserRole) if item else None
        self.current = next((v for v in BUILTIN_TEMPLATES + self.custom if v["id"] == identity), None)
        builtin = self.current in BUILTIN_TEMPLATES if self.current else True
        self.name.setText(ui_caption(self.name, self.current["name"] if self.current else ""))
        self.name.setReadOnly(builtin)
        self.language.setEnabled(not builtin)
        self.language.setCurrentIndex(self.language.findData(self.current["language"]) if self.current else 0)
        self.preview.set_language(self.language.currentData())
        self.preview.setPlainText(self.current["source"] if self.current else "")
        self.preview.setReadOnly(builtin)
        self.preview.document().setModified(False)
        self.delete_button.setEnabled(bool(self.current) and not builtin)
        self.open_button.setEnabled(bool(self.current))
        self.note.setText(ui_caption(self.note, "Mẫu có sẵn · Nhân bản để tùy chỉnh" if self.current and builtin else "Mẫu của bạn · Dùng Tab để chèn ký tự tab thật" if self.current else "Không tìm thấy mẫu. Thử tên khác hoặc tạo mẫu mới."))
        self.loading = False

    def edit(self, *_):
        if self.loading or self.current is None or self.current in BUILTIN_TEMPLATES:
            return
        self.current.update(name=self.name.text(), language=self.language.currentData(), source=self.preview.toPlainText())
        self.preview.set_language(self.language.currentData())
        item = self.list.currentItem()
        if item:
            item.setText(ui_caption(item, self.name.text() or "Chưa đặt tên"))
        self.message.setText(ui_caption(self.message, ui_value('editor_dialogs.TemplateDialog.edit.setText.1.0')))

    def create(self, source=None):
        self.search.clear()
        value = dict(id=uuid.uuid4().hex, name="Mẫu mới", language="cpp", source="")
        if source:
            value.update({k: source[k] for k in ("name", "language", "source")})
        self.custom.append(value)
        self.current = value
        self.populate()
        self.message.setText(ui_caption(self.message, ui_value('editor_dialogs.TemplateDialog.create.setText.1.0')))
        self.name.setFocus()
        self.name.selectAll()

    def clone(self):
        if self.current:
            self.create(dict(self.current, name=self.current["name"] + " · Bản sao"))

    def delete(self):
        if self.current is None or self.current in BUILTIN_TEMPLATES:
            return
        if QMessageBox.question(self, "Xóa mẫu?", self.current["name"],
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.custom.remove(self.current)
            self.current = None
            self.populate()
            self.message.setText(ui_caption(self.message, ui_value('editor_dialogs.TemplateDialog.delete.setText.1.0')))

    def save(self):
        if any(not value["name"].strip() for value in self.custom):
            self.message.setText(ui_caption(self.message, ui_value('editor_dialogs.TemplateDialog.save.setText.2.0')))
            return False
        self.templates_saved.emit(deepcopy(self.custom))
        self.saved = deepcopy(self.custom)
        self.message.setText(ui_caption(self.message, ui_value('editor_dialogs.TemplateDialog.save.setText.1.0')))
        return True

    def open_template(self):
        if self.current and (self.custom == self.saved or self.save()):
            self.template_opened.emit(deepcopy(self.current))
            self.accept()

    def reject(self):
        if self.custom != self.saved:
            choice = QMessageBox.question(self, "Lưu kho mẫu?", "Kho mẫu có thay đổi chưa lưu.",
                                          QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard |
                                          QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Save)
            if choice == QMessageBox.StandardButton.Cancel or (choice == QMessageBox.StandardButton.Save and not self.save()):
                return
        super().reject()
