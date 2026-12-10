"""Incremental Messenger bubbles: selectable code, copy, streaming and scroll retention."""
from ..ui_config import ui_caption, ui_format, ui_text, ui_value
import math
import re

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer
from PySide6.QtGui import QFont, QTextCursor, QTextDocument, QTextOption
from PySide6.QtWidgets import (
    QApplication, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QScrollArea,
    QTextBrowser, QToolButton, QVBoxLayout, QWidget,
)

from ..theme_tokens import colors


def public_text(text):
    return re.sub(r"```magide-(?:edit|file|generator)\s*\n.*?\n```",
                  "[Có đề xuất · bấm Xem bản sửa để duyệt]", text, flags=re.S)


class LocalDocument(QTextDocument):
    def loadResource(self, kind, url):
        # Model output must never load remote images or local file resources.
        return None


class Bubble(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.entry=None;self.signature=None;self.animation=None;self.measured=None
        row=QHBoxLayout(self);row.setContentsMargins(ui_value('agent.conversation.Bubble.__init__.setContentsMargins.1.0'),ui_value('agent.conversation.Bubble.__init__.setContentsMargins.1.1'),ui_value('agent.conversation.Bubble.__init__.setContentsMargins.1.2'),ui_value('agent.conversation.Bubble.__init__.setContentsMargins.1.3'));row.setSpacing(ui_value('agent.conversation.Bubble.__init__.setSpacing.1.0'))
        self.left=row.addStretch(1)
        self.paper=QFrame();self.paper.setObjectName("messageBubble");row.addWidget(self.paper)
        row.addStretch(1)
        layout=QVBoxLayout(self.paper);layout.setContentsMargins(ui_value('agent.conversation.Bubble.__init__.setContentsMargins.2.0'),ui_value('agent.conversation.Bubble.__init__.setContentsMargins.2.1'),ui_value('agent.conversation.Bubble.__init__.setContentsMargins.2.2'),ui_value('agent.conversation.Bubble.__init__.setContentsMargins.2.3'));layout.setSpacing(ui_value('agent.conversation.Bubble.__init__.setSpacing.2.0'))
        header=QHBoxLayout();header.setContentsMargins(ui_value('agent.conversation.Bubble.__init__.setContentsMargins.3.0'),ui_value('agent.conversation.Bubble.__init__.setContentsMargins.3.1'),ui_value('agent.conversation.Bubble.__init__.setContentsMargins.3.2'),ui_value('agent.conversation.Bubble.__init__.setContentsMargins.3.3'))
        self.name=QLabel();self.name.setTextFormat(Qt.TextFormat.PlainText);header.addWidget(self.name,1)
        self.copy=QToolButton();self.copy.setText(ui_caption(self.copy, ui_value('agent.conversation.Bubble.__init__.setText.1.0')));self.copy.setToolTip(ui_text(ui_value('agent.conversation.Bubble.__init__.setToolTip.1.0')))
        self.copy.setAccessibleName(ui_text(ui_value('agent.conversation.Bubble.__init__.setAccessibleName.1.0')));self.copy.clicked.connect(self.copy_text);header.addWidget(self.copy)
        layout.addLayout(header)
        self.text=QTextBrowser();self.text.setDocument(LocalDocument(self.text))
        self.text.setOpenExternalLinks(False);self.text.setOpenLinks(False)
        self.text.setFrameShape(QFrame.Shape.NoFrame);self.text.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.text.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.text.setSizeAdjustPolicy(QScrollArea.SizeAdjustPolicy.AdjustIgnored)
        option=self.text.document().defaultTextOption();option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.text.document().setDefaultTextOption(option);self.text.document().setDocumentMargin(0)
        layout.addWidget(self.text)
        self.text.document().documentLayout().documentSizeChanged.connect(self.fit_height)
        self.effect=QGraphicsOpacityEffect(self);self.setGraphicsEffect(self.effect);self.effect.setOpacity(1)

    def set_content_zoom(self, percent):
        self.popup_zoom = percent
        if self.entry is not None:
            self.signature = None
            self.measured = None
            self.update_entry(self.entry)
            self.measure(max(220, self.parentWidget().width()))
        for widget in (self.name, self.text):
            widget.setProperty('_popupAppliedZoom', percent)

    def update_entry(self, entry):
        self.entry=entry;signature=(entry["who"],entry["text"],entry.get("user",False),tuple(colors().items()))
        if signature==self.signature:return
        self.signature=signature;c=colors();outgoing=entry.get("user",False)
        scale=getattr(self,'popup_zoom',100)/100
        name_font=QFont(ui_value('agent.conversation.Bubble.update_entry.QFont.1.0'));name_font.setPointSizeF(8*scale)
        self.name.setText(ui_caption(self.name, entry["who"]));self.name.setFont(name_font)
        background=c["accent"] if outgoing else c["raised"]
        foreground=ui_value('agent.conversation.color.1') if outgoing else c["text"]
        self.paper.setStyleSheet(ui_format('agent.conversation.stylesheet.1', v0=background, v1=foreground, v2=foreground, v3=c['selection']))
        self.text.setStyleSheet(ui_format('agent.conversation.stylesheet.2', v0=foreground, v1=c['selection']))
        text_font=QFont(ui_value('agent.conversation.Bubble.update_entry.QFont.2.0'));text_font.setPointSizeF(10*scale)
        self.text.setFont(text_font);self.text.document().setDefaultFont(text_font)
        self.text.document().setDefaultStyleSheet("pre,code{font-family:Consolas;font-size:%gpx;} p{margin:0 0 5px;} h1,h2,h3{font-size:%gpx;}" % (12*scale,14*scale))
        content=public_text(entry["text"])
        if outgoing:self.text.setPlainText(content)
        else:self.text.setMarkdown(content)
        block=self.text.document().begin()
        while block.isValid():
            formatting=block.blockFormat()
            if formatting.nonBreakableLines():
                formatting.setNonBreakableLines(False);QTextCursor(block).setBlockFormat(formatting)
            block=block.next()
        self.text.setAccessibleName(ui_text(entry["who"]+": "+content))
        row=self.layout();row.setStretch(0,1 if outgoing else 0);row.setStretch(2,0 if outgoing else 1)

    def measure(self, width):
        measurement=(width,self.signature)
        if measurement==self.measured:return
        self.measured=measurement
        bubble_width=max(160,min(720,round((width-20)*.88)))
        self.paper.setFixedWidth(bubble_width)
        self.text.document().setTextWidth(bubble_width-26)
        self.fit_height()

    def fit_height(self,*_):
        self.text.setFixedHeight(max(22,math.ceil(self.text.document().size().height())+8))
        self.paper.layout().invalidate()
        self.setFixedHeight(self.paper.sizeHint().height()+6)

    def enter(self,reduced):
        if reduced:return
        self.animation=QPropertyAnimation(self.effect,b"opacity",self)
        self.animation.setDuration(180);self.animation.setStartValue(.15);self.animation.setEndValue(1)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic);self.animation.start()

    def copy_text(self):QApplication.clipboard().setText(self.entry["text"])


