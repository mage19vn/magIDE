"""Bounded live samples run in a separate core, independent of the author job."""
import json
from PySide6.QtCore import QProcess, QTimer, Qt
from PySide6.QtGui import QColor, QTextFormat, QTextCursor
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QPlainTextEdit,
                               QTextEdit, QToolButton, QVBoxLayout, QWidget)
from .theme_tokens import colors, events


class SampleText(QPlainTextEdit):
    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        if event.button() == Qt.LeftButton:
            self.pick(self.textCursor().blockNumber())


class InputPreview(QWidget):
    def __init__(self, model, path, font):
        super().__init__()
        self.model = model
        self.path = str(path)
        self.config = self.pending = None
        self.lines = []
        self.sample = 0
        self.process = None
        self.timer = QTimer(self, singleShot=True, interval=320)
        self.timer.timeout.connect(self.run)
        row = QHBoxLayout()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4,4,4,4)
        layout.addLayout(row)
        self.text = SampleText()
        self.text.setReadOnly(True)
        self.text.setFont(font)
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.text.pick = self.pick
        layout.addWidget(self.text,1)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.PlainText)
        layout.addWidget(self.info)
        for title, func in (("Đổi mẫu",self.next_sample),("Sao chép Input",self.copy)):
            btn = QToolButton()
            btn.setText(title)
            btn.clicked.connect(func)
            row.addWidget(btn)
        row.addStretch()
        model.selection.connect(self.highlight)
        model.changed.connect(self.highlight)
        events.changed.connect(self.highlight)

    def copy(self):
        QApplication.clipboard().setText(self.text.toPlainText())

    def next_sample(self):
        if self.config:
            self.sample += 1
            self.info.setText("Đang đổi mẫu…")
            self.timer.start()

    def schedule(self, config):
        if config != self.config:
            self.config = config
            self.sample = 0
            self.info.setText("Mẫu cũ · Đang cập nhật…" if self.lines else "Đang tạo mẫu…")
            self.timer.start()
            return True
        return False

    def stop(self):
        self.timer.stop()
        self.config = None
        if self.process:
            process, self.process = self.process, None
            process.kill()


    def invalid(self, message):
        self.config = None
        self.timer.stop()
        self.info.setText(("Mẫu cũ · " if self.lines else "") + message)

    def run(self):
        if not self.config or self.process:
            return
        config = self.config.copy()
        if self.sample:
            config.update(seed=(config["seed"]+self.sample) % 2**64, total_count=1,
                          groups=[dict(id="random",pattern="random",count=1,size_mode="auto")])
        self.pending = self.config, self.sample
        proc = self.process = QProcess(QApplication.instance())
        proc.setProperty("sampleSeed",str(config["seed"]))
        proc.finished.connect(self.done)
        proc.finished.connect(proc.deleteLater)
        proc.errorOccurred.connect(self.failed)
        proc.start(self.path,[])
        if self.process is proc:
            request = dict(protocol_version=1, request_id="sample",method="input_sample",params=config)
            proc.write(json.dumps(request,ensure_ascii=False).encode()+b"\n")
            proc.closeWriteChannel()
            QTimer.singleShot(5000,proc,lambda:proc.kill() if proc.state()!=QProcess.NotRunning else None)

    def failed(self,err):
        if err==QProcess.FailedToStart:
            self.sender().deleteLater()
            self.done()

    def done(self):
        proc=self.sender()
        seed=proc.property("sampleSeed")
        if proc is not self.process:
            return
        self.process = None
        if self.pending != (self.config,self.sample):
            if self.config:
                self.timer.start()
            return
        try:
            reply = json.loads(bytes(proc.readAllStandardOutput()))
            result = reply["result"]
            if reply["event"] != "finished":
                self.invalid(result["message"])
                return
            text = result["input"]
            self.lines = result["lines"]
            self.text.setPlainText(text)
            note = " · Đã rút gọn kích thước hoặc nội dung" if result["truncated"] else ""
            self.info.setText(f"Seed {seed} · {len(self.lines)} dòng · {len(text.encode())} byte{note}")
            self.highlight()
        except (ValueError,KeyError,TypeError):
            self.invalid("Không nhận được mẫu. Kiểm tra phiên bản magide-core.")

    def pick(self,line):
        if line<len(self.lines) and self.config:
            ids = [uid for uid in self.lines[line] if self.model.get(uid)]
            if ids:
                i = ids.index(self.model.selected)+1 if self.model.selected in ids else 0
                self.model.select(ids[i%len(ids)])

    def highlight(self):
        marks = []
        for i, ids in enumerate(self.lines):
            if self.model.selected in ids:
                mark = QTextEdit.ExtraSelection()
                mark.cursor = QTextCursor(self.text.document().findBlockByNumber(i))
                mark.format.setProperty(QTextFormat.FullWidthSelection,True)
                mark.format.setBackground(QColor(colors()["selection"]))
                marks.append(mark)
        self.text.setExtraSelections(marks)
