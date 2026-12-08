"""Contest overview, reader navigation and a builder that preserves problem packages."""
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal, QSize, QRectF
from PySide6.QtGui import QColor, QFont, QPen
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialogButtonBox, QFileDialog,
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QPlainTextEdit, QProgressBar, QPushButton, QSpinBox, QSplitter, QStackedWidget,
    QVBoxLayout, QWidget, QStyledItemDelegate, QStyle)

from .contest_package import ContestPackage, encode_contest, read_problem, _check_problems
from .problem_ui import atomic_write
from .theme_tokens import colors, events
from .difficulty import add_star_options, stars_text, matches_stars


from .window_controls import AppDialog as QDialog


class ContestTask(QThread):
    succeeded = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, operation, parent=None):
        super().__init__(parent)
        self.operation = operation

    def run(self):
        try:
            self.succeeded.emit(self.operation(self.progress.emit))
        except Exception as error:
            self.failed.emit(str(error))


def letter(index):
    result = ""
    index += 1
    while index:
        index, digit = divmod(index - 1, 26)
        result = chr(65 + digit) + result
    return result


class ContestCardDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(260, 164)

    def paint(self, painter, option, index):
        data = index.data(Qt.ItemDataRole.UserRole)
        if not data:
            return
        palette = colors()
        rectangle = option.rect.adjusted(5, 5, -5, -5)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        painter.save()
        painter.setClipRect(option.rect)
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        painter.setBrush(QColor(palette["selection"] if selected else palette["raised"]))
        painter.setPen(QPen(QColor(palette["accent"] if selected else palette["line"]), 1))
        painter.drawRoundedRect(QRectF(rectangle), 9, 9)
        x, y, width = rectangle.x(), rectangle.y(), rectangle.width()
        painter.setBrush(QColor(palette["selection"]))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(x + 12, y + 12, 30, 30), 7, 7)
        font = QFont(option.font)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(palette["accent"]))
        painter.drawText(rectangle.adjusted(12, 12, -(width - 42), -(rectangle.height() - 42)), Qt.AlignmentFlag.AlignCenter, data["letter"])
        painter.setPen(QColor(palette["text"]))
        painter.drawText(rectangle.adjusted(52, 10, -12, -(rectangle.height() - 52)), Qt.TextFlag.TextWordWrap, data["title"])
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(QColor(palette["muted"]))
        painter.drawText(x + 14, y + 72, option.fontMetrics.elidedText(data["meta"], Qt.TextElideMode.ElideRight, width - 28))
        painter.setPen(QColor(palette["accent"]))
        painter.drawText(x + 14, y + 94, data["stars"])
        painter.setPen(QColor(palette["muted"]))
        painter.drawText(x + 14, y + 116, data["limits"])
        status_color = palette["success"] if data["status"] == "AC" else palette["muted"] if data["status"] == "Chưa nộp" else palette["warning"]
        painter.setPen(QColor(status_color))
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(x + 14, y + 146, "●  " + data["status"])
        painter.restore()


