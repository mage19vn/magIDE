"""Native Markdown source hints, with no web renderer or external dependencies."""
import re
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
from .theme_tokens import colors, events


class MarkdownHighlighter(QSyntaxHighlighter):
    def __init__(self, document):
        super().__init__(document)
        self._styles = {}
        events.changed.connect(self.refresh_theme)

    def refresh_theme(self, *_):
        self._styles.clear()
        self.rehighlight()

    def style(self, color, bold=False, mono=False):
        key = (color, bold, mono)
        if key in self._styles:
            return self._styles[key]
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(colors()[color]))
        if bold:
            fmt.setFontWeight(QFont.Weight.DemiBold)
        if mono:
            fmt.setFontFamilies(["Consolas", "Cascadia Mono", "monospace"])
        self._styles[key] = fmt
        return fmt

    def highlightBlock(self, text):
        def paint(start, length, fmt):
            prefix = len(text[:start].encode("utf-16-le")) // 2
            count = len(text[start:start+length].encode("utf-16-le")) // 2
            self.setFormat(prefix, count, fmt)
        fence = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", text)
        state = self.previousBlockState()
        self.setCurrentBlockState(0)
        if state > 0:
            paint(0, len(text), self.style("string", mono=True))
            marker = "~" if state % 2 else "`"
            if not (fence and fence[1][0] == marker and len(fence[1]) >= state//2 and not fence[2].strip()):
                self.setCurrentBlockState(state)
            return
        if fence and (fence[1][0] != "`" or "`" not in fence[2]):
            self.setCurrentBlockState(len(fence[1])*2 + (fence[1][0] == "~"))
            paint(0, len(text), self.style("comment", mono=True))
            return
        if re.match(r"^ {0,3}#{1,6}(?:\s|$)", text):
            paint(0, len(text), self.style("accent", bold=True))
        for match in re.finditer(r"!?\[[^\]\n]*\]\([^\n)]*\)", text):
            paint(match.start(), len(match[0]), self.style("link"))
        for match in re.finditer(r"(`+)(.+?)\1", text):
            paint(match.start(), len(match[0]), self.style("string", mono=True))
        marker = re.match(r"^\s*(?:>+|[-+*]|\d+[.)])\s", text)
        if marker:
            paint(0, len(marker[0]), self.style("comment"))
