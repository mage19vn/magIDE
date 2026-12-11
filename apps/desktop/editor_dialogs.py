"""Editor settings, searchable commands and editable local template library."""
from .ui_config import ui_caption, ui_text, ui_value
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
        self.setWindowTitle(ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.setWindowTitle.1.0')))
        self.resize(ui_value('editor_dialogs.EditorSettingsDialog.__init__.resize.1.0'), ui_value('editor_dialogs.EditorSettingsDialog.__init__.resize.1.1'))
        root = QVBoxLayout(self)
        title = QLabel(ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.QLabel.1.0')))
        title.setObjectName("dialogHeading")
        root.addWidget(title)
        self.pages = QTabWidget()
        root.addWidget(self.pages, 1)
        editor_page = QWidget()
        self.pages.addTab(ui_text(editor_page), ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.addTab.1.1')))
        layout = QVBoxLayout(editor_page)
        hint = QLabel(ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.QLabel.2.0')))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        form = QFormLayout()
        form.setVerticalSpacing(ui_value('editor_dialogs.EditorSettingsDialog.__init__.setVerticalSpacing.1.0'))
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
        form.addRow(ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.addRow.1.0')), ui_text(self.family))
        form.addRow(ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.addRow.2.0')), ui_text(self.size))
        form.addRow(ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.addRow.3.0')), ui_text(self.tabs))
        form.addRow(ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.addRow.4.0')), ui_text(self.eol))
        self.checks = {}
        for key, label in [("auto_indent", "Tự động thụt lề khi Enter"), ("auto_pairs", "Tự đóng ngoặc và dấu nháy"),
                           ("word_wrap", "Ngắt dòng theo chiều rộng editor"), ("show_whitespace", "Hiện dấu cách và tab"),
                           ("auto_save", "Tự lưu code / bản soạn sau 1 giây và khôi phục bản nháp")]:
            self.checks[key] = QCheckBox(ui_text(label))
            form.addRow(ui_text(self.checks[key]))
        note = QLabel(ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.QLabel.3.0')))
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()
        workspace = workspace or {}
        layout_page = QWidget()
        self.pages.addTab(ui_text(layout_page), ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.addTab.2.1')))
        options = QVBoxLayout(layout_page)
        options.setSpacing(ui_value('editor_dialogs.EditorSettingsDialog.__init__.setSpacing.1.0'))
        self.floating_layout = QRadioButton(ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.QRadioButton.1.0')))
        self.docked_layout = QRadioButton(ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.QRadioButton.2.0')))
        options.addWidget(self.floating_layout)
        floating_hint = QLabel(ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.QLabel.4.0')))
        floating_hint.setWordWrap(True)
        options.addWidget(floating_hint)
        options.addSpacing(ui_value('editor_dialogs.EditorSettingsDialog.__init__.addSpacing.1.0'))
        options.addWidget(self.docked_layout)
        docked_hint = QLabel(ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.QLabel.5.0')))
        docked_hint.setWordWrap(True)
        options.addWidget(docked_hint)
        self.docked_options = QWidget()
        docked_form = QFormLayout(self.docked_options)
        docked_form.setContentsMargins(ui_value('editor_dialogs.EditorSettingsDialog.__init__.setContentsMargins.1.0'), ui_value('editor_dialogs.EditorSettingsDialog.__init__.setContentsMargins.1.1'), ui_value('editor_dialogs.EditorSettingsDialog.__init__.setContentsMargins.1.2'), ui_value('editor_dialogs.EditorSettingsDialog.__init__.setContentsMargins.1.3'))
        self.docked_preset = QComboBox()
        for key, text in [("code", "Viết code"), ("solve", "Giải bài"), ("author", "Soạn đề"),
                          ('sublime', 'Sublime · Code trái, Input/Output phải'), ('free', 'Tự do · Chỉ code, kéo tab để chia vùng')]:
            self.docked_preset.addItem(text, key)
        self.docked_preset.setCurrentIndex(max(0, self.docked_preset.findData(workspace.get("preset", "code"))))
        docked_form.addRow(ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.addRow.5.0')), ui_text(self.docked_preset))
        options.addWidget(self.docked_options)
        split_hint = QLabel(ui_text('Sublime và Tự do có hai trang Code / Đề bài. Kéo tab tới cạnh để chia vùng, '
                                   'thả giữa để gộp, hoặc bấm chuột phải trong vùng để chia. Terminal ẩn ban đầu. '
                                   'Màu và font tiếp tục dùng cấu hình giao diện.'))
        split_hint.setWordWrap(True)
        options.addWidget(split_hint)
        self.docked_layout.toggled.connect(self.docked_options.setEnabled)
        self.docked_layout.setChecked(workspace.get("mode") == "docked")
        self.floating_layout.setChecked(not self.docked_layout.isChecked())
        self.docked_options.setEnabled(self.docked_layout.isChecked())
        options.addStretch()
        from .theme_settings import ThemeSettingsPage
        self.theme_page = ThemeSettingsPage(self, window=parent if hasattr(parent, 'reload_ui_config') else None)
        self.pages.addTab(self.theme_page, ui_text('Giao diện'))
        if gam is not None:
            gam_page = QWidget()
            gam_layout = QVBoxLayout(gam_page)
            gam_note = QLabel(ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.QLabel.6.0')))
            gam_note.setWordWrap(True)
            gam_layout.addWidget(gam_note)
            gam_button = QPushButton(ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.QPushButton.1.0')))
            gam_button.clicked.connect(lambda: gam.configure(self))
            gam_layout.addWidget(gam_button)
            gam_layout.addStretch()
            self.pages.addTab(ui_text(gam_page), ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.addTab.3.1')))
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

    def theme_values(self):
        return self.theme_page.selected_patch()

    def restore_defaults(self):
        self.set_values(DEFAULTS)
        self.docked_layout.setChecked(True)
        self.docked_preset.setCurrentIndex(self.docked_preset.findData('free'))
        self.theme_page.restore_defaults()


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
