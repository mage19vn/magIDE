"""Theme sample picker with an isolated color preview, never a live document."""
from copy import deepcopy
import json

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QGridLayout,
                              QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy,
                              QToolButton, QVBoxLayout, QWidget)

from .theme_presets import import_preset, load_presets
from .theme_tokens import theme_name
from .ui_config import ui_config, ui_text
from .syntax_tokens import syntax_spans


class ThemePreview(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('themeColorPreview')
        self.setMinimumHeight(250)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.tokens = {}

    def set_tokens(self, tokens, weight=900):
        self.tokens = dict(tokens)
        self.highlight_weight = weight
        self.setAccessibleName(ui_text('Xem trước màu: ') + ', '.join(f'{k} {v}' for k, v in tokens.items()))
        self.update()

    def paintEvent(self, event):
        c = self.tokens
        if not c: return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(self.rect().adjusted(1, 1, -1, -1), 7, 7)
        painter.setClipPath(path)
        painter.fillRect(self.rect(), QColor(c['bg']))
        painter.fillRect(0, 0, self.width(), 34, QColor(c['surface']))
        painter.setPen(QColor(c['line']))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 7, 7)
        painter.fillRect(12, 0, 86, 2, QColor(c['accent']))
        painter.setPen(QColor(c['text']))
        painter.drawText(QRect(16, 0, 100, 34), Qt.AlignmentFlag.AlignVCenter, 'main.cpp')
        painter.setPen(QColor(c['muted']))
        painter.drawText(QRect(120, 0, 150, 34), Qt.AlignmentFlag.AlignVCenter, 'input.inp')
        font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        font.setPointSize(11)
        painter.setFont(font)
        left = round(self.width() * .69)
        painter.setPen(QColor(c['line']))
        painter.drawLine(left, 34, left, self.height())
        painter.drawLine(left, self.height()//2+16, self.width(), self.height()//2+16)
        lines = ['#include <iostream>', '// MagIDE · color preview',
                 'const int LIMIT = 42, n = 7;', 'int main() {',
                 '    std::cout << "Hello";', '    return LIMIT; }']
        step = painter.fontMetrics().height()+3
        painter.save()
        painter.setClipRect(QRect(0, 35, left, self.height()-35))
        for i, source in enumerate(lines):
            spans, _ = syntax_spans(source, 'cpp')
            parts, cursor = [], 0
            for start, end, token in sorted(spans):
                if cursor < start: parts.append(('text', source[cursor:start]))
                parts.append((token, source[start:end]))
                cursor = end
            if cursor < len(source): parts.append(('text', source[cursor:]))
            font.setWeight(QFont.Weight.Normal)
            painter.setFont(font)
            y = 54 + i*step
            painter.setPen(QColor(c['muted']))
            painter.drawText(12, y, str(i+1))
            if i == 2:
                painter.fillRect(36, y-step+4, max(0, left-44), step, QColor(c['selection']))
            x = 42
            for token, text in parts:
                font.setWeight(QFont.Weight(self.highlight_weight) if token != 'text' else QFont.Weight.Normal)
                painter.setFont(font)
                painter.setPen(QColor(c[token]))
                painter.drawText(x, y, text)
                x += painter.fontMetrics().horizontalAdvance(text)
        painter.restore()
        painter.setPen(QColor(c['muted']))
        painter.drawText(left+12, 55, 'Input')
        painter.setPen(QColor(c['number']))
        painter.drawText(left+12, 55+step, '42')
        y = self.height()//2 + 38
        painter.setPen(QColor(c['muted']))
        painter.drawText(left+12, y, 'Output')
        painter.setPen(QColor(c['success']))
        painter.drawText(left+12, y+step, 'AC')
        painter.setPen(QColor(c['error']))
        painter.drawText(left+60, y+step, 'Error')


def palette_icon(tokens):
    pixmap = QPixmap(64, 16)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    for i, key in enumerate(('bg', 'text', 'accent', 'string')):
        painter.fillRect(i*16, 0, 16, 16, QColor(tokens[key]))
    painter.end()
    return QIcon(pixmap)


class ThemeSettingsPage(QWidget):
    def __init__(self, parent=None, *, window=None):
        super().__init__(parent)
        self.window = window
        self.config = ui_config()
        self.baseline = deepcopy(self.config.data)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setObjectName('settingsPageScroll')
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        content = QWidget()
        content.setObjectName('settingsPageContent')
        root = QVBoxLayout(content)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)
        scroll.setWidget(content)
        outer.addWidget(scroll)
        note = QLabel(ui_text('Chọn bảng màu để xem trước.'))
        note.setObjectName('settingsDescription')
        note.setWordWrap(True)
        root.addWidget(note)
        self.choice = QComboBox()
        self.choice.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.choice.setMinimumContentsLength(12)
        self.choice.setObjectName('themePresetChoice')
        self.choice.setAccessibleName(ui_text('Mẫu giao diện'))
        self.choice.setIconSize(QSize(64, 16))
        root.addWidget(self.choice)
        self.choice.hide()  # Accessible buttons replace the duplicate dropdown.
        self.preset_grid = QGridLayout()
        self.preset_buttons = {}
        root.addLayout(self.preset_grid)
        self.description = QLabel()
        self.description.setTextFormat(Qt.TextFormat.PlainText)
        self.description.setWordWrap(True)
        root.addWidget(self.description)
        self.preview = ThemePreview()
        root.addWidget(self.preview, 1)
        self.swatches = {}
        grid = self.swatch_grid = QGridLayout()
        for i, (key, title) in enumerate((('bg', 'Nền'), ('text', 'Chữ'), ('accent', 'Điểm nhấn'), ('keyword', 'Từ khóa'))):
            chip = QLabel()
            label = QLabel()
            label.setTextFormat(Qt.TextFormat.PlainText)
            grid.addWidget(chip, 0, i*2)
            grid.addWidget(label, 0, i*2+1)
            self.swatches[key] = (chip, label)
            label.setProperty('swatchTitle', title)
            chip.hide()
            label.hide()
        root.addLayout(grid)
        row = QHBoxLayout()
        self.import_button = QPushButton(ui_text('Thêm bảng màu từ file…'))
        self.import_button.clicked.connect(self.add_sample)
        row.addWidget(self.import_button)
        row.addStretch()
        root.addLayout(row)
        self.advanced_toggle = QToolButton()
        self.advanced_toggle.setText(ui_text('Tùy chỉnh nâng cao'))
        self.advanced_toggle.setCheckable(True)
        self.advanced_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.advanced_toggle.setArrowType(Qt.ArrowType.RightArrow)
        root.addWidget(self.advanced_toggle)
        self.advanced = QWidget()
        advanced_layout = QVBoxLayout(self.advanced)
        advanced_layout.setContentsMargins(0, 0, 0, 0)
        advanced_note = QLabel(ui_text('Dành cho khi bạn muốn tự sửa file giao diện hoặc nhờ AI tạo bảng màu riêng. '
                                      'Mở/sửa file hoặc thêm mẫu là thao tác riêng, không hoàn tác bằng nút Hủy của cửa sổ này.'))
        advanced_note.setWordWrap(True)
        advanced_layout.addWidget(advanced_note)
        self.copy_button = QPushButton(ui_text('Sao chép hướng dẫn cho AI'))
        self.copy_button.clicked.connect(self.copy_guide)
        advanced_layout.addWidget(self.copy_button)
        row = QHBoxLayout()
        self.open_button = QPushButton(ui_text('Mở file config…'))
        self.reload_button = QPushButton(ui_text('Tải lại config'))
        self.open_button.setEnabled(window is not None)
        self.reload_button.setEnabled(window is not None)
        self.open_button.clicked.connect(lambda: window.open_ui_config())
        self.reload_button.clicked.connect(self.reload_config)
        row.addWidget(self.open_button)
        row.addWidget(self.reload_button)
        advanced_layout.addLayout(row)
        root.addWidget(self.advanced)
        self.advanced.hide()
        self.advanced_toggle.toggled.connect(self.toggle_advanced)
        self.message = QLabel()
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setWordWrap(True)
        root.addWidget(self.message)
        self.choice.currentIndexChanged.connect(self.update_preview)
        self.refresh_samples()

    def active_tokens(self, data):
        name = data['appearance']['theme'] or theme_name()
        return data['themes'][name]

    def refresh_samples(self, selected=None):
        self.presets, errors = load_presets(self.config)
        self.choice.blockSignals(True)
        self.choice.clear()
        metadata = self.baseline.get('_preset', {})
        name = metadata.get('name') if isinstance(metadata, dict) else None
        title = ui_text('Cấu hình hiện tại · ') + (name if isinstance(name, str) else ui_text('Tùy chỉnh'))
        self.choice.addItem(palette_icon(self.active_tokens(self.baseline)), title)
        for preset in self.presets:
            tokens = self.active_tokens(preset.preview(self.baseline))
            self.choice.addItem(palette_icon(tokens), preset.name)
        self.choice.setCurrentIndex(0)
        if selected:
            for i, preset in enumerate(self.presets, 1):
                if preset.identifier == selected: self.choice.setCurrentIndex(i)
        self.choice.blockSignals(False)
        self.message.setText('\n'.join(errors))
        self.update_preview()
        self.refresh_buttons()

    def refresh_buttons(self):
        while self.preset_grid.count():
            item = self.preset_grid.takeAt(0)
            item.widget().deleteLater()
        self.preset_buttons = {}
        options = [(None, ui_text('Đang dùng'), self.active_tokens(self.baseline))]
        options += [(p.identifier, p.name, self.active_tokens(p.preview(self.baseline))) for p in self.presets]
        for index, (key, name, tokens) in enumerate(options):
            button = QPushButton(palette_icon(tokens), name)
            button.setIconSize(QSize(64, 16))
            button.setCheckable(True)
            button.setProperty('settingsChoice', True)
            button.setMinimumHeight(32)
            button.setAccessibleName(ui_text('Bảng màu: ') + name)
            button.clicked.connect(lambda checked=False, i=index: self.choice.setCurrentIndex(i))
            button.clicked.connect(self.update_preview)
            self.preset_buttons[key] = button
            self.preset_grid.addWidget(button, index // 2, index % 2)
        self.arrange_buttons()
        self.sync_buttons()

    def arrange_buttons(self):
        columns = 3 if self.width() >= 740 else 2 if self.width() >= 560 else 1
        for index, button in enumerate(self.preset_buttons.values()):
            self.preset_grid.removeWidget(button)
            self.preset_grid.addWidget(button, index // columns, index % columns)
        for column in range(3):
            self.preset_grid.setColumnStretch(column, 1 if column < columns else 0)
        swatch_columns = 4 if self.width() >= 560 else 2
        for index, (chip, label) in enumerate(self.swatches.values()):
            self.swatch_grid.removeWidget(chip)
            self.swatch_grid.removeWidget(label)
            row, column = index // swatch_columns, (index % swatch_columns) * 2
            self.swatch_grid.addWidget(chip, row, column)
            self.swatch_grid.addWidget(label, row, column + 1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange_buttons()

    def sync_buttons(self):
        for index, button in enumerate(self.preset_buttons.values()):
            button.setChecked(index == self.choice.currentIndex())

    def toggle_advanced(self, expanded):
        self.advanced.setVisible(expanded)
        self.advanced_toggle.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)

    def selected_patch(self):
        index = self.choice.currentIndex()-1
        return deepcopy(self.presets[index].patch) if 0 <= index < len(self.presets) else None

    def update_preview(self, *_):
        index = self.choice.currentIndex()-1
        if index < 0:
            data = self.baseline
            self.description.setText(ui_text('Bảng màu đang dùng. Giữ nguyên lựa chọn này để không áp dụng mẫu mới.'))
        else:
            preset = self.presets[index]
            data = preset.preview(self.baseline)
            self.description.setText(preset.description)
        tokens = self.active_tokens(data)
        self.preview.set_tokens(tokens, data['editor_font']['highlight_weight'])
        for key, (chip, label) in self.swatches.items():
            pixmap = QPixmap(14, 14)
            pixmap.fill(QColor(tokens[key]))
            chip.setPixmap(pixmap)
            label.setText(ui_text(label.property('swatchTitle')))
            label.setToolTip(tokens[key])
        self.sync_buttons()

    def add_sample(self):
        path, _ = QFileDialog.getOpenFileName(self, ui_text('Thêm mẫu cấu hình giao diện'), '', 'JSON (*.json)')
        if not path: return
        try:
            preset = import_preset(path, self.config)
            self.refresh_samples(preset.identifier)
            self.message.setText(ui_text('Đã thêm mẫu. Bấm Lưu để áp dụng, hoặc chọn mẫu khác để xem trước.'))
        except (OSError, ValueError, RecursionError) as error:
            self.message.setText(str(error))

    def copy_guide(self):
        QApplication.clipboard().setText(json.dumps(self.config.data['_ai_guide'], ensure_ascii=False, indent=2))
        self.message.setText(ui_text('Đã sao chép prompt. Gửi prompt cùng file config và yêu cầu chỉnh sửa cho AI.'))

    def reload_config(self):
        if self.window is not None and self.window.reload_ui_config():
            self.baseline = deepcopy(self.config.data)
            self.refresh_samples()
            self.message.setText(ui_text('Đã tải lại file config và cập nhật preview.'))
        elif self.window is not None:
            self.message.setText('; '.join(self.config.errors) or ui_text('Chưa tải được file config.'))

    def restore_defaults(self):
        self.refresh_samples('classic-dark')
