"""User-facing settings with draft-only previews and a fixed action footer."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QBoxLayout, QButtonGroup, QCheckBox, QComboBox, QDialogButtonBox, QFontComboBox,
    QFormLayout, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from .editor import CodeEditor
from .preferences import DEFAULTS
from .settings_widgets import LAYOUTS, LayoutPreview, SettingsCard, description
from .theme_settings import ThemeSettingsPage
from .ui_config import merge_json, ui_text, ui_value
from .window_controls import AppDialog


def scroll_page():
    scroll = QScrollArea()
    scroll.setObjectName('settingsPageScroll')
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QScrollArea.Shape.NoFrame)
    content = QWidget()
    content.setObjectName('settingsPageContent')
    layout = QVBoxLayout(content)
    layout.setContentsMargins(12, 14, 12, 14)
    layout.setSpacing(12)
    scroll.setWidget(content)
    return scroll, layout


class EditorSettingsDialog(AppDialog):
    def __init__(self, values, parent=None, *, workspace=None, gam=None):
        super().__init__(parent)
        self.setObjectName('settingsDialog')
        self.setWindowTitle(ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.setWindowTitle.1.0')))
        self.resize(ui_value('editor_dialogs.EditorSettingsDialog.__init__.resize.1.0'),
                    ui_value('editor_dialogs.EditorSettingsDialog.__init__.resize.1.1'))
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)
        header = QHBoxLayout()
        heading = QVBoxLayout()
        title = QLabel(ui_text(ui_value('editor_dialogs.EditorSettingsDialog.__init__.QLabel.1.0')))
        title.setObjectName('dialogHeading')
        heading.addWidget(title)
        header.addLayout(heading, 1)
        self.popup_toolbar_layout = QHBoxLayout()
        header.addLayout(self.popup_toolbar_layout)
        root.addLayout(header)
        self.pages = QTabWidget()
        self.pages.setObjectName('settingsTabs')
        self.pages.setAccessibleName(ui_text('Nhóm cài đặt'))
        root.addWidget(self.pages, 1)
        # Each page scrolls independently. AppDialog leaves the footer in place.
        self.popup_embedded_content = self.pages
        self._build_editor(values)
        self._build_workspace(workspace or {})
        self.theme_page = ThemeSettingsPage(self, window=parent if hasattr(parent, 'reload_ui_config') else None)
        self.pages.addTab(self.theme_page, ui_text('Màu sắc'))
        if gam is not None:
            page, layout = scroll_page()
            card = SettingsCard('Gam · Trợ lý của bạn',
                                'Tùy chỉnh ngoại hình, chuyển động và kết nối AI cho Gam.')
            button = QPushButton(ui_text('Mở cài đặt Gam và AI…'))
            button.setMinimumHeight(36)
            button.clicked.connect(lambda: gam.configure(self))
            card.body.addWidget(button)
            card.body.addWidget(description('Cài đặt Gam được lưu trong cửa sổ riêng. '
                                            'Bạn tự chọn dịch vụ AI và API key; có thể dùng editor mà không bật AI.'))
            layout.addWidget(card)
            layout.addStretch()
            self.pages.addTab(page, ui_text('Gam và AI'))
        self.save_note = description('Chỉ áp dụng khi bấm Lưu thay đổi.')
        root.addWidget(self.save_note)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save |
                                       QDialogButtonBox.StandardButton.Cancel |
                                       QDialogButtonBox.StandardButton.RestoreDefaults)
        save = self.buttons.button(QDialogButtonBox.StandardButton.Save)
        save.setText(ui_text('Lưu thay đổi'))
        save.setObjectName('primaryButton')
        save.setDefault(True)
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(ui_text('Hủy'))
        reset = self.buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults)
        reset.setText(ui_text('Khôi phục mặc định'))
        reset.setToolTip(ui_text('Chọn lại các giá trị mặc định. Bạn vẫn cần bấm Lưu để áp dụng.'))
        reset.clicked.connect(self.restore_defaults)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        root.addWidget(self.buttons)
        self.set_values(values)
        self._initial_font = (self.family.currentFont().family(), self.size.value())
        self._reset_font = False

    def _build_editor(self, values):
        page, layout = scroll_page()
        self.pages.addTab(page, ui_text('Viết code'))
        card = SettingsCard('Chữ và khoảng cách', 'Chọn cỡ chữ dễ đọc. Mẫu code bên dưới sẽ đổi ngay để bạn so sánh.')
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setVerticalSpacing(6)
        self.family = QFontComboBox()
        self.family.setFontFilters(QFontComboBox.FontFilter.MonospacedFonts)
        self.family.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.family.setMinimumContentsLength(12)
        self.family.setAccessibleName(ui_text('Phông chữ code'))
        form.addRow(ui_text('Phông chữ'), self.family)
        self.size = QSpinBox()
        self.size.setRange(8, 32)
        self.size.setSuffix(' pt')
        self.size.setAccessibleName(ui_text('Cỡ chữ code'))
        size_row = QHBoxLayout()
        smaller = QPushButton('A−')
        larger = QPushButton('A+')
        smaller.setMaximumWidth(48)
        larger.setMaximumWidth(48)
        self.size.setMaximumWidth(100)
        smaller.setAccessibleName(ui_text('Giảm cỡ chữ code'))
        larger.setAccessibleName(ui_text('Tăng cỡ chữ code'))
        smaller.clicked.connect(self.size.stepDown)
        larger.clicked.connect(self.size.stepUp)
        for widget in (smaller, self.size, larger):
            size_row.addWidget(widget)
        size_row.addStretch()
        form.addRow(ui_text('Cỡ chữ'), size_row)
        self.font_size_buttons = {}
        font_choices = QHBoxLayout()
        for number, label in ((12, 'Nhỏ'), (14, 'Vừa'), (16, 'Lớn')):
            button = self._choice(f'{label} · {number}', lambda checked=False, n=number: self.size.setValue(n))
            button.clicked.connect(self.refresh_editor_preview)
            self.font_size_buttons[number] = button
            font_choices.addWidget(button)
        form.addRow(font_choices)
        self.tabs = QSpinBox()
        self.tabs.setRange(1, 8)
        self.tabs.setSuffix(ui_text(' cột'))
        self.tabs.setAccessibleName(ui_text('Độ rộng hiển thị tab'))
        form.addRow(ui_text('Độ rộng tab'), self.tabs)
        card.body.addLayout(form)
        card.body.addWidget(description('Phím Tab vẫn chèn ký tự tab thật. Độ rộng chỉ thay đổi cách hiển thị.'))
        card.body.addStretch()
        preview_card = SettingsCard('Thử trước khi lưu')
        self.preview_language = QComboBox()
        self.preview_language.addItem('C++17', 'cpp')
        self.preview_language.addItem('Python', 'python')
        self.preview_language.setAccessibleName(ui_text('Ngôn ngữ mẫu xem trước'))
        preview_card.body.addWidget(self.preview_language)
        self.code_preview = CodeEditor()
        self.code_preview.setObjectName('settingsCodePreview')
        self.code_preview.setReadOnly(True)
        self.code_preview.setMinimumHeight(200)
        self.code_preview.setMaximumHeight(300)
        self.code_preview.setAccessibleName(ui_text('Mẫu code xem trước cỡ chữ và khoảng cách'))
        preview_card.body.addWidget(self.code_preview, 1)
        self.preview_summary = description('')
        preview_card.body.addWidget(self.preview_summary)
        preview_card.body.addStretch()
        self.editor_top = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        self.editor_top.setSpacing(12)
        self.editor_top.addWidget(card, 1)
        self.editor_top.addWidget(preview_card, 1)
        layout.addLayout(self.editor_top)
        behavior = SettingsCard('Giúp bạn viết nhanh hơn')
        self.checks = {}
        for key, label in (
            ('auto_save', 'Tự lưu và khôi phục'),
            ('auto_indent', 'Giữ thụt lề khi Enter'),
            ('auto_pairs', 'Tự đóng ngoặc và nháy'),
            ('word_wrap', 'Ngắt dòng dài để dễ đọc'),
            ('show_whitespace', 'Hiện dấu cách và ký tự tab'),
        ):
            check = QCheckBox(ui_text(label))
            self.checks[key] = check
            behavior.body.addWidget(check)
            if key == 'auto_save':
                behavior.body.addWidget(description('Lưu sau khi ngừng gõ 1 giây; giữ bản nháp của các tệp chưa đặt tên.'))
        self.eol = QComboBox()
        self.eol.addItem(ui_text('LF · macOS / Linux'), 'LF')
        self.eol.addItem(ui_text('CRLF · Windows'), 'CRLF')
        self.eol.setAccessibleName(ui_text('Kiểu xuống dòng cho tệp mới'))
        advanced = QFormLayout()
        advanced.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        advanced.addRow(ui_text('Tệp mới'), self.eol)
        behavior.body.addLayout(advanced)
        behavior.body.addWidget(description('Tệp đang mở giữ nguyên kiểu xuống dòng. Tùy chọn này chỉ áp dụng cho tệp tạo mới.'))
        layout.addWidget(behavior)
        for control in (self.size, self.tabs):
            control.valueChanged.connect(self.refresh_editor_preview)
        self.family.currentFontChanged.connect(self.refresh_editor_preview)
        self.eol.currentIndexChanged.connect(self.refresh_editor_preview)
        for check in self.checks.values():
            check.toggled.connect(self.refresh_editor_preview)
        self.preview_language.currentIndexChanged.connect(self.change_preview_language)
        self.change_preview_language()

    def _build_workspace(self, workspace):
        page, layout = scroll_page()
        self.pages.addTab(page, ui_text('Bố cục'))
        card = SettingsCard('Sắp xếp theo cách bạn làm việc', 'Bấm một nút để xem sơ đồ. Bố cục thật chỉ thay đổi sau khi bạn lưu.')
        modes = QHBoxLayout()
        self.floating_layout = self._choice('Khung nổi')
        self.docked_layout = self._choice('Trong một cửa sổ')
        self.mode_group = QButtonGroup(self)
        self.mode_group.addButton(self.floating_layout)
        self.mode_group.addButton(self.docked_layout)
        modes.addWidget(self.docked_layout)
        modes.addWidget(self.floating_layout)
        card.body.addLayout(modes)
        self.layout_preview = LayoutPreview()
        card.body.addWidget(self.layout_preview)
        self.layout_description = description('')
        card.body.addWidget(self.layout_description)
        self.docked_options = QWidget()
        choices = QVBoxLayout(self.docked_options)
        choices.setContentsMargins(0, 0, 0, 0)
        self.docked_preset = QComboBox()
        self.docked_preset.setAccessibleName(ui_text('Bố cục trong một cửa sổ'))
        self.layout_buttons = {}
        grid = QGridLayout()
        self.layout_group = QButtonGroup(self)
        for index, key in enumerate(('code', 'solve', 'author', 'sublime', 'free')):
            name, hint = LAYOUTS[key]
            self.docked_preset.addItem(ui_text(name), key)
            button = self._choice(name, lambda checked=False, k=key: self.choose_layout(k))
            button.setToolTip(ui_text(hint))
            button.setAccessibleDescription(ui_text(hint))
            button.setMinimumHeight(38)
            self.layout_group.addButton(button)
            self.layout_buttons[key] = button
            grid.addWidget(button, index // 2, index % 2)
        choices.addLayout(grid)
        choices.addWidget(self.docked_preset)
        self.docked_preset.hide()  # The buttons are the visible selector; keep one shared value model.
        card.body.addWidget(self.docked_options)
        card.body.addWidget(description('Sơ đồ minh họa vị trí chính. Bạn có thể kéo các khung để chỉnh thêm; code, Input và Output vẫn được giữ.'))
        layout.addWidget(card)
        layout.addStretch()
        self.docked_preset.setCurrentIndex(max(0, self.docked_preset.findData(workspace.get('preset', 'code'))))
        self.docked_preset.currentIndexChanged.connect(self.refresh_layout_preview)
        self.docked_layout.toggled.connect(self.refresh_layout_preview)
        self.floating_layout.toggled.connect(self.refresh_layout_preview)
        self.docked_layout.setChecked(workspace.get('mode') == 'docked')
        self.floating_layout.setChecked(not self.docked_layout.isChecked())
        self.refresh_layout_preview()

    @staticmethod
    def _choice(text, callback=None):
        button = QPushButton(ui_text(text))
        button.setProperty('settingsChoice', True)
        button.setCheckable(True)
        button.setMinimumHeight(32)
        if callback is not None:
            button.clicked.connect(callback)
        return button

    def choose_layout(self, key):
        self.docked_layout.setChecked(True)
        self.docked_preset.setCurrentIndex(self.docked_preset.findData(key))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'editor_top'):
            direction = QBoxLayout.Direction.LeftToRight if self.width() >= 820 else QBoxLayout.Direction.TopToBottom
            self.editor_top.setDirection(direction)

    def refresh_layout_preview(self, *_):
        docked = self.docked_layout.isChecked()
        self.docked_options.setEnabled(docked)
        self.docked_options.setVisible(docked)
        key = self.docked_preset.currentData() if docked else 'floating'
        self.layout_preview.set_preset(key)
        self.layout_description.setText(ui_text(LAYOUTS[key][1]))
        for name, button in self.layout_buttons.items():
            button.setChecked(name == self.docked_preset.currentData())

    def change_preview_language(self, *_):
        language = self.preview_language.currentData()
        self.code_preview.set_language(language)
        sample = ('#include <iostream>\n// Xin chào MagIDE!\nint main() {\n\tint answer = 42;\n\tstd::cout << answer;\n}\n'
                  if language == 'cpp' else
                  '# Mẫu code · không chạy chương trình\n\ndef hello(name):\n\tmessage = "Xin chào " + name\n\tprint(message)\n\nhello("MagIDE")\n')
        self.code_preview.setPlainText(sample)
        self.refresh_editor_preview()

    def refresh_editor_preview(self, *_):
        values = self.values()
        self.code_preview.apply_preferences(values, use_config_overrides=False)
        self.preview_summary.setText(ui_text(f'{values["font_size"]} pt · Tab rộng {values["tab_size"]} cột · Mẫu chỉ để xem trước'))
        for size, button in self.font_size_buttons.items():
            button.setChecked(size == self.size.value())

    def set_values(self, values):
        self.family.setCurrentFont(QFont(values['font_family']))
        self.size.setValue(values['font_size'])
        self.tabs.setValue(values['tab_size'])
        self.eol.setCurrentIndex(max(0, self.eol.findData(values['line_ending'])))
        for key, check in self.checks.items():
            check.setChecked(values[key])
        self.refresh_editor_preview()

    def values(self):
        return dict(font_family=self.family.currentFont().family(), font_size=self.size.value(),
                    tab_size=self.tabs.value(), line_ending=self.eol.currentData(),
                    **{key: check.isChecked() for key, check in self.checks.items()})

    def workspace_values(self):
        return dict(mode='docked' if self.docked_layout.isChecked() else 'floating',
                    preset=self.docked_preset.currentData())

    def theme_values(self):
        patch = self.theme_page.selected_patch()
        current = (self.family.currentFont().family(), self.size.value())
        font = {}
        if self._reset_font or current[0] != self._initial_font[0]:
            font['family'] = current[0]
        if self._reset_font or current[1] != self._initial_font[1]:
            font['size'] = current[1]
        # Explicit font controls win over JSON or a preset, but only after Save.
        return merge_json(patch or {}, {'editor_font': font}) if font else patch

    def restore_defaults(self):
        self.set_values(DEFAULTS)
        self.choose_layout('free')
        self.theme_page.restore_defaults()
        self._reset_font = True
        self.save_note.setText(ui_text('Đã chọn lại mặc định. Bấm Lưu thay đổi để áp dụng, hoặc Hủy để giữ cài đặt cũ.'))
