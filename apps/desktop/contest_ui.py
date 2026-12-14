"""Contest overview, reader navigation and a builder that preserves problem packages."""
from .ui_config import ui_caption, ui_text, ui_value
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal, QSize, QRectF
from PySide6.QtGui import QColor, QFont, QPen
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialogButtonBox, QFileDialog,
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QPlainTextEdit, QProgressBar, QPushButton, QSpinBox, QSplitter, QStackedWidget,
    QVBoxLayout, QWidget, QStyledItemDelegate, QStyle, QToolButton, QMenu, QSizePolicy)

from .contest_package import ContestPackage, encode_contest, read_problem, _check_problems
from .problem_ui import atomic_write
from .theme_tokens import colors, events
from .icons import icon
from .difficulty import add_star_options, stars_text, matches_stars
from .submission_progress import status_label
from .problem_inspector import ProblemInspector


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
    """One readable row per problem; status stays separate from the title."""
    def sizeHint(self, option, index):
        return QSize(ui_value('contest_ui.ContestCardDelegate.sizeHint.QSize.1.0'), ui_value('contest_ui.ContestCardDelegate.sizeHint.QSize.1.1'))

    def paint(self, painter, option, index):
        data = index.data(Qt.ItemDataRole.UserRole)
        if not data:
            return
        palette = colors()
        rect = option.rect.adjusted(0, 0, -1, -1)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        painter.save()
        painter.setClipRect(option.rect)
        painter.fillRect(rect, QColor(palette['selection'] if selected else palette['surface'] if hovered else palette['bg']))
        painter.setPen(QColor(palette['line']))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        font = QFont(option.font)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(palette['accent']))
        painter.drawText(QRectF(rect.x()+10,rect.y(),38,rect.height()),Qt.AlignmentFlag.AlignCenter,data['letter'])
        painter.setPen(QColor(palette['text']))
        width = max(20, rect.width()-168)
        painter.drawText(rect.x()+60,rect.y()+29,option.fontMetrics.elidedText(data['title'],Qt.TextElideMode.ElideRight,width))
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(QColor(palette['muted']))
        detail = data['meta'].split(' · ')[0] + ' · ' + data['stars'] + ' · ' + data['limits']
        painter.drawText(rect.x()+60,rect.y()+53,option.fontMetrics.elidedText(detail,Qt.TextElideMode.ElideRight,max(20,rect.width()-78)))
        status = data['status']
        painter.setPen(QColor(palette['success'] if status=='AC' else palette['muted'] if status=='Chưa nộp' else palette['warning']))
        painter.drawText(QRectF(rect.right()-101,rect.y()+12,90,24),Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter,status)
        painter.restore()