class ContestReader(QWidget):
    problem_requested = Signal(int)
    edit_requested = Signal()
    export_requested = Signal()

    def __init__(self, reader, parent=None):
        super().__init__(parent)
        self.contest = None
        self.current = -1
        self.results = {}
        self.can_navigate = True
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.header = QWidget()
        header = QVBoxLayout(self.header)
        header.setContentsMargins(12, 10, 12, 8)
        self.title = QLabel()
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setObjectName("dialogHeading")
        self.title.setWordWrap(True)
        header.addWidget(self.title)
        self.caption = QLabel()
        self.caption.setObjectName("readerCaption")
        header.addWidget(self.caption)
        row = QHBoxLayout()
        self.overview_button = QPushButton("Tổng quan")
        self.overview_button.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        row.addWidget(self.overview_button)
        self.previous = QPushButton("← Bài trước")
        self.previous.clicked.connect(lambda: self.request(self.current - 1))
        row.addWidget(self.previous)
        self.next = QPushButton("Bài sau →")
        self.next.clicked.connect(lambda: self.request(self.current + 1))
        row.addWidget(self.next)
        row.addStretch()
        self.edit_button = QPushButton("Sửa bộ đề")
        self.edit_button.clicked.connect(self.edit_requested)
        row.addWidget(self.edit_button)
        self.export_button = QPushButton("Xuất bài .mgj")
        self.export_button.clicked.connect(self.export_requested)
        row.addWidget(self.export_button)
        header.addLayout(row)
        self.progress = QProgressBar()
        self.progress.setMaximumHeight(20)
        header.addWidget(self.progress)
        layout.addWidget(self.header)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        overview = QWidget()
        page = QVBoxLayout(overview)
        self.description = QLabel()
        self.description.setTextFormat(Qt.TextFormat.PlainText)
        self.description.setWordWrap(True)
        self.description.setMaximumHeight(110)
        page.addWidget(self.description)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Tìm tên hoặc mã bài trong bộ đề…")
        self.search.setAccessibleName("Tìm bài trong bộ đề")
        self.search.textChanged.connect(self.filter)
        page.addWidget(self.search)
        self.star_filter = QComboBox()
        add_star_options(self.star_filter, filtering=True)
        self.star_filter.currentIndexChanged.connect(lambda *_: self.filter(self.search.text()))
        page.addWidget(self.star_filter)
        self.cards = QListWidget()
        self.cards.setViewMode(QListWidget.ViewMode.IconMode)
        self.cards.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.cards.setMovement(QListWidget.Movement.Static)
        self.cards.setWordWrap(True)
        self.cards.setSpacing(8)
        self.cards.setGridSize(QSize(270, 174))
        self.cards.setItemDelegate(ContestCardDelegate(self.cards))
        self.cards.setAccessibleName("Các bài toán trong bộ đề")
        self.cards.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.cards.itemClicked.connect(lambda item: self.request(self.cards.row(item)))
        self.cards.itemActivated.connect(lambda item: self.request(self.cards.row(item)))
        page.addWidget(self.cards, 1)
        self.empty = QLabel("Không tìm thấy bài phù hợp.")
        page.addWidget(self.empty)
        self.stack.addWidget(overview)
        split = QSplitter()
        self.sidebar = QListWidget()
        self.sidebar.setMinimumWidth(135)
        self.sidebar.setMaximumWidth(290)
        self.sidebar.setWordWrap(True)
        self.sidebar.setSpacing(4)
        self.sidebar.setAccessibleName("Chuyển bài trong bộ đề")
        self.sidebar.itemClicked.connect(lambda item: self.request(self.sidebar.row(item)))
        self.sidebar.itemActivated.connect(lambda item: self.request(self.sidebar.row(item)))
        split.addWidget(self.sidebar)
        split.addWidget(reader)
        split.setStretchFactor(1, 1)
        split.setSizes([190, 700])
        self.stack.addWidget(split)
        events.changed.connect(self.refresh)
        self.clear()

    def clear(self):
        self.contest = None
        self.header.hide()
        self.sidebar.hide()
        self.stack.setCurrentIndex(1)

    def load(self, contest):
        self.contest = contest
        self.current = -1
        self.results = {}
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.star_filter.blockSignals(True)
        self.star_filter.setCurrentIndex(0)
        self.star_filter.blockSignals(False)
        self.cards.clear()
        self.sidebar.clear()
        self.title.setText(contest.title)
        self.description.setText(contest.description or "Chọn một bài để bắt đầu đọc đề và làm bài.")
        self.description.setToolTip(contest.description)
        self.header.show()
        self.sidebar.show()
        for problem in contest.problems:
            self.cards.addItem(QListWidgetItem())
            self.sidebar.addItem(QListWidgetItem())
        self.refresh()
        self.stack.setCurrentIndex(0)

    def refresh(self, *_):
        if self.contest is None:
            return
        solved = sum(result.get("verdict") == "AC" for result in self.results.values())
        total = len(self.contest.problems)
        duration = f" · {self.contest.duration_minutes} phút" if self.contest.duration_minutes else ""
        self.caption.setText(f"BỘ ĐỀ · {total} bài{duration} · Kết quả trong phiên này")
        self.progress.setRange(0, total)
        self.progress.setValue(solved)
        self.progress.setFormat(f"{solved}/{total} bài đã đạt AC")
        for index, problem in enumerate(self.contest.problems):
            info = problem.info
            result = self.results.get(index, {})
            status = result.get("verdict") or ("Lỗi công cụ" if result else "Chưa nộp")
            mode = "Chấm offline" if info["kind"] == "judge" else "Đọc đề"
            limits = info["limits"]
            title = f"{letter(index)} · {info['title']}"
            rating = stars_text(info.get("difficulty_stars"))
            text = f"{title}\n{rating}\n{info['id']} · {mode}\n{limits['wall_ms'] / 1000:g}s · {limits['memory_mib']} MiB\n{status}"
            self.cards.item(index).setText(text)
            self.cards.item(index).setData(Qt.ItemDataRole.UserRole, dict(
                letter=letter(index), title=info["title"], stars=rating, meta=info["id"] + " · " + mode,
                limits=f"{limits['wall_ms'] / 1000:g} giây · {limits['memory_mib']} MiB", status=status))
            self.cards.item(index).setToolTip(text)
            self.sidebar.item(index).setText(f"{title}\n{rating}\n{status}")
            self.sidebar.item(index).setToolTip(info["id"])
            color = colors()["success"] if status == "AC" else colors()["warning"] if result else colors()["text"]
            for item in (self.cards.item(index), self.sidebar.item(index)):
                item.setForeground(QColor(color))
        self.set_busy(not self.can_navigate)
        self.filter(self.search.text())

    def filter(self, text):
        if self.contest is None:
            return
        count = 0
        for index, problem in enumerate(self.contest.problems):
            match = text.strip().casefold() in (letter(index) + " " + problem.info["title"] + " " + problem.info["id"]).casefold()
            match = match and matches_stars(problem.info.get("difficulty_stars"), self.star_filter.currentData())
            self.cards.item(index).setHidden(not match)
            count += match
        self.empty.setVisible(count == 0)

    def set_busy(self, busy):
        self.can_navigate = not busy
        self.cards.setEnabled(not busy)
        self.sidebar.setEnabled(not busy)
        self.edit_button.setEnabled(not busy)
        self.export_button.setEnabled(not busy and self.current >= 0)
        total = len(self.contest.problems) if self.contest else 0
        self.previous.setEnabled(not busy and self.current > 0)
        self.next.setEnabled(not busy and 0 <= self.current < total - 1)

    def request(self, index):
        if self.contest and self.can_navigate and 0 <= index < len(self.contest.problems):
            self.problem_requested.emit(index)

    def show_problem(self, index):
        self.current = index
        self.sidebar.setCurrentRow(index)
        self.cards.setCurrentRow(index)
        self.stack.setCurrentIndex(1)
        self.set_busy(not self.can_navigate)

    def record_result(self, result):
        if self.contest and self.current >= 0:
            # Keep the best AC while allowing later attempts to be reviewed in results.
            if self.results.get(self.current, {}).get("verdict") != "AC":
                self.results[self.current] = dict(result)
            self.refresh()