class Conversation(QScrollArea):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame);self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.canvas=QWidget();self.canvas.setObjectName("conversationCanvas");self.setWidget(self.canvas)
        self.stack=QVBoxLayout(self.canvas);self.stack.setContentsMargins(ui_value('agent.conversation.Conversation.__init__.setContentsMargins.1.0'),ui_value('agent.conversation.Conversation.__init__.setContentsMargins.1.1'),ui_value('agent.conversation.Conversation.__init__.setContentsMargins.1.2'),ui_value('agent.conversation.Conversation.__init__.setContentsMargins.1.3'));self.stack.setSpacing(ui_value('agent.conversation.Conversation.__init__.setSpacing.1.0'))
        self.stack.addStretch(1)
        self.rows={};self.entries=[];self.follow_tail=True;self.reduced_motion=False
        self.setStyleSheet(ui_value('agent.conversation.stylesheet.3'))
        self.verticalScrollBar().valueChanged.connect(self.scrolled)

    def scrolled(self,value):self.follow_tail=self.verticalScrollBar().maximum()-value<35

    def sync(self,entries):
        bar=self.verticalScrollBar();follow=self.follow_tail or not self.isVisible();previous=bar.value()
        self.entries=entries[-80:];keep={entry["id"] for entry in self.entries}
        for identity in list(self.rows):
            if identity not in keep:
                row=self.rows.pop(identity);self.stack.removeWidget(row);row.hide();row.deleteLater()
        for index,entry in enumerate(self.entries):
            identity=entry["id"];fresh=identity not in self.rows
            row=self.rows.get(identity)
            if fresh:row=Bubble(self.canvas);self.rows[identity]=row
            row.update_entry(entry)
            if self.stack.indexOf(row)!=index+1:self.stack.insertWidget(index+1,row)
            row.measure(max(220,self.viewport().width()));row.show()
            if fresh:row.enter(self.reduced_motion or not self.isVisible())
        self.stack.activate();self.follow_tail=follow
        def settled():
            self.follow_tail=follow
            if follow:self.scroll_tail()
            else:bar.setValue(previous)
        QTimer.singleShot(0,self,settled)

    def scroll_tail(self):
        if self.follow_tail:self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())

    def toPlainText(self):return "\n".join(entry["who"]+"\n"+entry["text"] for entry in self.entries)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        for row in self.rows.values():row.measure(max(220,self.viewport().width()))
        if self.follow_tail:QTimer.singleShot(0,self,self.scroll_tail)
