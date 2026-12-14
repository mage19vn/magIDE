"""Native, lazy-start terminal with a VT screen and a separate application log."""
from .ui_config import ui_caption, ui_text, ui_value
import os
from pathlib import Path
import time
import sys

from PySide6.QtCore import QEvent,Qt,QTimer,Signal
from PySide6.QtGui import QColor,QFont,QFontDatabase,QFontMetricsF,QKeyEvent,QTextCharFormat,QTextCursor
from PySide6.QtWidgets import QApplication,QComboBox,QHBoxLayout,QLabel,QMenu,QPlainTextEdit,QPushButton,QTabWidget,QTextEdit,QVBoxLayout,QWidget

from .terminal_backend import PtySession,shell_choices
from .theme_tokens import colors,events


class TerminalView(QPlainTextEdit):
    input_ready=Signal(str)
    resized=Signal()

    def __init__(self,parent=None):
        super().__init__(parent)
        self.setObjectName("shellTerminal")
        self.setReadOnly(True)
        self.setUndoRedoEnabled(False)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.setFont(QFont(ui_value('terminal_ui.TerminalView.__init__.QFont.1.0'),ui_value('terminal_ui.TerminalView.__init__.QFont.1.1')))
        if sys.platform == 'darwin' and self.font().family() == 'Consolas':
            font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
            font.setPointSize(ui_value('terminal_ui.TerminalView.__init__.QFont.1.1'))
            self.setFont(font)
        self.document().setDocumentMargin(2)
        self.setAccessibleName(ui_text(ui_value('terminal_ui.TerminalView.__init__.setAccessibleName.1.0')))
        self.setAttribute(Qt.WidgetAttribute.WA_InputMethodEnabled,True)
        self.setPlaceholderText(ui_text(ui_value('terminal_ui.TerminalView.__init__.setPlaceholderText.1.0')))

    def event(self,event):
        if event.type()==QEvent.Type.ShortcutOverride:
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier and event.key() in (Qt.Key.Key_A,Qt.Key.Key_C,Qt.Key.Key_V,Qt.Key.Key_D,Qt.Key.Key_L,Qt.Key.Key_Z):
                event.accept();return True
        return super().event(event)

    def keyPressEvent(self,event):
        key=event.key();modifiers=event.modifiers()
        control=bool(modifiers & Qt.KeyboardModifier.ControlModifier)
        shift=bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        if control and key==Qt.Key.Key_C and (sys.platform == 'darwin' or shift or self.textCursor().hasSelection()):self.copy();return
        if control and key==Qt.Key.Key_V:
            self.paste();return
        if sys.platform == 'darwin' and control and key == Qt.Key.Key_A:
            self.selectAll();return
        if sys.platform == 'darwin':
            # Qt maps Command to ControlModifier and physical Ctrl to MetaModifier.
            control = bool(modifiers & Qt.KeyboardModifier.MetaModifier)
        mapping={Qt.Key.Key_Return:"\r",Qt.Key.Key_Enter:"\r",Qt.Key.Key_Backspace:"\x7f",Qt.Key.Key_Tab:"\t",Qt.Key.Key_Backtab:"\x1b[Z",Qt.Key.Key_Escape:"\x1b",Qt.Key.Key_Up:"\x1b[A",Qt.Key.Key_Down:"\x1b[B",Qt.Key.Key_Right:"\x1b[C",Qt.Key.Key_Left:"\x1b[D",Qt.Key.Key_Home:"\x1b[H",Qt.Key.Key_End:"\x1b[F",Qt.Key.Key_Delete:"\x1b[3~",Qt.Key.Key_Insert:"\x1b[2~",Qt.Key.Key_PageUp:"\x1b[5~",Qt.Key.Key_PageDown:"\x1b[6~"}
        if shift and key in(Qt.Key.Key_PageUp,Qt.Key.Key_PageDown):
            bar=self.verticalScrollBar();bar.setValue(bar.value()+(-bar.pageStep() if key==Qt.Key.Key_PageUp else bar.pageStep()));return
        if control and Qt.Key.Key_A<=key<=Qt.Key.Key_Z:data=chr(key-Qt.Key.Key_A+1)
        else:data=mapping.get(key,event.text())
        if data:
            if modifiers & Qt.KeyboardModifier.AltModifier:data="\x1b"+data
            self.input_ready.emit(data)
        event.accept()

    def paste(self):
        text=QApplication.clipboard().text().replace("\r\n","\n").replace("\n","\r")
        if text:self.input_ready.emit(text)

    def contextMenuEvent(self,event):
        menu=QMenu(ui_text(self))
        copy=menu.addAction(ui_text(ui_value('terminal_ui.TerminalView.contextMenuEvent.addAction.1.0')),ui_text(self.copy))
        copy.setEnabled(self.textCursor().hasSelection())
        paste=menu.addAction(ui_text(ui_value('terminal_ui.TerminalView.contextMenuEvent.addAction.2.0')),ui_text(self.paste))
        paste.setEnabled(bool(QApplication.clipboard().text()))
        menu.addAction(ui_text(ui_value('terminal_ui.TerminalView.contextMenuEvent.addAction.3.0')),ui_text(self.selectAll))
        menu.exec(event.globalPos())

    def insertFromMimeData(self,source):
        if source.hasText():self.input_ready.emit(source.text().replace("\r\n","\n").replace("\n","\r"))

    def inputMethodEvent(self,event):
        if event.commitString():self.input_ready.emit(event.commitString())
        event.accept()

    def resizeEvent(self,event):
        super().resizeEvent(event);self.resized.emit()