class ContestBuilderDialog(QDialog):
    saved = Signal(str)

    def __init__(self, core, parent=None, contest=None):
        super().__init__(parent)
        self.setWindowTitle("Bộ đề · Contest")
        self.resize(860, 650)
        self.core = core
        self.problems = list(contest.problems) if contest else []
        self.task = None
        layout = QVBoxLayout(self)
        heading = QLabel("Tạo bộ đề từ các bài toán")
        heading.setObjectName("dialogHeading")
        layout.addWidget(heading)
        note = QLabel("Gom nhiều bài vào một file .mgc có nén. Mỗi bài vẫn giữ nguyên gói .mgj và có thể xuất riêng.")
        note.setWordWrap(True)
        layout.addWidget(note)
        form = QFormLayout()
        self.title = QLineEdit(contest.title if contest else "")
        self.title.setMaxLength(512)
        self.title.setPlaceholderText("Ví dụ: Luyện tập vòng 1")
        form.addRow("Tên bộ đề", self.title)
        self.description = QPlainTextEdit(contest.description if contest else "")
        self.description.setMaximumHeight(90)
        form.addRow("Giới thiệu", self.description)
        self.duration = QSpinBox()
        self.duration.setRange(0, 10080)
        self.duration.setSpecialValueText("Không đặt")
        self.duration.setSuffix(" phút")
        self.duration.setValue(contest.duration_minutes if contest else 0)
        form.addRow("Thời lượng dự kiến", self.duration)
        layout.addLayout(form)
        self.list = QListWidget()
        self.list.setSpacing(4)
        layout.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.add_button = QPushButton("+ Thêm bài .mgj / .json")
        self.add_button.clicked.connect(self.choose_files)
        row.addWidget(self.add_button)
        self.remove_button = QPushButton("Bỏ bài")
        self.remove_button.clicked.connect(self.remove)
        row.addWidget(self.remove_button)
        self.up_button = QPushButton("↑ Lên")
        self.up_button.clicked.connect(lambda: self.move(-1))
        row.addWidget(self.up_button)
        self.down_button = QPushButton("↓ Xuống")
        self.down_button.clicked.connect(lambda: self.move(1))
        row.addWidget(self.down_button)
        row.addStretch()
        layout.addLayout(row)
        self.notice = QLabel()
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("Đóng")
        buttons.rejected.connect(self.reject)
        self.save_button = buttons.addButton("Lưu bộ đề .mgc…", QDialogButtonBox.ButtonRole.ActionRole)
        self.save_button.setObjectName("primaryButton")
        self.save_button.clicked.connect(self.save)
        layout.addWidget(buttons)
        self.refresh()

    def refresh(self, *_):
        selected = self.list.currentRow()
        self.list.clear()
        for index, problem in enumerate(self.problems):
            info = problem.info
            mode = "Có test chấm" if info["kind"] == "judge" else "Chỉ đọc đề"
            private = " · Kèm lời giải giáo viên" if info["solutions"] else ""
            self.list.addItem(f"{letter(index)} · {info['title']}\n{stars_text(info.get('difficulty_stars'))}\n{info['id']} · {mode} · {len(problem.package):,} byte{private}")
        if self.problems:
            self.list.setCurrentRow(max(0, min(selected, len(self.problems) - 1)))
        total = sum(len(p.package) for p in self.problems)
        self.notice.setText(f"{len(self.problems)} bài · {total:,} byte trước nén. Thứ tự trong danh sách là thứ tự A, B, C…")
        self.save_button.setEnabled(bool(self.problems))

    def choose_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Thêm các gói đề đã xuất", "", "Đề MagIDE (*.mgj *.json)")
        if paths:
            self.add_files(paths)

    def run_task(self, operation, done):
        if self.task is not None:
            return
        for widget in (self.title, self.description, self.duration, self.list, self.add_button,
                       self.remove_button, self.up_button, self.down_button, self.save_button):
            widget.setEnabled(False)
        task = self.task = ContestTask(operation, self)
        task.progress.connect(self.notice.setText)
        task.succeeded.connect(done)
        task.failed.connect(lambda message: self.notice.setText("Không thực hiện được: " + message))
        def finished():
            self.task = None
            for widget in (self.title, self.description, self.duration, self.list, self.add_button,
                           self.remove_button, self.up_button, self.down_button):
                widget.setEnabled(True)
            self.save_button.setEnabled(bool(self.problems))
            task.deleteLater()
        task.finished.connect(finished)
        task.start()

    def add_files(self, paths):
        existing = list(self.problems)
        def operation(progress):
            if len(existing) + len(paths) > 500:
                raise ValueError("Một bộ đề có tối đa 500 bài.")
            added = []
            for index, path in enumerate(paths):
                progress(f"Đang thêm bài {index + 1}/{len(paths)}…")
                added.append(read_problem(path, self.core))
            _check_problems(existing + added)
            return added
        def done(added):
            self.problems.extend(added)
            self.refresh()
        self.run_task(operation, done)

    def remove(self):
        index = self.list.currentRow()
        if 0 <= index < len(self.problems):
            del self.problems[index]
            self.refresh()

    def move(self, delta):
        index = self.list.currentRow()
        target = index + delta
        if 0 <= index < len(self.problems) and 0 <= target < len(self.problems):
            self.problems[index], self.problems[target] = self.problems[target], self.problems[index]
            self.refresh()
            self.list.setCurrentRow(target)

    def save(self, path=None):
        if not self.title.text().strip():
            self.notice.setText("Nhập tên bộ đề trước khi lưu.")
            self.title.setFocus()
            return
        if not path or isinstance(path, bool):
            path, _ = QFileDialog.getSaveFileName(self, "Lưu bộ đề", "Bo-de.mgc", "Bộ đề MagIDE (*.mgc)")
        if not path:
            return
        path = Path(path)
        if path.suffix.lower() != ".mgc":
            path = Path(str(path) + ".mgc")
        contest = ContestPackage(self.title.text().strip(), self.description.toPlainText(), self.duration.value(), list(self.problems))
        def operation(progress):
            progress("Đang mã hóa và nén bộ đề…")
            return encode_contest(contest, self.core)
        def done(data):
            try:
                atomic_write(path, data)
            except OSError as error:
                self.notice.setText("Không lưu được: " + str(error))
                return
            self.notice.setText(f"Đã lưu {path.name} · {len(data):,} byte sau nén.")
            self.saved.emit(str(path))
        self.run_task(operation, done)

    def accept(self):
        if self.task is not None:
            self.notice.setText("Đang xử lý bộ đề, đợi hoàn tất trước khi mở.")
            return
        super().accept()

    def reject(self):
        if self.task is not None:
            self.notice.setText("Đang xử lý bộ đề, đợi hoàn tất trước khi đóng.")
            return
        super().reject()

    def closeEvent(self, event):
        if self.task is not None:
            event.ignore()
        else:
            super().closeEvent(event)
