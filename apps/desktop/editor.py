"""Native code editor: line numbers, breakpoints, highlighting and small editing helpers."""
from .ui_config import ui_value, ui_text
import keyword
import re

from PySide6.QtCore import QRect, QSize, QStringListModel, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QSyntaxHighlighter, QTextBlockUserData, QTextCharFormat, QTextCursor, QTextFormat, QTextOption
from PySide6.QtWidgets import QCompleter, QPlainTextEdit, QTextEdit, QWidget

from .preferences import DEFAULTS, validated_preferences
from .theme_tokens import colors, events

CPP_KEYWORDS = "alignas auto bool break case catch char class const constexpr continue default delete do double else enum explicit extern false float for friend if inline int long namespace new noexcept nullptr operator override private protected public return short signed sizeof static struct switch template this throw true try typedef typename union unsigned using virtual void volatile while".split()


class Highlighter(QSyntaxHighlighter):
    def __init__(self, document):
        super().__init__(document)
        self.language = "cpp"
        events.changed.connect(self.rehighlight)

    def highlightBlock(self, text):
        def color(start, count, name):
            self.setFormat(start, count, QColor(name))
        words = keyword.kwlist if self.language == "python" else CPP_KEYWORDS
        for match in re.finditer(r"\b[A-Za-z_]\w*\b|\b\d+(?:\.\d+)?\b", text):
            if match[0] in words:
                color(match.start(), len(match[0]), colors()["keyword"])
            elif match[0][0].isdigit():
                color(match.start(), len(match[0]), colors()["number"])
        pattern = r'''(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\#.*)''' if self.language == "python" else r'''(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|//.*)'''
        for match in re.finditer(pattern, text):
            comment = match[0].startswith("#" if self.language == "python" else "//")
            color(match.start(), len(match[0]), colors()["comment" if comment else "string"])
        self.setCurrentBlockState(0)
        opening, closing = ('"""', '"""') if self.language == "python" else ("/*", "*/")
        start = 0 if self.previousBlockState() == 1 else text.find(opening)
        while start >= 0:
            end = text.find(closing, start if self.previousBlockState() == 1 and start == 0 else start + len(opening))
            if end < 0:
                self.setCurrentBlockState(1)
                color(start, len(text) - start, colors()["comment"])
                break
            color(start, end + len(closing) - start, colors()["comment"])
            start = text.find(opening, end + len(closing))


class LineData(QTextBlockUserData):
    pass