class ContestReader(QWidget):
    problem_requested = Signal(int)
    edit_requested = Signal()
    export_requested = Signal()
    open_requested = Signal()

    def __init__(self, reader, parent=None):
        super().__init__(parent)
        self.reader = reader
        self.contest = None
        self.current = -1
        self.results = {}
        self.can_navigate = True
        layout = QVBoxLayout(self)
        layout.setContentsMargins(ui_value('contest_ui.ContestReader.__init__.setContentsMargins.1.0'),ui_value('contest_ui.ContestReader.__init__.setContentsMargins.1.1'),ui_value('contest_ui.ContestReader.__init__.setContentsMargins.1.2'),ui_value('contest_ui.ContestReader.__init__.setContentsMargins.1.3'))
        layout.setSpacing(ui_value('contest_ui.ContestReader.__init__.setSpacing.1.0'))
        self.opening_notice = QLabel()
        self.opening_notice.setTextFormat(Qt.TextFormat.PlainText)
        self.opening_notice.setObjectName('problemMessage')
        self.opening_notice.setWordWrap(True)
        self.opening_notice.hide()
        layout.addWidget(self.opening_notice)
        self.header = QWidget()
        self.header.setObjectName('contestReaderHeader')
        header = QVBoxLayout(self.header)
        header.setContentsMargins(ui_value('contest_ui.ContestReader.__init__.setContentsMargins.2.0'),ui_value('contest_ui.ContestReader.__init__.setContentsMargins.2.1'),ui_value('contest_ui.ContestReader.__init__.setContentsMargins.2.2'),ui_value('contest_ui.ContestReader.__init__.setContentsMargins.2.3'))
        header.setSpacing(ui_value('contest_ui.ContestReader.__init__.setSpacing.2.0'))
        top = QHBoxLayout()
        self.overview_button = QPushButton(ui_text(ui_value('contest_ui.ContestReader.__init__.QPushButton.1.0')))
        self.overview_button.setIcon(icon('back'))
        self.overview_button.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        top.addWidget(self.overview_button)
        self.title = QLabel()
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setObjectName('contestReaderTitle')
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        top.addWidget(self.title,1)
        self.options = QToolButton()
        self.options.setIcon(icon('more'))
        self.options.setToolTip(ui_text(ui_value('contest_ui.ContestReader.__init__.setToolTip.1.0')))
        self.options.setAccessibleName(ui_text(ui_value('contest_ui.ContestReader.__init__.setAccessibleName.1.0')))
        self.options.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(ui_text(self.options))
        self.open_action = menu.addAction(ui_text(ui_value('contest_ui.ContestReader.__init__.addAction.1.0')),ui_text(lambda checked=False:self.open_requested.emit()))
        menu.addSeparator()
        self.edit_button = menu.addAction(ui_text(ui_value('contest_ui.ContestReader.__init__.addAction.2.0')),ui_text(lambda checked=False:self.edit_requested.emit()))
        self.export_button = menu.addAction(ui_text(ui_value('contest_ui.ContestReader.__init__.addAction.3.0')),ui_text(lambda checked=False:self.export_requested.emit()))
        self.options.setMenu(menu)
        top.addWidget(self.options)
        header.addLayout(top)
        self.navigation = QWidget()
        row = QHBoxLayout(self.navigation)
        row.setContentsMargins(ui_value('contest_ui.ContestReader.__init__.setContentsMargins.3.0'),ui_value('contest_ui.ContestReader.__init__.setContentsMargins.3.1'),ui_value('contest_ui.ContestReader.__init__.setContentsMargins.3.2'),ui_value('contest_ui.ContestReader.__init__.setContentsMargins.3.3'))
        row.setSpacing(ui_value('contest_ui.ContestReader.__init__.setSpacing.3.0'))
        self.problem_choice = QComboBox()
        self.problem_choice.setMinimumWidth(ui_value('contest_ui.ContestReader.__init__.setMinimumWidth.1.0'))
        self.problem_choice.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.problem_choice.setAccessibleName(ui_text(ui_value('contest_ui.ContestReader.__init__.setAccessibleName.2.0')))
        self.problem_choice.activated.connect(self.request)
        row.addWidget(self.problem_choice,1)
        self.previous = QPushButton()
        self.previous.setIcon(icon('back'))
        self.previous.setToolTip(ui_text(ui_value('contest_ui.ContestReader.__init__.setToolTip.2.0')))
        self.previous.setAccessibleName(ui_text(ui_value('contest_ui.ContestReader.__init__.setAccessibleName.3.0')))
        self.previous.setFixedWidth(ui_value('contest_ui.ContestReader.__init__.setFixedWidth.1.0'))
        self.previous.clicked.connect(lambda: self.request(self.current-1))
        row.addWidget(self.previous)
        self.next = QPushButton()
        self.next.setIcon(icon('forward'))
        self.next.setToolTip(ui_text(ui_value('contest_ui.ContestReader.__init__.setToolTip.3.0')))
        self.next.setAccessibleName(ui_text(ui_value('contest_ui.ContestReader.__init__.setAccessibleName.4.0')))
        self.next.setFixedWidth(ui_value('contest_ui.ContestReader.__init__.setFixedWidth.2.0'))
        self.next.clicked.connect(lambda: self.request(self.current+1))
        row.addWidget(self.next)
        top.insertWidget(1,self.navigation,1)
        self.caption = QLabel()
        self.caption.setObjectName('readerCaption')
        self.caption.setWordWrap(True)
        header.addWidget(self.caption)
        self.progress = QProgressBar()
        self.progress.setFixedHeight(ui_value('contest_ui.ContestReader.__init__.setFixedHeight.1.0'))
        self.progress.setTextVisible(False)
        header.addWidget(self.progress)
        layout.addWidget(self.header)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack,1)
        overview = QWidget()
        overview.setObjectName('contestOverview')
        page = QVBoxLayout(overview)
        page.setContentsMargins(ui_value('contest_ui.ContestReader.__init__.setContentsMargins.4.0'),ui_value('contest_ui.ContestReader.__init__.setContentsMargins.4.1'),ui_value('contest_ui.ContestReader.__init__.setContentsMargins.4.2'),ui_value('contest_ui.ContestReader.__init__.setContentsMargins.4.3'))
        page.setSpacing(ui_value('contest_ui.ContestReader.__init__.setSpacing.4.0'))
        self.description = QLabel()
        self.description.setTextFormat(Qt.TextFormat.PlainText)
        self.description.setWordWrap(True)
        self.description.setObjectName('readerCaption')
        self.description.setMaximumHeight(ui_value('contest_ui.ContestReader.__init__.setMaximumHeight.1.0'))
        page.addWidget(self.description)
        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(ui_text(ui_value('contest_ui.ContestReader.__init__.setPlaceholderText.1.0')))
        self.search.setAccessibleName(ui_text(ui_value('contest_ui.ContestReader.__init__.setAccessibleName.5.0')))
        self.search.textChanged.connect(self.filter)
        filters.addWidget(self.search,1)
        self.star_filter = QComboBox()
        self.star_filter.setAccessibleName(ui_text(ui_value('contest_ui.ContestReader.__init__.setAccessibleName.6.0')))
        add_star_options(self.star_filter,filtering=True)
        self.star_filter.currentIndexChanged.connect(lambda *_:self.filter(self.search.text()))
        self.star_filter.setMaximumWidth(ui_value('contest_ui.ContestReader.__init__.setMaximumWidth.1.0'))
        self.star_filter.setMinimumContentsLength(10)
        self.star_filter.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        filters.addWidget(self.star_filter)
        page.addLayout(filters)
        self.cards = QListWidget()
        self.cards.setObjectName('contestProblemList')
        self.cards.setUniformItemSizes(True)
        self.cards.setMouseTracking(True)
        self.cards.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.cards.setItemDelegate(ContestCardDelegate(self.cards))
        self.cards.setAccessibleName(ui_text(ui_value('contest_ui.ContestReader.__init__.setAccessibleName.7.0')))
        self.cards.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.cards.itemClicked.connect(lambda item:self.request(self.cards.row(item)))
        self.cards.itemActivated.connect(lambda item:self.request(self.cards.row(item)))
        page.addWidget(self.cards,1)
        self.empty = QLabel(ui_text(ui_value('contest_ui.ContestReader.__init__.QLabel.5.0')))
        self.empty.setWordWrap(True)
        self.empty.setObjectName('readerCaption')
        page.addWidget(self.empty)
        self.stack.addWidget(overview)
        self.stack.addWidget(reader)
        loading = QWidget()
        loading_layout = QVBoxLayout(loading)
        loading_layout.setContentsMargins(ui_value('contest_ui.ContestReader.__init__.setContentsMargins.5.0'),ui_value('contest_ui.ContestReader.__init__.setContentsMargins.5.1'),ui_value('contest_ui.ContestReader.__init__.setContentsMargins.5.2'),ui_value('contest_ui.ContestReader.__init__.setContentsMargins.5.3'))
        loading_layout.addStretch()
        loading_title = QLabel(ui_text(ui_value('contest_ui.ContestReader.__init__.QLabel.6.0')))
        loading_title.setObjectName('dialogHeading')
        loading_layout.addWidget(loading_title)
        self.loading_message = QLabel(ui_text(ui_value('contest_ui.ContestReader.__init__.QLabel.7.0')))
        self.loading_message.setTextFormat(Qt.TextFormat.PlainText)
        self.loading_message.setWordWrap(True)
        self.loading_message.setObjectName('readerCaption')
        loading_layout.addWidget(self.loading_message)
        loading_bar = QProgressBar()
        loading_bar.setRange(0,0)
        loading_bar.setTextVisible(False)
        loading_bar.setMaximumHeight(ui_value('contest_ui.ContestReader.__init__.setMaximumHeight.2.0'))
        loading_layout.addWidget(loading_bar)
        loading_layout.addStretch()
        self.stack.addWidget(loading)
        self.stack.currentChanged.connect(self.sync_navigation)
        events.changed.connect(self.refresh)
        self.clear()

    def show_loading(self):
        self._previous_page = self.stack.currentIndex()
        self.opening_notice.hide()
        self.header.hide()
        self.loading_message.setText(ui_caption(self.loading_message, ui_value('contest_ui.ContestReader.show_loading.setText.1.0')))
        self.stack.setCurrentIndex(2)

    def fail_loading(self, message):
        self.stack.setCurrentIndex(getattr(self,'_previous_page',1))
        self.header.setVisible(self.contest is not None)
        self.opening_notice.setText(ui_caption(self.opening_notice, 'Không mở được bộ đề: '+message))
        self.opening_notice.show()

    def sync_navigation(self, *_):
        reading = self.stack.currentIndex()==1 and self.contest is not None
        self.navigation.setVisible(reading)
        self.overview_button.setVisible(reading)
        self.title.setVisible(not reading)
        self.caption.setVisible(not reading)
        self.progress.setVisible(not reading)

    def set_reader_context(self, active):
        self.reader.setProperty('contestContext',active)
        button = getattr(self.reader,'open_button',None)
        if button is not None:
            button.setVisible(not active and not self.reader.property('previewOnly'))

    def clear(self):
        self.set_reader_context(False)
        self.contest = None
        self.header.hide()
        self.opening_notice.hide()
        self.stack.setCurrentIndex(1)
        self.sync_navigation()

    def load(self, contest, progress=None):
        self.set_reader_context(True)
        self.contest = contest
        self.opening_notice.hide()
        self.current = -1
        self.results = {i: progress[p.info['progress_key']] for i, p in enumerate(contest.problems)
                        if progress and p.info.get('progress_key') in progress
                        and progress[p.info['progress_key']]['attempts']}
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.star_filter.blockSignals(True)
        self.star_filter.setCurrentIndex(0)
        self.star_filter.blockSignals(False)
        self.cards.clear()
        self.problem_choice.clear()
        self.title.setText(ui_caption(self.title, contest.title))
        self.title.setToolTip(ui_text(contest.title))
        self.overview_button.setToolTip(ui_text("Danh sách bài · "+contest.title))
        self.description.setText(ui_caption(self.description, contest.description or 'Chọn một bài để đọc đề và bắt đầu luyện tập.'))
        self.description.setToolTip(ui_text(contest.description))
        self.header.show()
        for problem in contest.problems:
            self.cards.addItem(QListWidgetItem())
            self.problem_choice.addItem('')
        self.refresh()
        self.stack.setCurrentIndex(0)
        self.sync_navigation()

    def refresh(self, *_):
        if self.contest is None:
            return
        solved = sum(result.get('verdict')=='AC' for result in self.results.values())
        total = len(self.contest.problems)
        duration = f' · {self.contest.duration_minutes} phút' if self.contest.duration_minutes else ''
        self.caption.setText(ui_caption(self.caption, f'{total} bài{duration} · Đã hoàn thành {solved}/{total}'))
        self.progress.setRange(0,total)
        self.progress.setValue(solved)
        self.progress.setToolTip(ui_text(f'{solved}/{total} bài đã đạt AC'))
        for index,problem in enumerate(self.contest.problems):
            info = problem.info
            result = self.results.get(index,{})
            status = status_label(result.get('verdict') or ('system_error' if result else 'Chưa nộp'))
            limits = info['limits']
            title = f"{letter(index)} · {info['title']}"
            rating = f"{info['difficulty_stars']} sao" if info.get('difficulty_stars') is not None else 'Chưa xếp sao'
            data = dict(letter=letter(index),title=info['title'],stars=rating,meta=info['id'],
                        limits=f"{limits['wall_ms']/1000:g} giây · {limits['memory_mib']} MiB",status=status)
            item = self.cards.item(index)
            item.setText(ui_caption(item, title+'\n'+rating+' · '+status))
            item.setData(Qt.ItemDataRole.UserRole,data)
            history = (f"\nĐã nộp {result['attempts']} lần · Gần nhất: {status_label(result['last_verdict'])}"
                       if result.get('attempts') else '')
            item.setToolTip(ui_text(title+'\n'+info['id']+' · '+rating+' · '+status+history))
            self.problem_choice.setItemText(index,title)
            self.problem_choice.setItemData(index,status,Qt.ItemDataRole.ToolTipRole)
        self.cards.viewport().update()
        self.set_busy(not self.can_navigate)
        self.filter(self.search.text())

    def filter(self,text):
        if self.contest is None:
            return
        count = 0
        for index,problem in enumerate(self.contest.problems):
            match = text.strip().casefold() in (letter(index)+' '+problem.info['title']+' '+problem.info['id']).casefold()
            match = match and matches_stars(problem.info.get('difficulty_stars'),self.star_filter.currentData())
            self.cards.item(index).setHidden(not match)
            count += match
        self.empty.setVisible(count==0)
        self.cards.setVisible(count>0)

    def set_busy(self,busy):
        self.can_navigate = not busy
        self.cards.setEnabled(not busy)
        self.open_action.setEnabled(not busy)
        self.problem_choice.setEnabled(not busy)
        self.edit_button.setEnabled(not busy)
        self.export_button.setEnabled(not busy and self.current>=0)
        total = len(self.contest.problems) if self.contest else 0
        self.previous.setEnabled(not busy and self.current>0)
        self.next.setEnabled(not busy and 0<=self.current<total-1)

    def request(self,index):
        if self.contest and self.can_navigate and 0<=index<len(self.contest.problems):
            self.problem_requested.emit(index)
            if self.current >= 0 and self.current != index:
                self.problem_choice.setCurrentIndex(self.current)

    def show_problem(self,index):
        self.current = index
        self.problem_choice.setCurrentIndex(index)
        self.cards.setCurrentRow(index)
        self.stack.setCurrentIndex(1)
        self.set_busy(not self.can_navigate)

    def record_result(self,result):
        if self.contest and self.current>=0:
            if 'attempts' in result or self.results.get(self.current,{}).get('verdict')!='AC':
                self.results[self.current] = dict(result)
            self.refresh()


