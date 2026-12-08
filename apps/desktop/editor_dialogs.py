"""Editor settings, searchable commands and editable local template library."""
from copy import deepcopy
import uuid

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialogButtonBox, QFontComboBox, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QPushButton, QRadioButton, QSpinBox, QSplitter, QTabWidget, QVBoxLayout, QWidget,
)

from .editor import CodeEditor
from .icons import icon
from .preferences import BUILTIN_TEMPLATES, DEFAULTS


from .window_controls import AppDialog as QDialog


class EditorSettingsDialog(QDialog):
    def __init__(self, values, parent=None, *, workspace=None, gam=None):
        super().__init__(parent)
        self.setWindowTitle("Cài đặt MagIDE")
        self.resize(560, 560)
        root = QVBoxLayout(self)
        title = QLabel("Cài đặt MagIDE")
        title.setObjectName("dialogHeading")
        root.addWidget(title)
        self.pages = QTabWidget()
        root.addWidget(self.pages, 1)
        editor_page = QWidget()
        self.pages.addTab(editor_page, "Editor")
        layout = QVBoxLayout(editor_page)
        hint = QLabel("Áp dụng cho mọi tab. Tab luôn chèn ký tự tab thật (\\t).")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        form = QFormLayout()
        form.setVerticalSpacing(16)
        layout.addLayout(form)
        self.family = QFontComboBox()
        self.family.setFontFilters(QFontComboBox.FontFilter.MonospacedFonts)
        self.size = QSpinBox()
        self.size.setRange(8, 32)
        self.tabs = QSpinBox()
        self.tabs.setRange(1, 8)
        self.tabs.setSuffix(" cột")
        self.eol = QComboBox()
        self.eol.addItems(["LF", "CRLF"])
        form.addRow("Phông chữ", self.family)
        form.addRow("Cỡ chữ", self.size)
        form.addRow("Độ rộng hiển thị tab", self.tabs)
        form.addRow("Xuống dòng mặc định cho tệp mới", self.eol)
        self.checks = {}
        for key, label in [("auto_indent", "Tự động thụt lề khi Enter"), ("auto_pairs", "Tự đóng ngoặc và dấu nháy"),
                           ("word_wrap", "Ngắt dòng theo chiều rộng editor"), ("show_whitespace", "Hiện dấu cách và tab"),
                           ("auto_save", "Tự lưu code / bản soạn sau 1 giây và khôi phục bản nháp")]:
            self.checks[key] = QCheckBox(label)
            form.addRow(self.checks[key])
        note = QLabel("Tệp đang mở giữ kiểu LF/CRLF riêng. Đổi kiểu tại menu Sửa → Kiểu xuống dòng.")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()
        workspace = workspace or {}
        layout_page = QWidget()
        self.pages.addTab(layout_page, "Bố cục")
        options = QVBoxLayout(layout_page)
        options.setSpacing(14)
        self.floating_layout = QRadioButton("Nổi · mặc định")
        self.docked_layout = QRadioButton("Ghim · tùy chọn")
        options.addWidget(self.floating_layout)
        floating_hint = QLabel("Đề bài, Input, Output, Nhật ký và Debug là các khung nổi riêng.\nMở hoặc thu từng khung bằng icon; kéo và đổi kích thước độc lập.")
        floating_hint.setWordWrap(True)
        options.addWidget(floating_hint)
        options.addSpacing(8)
        options.addWidget(self.docked_layout)
        docked_hint = QLabel("Ghim các khung vào cạnh cửa sổ, dùng khi cần một không gian cố định.")
        docked_hint.setWordWrap(True)
        options.addWidget(docked_hint)
        self.docked_options = QWidget()
        docked_form = QFormLayout(self.docked_options)
        docked_form.setContentsMargins(0, 0, 0, 0)
        self.docked_preset = QComboBox()
        for key, text in [("code", "Viết code"), ("solve", "Giải bài"), ("author", "Soạn đề")]:
            self.docked_preset.addItem(text, key)
        self.docked_preset.setCurrentIndex(max(0, self.docked_preset.findData(workspace.get("preset", "code"))))
        docked_form.addRow("Không gian ghim", self.docked_preset)
        options.addWidget(self.docked_options)
        self.docked_layout.toggled.connect(self.docked_options.setEnabled)
        self.docked_layout.setChecked(workspace.get("mode") == "docked")
        self.floating_layout.setChecked(not self.docked_layout.isChecked())
        self.docked_options.setEnabled(self.docked_layout.isChecked())
        options.addStretch()
        if gam is not None:
            gam_page = QWidget()
            gam_layout = QVBoxLayout(gam_page)
            gam_note = QLabel("Gam là pet bò di chuyển trên desktop với chat nổi. Bạn tự thêm AI/model/API key và tạo nhóm nhiều AI để hỏi, tổng hợp hoặc phân vai.\n\nCó ba ngoại hình mới: pixel, pet tròn và nét vẽ tay; mỗi kiểu có animation và mây bay quanh bò.")
            gam_note.setWordWrap(True)
            gam_layout.addWidget(gam_note)
            gam_button = QPushButton("Mở cài đặt Gam & AI…")
            gam_button.clicked.connect(lambda: gam.configure(self))
            gam_layout.addWidget(gam_button)
            gam_layout.addStretch()
            self.pages.addTab(gam_page, "Gam & AI")
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel |
                                  QDialogButtonBox.StandardButton.RestoreDefaults)
        for key, text in [(QDialogButtonBox.StandardButton.Save, "Lưu"),
                          (QDialogButtonBox.StandardButton.Cancel, "Hủy"),
                          (QDialogButtonBox.StandardButton.RestoreDefaults, "Khôi phục mặc định")]:
            buttons.button(key).setText(text)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(self.restore_defaults)
        root.addWidget(buttons)
        self.set_values(values)

    def set_values(self, values):
        self.family.setCurrentFont(QFont(values["font_family"]))
        self.size.setValue(values["font_size"])
        self.tabs.setValue(values["tab_size"])
        self.eol.setCurrentText(values["line_ending"])
        for key, check in self.checks.items():
            check.setChecked(values[key])

    def values(self):
        return dict(font_family=self.family.currentFont().family(), font_size=self.size.value(),
                    tab_size=self.tabs.value(), line_ending=self.eol.currentText(),
                    **{key: check.isChecked() for key, check in self.checks.items()})

    def workspace_values(self):
        return dict(mode="docked" if self.docked_layout.isChecked() else "floating", preset=self.docked_preset.currentData())

    def restore_defaults(self):
        self.set_values(DEFAULTS)
        self.floating_layout.setChecked(True)
        self.docked_preset.setCurrentIndex(0)


class CommandDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle("Lệnh & phím tắt")
        self.resize(660, 500)
        layout = QVBoxLayout(self)
        self.query = QLineEdit()
        self.query.setPlaceholderText("Tìm lệnh hoặc phím tắt…")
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
        layout.addWidget(QLabel("Enter để chạy lệnh đã chọn · Esc để đóng"))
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
        self.setWindowTitle("Kho mẫu code")
        self.resize(920, 620)
        self.custom = deepcopy(custom)
        self.saved = deepcopy(custom)
        self.current = None
        self.loading = False
        self.preferences = preferences
        layout = QVBoxLayout(self)
        heading = QLabel("Bắt đầu từ một mẫu code")
        heading.setObjectName("dialogHeading")
        layout.addWidget(heading)
        layout.addWidget(QLabel("Mẫu có sẵn và mẫu của bạn · Lưu trên máy · Mở thành tab mới"))
        splitter = QSplitter()
        layout.addWidget(splitter, 1)
        sidebar = QWidget()
        left = QVBoxLayout(sidebar)
        left.setContentsMargins(0, 0, 10, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Tìm mẫu…")
        self.search.setClearButtonEnabled(True)
        left.addWidget(self.search)
        self.list = QListWidget()
        left.addWidget(self.list)
        row = QHBoxLayout()
        for label, callback in [("Tạo mới", self.create), ("Nhân bản", self.clone), ("Xóa", self.delete)]:
            button = QPushButton(label)
            button.clicked.connect(lambda _=False, cb=callback: cb())
            row.addWidget(button)
            if label == "Xóa":
                self.delete_button = button
        left.addLayout(row)
        splitter.addWidget(sidebar)
        right = QWidget()
        form = QVBoxLayout(right)
        form.setContentsMargins(8, 0, 0, 0)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Tên mẫu")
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
        splitter.setSizes([310, 580])
        row = QHBoxLayout()
        self.message = QLabel()
        row.addWidget(self.message, 1)
        save = QPushButton("Lưu thay đổi")
        save.setIcon(icon("save"))
        save.clicked.connect(self.save)
        row.addWidget(save)
        self.open_button = QPushButton("Mở thành tệp mới")
        self.open_button.setObjectName("primaryButton")
        self.open_button.clicked.connect(self.open_template)
        row.addWidget(self.open_button)
        close = QPushButton("Đóng")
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
        self.name.setText(self.current["name"] if self.current else "")
        self.name.setReadOnly(builtin)
        self.language.setEnabled(not builtin)
        self.language.setCurrentIndex(self.language.findData(self.current["language"]) if self.current else 0)
        self.preview.set_language(self.language.currentData())
        self.preview.setPlainText(self.current["source"] if self.current else "")
        self.preview.setReadOnly(builtin)
        self.preview.document().setModified(False)
        self.delete_button.setEnabled(bool(self.current) and not builtin)
        self.open_button.setEnabled(bool(self.current))
        self.note.setText("Mẫu có sẵn · Nhân bản để tùy chỉnh" if self.current and builtin else "Mẫu của bạn · Dùng Tab để chèn ký tự tab thật" if self.current else "Không tìm thấy mẫu. Thử tên khác hoặc tạo mẫu mới.")
        self.loading = False

    def edit(self, *_):
        if self.loading or self.current is None or self.current in BUILTIN_TEMPLATES:
            return
        self.current.update(name=self.name.text(), language=self.language.currentData(), source=self.preview.toPlainText())
        self.preview.set_language(self.language.currentData())
        item = self.list.currentItem()
        if item:
            item.setText(self.name.text() or "Chưa đặt tên")
        self.message.setText("Có thay đổi chưa lưu")

    def create(self, source=None):
        self.search.clear()
        value = dict(id=uuid.uuid4().hex, name="Mẫu mới", language="cpp", source="")
        if source:
            value.update({k: source[k] for k in ("name", "language", "source")})
        self.custom.append(value)
        self.current = value
        self.populate()
        self.message.setText("Có thay đổi chưa lưu")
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
            self.message.setText("Có thay đổi chưa lưu")

    def save(self):
        if any(not value["name"].strip() for value in self.custom):
            self.message.setText("Hãy đặt tên cho mọi mẫu trước khi lưu.")
            return False
        self.templates_saved.emit(deepcopy(self.custom))
        self.saved = deepcopy(self.custom)
        self.message.setText("Đã lưu kho mẫu trên máy")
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
