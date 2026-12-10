"""Readable, local-only Markdown and interactive sample inputs for offline problems."""
from .ui_config import ui_caption, ui_text, ui_value
from bisect import bisect_right

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument, QTextFormat, QTextTable
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QPlainTextEdit, QScrollArea, QSizePolicy, QTextBrowser,
    QToolButton, QVBoxLayout, QWidget,
)

from .icons import icon
from .theme_tokens import colors, events


class NoticeLabel(QLabel):
    """Empty messages should not reserve a row in the reading layout."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("problemMessage")
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.clear()

    def setText(self, text):
        super().setText(text)
        self.setVisible(bool(text))

    def clear(self):
        self.setText(ui_caption(self, ""))


class MarkdownView(QTextBrowser):
    headings_changed = Signal(object)
    active_heading_changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("statementDocument")
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.source_markdown = ""
        self.title_to_hide = None
        from .ui_config import ui_config
        self.text_size = ui_config().data['reader_font']['size']
        self.headings = []
        self._heading_tops = []
        self._margins_pending = False
        self._generation = 0
        self._rendered_key = None
        self.verticalScrollBar().valueChanged.connect(self.update_active_heading)
        events.changed.connect(self.refresh_theme)
        self.refresh_theme()

    def refresh_theme(self, *_):
        palette = colors()
        self.document().setDefaultStyleSheet(
            "code {font-family:Consolas; color:" + palette["string"] + ";}"
            "td, th {padding:8px; border:1px solid " + palette["line"] + ";}"
            "a {color:" + palette["link"] + ";}"
        )
        if self._rendered_key is not None:
            bar = self.verticalScrollBar()
            ratio = bar.value() / max(1, bar.maximum())
            self._render(parse=False)
            bar.setValue(round(ratio * bar.maximum()))

    def loadResource(self, resource_type, name):
        return None

    def show_markdown(self, text, hide_title=None, preserve_position=False):
        self._generation += 1
        generation = self._generation
        ratio = self.verticalScrollBar().value() / max(1, self.verticalScrollBar().maximum()) if preserve_position else 0
        key = (text, hide_title)
        if preserve_position and key == self._rendered_key:
            return
        self.source_markdown = text
        self.title_to_hide = hide_title
        if key != self._rendered_key:
            self._render()
            self._rendered_key = key
        self.restore_position(generation, ratio)
        QTimer.singleShot(0, self, lambda: self.restore_position(generation, ratio))

    def restore_position(self, generation, ratio=0):
        if generation != self._generation:
            return
        self.setTextCursor(QTextCursor(self.document()))
        self.verticalScrollBar().setValue(round(ratio * self.verticalScrollBar().maximum()))

    def _render(self, parse=True):
        palette = colors()
        from .ui_config import ui_config
        font = QFont(ui_config().data['reader_font']['family'])
        font.setPointSizeF(self.text_size)
        self.setFont(font)
        document = self.document()
        document.setDefaultFont(font)
        flags = QTextDocument.MarkdownFeature.MarkdownDialectGitHub | QTextDocument.MarkdownFeature.MarkdownNoHTML
        if parse:
            document.setMarkdown(self.source_markdown, flags)
        first = document.begin()
        if (parse and self.title_to_hide and first.blockFormat().headingLevel() == 1
                and " ".join(first.text().split()).casefold() == " ".join(self.title_to_hide.split()).casefold()):
            cursor = QTextCursor(first)
            following = first.next()
            following_format = following.blockFormat() if following.isValid() else QTextBlockFormat()
            cursor.setPosition(following.position() if following.isValid() else document.characterCount() - 1,
                               QTextCursor.MoveMode.KeepAnchor)
            cursor.removeSelectedText()
            cursor.setBlockFormat(following_format)
            cursor.setBlockCharFormat(QTextCharFormat())
        cursor = QTextCursor(document)
        cursor.select(QTextCursor.SelectionType.Document)
        base = QTextCharFormat()
        base.setFontPointSize(self.text_size)
        cursor.mergeCharFormat(base)
        headings = []
        block = document.begin()
        while block.isValid():
            cursor = QTextCursor(block)
            fmt = block.blockFormat()
            level = fmt.headingLevel()
            code = fmt.hasProperty(QTextFormat.Property.BlockCodeFence)
            fmt.setLineHeight(148 if not level else 125, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
            fmt.setTopMargin(22 if level else 0)
            fmt.setBottomMargin(10 if level else 16)
            char = QTextCharFormat()
            if level:
                char.setFontPointSize(self.text_size + (6 if level == 1 else 3 if level == 2 else 1))
                char.setFontWeight(QFont.Weight.DemiBold.value)
                char.setForeground(QColor(palette["text"]))
                headings.append(dict(title=block.text(), level=level, position=block.position()))
            elif code:
                fmt.setTopMargin(0)
                fmt.setBottomMargin(0)
                fmt.setLeftMargin(14)
                fmt.setRightMargin(14)
                fmt.setBackground(QColor(palette["surface"]))
                char.setFontFamilies(["Consolas", "Cascadia Mono", "monospace"])
                char.setFontPointSize(self.text_size - 1)
                char.setForeground(QColor(palette["string"]))
            if not code:
                spans = []
                iterator = block.begin()
                while not iterator.atEnd():
                    fragment = iterator.fragment()
                    if fragment.isValid():
                        style = fragment.charFormat()
                        families = [family.casefold() for family in (style.fontFamilies() or [])]
                        if style.fontFixedPitch() or any(family in ("consolas", "cascadia mono", "monospace") for family in families):
                            spans.append((fragment.position(), fragment.length()))
                    iterator += 1
                for position, length in spans:
                    inline = QTextCursor(document)
                    inline.setPosition(position)
                    inline.setPosition(position + length, QTextCursor.MoveMode.KeepAnchor)
                    style = QTextCharFormat()
                    style.setForeground(QColor(palette["string"]))
                    inline.mergeCharFormat(style)
            cursor.setBlockFormat(fmt)
            if level or code:
                cursor.select(QTextCursor.SelectionType.BlockUnderCursor)
                cursor.mergeCharFormat(char)
            block = block.next()
        frames = list(document.rootFrame().childFrames())
        while frames:
            frame = frames.pop()
            frames.extend(frame.childFrames())
            if isinstance(frame, QTextTable):
                table_format = frame.format()
                table_format.setBorderBrush(QColor(palette["line"]))
                table_format.setCellPadding(8)
                frame.setFormat(table_format)
        self.headings = headings
        self.update_document_margins()
        self.headings_changed.emit(headings)
        self.update_active_heading()

    def set_text_size(self, value):
        value = max(8, min(36, value))
        if value == self.text_size:
            return
        bar = self.verticalScrollBar()
        ratio = bar.value() / max(1, bar.maximum())
        self.text_size = value
        self._render(parse=False)
        self.document().documentLayout().documentSize()
        bar.setValue(round(ratio * bar.maximum()))

    def update_document_margins(self):
        self._margins_pending = False
        document = self.document()
        margin = max(14, (self.viewport().width() - 760) / 2)
        frame = document.rootFrame().frameFormat()
        frame.setLeftMargin(margin)
        frame.setRightMargin(margin)
        frame.setTopMargin(22)
        frame.setBottomMargin(32)
        document.rootFrame().setFrameFormat(frame)
        layout = document.documentLayout()
        layout.documentSize()
        self._heading_tops = [layout.blockBoundingRect(document.findBlock(h["position"])).top() for h in self.headings]
        self.update_active_heading()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self._margins_pending:
            self._margins_pending = True
            QTimer.singleShot(0, self, self.update_document_margins)

    def jump_to_heading(self, index):
        if not 0 <= index < len(self.headings):
            return
        cursor = QTextCursor(self.document().findBlock(self.headings[index]["position"]))
        self.setTextCursor(cursor)
        self.ensureCursorVisible()
        bar = self.verticalScrollBar()
        bar.setValue(bar.value() + self.cursorRect().top() - 18)
        self.setFocus()

    def update_active_heading(self, *_):
        self.active_heading_changed.emit(bisect_right(self._heading_tops, self.verticalScrollBar().value() + 40) - 1)


class ReaderPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("readerPage")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(ui_value('statement_view.ReaderPage.__init__.setContentsMargins.1.0'), ui_value('statement_view.ReaderPage.__init__.setContentsMargins.1.1'), ui_value('statement_view.ReaderPage.__init__.setContentsMargins.1.2'), ui_value('statement_view.ReaderPage.__init__.setContentsMargins.1.3'))
        layout.setSpacing(ui_value('statement_view.ReaderPage.__init__.setSpacing.1.0'))
        self.sidebar = QWidget()
        self.sidebar.setObjectName("statementOutline")
        self.sidebar.setFixedWidth(ui_value('statement_view.ReaderPage.__init__.setFixedWidth.1.0'))
        side = QVBoxLayout(self.sidebar)
        side.setContentsMargins(ui_value('statement_view.ReaderPage.__init__.setContentsMargins.2.0'), ui_value('statement_view.ReaderPage.__init__.setContentsMargins.2.1'), ui_value('statement_view.ReaderPage.__init__.setContentsMargins.2.2'), ui_value('statement_view.ReaderPage.__init__.setContentsMargins.2.3'))
        caption = QLabel(ui_text(ui_value('statement_view.ReaderPage.__init__.QLabel.1.0')))
        caption.setObjectName("readerCaption")
        side.addWidget(caption)
        self.outline = QListWidget()
        self.outline.setObjectName("statementOutlineList")
        self.outline.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.outline.setWordWrap(True)
        side.addWidget(self.outline, 1)
        layout.addWidget(self.sidebar)
        content = QWidget()
        content.setObjectName("readerSurface")
        center = QVBoxLayout(content)
        center.setContentsMargins(ui_value('statement_view.ReaderPage.__init__.setContentsMargins.3.0'), ui_value('statement_view.ReaderPage.__init__.setContentsMargins.3.1'), ui_value('statement_view.ReaderPage.__init__.setContentsMargins.3.2'), ui_value('statement_view.ReaderPage.__init__.setContentsMargins.3.3'))
        center.setSpacing(ui_value('statement_view.ReaderPage.__init__.setSpacing.2.0'))
        tools = QWidget()
        tools.setObjectName("readingTools")
        row = QHBoxLayout(tools)
        row.setContentsMargins(ui_value('statement_view.ReaderPage.__init__.setContentsMargins.4.0'), ui_value('statement_view.ReaderPage.__init__.setContentsMargins.4.1'), ui_value('statement_view.ReaderPage.__init__.setContentsMargins.4.2'), ui_value('statement_view.ReaderPage.__init__.setContentsMargins.4.3'))
        self.jump = QComboBox()
        self.jump.setAccessibleName(ui_text(ui_value('statement_view.ReaderPage.__init__.setAccessibleName.1.0')))
        self.jump.setMinimumWidth(ui_value('statement_view.ReaderPage.__init__.setMinimumWidth.1.0'))
        self.jump.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.jump.addItem("Mục lục · chọn mục…")
        row.addWidget(self.jump, 1)
        self.reading_label = QLabel(ui_text(ui_value('statement_view.ReaderPage.__init__.QLabel.2.0')))
        self.reading_label.setObjectName("readerCaption")
        row.addWidget(self.reading_label, 1)
        self.smaller = QToolButton()
        self.smaller.setIcon(icon("minus"))
        self.smaller.setToolTip(ui_text(ui_value('statement_view.ReaderPage.__init__.setToolTip.1.0')))
        self.smaller.setAccessibleName(ui_text(self.smaller.toolTip()))
        row.addWidget(self.smaller)
        self.size_label = QLabel(ui_text(ui_value('statement_view.ReaderPage.__init__.QLabel.3.0')))
        self.size_label.setObjectName("readingSize")
        row.addWidget(self.size_label)
        self.larger = QToolButton()
        self.larger.setIcon(icon("plus"))
        self.larger.setToolTip(ui_text(ui_value('statement_view.ReaderPage.__init__.setToolTip.2.0')))
        self.larger.setAccessibleName(ui_text(self.larger.toolTip()))
        row.addWidget(self.larger)
        center.addWidget(tools)
        self.view = MarkdownView()
        center.addWidget(self.view, 1)
        layout.addWidget(content, 1)
        self.view.headings_changed.connect(self.set_headings)
        self.view.active_heading_changed.connect(self.set_active_heading)
        self.outline.currentRowChanged.connect(self.view.jump_to_heading)
        self.jump.activated.connect(lambda index: self.view.jump_to_heading(index - 1))
        self.smaller.clicked.connect(lambda: self.change_size(-1))
        self.larger.clicked.connect(lambda: self.change_size(1))
        self._has_headings = False

    def change_size(self, delta):
        self.view.set_text_size(self.view.text_size + delta)
        self.size_label.setText(ui_caption(self.size_label, str(self.view.text_size)))
        self.smaller.setEnabled(self.view.text_size > 10)
        self.larger.setEnabled(self.view.text_size < 18)

    def set_headings(self, headings):
        self.outline.blockSignals(True)
        self.jump.blockSignals(True)
        self.outline.clear()
        self.jump.clear()
        self.jump.addItem("Mục lục · chọn mục…")
        for heading in headings:
            item = QListWidgetItem(heading["title"])
            item.setToolTip(ui_text(heading["title"]))
            self.outline.addItem(item)
            self.jump.addItem(heading["title"])
        self.outline.blockSignals(False)
        self.jump.blockSignals(False)
        self._has_headings = bool(headings)
        self.update_navigation()

    def set_active_heading(self, index):
        self.outline.blockSignals(True)
        self.jump.blockSignals(True)
        self.outline.setCurrentRow(index)
        self.jump.setCurrentIndex(index + 1)
        self.outline.blockSignals(False)
        self.jump.blockSignals(False)

    def update_navigation(self):
        self.sidebar.hide()
        self.jump.setVisible(self._has_headings)
        self.reading_label.setVisible(not self._has_headings)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_navigation()


class SampleBlock(QFrame):
    def __init__(self, title, text, truncated, test_id, parent=None):
        super().__init__(parent)
        self.text = text
        self.truncated = truncated
        self.setObjectName("sampleCodeSurface")
        self.setMinimumWidth(ui_value('statement_view.SampleBlock.__init__.setMinimumWidth.1.0'))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(ui_value('statement_view.SampleBlock.__init__.setContentsMargins.1.0'), ui_value('statement_view.SampleBlock.__init__.setContentsMargins.1.1'), ui_value('statement_view.SampleBlock.__init__.setContentsMargins.1.2'), ui_value('statement_view.SampleBlock.__init__.setContentsMargins.1.3'))
        layout.setSpacing(ui_value('statement_view.SampleBlock.__init__.setSpacing.1.0'))
        top = QHBoxLayout()
        label = QLabel(ui_text(title))
        label.setObjectName("sampleLabel")
        top.addWidget(label, 1)
        self.copy_button = QToolButton()
        self.copy_button.setText(ui_caption(self.copy_button, ui_value('statement_view.SampleBlock.__init__.setText.1.0')))
        self.copy_button.setIcon(icon("copy"))
        self.copy_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.copy_button.setObjectName("copySampleButton")
        self.copy_button.setAccessibleName(ui_text(f"Sao chép {title} của ví dụ {test_id}"))
        self.copy_button.setEnabled(not truncated)
        self.copy_button.setToolTip(ui_text("Ví dụ đã thu gọn, không thể sao chép toàn bộ." if truncated else f"Sao chép {title}"))
        self.copy_button.clicked.connect(self.copy_text)
        top.addWidget(self.copy_button)
        layout.addLayout(top)
        self.code = QPlainTextEdit()
        self.code.setObjectName("sampleCode")
        self.code.setReadOnly(True)
        self.code.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        font = QFont(ui_value('statement_view.SampleBlock.__init__.QFont.1.0'), ui_value('statement_view.SampleBlock.__init__.QFont.1.1'))
        self.code.setFont(font)
        self.code.setPlainText(text)
        self.code.setAccessibleName(ui_text(f"{title} của ví dụ {test_id}"))
        lines = min(8, max(2, self.code.blockCount()))
        self.code.setFixedHeight(lines * self.code.fontMetrics().lineSpacing() + 18)
        self.code.setMinimumWidth(ui_value('statement_view.SampleBlock.__init__.setMinimumWidth.2.0'))
        layout.addWidget(self.code)
        if truncated:
            label = QLabel(ui_text(ui_value('statement_view.SampleBlock.__init__.QLabel.2.0')))
            label.setWordWrap(True)
            label.setObjectName("readerCaption")
            layout.addWidget(label)

    def copy_text(self):
        if self.truncated:
            return
        QApplication.clipboard().setText(self.text)
        self.copy_button.setText(ui_caption(self.copy_button, ui_value('statement_view.SampleBlock.copy_text.setText.2.0')))
        QTimer.singleShot(1400, self, lambda: self.copy_button.setText(ui_caption(self.copy_button, ui_value('statement_view.SampleBlock.copy_text.setText.3.0'))))


class SampleCard(QFrame):
    use_requested = Signal(str)

    def __init__(self, test, index, parent=None):
        super().__init__(parent)
        self.setObjectName("exampleCard")
        self.setMinimumWidth(ui_value('statement_view.SampleCard.__init__.setMinimumWidth.1.0'))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(ui_value('statement_view.SampleCard.__init__.setContentsMargins.1.0'), ui_value('statement_view.SampleCard.__init__.setContentsMargins.1.1'), ui_value('statement_view.SampleCard.__init__.setContentsMargins.1.2'), ui_value('statement_view.SampleCard.__init__.setContentsMargins.1.3'))
        layout.setSpacing(ui_value('statement_view.SampleCard.__init__.setSpacing.1.0'))
        row = QHBoxLayout()
        label = QLabel(ui_text(f"Ví dụ {index}"))
        label.setObjectName("sampleTitle")
        row.addWidget(label)
        identity = QLabel(ui_text(test["id"]))
        identity.setTextFormat(Qt.TextFormat.PlainText)
        identity.setObjectName("readerCaption")
        identity.setMinimumWidth(ui_value('statement_view.SampleCard.__init__.setMinimumWidth.2.0'))
        identity.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        identity.setToolTip(ui_text(test["id"]))
        row.addWidget(identity, 1)
        self.use_button = QToolButton()
        self.use_button.setText(ui_caption(self.use_button, ui_value('statement_view.SampleCard.__init__.setText.1.0')))
        self.use_button.setIcon(icon("input", ui_value('statement_view.color.1')))
        self.use_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.use_button.setToolTip(ui_text(ui_value('statement_view.SampleCard.__init__.setToolTip.2.0')))
        self.use_button.setEnabled(not test.get("input_truncated", False))
        self.use_button.clicked.connect(lambda: self.use_requested.emit(test["input"]))
        row.addWidget(self.use_button)
        layout.addLayout(row)
        self.blocks = QGridLayout()
        self.blocks.setContentsMargins(ui_value('statement_view.SampleCard.__init__.setContentsMargins.2.0'), ui_value('statement_view.SampleCard.__init__.setContentsMargins.2.1'), ui_value('statement_view.SampleCard.__init__.setContentsMargins.2.2'), ui_value('statement_view.SampleCard.__init__.setContentsMargins.2.3'))
        self.blocks.setSpacing(ui_value('statement_view.SampleCard.__init__.setSpacing.2.0'))
        self.input = SampleBlock("Input", test["input"], test.get("input_truncated", False), test["id"])
        self.output = SampleBlock("Output", test["answer"], test.get("answer_truncated", False), test["id"])
        self.blocks.addWidget(self.input, 0, 0)
        self.blocks.addWidget(self.output, 1, 0)
        self.blocks.setColumnStretch(0, 1)
        self.blocks.setColumnStretch(1, 0)
        layout.addLayout(self.blocks)
        self._columns = 1

    def set_columns(self, columns):
        if columns != self._columns:
            self._columns = columns
            self.blocks.removeWidget(self.output)
            self.blocks.addWidget(self.output, 0 if columns == 2 else 1, 1 if columns == 2 else 0)
            self.blocks.setColumnStretch(1, 1 if columns == 2 else 0)


class ExamplesPage(QScrollArea):
    use_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("examplesPage")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.cards = []
        self.tests = []
        self.host = None
        self.set_tests([])

    def set_tests(self, tests):
        old = self.takeWidget()
        if old:
            old.deleteLater()
        self.tests = [test for test in tests if test["visibility"] == "sample"]
        self.cards = []
        self.host = QWidget()
        self.host.setObjectName("examplesHost")
        self.host.setMinimumWidth(ui_value('statement_view.ExamplesPage.set_tests.setMinimumWidth.1.0'))
        layout = QVBoxLayout(self.host)
        layout.setContentsMargins(ui_value('statement_view.ExamplesPage.set_tests.setContentsMargins.1.0'), ui_value('statement_view.ExamplesPage.set_tests.setContentsMargins.1.1'), ui_value('statement_view.ExamplesPage.set_tests.setContentsMargins.1.2'), ui_value('statement_view.ExamplesPage.set_tests.setContentsMargins.1.3'))
        layout.setSpacing(ui_value('statement_view.ExamplesPage.set_tests.setSpacing.1.0'))
        intro = QLabel(ui_text(ui_value('statement_view.ExamplesPage.set_tests.QLabel.1.0')))
        intro.setWordWrap(True)
        intro.setObjectName("readerCaption")
        layout.addWidget(intro)
        for index, test in enumerate(self.tests, 1):
            card = SampleCard(test, index)
            card.use_requested.connect(self.use_requested)
            self.cards.append(card)
            layout.addWidget(card)
        if not self.tests:
            empty = QLabel(ui_text(ui_value('statement_view.ExamplesPage.set_tests.QLabel.2.0')))
            empty.setObjectName("sampleTitle")
            empty.setWordWrap(True)
            layout.addWidget(empty)
        layout.addStretch()
        self.setWidget(self.host)

    def resizeEvent(self, event):
        for card in self.cards:
            card.set_columns(2 if self.viewport().width() >= 660 else 1)
        super().resizeEvent(event)

    def toPlainText(self):
        return "\n\n".join(f"Ví dụ {index}\nInput:\n{test['input']}\nOutput:\n{test['answer']}"
                            for index, test in enumerate(self.tests, 1))