class ContestBuilderDialog(QDialog):
    saved = Signal(str)

    def __init__(self, core, parent=None, contest=None):
        super().__init__(parent)
        self.setWindowTitle(ui_text(ui_value('contest_ui.ContestBuilderDialog.__init__.setWindowTitle.1.0')))
        self.resize(ui_value('contest_ui.ContestBuilderDialog.__init__.resize.1.0'), ui_value('contest_ui.ContestBuilderDialog.__init__.resize.1.1'))
        self.core = core
        self.problems = list(contest.problems) if contest else []
        self.task = None
        layout = QVBoxLayout(self)
        heading = QLabel(ui_text(ui_value('contest_ui.ContestBuilderDialog.__init__.QLabel.1.0')))
        heading.setObjectName("dialogHeading")
        layout.addWidget(heading)
        note = QLabel(ui_text(ui_value('contest_ui.ContestBuilderDialog.__init__.QLabel.2.0')))
        note.setWordWrap(True)
        layout.addWidget(note)
        form = QFormLayout()
        self.title = QLineEdit(contest.title if contest else "")
        self.title.setMaxLength(512)
        self.title.setPlaceholderText(ui_text(ui_value('contest_ui.ContestBuilderDialog.__init__.setPlaceholderText.1.0')))
        form.addRow(ui_text(ui_value('contest_ui.ContestBuilderDialog.__init__.addRow.1.0')), ui_text(self.title))
        self.description = QPlainTextEdit(contest.description if contest else "")
        self.description.setMaximumHeight(ui_value('contest_ui.ContestBuilderDialog.__init__.setMaximumHeight.1.0'))
        form.addRow(ui_text(ui_value('contest_ui.ContestBuilderDialog.__init__.addRow.2.0')), ui_text(self.description))
        self.duration = QSpinBox()
        self.duration.setRange(0, 10080)
        self.duration.setSpecialValueText("Không đặt")
        self.duration.setSuffix(" phút")
        self.duration.setValue(contest.duration_minutes if contest else 0)
        form.addRow(ui_text(ui_value('contest_ui.ContestBuilderDialog.__init__.addRow.3.0')), ui_text(self.duration))
        layout.addLayout(form)
        self.list = QListWidget()
        self.list.setSpacing(ui_value('contest_ui.ContestBuilderDialog.__init__.setSpacing.1.0'))
        layout.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.add_button = QPushButton(ui_text(ui_value('contest_ui.ContestBuilderDialog.__init__.QPushButton.1.0')))
        self.add_button.clicked.connect(self.choose_files)
        row.addWidget(self.add_button)
        self.remove_button = QPushButton(ui_text(ui_value('contest_ui.ContestBuilderDialog.__init__.QPushButton.2.0')))
        self.remove_button.clicked.connect(self.remove)
        row.addWidget(self.remove_button)
        self.up_button = QPushButton(ui_text(ui_value('contest_ui.ContestBuilderDialog.__init__.QPushButton.3.0')))
        self.up_button.clicked.connect(lambda: self.move(-1))
        row.addWidget(self.up_button)
        self.down_button = QPushButton(ui_text(ui_value('contest_ui.ContestBuilderDialog.__init__.QPushButton.4.0')))
        self.down_button.clicked.connect(lambda: self.move(1))
        row.addWidget(self.down_button)
        row.addStretch()
        layout.addLayout(row)
        self.notice = QLabel()
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(ui_value('contest_ui.ContestBuilderDialog.__init__.setText.1.0'))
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
        self.notice.setText(ui_caption(self.notice, f"{len(self.problems)} bài · {total:,} byte trước nén. Thứ tự trong danh sách là thứ tự A, B, C…"))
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
        task.failed.connect(lambda message: self.notice.setText(ui_caption(self.notice, "Không thực hiện được: " + message)))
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
            with ProblemInspector(self.core) as inspector:
                for index, path in enumerate(paths):
                    progress(f"Đang thêm bài {index + 1}/{len(paths)}…")
                    added.append(read_problem(path, self.core, inspector=inspector))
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
            self.notice.setText(ui_caption(self.notice, ui_value('contest_ui.ContestBuilderDialog.save.setText.1.0')))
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
                self.notice.setText(ui_caption(self.notice, "Không lưu được: " + str(error)))
                return
            self.notice.setText(ui_caption(self.notice, f"Đã lưu {path.name} · {len(data):,} byte sau nén."))
            self.saved.emit(str(path))
        self.run_task(operation, done)

    def accept(self):
        if self.task is not None:
            self.notice.setText(ui_caption(self.notice, ui_value('contest_ui.ContestBuilderDialog.accept.setText.1.0')))
            return
        super().accept()

    def reject(self):
        if self.task is not None:
            self.notice.setText(ui_caption(self.notice, ui_value('contest_ui.ContestBuilderDialog.reject.setText.1.0')))
            return
        super().reject()

    def closeEvent(self, event):
        if self.task is not None:
            event.ignore()
        else:
            super().closeEvent(event)