class TerminalWidget(QWidget):
    output_received=Signal(str)

    def __init__(self,cwd_provider,tools_provider=None,parent=None):
        super().__init__(parent)
        self.cwd_provider=cwd_provider
        self.tools_provider=tools_provider or (lambda:{})
        self.session=None;self.screen=None;self.stream=None
        self.started_once=False;self.stopped=False;self.dead_since=None
        self._last_size=None;self._formats={};self._last_text=None
        layout=QVBoxLayout(self);layout.setContentsMargins(ui_value('terminal_ui.TerminalWidget.__init__.setContentsMargins.1.0'),ui_value('terminal_ui.TerminalWidget.__init__.setContentsMargins.1.1'),ui_value('terminal_ui.TerminalWidget.__init__.setContentsMargins.1.2'),ui_value('terminal_ui.TerminalWidget.__init__.setContentsMargins.1.3'));layout.setSpacing(ui_value('terminal_ui.TerminalWidget.__init__.setSpacing.1.0'))
        row=QHBoxLayout()
        self.shell=QComboBox()
        self.choices=shell_choices()
        for title,argv in self.choices:self.shell.addItem(title,argv)
        self.shell.setAccessibleName(ui_text(ui_value('terminal_ui.TerminalWidget.__init__.setAccessibleName.1.0')))
        row.addWidget(self.shell)
        self.restart_button=QPushButton(ui_text(ui_value('terminal_ui.TerminalWidget.__init__.QPushButton.1.0')))
        self.restart_button.setToolTip(ui_text(ui_value('terminal_ui.TerminalWidget.__init__.setToolTip.1.0')))
        self.restart_button.clicked.connect(self.start);row.addWidget(self.restart_button)
        stop=QPushButton(ui_text(ui_value('terminal_ui.TerminalWidget.__init__.QPushButton.2.0')));stop.clicked.connect(self.stop);row.addWidget(stop)
        clear=QPushButton(ui_text(ui_value('terminal_ui.TerminalWidget.__init__.QPushButton.3.0')));clear.clicked.connect(self.clear);row.addWidget(clear)
        row.addStretch();layout.addLayout(row)
        self.status=QLabel(ui_text(ui_value('terminal_ui.TerminalWidget.__init__.QLabel.1.0')))
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True);self.status.setObjectName("readerCaption");layout.addWidget(self.status)
        self.view=TerminalView();layout.addWidget(self.view,1)
        self.view.input_ready.connect(self.send_input)
        self.view.resized.connect(self.schedule_resize)
        self.shell.currentIndexChanged.connect(self.shell_changed)
        self.timer=QTimer(self);self.timer.setInterval(30);self.timer.timeout.connect(self.poll)
        self.resize_timer=QTimer(self);self.resize_timer.setSingleShot(True);self.resize_timer.setInterval(80);self.resize_timer.timeout.connect(self.resize_session)
        events.changed.connect(self.refresh_theme)

    def showEvent(self,event):
        super().showEvent(event)
        if not self.started_once and not self.stopped:
            self.started_once=True
            QTimer.singleShot(0,self,lambda:self.start() if self.isVisible() and not self.stopped else None)

    def dimensions(self):
        metrics=QFontMetricsF(self.view.font())
        return max(20,min(300,int((self.view.viewport().width()-4)/max(1,metrics.horizontalAdvance("M"))))),max(4,min(100,int((self.view.viewport().height()-4)/max(1,metrics.lineSpacing()))))

    def start(self):
        self.stop()
        self.stopped=False;self.started_once=True;self.dead_since=None;self._last_text=None
        try:
            import pyte
            cwd=Path(self.cwd_provider() or Path.home()).resolve()
            if not cwd.is_dir():raise ValueError("Thư mục mở terminal không còn tồn tại")
            columns,rows=self.dimensions()
            self.screen=pyte.HistoryScreen(columns,rows,history=1000)
            self.screen.write_process_input=self.send_input
            self.stream=pyte.Stream(self.screen)
            env=dict(os.environ)
            tool_paths=[]
            for value in self.tools_provider().values():
                path=Path(value)
                if path.is_absolute() and path.is_file():tool_paths.append(str(path.parent))
            env["PATH"]=os.pathsep.join(dict.fromkeys(tool_paths+[env.get("PATH","")]))
            self.session=PtySession(self.shell.currentData(),cwd,columns,rows,env)
            self._last_size=(columns,rows)
            self.status.setText(ui_caption(self.status, "Khởi chạy tại: "+str(cwd)))
            self.status.setToolTip(ui_text(ui_value('terminal_ui.TerminalWidget.start.setToolTip.1.0')))
            self.timer.start();self.view.setFocus();self.render()
        except Exception as error:
            self.stop()
            self.status.setText(ui_caption(self.status, "Không mở được terminal: "+str(error)))

    def shell_changed(self,*_):
        if self.started_once and self.isVisible():self.start()

    def send_input(self,data):
        if self.session is None:return
        try:self.session.write(data)
        except Exception as error:self.status.setText(ui_caption(self.status, "Không gửi được dữ liệu terminal: "+str(error)))

    def poll(self):
        if self.session is None:return
        try:
            chunks=[];size=0;deadline=time.monotonic()+.005
            while size<32768 and time.monotonic()<deadline:
                chunk=self.session.read()
                if not chunk:break
                chunks.append(chunk);size+=len(chunk)
            data="".join(chunks)
            if data:
                self.output_received.emit(data)
                self.stream.feed(data)
            if data or self.screen.dirty:self.render()
            # A shell can exit while ConPTY still has buffered output. Drain it
            # until quiet before disposing the console and its process tree.
            if data or self.session.isalive():self.dead_since=None
            elif self.dead_since is None:self.dead_since=time.monotonic()
            elif time.monotonic()-self.dead_since>.3:
                self.stop();self.status.setText(ui_caption(self.status, ui_value('terminal_ui.TerminalWidget.poll.setText.2.0')))
        except Exception as error:
            self.stop();self.status.setText(ui_caption(self.status, "Terminal đã ngắt: "+str(error)))

    def schedule_resize(self):
        self.resize_timer.start()

    def resize_session(self):
        if self.screen is None:return
        dimensions=self.dimensions()
        if dimensions==self._last_size:return
        columns,rows=dimensions
        self._last_size=dimensions
        # pyte's default shrink drops top lines even when the cursor is near
        # the top. Preserve those lines; scroll only enough to keep the cursor.
        if rows < self.screen.lines:
            shift=max(0,self.screen.cursor.y-rows+1)
            previous=dict(self.screen.buffer)
            for row in range(shift):
                if row in previous:self.screen.history.top.append(previous[row])
            self.screen.buffer.clear()
            for row in range(rows):
                if row+shift in previous:self.screen.buffer[row]=previous[row+shift]
            self.screen.cursor.y=max(0,self.screen.cursor.y-shift)
            self.screen.lines=rows
            self.screen.set_margins()
            self.screen.dirty.update(range(rows))
        self.screen.resize(lines=rows,columns=columns)
        self.screen.cursor.x=min(self.screen.cursor.x,columns-1)
        if self.session:
            try:self.session.resize(columns,rows)
            except Exception as error:self.status.setText(ui_caption(self.status, "Không đổi được kích thước terminal: "+str(error)))
        self.render()

    def refresh_theme(self,*_):
        self._formats.clear()
        if self.screen is not None:self.render()

    def char_format(self,char):
        key=(char.fg,char.bg,char.bold,char.italics,char.underscore,char.reverse)
        if len(self._formats)>1024:self._formats.clear()
        if key not in self._formats:
            palette=colors()
            ansi={"black":ui_value('terminal_ui.color.1'),"red":ui_value('terminal_ui.color.2'),"green":ui_value('terminal_ui.color.3'),"brown":ui_value('terminal_ui.color.4'),"blue":ui_value('terminal_ui.color.5'),"magenta":ui_value('terminal_ui.color.6'),"cyan":ui_value('terminal_ui.color.7'),"white":ui_value('terminal_ui.color.8')}
            def color(value,default):return QColor(ansi.get(value,"#"+value if len(value)==6 and all(c in "0123456789abcdefABCDEF" for c in value) else default))
            fg=color(char.fg,palette["text"]);bg=color(char.bg,palette["bg"])
            if char.reverse:fg,bg=bg,fg
            fmt=QTextCharFormat();fmt.setForeground(fg);fmt.setBackground(bg)
            fmt.setFontWeight(QFont.Weight.Bold if char.bold else QFont.Weight.Normal)
            fmt.setFontItalic(char.italics);fmt.setFontUnderline(char.underscore)
            self._formats[key]=fmt
        return self._formats[key]

    def render(self):
        if self.screen is None:return
        screen=self.screen
        history=list(screen.history.top)
        lines=["".join(row.get(col,screen.default_char).data for col in range(screen.columns)).rstrip() for row in history]
        lines.extend(screen.display)
        text="\n".join(lines)
        bar=self.view.verticalScrollBar();tail=bar.value()>=bar.maximum()-2;scroll=bar.value()
        selection=self.view.textCursor();anchor,position=selection.anchor(),selection.position()
        if text!=self._last_text:
            self.view.setPlainText(text);self._last_text=text
        document=self.view.document()
        for row in range(screen.lines):
            block=document.findBlockByNumber(len(history)+row)
            if not block.isValid():continue
            column=0;offset=block.position()
            while column<screen.columns:
                char=screen.buffer[row][column];end=column+1
                while end<screen.columns and screen.buffer[row][end]._replace(data="")==char._replace(data=""):end+=1
                value="".join(screen.buffer[row][index].data for index in range(column,end))
                length=len(value.encode("utf-16-le"))//2
                cursor=QTextCursor(document);cursor.setPosition(offset);cursor.setPosition(offset+length,QTextCursor.MoveMode.KeepAnchor);cursor.setCharFormat(self.char_format(char))
                offset+=length;column=end
        if selection.hasSelection():
            selected=QTextCursor(document);selected.setPosition(min(anchor,document.characterCount()-1));selected.setPosition(min(position,document.characterCount()-1),QTextCursor.MoveMode.KeepAnchor);self.view.setTextCursor(selected)
        cursor_row=min(screen.cursor.y,screen.lines-1)
        block=document.findBlockByNumber(len(history)+cursor_row)
        prefix="".join(screen.buffer[cursor_row][index].data for index in range(min(screen.cursor.x,screen.columns)))
        position=block.position()+len(prefix.encode("utf-16-le"))//2
        cursor=QTextCursor(document);cursor.setPosition(min(position,document.characterCount()-1))
        marker=QTextEdit.ExtraSelection();marker.cursor=cursor;marker.cursor.movePosition(QTextCursor.MoveOperation.NextCharacter,QTextCursor.MoveMode.KeepAnchor)
        marker.format.setBackground(QColor(colors()["accent"]));marker.format.setForeground(QColor(colors()["bg"]))
        self.view.setExtraSelections([] if screen.cursor.hidden or selection.hasSelection() else [marker])
        bar.setValue(bar.maximum() if tail else scroll)
        screen.dirty.clear()

    def clear(self):
        if self.screen is not None:self.screen.reset();self.render()

    def stop(self):
        self.timer.stop();self.resize_timer.stop();self.stopped=True
        if self.session is not None:
            session=self.session;self.session=None
            session.close()
        self.status.setText(ui_caption(self.status, ui_value('terminal_ui.TerminalWidget.stop.setText.1.0')))

    shutdown=stop


class TerminalTabs(QTabWidget):
    def __init__(self,shell,log,parent=None):
        super().__init__(parent)
        self.addTab(ui_text(shell),ui_text(ui_value('terminal_ui.TerminalTabs.__init__.addTab.1.1')));self.addTab(ui_text(log),ui_text(ui_value('terminal_ui.TerminalTabs.__init__.addTab.2.1')))
        log.document().contentsChanged.connect(lambda:self.setTabText(1,"Nhật ký •" if self.currentIndex()!=1 else "Nhật ký"))
        self.currentChanged.connect(lambda index:self.setTabText(1,"Nhật ký") if index==1 else None)