class Gutter(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(ui_text(ui_value('editor.Gutter.__init__.setToolTip.1.0')))

    def sizeHint(self):
        return QSize(self.editor.gutter_width(), ui_value('editor.Gutter.sizeHint.QSize.1.1'))

    def paintEvent(self, event):
        self.editor.paint_gutter(event)

    def mousePressEvent(self, event):
        if not self.editor.isReadOnly():
            block = self.editor.firstVisibleBlock()
            while block.isValid():
                top = self.editor.blockBoundingGeometry(block).translated(self.editor.contentOffset()).top()
                if top <= event.position().y() < top + self.editor.blockBoundingRect(block).height():
                    self.editor.toggle_breakpoint(block.blockNumber() + 1)
                    break
                block = block.next()


class CodeEditor(QPlainTextEdit):
    breakpoints_changed = Signal()
    appearance_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.language = "cpp"
        self.preferences = dict(DEFAULTS)
        self.line_ending = "LF"
        self.debug_line = 0
        self.gutter = Gutter(self)
        self.highlighter = Highlighter(self.document())
        self.completer = QCompleter(self)
        self.completion_model = QStringListModel(self)
        self.completer.setModel(self.completion_model)
        self.completer.setWidget(self)
        self.completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.completer.activated.connect(self.insert_completion)
        self.blockCountChanged.connect(self.update_margin)
        self.updateRequest.connect(self.update_gutter)
        self.cursorPositionChanged.connect(self.highlight_lines)
        events.changed.connect(self.refresh_theme)
        self.update_margin()

    def refresh_theme(self, *_):
        self.highlight_lines()
        self.gutter.update()

    def apply_preferences(self, values):
        self.preferences = validated_preferences(values)
        font = QFont(self.preferences["font_family"], self.preferences["font_size"])
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.setFont(font)
        self.setTabStopDistance(QFontMetricsF(font).horizontalAdvance(" ") * self.preferences["tab_size"])
        self.setLineWrapMode(self.LineWrapMode.WidgetWidth if self.preferences["word_wrap"] else self.LineWrapMode.NoWrap)
        option = self.document().defaultTextOption()
        flags = option.flags() & ~QTextOption.Flag.ShowTabsAndSpaces
        if self.preferences["show_whitespace"]:
            flags |= QTextOption.Flag.ShowTabsAndSpaces
        option.setFlags(flags)
        self.document().setDefaultTextOption(option)
        self.update_margin()
        self.appearance_changed.emit()

    def serialized_text(self):
        text = self.toPlainText()
        return text.replace("\n", "\r\n") if self.line_ending == "CRLF" else text

    def zoomIn(self, range=1):
        size = max(8, min(32, self.font().pointSize() + range))
        font = self.font()
        font.setPointSize(size)
        self.setFont(font)
        self.setTabStopDistance(QFontMetricsF(font).horizontalAdvance(" ") * self.preferences["tab_size"])
        self.update_margin()
        self.appearance_changed.emit()

    def zoomOut(self, range=1):
        self.zoomIn(-range)

    def set_language(self, language):
        if self.language == language and self.highlighter.language == language:
            return
        self.language = self.highlighter.language = language
        self.highlighter.rehighlight()

    def gutter_width(self):
        return 26 + self.fontMetrics().horizontalAdvance("9") * len(str(self.blockCount()))

    def update_margin(self, *_):
        self.gutter.setFixedWidth(self.gutter_width())
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)

    def update_gutter(self, rect, dy):
        if dy:
            self.gutter.scroll(0, dy)
        else:
            self.gutter.update(0, rect.y(), self.gutter.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self.update_margin()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.gutter.setGeometry(QRect(self.contentsRect().left(), self.contentsRect().top(), self.gutter_width(), self.contentsRect().height()))

    def paint_gutter(self, event):
        painter = QPainter(self.gutter)
        painter.fillRect(event.rect(), QColor(colors()["bg"]))
        block = self.firstVisibleBlock()
        while block.isValid():
            top = int(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
            height = int(self.blockBoundingRect(block).height())
            if top > event.rect().bottom():
                break
            if block.isVisible() and top + height >= event.rect().top():
                line = block.blockNumber() + 1
                if block.userData() is not None:
                    painter.setBrush(QColor(colors()["error"]))
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.drawEllipse(5, top + max(0, (height - 10) // 2), 10, 10)
                painter.setPen(QColor(colors()["warning" if line == self.debug_line else "muted"]))
                painter.drawText(20, top, self.gutter.width() - 25, height, Qt.AlignmentFlag.AlignRight, str(line))
            block = block.next()

    @property
    def breakpoints(self):
        values = []
        block = self.document().firstBlock()
        while block.isValid():
            if block.userData() is not None:
                values.append(block.blockNumber() + 1)
            block = block.next()
        return values

    def toggle_breakpoint(self, line=None):
        if self.isReadOnly():
            return
        line = line or self.textCursor().blockNumber() + 1
        block = self.document().findBlockByNumber(line - 1)
        if block.isValid():
            block.setUserData(None if block.userData() else LineData())
            self.gutter.update()
            self.breakpoints_changed.emit()

    def show_debug_line(self, line):
        self.debug_line = line
        if line > 0:
            cursor = QTextCursor(self.document().findBlockByNumber(line - 1))
            self.setTextCursor(cursor)
            self.centerCursor()
        self.highlight_lines()
        self.gutter.update()

    def highlight_lines(self):
        selections = []
        for line, color in [(self.textCursor().blockNumber() + 1, colors()["raised"]), (self.debug_line, colors()["debug"])]:
            if line <= 0:
                continue
            selection = QTextEdit.ExtraSelection()
            selection.format.setBackground(QColor(color))
            selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            selection.cursor = QTextCursor(self.document().findBlockByNumber(line - 1))
            selection.cursor.clearSelection()
            selections.append(selection)
        self.setExtraSelections(selections)

    def insert_completion(self, value):
        cursor = self.textCursor()
        cursor.select(QTextCursor.SelectionType.WordUnderCursor)
        cursor.insertText(value)
        self.setTextCursor(cursor)

    def keyPressEvent(self, event):
        if self.completer.popup().isVisible() and event.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return, Qt.Key.Key_Escape, Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            event.ignore()
            return
        if event.modifiers() == Qt.KeyboardModifier.ControlModifier and event.key() == Qt.Key.Key_Space:
            if self.isReadOnly():
                return
            words = set(re.findall(r"\b[A-Za-z_]\w{2,}\b", self.toPlainText()[:1024 * 1024]))
            words.update(keyword.kwlist if self.language == "python" else CPP_KEYWORDS)
            self.completion_model.setStringList(sorted(words))
            cursor = self.textCursor()
            cursor.select(QTextCursor.SelectionType.WordUnderCursor)
            self.completer.setCompletionPrefix(cursor.selectedText())
            self.completer.complete(self.cursorRect())
            return
        if event.key() == Qt.Key.Key_Home and event.modifiers() in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier):
            cursor = self.textCursor()
            indent = len(cursor.block().text()) - len(cursor.block().text().lstrip())
            target = cursor.block().position() + (0 if cursor.positionInBlock() == indent else indent)
            cursor.setPosition(target, QTextCursor.MoveMode.KeepAnchor if event.modifiers() else QTextCursor.MoveMode.MoveAnchor)
            self.setTextCursor(cursor)
            return
        if not self.isReadOnly() and event.key() == Qt.Key.Key_Tab and event.modifiers() == Qt.KeyboardModifier.NoModifier:
            if self.textCursor().hasSelection():
                self.indent_selection(False)
            else:
                self.insertPlainText("\t")
            return
        if not self.isReadOnly() and event.key() == Qt.Key.Key_Backtab:
            self.indent_selection(True)
            return
        if not self.isReadOnly() and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and event.modifiers() == Qt.KeyboardModifier.NoModifier:
            self.insert_newline()
            return
        if not self.isReadOnly() and not event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            cursor = self.textCursor()
            text = event.text()
            pairs = {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'"} if self.preferences["auto_pairs"] else {}
            following = self.document().characterAt(cursor.position())
            if event.key() == Qt.Key.Key_Backspace and not cursor.hasSelection():
                previous = self.document().characterAt(cursor.position() - 1) if cursor.position() else ""
                if previous in pairs and pairs[previous] == following:
                    cursor.beginEditBlock()
                    cursor.deletePreviousChar()
                    cursor.deleteChar()
                    cursor.endEditBlock()
                    self.setTextCursor(cursor)
                    return
                prefix = cursor.block().text().encode("utf-16-le")[:cursor.positionInBlock() * 2].decode("utf-16-le")
                if prefix and not prefix.strip() and prefix.endswith(" "):
                    count = (len(prefix) - 1) % self.preferences["tab_size"] + 1
                    cursor.beginEditBlock()
                    for _ in range(min(count, len(prefix) - len(prefix.rstrip(" ")))):
                        cursor.deletePreviousChar()
                    cursor.endEditBlock()
                    self.setTextCursor(cursor)
                    return
            if self.preferences["auto_pairs"] and text in ")]}'\"" and text and following == text and not cursor.hasSelection():
                cursor.movePosition(QTextCursor.MoveOperation.NextCharacter)
                self.setTextCursor(cursor)
                return
            if text in pairs and (text not in ('"', "'") or cursor.hasSelection() or following.isspace() or following in ")]},;\u2029\x00"):
                selected = cursor.selectedText().replace("\u2029", "\n")
                start = cursor.selectionStart()
                cursor.insertText(text + selected + pairs[text])
                if selected:
                    cursor.setPosition(start + 1)
                    cursor.setPosition(start + 1 + len(selected.encode("utf-16-le")) // 2, QTextCursor.MoveMode.KeepAnchor)
                else:
                    cursor.movePosition(QTextCursor.MoveOperation.PreviousCharacter)
                self.setTextCursor(cursor)
                return
        super().keyPressEvent(event)

    def indent_selection(self, dedent):
        if self.isReadOnly():
            return
        original = self.textCursor()
        start, end = original.selectionStart(), original.selectionEnd()
        first = self.document().findBlock(start)
        last = self.document().findBlock(max(start, end - 1))
        cursor = QTextCursor(first)
        cursor.beginEditBlock()
        block = first
        while block.isValid():
            cursor.setPosition(block.position())
            if dedent:
                if self.document().characterAt(cursor.position()) == "\t":
                    cursor.deleteChar()
                else:
                    for _ in range(self.preferences["tab_size"]):
                        if self.document().characterAt(cursor.position()) != " ":
                            break
                        cursor.deleteChar()
            else:
                cursor.insertText("\t")
            if block == last:
                break
            block = block.next()
        cursor.endEditBlock()
        if original.hasSelection():
            original.setPosition(first.position())
            original.setPosition(last.position() + last.length() - 1, QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(original)

    def insert_newline(self, where=None):
        if self.isReadOnly():
            return
        cursor = self.textCursor()
        cursor.beginEditBlock()
        if where == "above":
            cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
            indent = re.match(r"[ \t]*", cursor.block().text())[0] if self.preferences["auto_indent"] else ""
            position = cursor.position()
            cursor.insertText(indent + "\n")
            cursor.setPosition(position + len(indent))
        else:
            if where == "below":
                cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
            if cursor.hasSelection():
                cursor.removeSelectedText()
            before = QTextCursor(cursor)
            before.movePosition(QTextCursor.MoveOperation.StartOfBlock, QTextCursor.MoveMode.KeepAnchor)
            prefix = before.selectedText()
            indent = re.match(r"[ \t]*", prefix)[0] if self.preferences["auto_indent"] else ""
            opens = prefix.rstrip().endswith(":" if self.language == "python" else "{")
            unit = " " * self.preferences["tab_size"] if indent.startswith(" ") else "\t"
            extra = unit if opens and self.preferences["auto_indent"] else ""
            closing = self.document().characterAt(cursor.position()) == "}" and self.language == "cpp" and bool(extra)
            cursor.insertText("\n" + indent + extra)
            if closing:
                position = cursor.position()
                cursor.insertText("\n" + indent)
                cursor.setPosition(position)
        cursor.endEditBlock()
        self.setTextCursor(cursor)
        self.ensureCursorVisible()

    def selected_blocks(self):
        cursor = self.textCursor()
        first = self.document().findBlock(cursor.selectionStart())
        last = self.document().findBlock(max(cursor.selectionStart(), cursor.selectionEnd() - 1)) if cursor.hasSelection() else first
        blocks = []
        block = first
        while block.isValid():
            blocks.append(block)
            if block == last:
                break
            block = block.next()
        return blocks

    def toggle_comment(self):
        if self.isReadOnly():
            return
        blocks = [block for block in self.selected_blocks() if block.text().strip()]
        if not blocks:
            return
        marker = "#" if self.language == "python" else "//"
        remove = all(block.text().lstrip().startswith(marker) for block in blocks)
        column = min(len(block.text()) - len(block.text().lstrip()) for block in blocks)
        original = self.textCursor()
        cursor = QTextCursor(self.document())
        cursor.beginEditBlock()
        for block in blocks:
            indent = len(block.text()) - len(block.text().lstrip())
            cursor.setPosition(block.position() + (indent if remove else column))
            if remove:
                for _ in marker:
                    cursor.deleteChar()
                if self.document().characterAt(cursor.position()) == " ":
                    cursor.deleteChar()
            else:
                cursor.insertText(marker + " ")
        cursor.endEditBlock()
        self.setTextCursor(original)

    def transform_lines(self, operation, direction=1):
        """Move, duplicate or delete complete lines in one undo transaction."""
        if self.isReadOnly():
            return
        blocks = self.selected_blocks()
        first, last = blocks[0], blocks[-1]
        start_line = first.blockNumber()
        texts = [block.text() for block in blocks]
        count = len(texts)
        column = self.textCursor().positionInBlock()
        selected = self.textCursor().hasSelection()
        marks = self.breakpoints
        cursor = QTextCursor(first)
        if operation == "move":
            neighbor = first.previous() if direction < 0 else last.next()
            if not neighbor.isValid():
                return
            low, high = (neighbor, last) if direction < 0 else (first, neighbor)
            replacement = texts + [neighbor.text()] if direction < 0 else [neighbor.text()] + texts
            cursor.setPosition(low.position())
            cursor.setPosition(high.position() + high.length() - 1, QTextCursor.MoveMode.KeepAnchor)
            start_line += direction
        elif operation == "duplicate":
            if direction < 0:
                cursor.setPosition(first.position())
                replacement = "\n".join(texts) + "\n"
            else:
                cursor.setPosition(last.position() + last.length() - 1)
                replacement = "\n" + "\n".join(texts)
                start_line += count
        else:
            cursor.setPosition(first.position())
            end = last.position() + last.length()
            if last.next().isValid():
                cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            else:
                if first.previous().isValid():
                    cursor.setPosition(first.position() - 1)
                cursor.setPosition(self.document().characterCount() - 1, QTextCursor.MoveMode.KeepAnchor)
            replacement = ""
        cursor.beginEditBlock()
        cursor.insertText("\n".join(replacement) if isinstance(replacement, list) else replacement)
        cursor.endEditBlock()
        if operation == "move":
            # QTextBlock user data is not moved by a text replacement.
            original_start = start_line - direction + 1
            original_end = original_start + count - 1
            affected = set(range(min(original_start, original_start + direction), max(original_end, original_end + direction) + 1))
            moved = {line + direction if original_start <= line <= original_end else line - direction * count
                     for line in marks if line in affected}
            for line in affected:
                self.document().findBlockByNumber(line - 1).setUserData(LineData() if line in moved else None)
            self.gutter.update()
            self.breakpoints_changed.emit()
        block = self.document().findBlockByNumber(min(start_line, self.blockCount() - 1))
        cursor.setPosition(block.position() + min(column, block.length() - 1))
        if selected and operation != "delete":
            cursor.setPosition(block.position())
            end_block = self.document().findBlockByNumber(start_line + count - 1)
            cursor.setPosition(end_block.position() + end_block.length() - 1, QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(cursor)
        self.ensureCursorVisible()

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoomIn(1 if event.angleDelta().y() > 0 else -1)
            self.update_margin()
            event.accept()
        else:
            super().wheelEvent(event)
