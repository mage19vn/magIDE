"""Curated offline contests bundled with the app; packages load only when selected."""
from .ui_config import ui_caption, ui_text, ui_value
import json
from pathlib import Path
import re
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QLabel, QLineEdit,
                              QPushButton, QFileDialog, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QSplitter, QWidget, QSizePolicy, QHeaderView)

from .icons import icon
from .difficulty import add_star_options, matches_stars, validate_stars


from .window_controls import AppDialog as QDialog


def library_root():
    root = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
    return root / "examples" / "contests"


def read_catalog(root=None):
    root = Path(root) if root is not None else library_root()
    contests, errors = [], []
    if not root.is_dir():
        return contests, errors
    for manifest in sorted(root.glob("*/contest.json")):
        if manifest.parent.name.startswith("."):
            continue
        try:
            with manifest.open("rb") as file:
                data = file.read(256 * 1024 + 1)
            if len(data) > 256 * 1024:
                raise ValueError("manifest exceeds 256 KiB")
            value = json.loads(data)
            if value.get("format") != "magide.contest" or value.get("schema_version") != 1:
                raise ValueError("unsupported contest format")
            if not isinstance(value.get("id"), str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",value["id"]):
                raise ValueError("invalid contest id")
            if not isinstance(value.get("title"), str) or not value["title"].strip():
                raise ValueError("missing contest title")
            entries = value.get("problems")
            if not isinstance(entries,list) or not 1 <= len(entries) <= 500:
                raise ValueError("contest needs 1..500 problems")
            directory = manifest.parent.resolve()
            if not directory.is_relative_to(root.resolve()):
                raise ValueError("contest directory is outside the library")
            problems, seen = [], set()
            for entry in entries:
                if not isinstance(entry,dict) or not all(isinstance(entry.get(key),str) and entry[key].strip() for key in ("id","title","file")):
                    raise ValueError("invalid problem entry")
                path = (directory / entry["file"]).resolve()
                if not path.is_relative_to(directory) or not path.is_file() or path.suffix.lower() not in (".mgj", ".json"):
                    raise ValueError("missing problem or file outside contest directory")
                if entry["id"].casefold() in seen:
                    raise ValueError("duplicate problem id")
                seen.add(entry["id"].casefold())
                problems.append(dict(id=entry["id"], title=entry["title"], path=path, difficulty_stars=validate_stars(entry.get("difficulty_stars"))))
            description = value.get("description", "")
            if not isinstance(description,str):
                raise ValueError("invalid description")
            package = None
            if value.get("package") is not None:
                if not isinstance(value["package"], str):
                    raise ValueError("invalid contest package")
                package = (directory / value["package"]).resolve()
                if not package.is_relative_to(directory) or package.suffix.lower() != ".mgc" or not package.is_file():
                    raise ValueError("missing contest package or path outside directory")
            contests.append(dict(id=value["id"], title=value["title"], description=description, problems=problems, package=package))
        except (OSError, ValueError, TypeError, AttributeError, RecursionError) as error:
            errors.append(f"{manifest.parent.name}: {error}")
    return contests, errors


class ContestLibraryDialog(QDialog):
    """Choose a collection first, then one problem or the complete contest."""
    def __init__(self, parent=None, root=None):
        super().__init__(parent)
        self.setWindowTitle(ui_text(ui_value('contest_library.ContestLibraryDialog.__init__.setWindowTitle.1.0')))
        self.resize(ui_value('contest_library.ContestLibraryDialog.__init__.resize.1.0'), ui_value('contest_library.ContestLibraryDialog.__init__.resize.1.1'))
        self.selected_path = None
        self.contests, self.errors = read_catalog(root)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(ui_value('contest_library.ContestLibraryDialog.__init__.setContentsMargins.1.0'), ui_value('contest_library.ContestLibraryDialog.__init__.setContentsMargins.1.1'), ui_value('contest_library.ContestLibraryDialog.__init__.setContentsMargins.1.2'), ui_value('contest_library.ContestLibraryDialog.__init__.setContentsMargins.1.3'))
        layout.setSpacing(ui_value('contest_library.ContestLibraryDialog.__init__.setSpacing.1.0'))
        title = QLabel(ui_text(ui_value('contest_library.ContestLibraryDialog.__init__.QLabel.1.0')))
        title.setObjectName('dialogHeading')
        layout.addWidget(title)
        caption = QLabel(ui_text(ui_value('contest_library.ContestLibraryDialog.__init__.QLabel.2.0')))
        caption.setObjectName('readerCaption')
        layout.addWidget(caption)
        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(ui_text(ui_value('contest_library.ContestLibraryDialog.__init__.setPlaceholderText.1.0')))
        self.search.setAccessibleName(ui_text(ui_value('contest_library.ContestLibraryDialog.__init__.setAccessibleName.1.0')))
        filters.addWidget(self.search, 1)
        self.star_filter = QComboBox()
        self.star_filter.setAccessibleName(ui_text(ui_value('contest_library.ContestLibraryDialog.__init__.setAccessibleName.2.0')))
        add_star_options(self.star_filter, filtering=True)
        self.star_filter.setMaximumWidth(ui_value('contest_library.ContestLibraryDialog.__init__.setMaximumWidth.1.0'))
        self.star_filter.setMinimumContentsLength(10)
        self.star_filter.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        filters.addWidget(self.star_filter)
        layout.addLayout(filters)
        self.summary = QLabel()
        self.summary.setObjectName('readerCaption')
        layout.addWidget(self.summary)
        self.split = QSplitter()
        self.tree = QTreeWidget()
        self.tree.setObjectName('libraryTree')
        self.tree.setHeaderLabels(ui_value('contest_library.ContestLibraryDialog.__init__.setHeaderLabels.1.0'))
        self.tree.setAccessibleName(ui_text(ui_value('contest_library.ContestLibraryDialog.__init__.setAccessibleName.3.0')))
        self.tree.setRootIsDecorated(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tree.setColumnWidth(ui_value('contest_library.ContestLibraryDialog.__init__.setColumnWidth.1.0'), ui_value('contest_library.ContestLibraryDialog.__init__.setColumnWidth.1.1'))
        self.tree.header().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1,QHeaderView.ResizeMode.ResizeToContents)
        self.tree.header().setSectionResizeMode(2,QHeaderView.ResizeMode.ResizeToContents)
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(False)
        self.split.addWidget(self.tree)
        self.preview_panel = QWidget()
        self.preview_panel.setObjectName('libraryPreview')
        preview = QVBoxLayout(self.preview_panel)
        preview.setContentsMargins(ui_value('contest_library.ContestLibraryDialog.__init__.setContentsMargins.2.0'), ui_value('contest_library.ContestLibraryDialog.__init__.setContentsMargins.2.1'), ui_value('contest_library.ContestLibraryDialog.__init__.setContentsMargins.2.2'), ui_value('contest_library.ContestLibraryDialog.__init__.setContentsMargins.2.3'))
        preview.setSpacing(ui_value('contest_library.ContestLibraryDialog.__init__.setSpacing.2.0'))
        self.preview_kind = QLabel(ui_text(ui_value('contest_library.ContestLibraryDialog.__init__.QLabel.4.0')))
        self.preview_kind.setObjectName('readerCaption')
        preview.addWidget(self.preview_kind)
        self.preview_title = QLabel(ui_text(ui_value('contest_library.ContestLibraryDialog.__init__.QLabel.5.0')))
        self.preview_title.setTextFormat(Qt.TextFormat.PlainText)
        self.preview_title.setObjectName('libraryPreviewTitle')
        self.preview_title.setWordWrap(True)
        preview.addWidget(self.preview_title)
        self.preview_description = QLabel(ui_text(ui_value('contest_library.ContestLibraryDialog.__init__.QLabel.6.0')))
        self.preview_description.setTextFormat(Qt.TextFormat.PlainText)
        self.preview_description.setWordWrap(True)
        self.preview_description.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.preview_description.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        preview.addWidget(self.preview_description, 1)
        self.preview_hint = QLabel()
        self.preview_hint.setTextFormat(Qt.TextFormat.PlainText)
        self.preview_hint.setObjectName('readerCaption')
        self.preview_hint.setWordWrap(True)
        preview.addWidget(self.preview_hint)
        self.split.addWidget(self.preview_panel)
        self.split.setStretchFactor(0, 3)
        self.split.setStretchFactor(1, 2)
        self.split.setSizes(ui_value('contest_library.ContestLibraryDialog.__init__.setSizes.1.0'))
        layout.addWidget(self.split, 1)
        for contest in self.contests:
            group = QTreeWidgetItem(self.tree, [contest['title'], f"{len(contest['problems'])} bài", ''])
            group.setData(0, Qt.ItemDataRole.UserRole, contest)
            group.setExpanded(False)
            for problem in contest['problems']:
                child = QTreeWidgetItem(group, [problem['title'], problem['id'], f"{problem['difficulty_stars']} sao" if problem.get('difficulty_stars') is not None else 'Chưa xếp sao'])
                child.setData(0, Qt.ItemDataRole.UserRole, problem['path'])
                child.setData(2, Qt.ItemDataRole.UserRole, problem.get('difficulty_stars'))
                child.setToolTip(ui_text(0), ui_text(problem['title']))
        self.notice = QLabel(ui_text('Một số bộ đề chưa đọc được. ' + ' | '.join(self.errors) if self.errors else ''))
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.notice.setWordWrap(True)
        self.notice.setObjectName('problemMessage')
        self.notice.setVisible(bool(self.errors))
        layout.addWidget(self.notice)
        actions = QHBoxLayout()
        self.file_button = QPushButton(ui_text(ui_value('contest_library.ContestLibraryDialog.__init__.QPushButton.1.0')))
        self.file_button.setIcon(icon('folder'))
        self.file_button.clicked.connect(self.choose_file)
        actions.addWidget(self.file_button)
        actions.addStretch()
        close = QPushButton(ui_text(ui_value('contest_library.ContestLibraryDialog.__init__.QPushButton.2.0')))
        close.clicked.connect(self.reject)
        actions.addWidget(close)
        self.open_button = QPushButton(ui_text(ui_value('contest_library.ContestLibraryDialog.__init__.QPushButton.3.0')))
        self.open_button.setObjectName('primaryButton')
        self.open_button.setEnabled(False)
        self.open_button.setDefault(True)
        self.open_button.clicked.connect(self.choose)
        actions.addWidget(self.open_button)
        layout.addLayout(actions)
        self.search.textChanged.connect(self.filter)
        self.star_filter.currentIndexChanged.connect(lambda *_: self.filter(self.search.text()))
        self.tree.currentItemChanged.connect(self.selection_changed)
        self.tree.itemDoubleClicked.connect(lambda *_: self.choose())
        self.tree.itemActivated.connect(lambda *_: self.choose())
        self.filter('')
        for index in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(index)
            if not item.isHidden():
                self.tree.setCurrentItem(item)
                break

    def resizeEvent(self, event):
        super().resizeEvent(event)
        wide = self.width() >= 820
        was_hidden = self.preview_panel.isHidden()
        self.preview_panel.setVisible(wide)
        if wide and was_hidden:
            width = max(1,self.split.width())
            self.split.setSizes([round(width*.6),round(width*.4)])
        elif not wide:
            self.split.setSizes([max(1,self.split.width()),0])

    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Mở bài hoặc bộ đề', '', 'Bài / Bộ đề MagIDE (*.mgc *.mgj *.json)')
        if path:
            self.selected_path = Path(path)
            self.accept()

    def filter(self, text):
        query = text.strip().casefold()
        visible = 0
        groups = 0
        filtering = bool(query) or self.star_filter.currentData() != 'all'
        for index in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(index)
            contest = group.data(0, Qt.ItemDataRole.UserRole)
            count = 0
            for row in range(group.childCount()):
                child = group.child(row)
                matches = query in (contest['title'] + ' ' + contest['id'] + ' ' + child.text(0) + ' ' + child.text(1)).casefold()
                matches = matches and matches_stars(child.data(2, Qt.ItemDataRole.UserRole), self.star_filter.currentData())
                child.setHidden(not matches)
                count += int(matches)
            group.setHidden(count == 0)
            group.setExpanded(filtering)
            visible += count
            groups += count > 0
        self.summary.setText(ui_caption(self.summary, f'{groups} bộ đề · {visible} bài phù hợp' if visible else 'Không có kết quả. Thử tên khác hoặc bỏ lọc độ khó.' if self.contests else 'Chưa có bộ đề đi kèm. Bạn có thể mở tệp từ máy.'))
        if not filtering:
            current = self.tree.currentItem()
            if current is not None and current.parent() is not None:
                self.tree.setCurrentItem(current.parent())
        self.selection_changed()

    def selection_changed(self, *_):
        item = self.tree.currentItem()
        enabled = item is not None and not item.isHidden()
        group = enabled and item.parent() is None
        if group:
            contest = item.data(0, Qt.ItemDataRole.UserRole)
            enabled = True
            complete = bool(contest.get('package'))
            self.preview_kind.setText(ui_caption(self.preview_kind, ui_value('contest_library.ContestLibraryDialog.selection_changed.setText.2.0')))
            self.preview_title.setText(ui_caption(self.preview_title, contest['title']))
            self.preview_description.setText(ui_caption(self.preview_description, contest['description'] or 'Mở toàn bộ để xem danh sách bài và làm bài theo thứ tự bạn chọn.'))
            self.preview_hint.setText(ui_caption(self.preview_hint, f"{len(contest['problems'])} bài · Luyện tập offline" if complete else f"{len(contest['problems'])} bài · Chọn một bài trong danh sách để mở riêng."))
        elif enabled:
            enabled = not item.parent().isHidden()
            self.preview_kind.setText(ui_caption(self.preview_kind, ui_value('contest_library.ContestLibraryDialog.selection_changed.setText.9.0')))
            self.preview_title.setText(ui_caption(self.preview_title, item.text(0)))
            self.preview_description.setText(ui_caption(self.preview_description, item.parent().text(0)))
            self.preview_hint.setText(ui_caption(self.preview_hint, item.text(1) + ' · ' + item.text(2) + '\nMở riêng bài này để đọc đề và luyện tập.'))
        if not enabled and not group:
            self.preview_kind.setText(ui_caption(self.preview_kind, ui_value('contest_library.ContestLibraryDialog.selection_changed.setText.6.0')))
            self.preview_title.setText(ui_caption(self.preview_title, ui_value('contest_library.ContestLibraryDialog.selection_changed.setText.7.0')))
            self.preview_description.setText(ui_caption(self.preview_description, ui_value('contest_library.ContestLibraryDialog.selection_changed.setText.8.0')))
            self.preview_hint.clear()
        self.open_button.setEnabled(enabled)
        self.open_button.setText(ui_caption(self.open_button, ('Mở bộ đề' if complete else 'Xem các bài') if group else 'Mở bài này'))

    def choose(self):
        if not self.open_button.isEnabled():
            return
        item = self.tree.currentItem()
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if item.parent() is None and not data.get('package'):
            item.setExpanded(True)
            for index in range(item.childCount()):
                child = item.child(index)
                if not child.isHidden():
                    self.tree.setCurrentItem(child)
                    break
            return
        self.selected_path = data['package'] if item.parent() is None else data
        self.accept()
