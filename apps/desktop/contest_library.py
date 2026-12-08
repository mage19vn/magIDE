"""Curated offline contests bundled with the app; packages load only when selected."""
import json
from pathlib import Path
import re
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QLabel, QLineEdit,
                              QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from .difficulty import add_star_options, matches_stars, stars_text, validate_stars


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
    def __init__(self, parent=None, root=None):
        super().__init__(parent)
        self.setWindowTitle("Thư viện đề và contest")
        self.resize(850,620)
        self.selected_path = None
        self.contests, self.errors = read_catalog(root)
        layout=QVBoxLayout(self)
        title=QLabel("Đề có sẵn trong ứng dụng")
        title.setObjectName("dialogHeading")
        layout.addWidget(title)
        caption=QLabel("Chọn một đề để đọc và làm bài offline. Không cần tải đề từ Internet.")
        caption.setWordWrap(True)
        caption.setObjectName("readerCaption")
        layout.addWidget(caption)
        self.search=QLineEdit()
        self.search.setPlaceholderText("Tìm theo tên contest, mã hoặc tên bài…")
        self.search.setAccessibleName("Tìm đề trong thư viện")
        layout.addWidget(self.search)
        self.star_filter=QComboBox()
        add_star_options(self.star_filter, filtering=True)
        self.star_filter.currentIndexChanged.connect(lambda *_:self.filter(self.search.text()))
        layout.addWidget(self.star_filter)
        self.tree=QTreeWidget()
        self.tree.setHeaderLabels(["Contest / Bài toán", "Mã bài", "Độ khó"])
        self.tree.setRootIsDecorated(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tree.setColumnWidth(0,440)
        layout.addWidget(self.tree,1)
        for contest in self.contests:
            group=QTreeWidgetItem(self.tree,[f"{contest['title']} ({len(contest['problems'])} đề)", ""])
            group.setData(0,Qt.ItemDataRole.UserRole,contest)
            group.setExpanded(True)
            for problem in contest["problems"]:
                child=QTreeWidgetItem(group,[problem["title"],problem["id"],stars_text(problem.get("difficulty_stars"))])
                child.setData(0,Qt.ItemDataRole.UserRole,problem["path"])
                child.setToolTip(0,contest["description"])
                child.setData(2,Qt.ItemDataRole.UserRole,problem.get("difficulty_stars"))
        self.summary=QLabel()
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        self.summary.setWordWrap(True)
        self.summary.setObjectName("readerCaption")
        layout.addWidget(self.summary)
        self.notice=QLabel()
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.notice.setWordWrap(True)
        self.notice.setText("Một số contest chưa đọc được. " + " | ".join(self.errors) if self.errors else "")
        self.notice.setVisible(bool(self.errors))
        layout.addWidget(self.notice)
        actions=QHBoxLayout()
        actions.addStretch()
        close=QPushButton("Đóng")
        close.clicked.connect(self.reject)
        actions.addWidget(close)
        self.open_button=QPushButton("Mở đề")
        self.open_button.setObjectName("primaryButton")
        self.open_button.setEnabled(False)
        self.open_button.clicked.connect(self.choose)
        actions.addWidget(self.open_button)
        layout.addLayout(actions)
        self.search.textChanged.connect(self.filter)
        self.tree.currentItemChanged.connect(self.selection_changed)
        self.tree.itemDoubleClicked.connect(lambda *_:self.choose())
        self.filter("")

    def filter(self, text):
        query=text.strip().casefold()
        visible=0
        for index in range(self.tree.topLevelItemCount()):
            group=self.tree.topLevelItem(index)
            contest=group.data(0,Qt.ItemDataRole.UserRole)
            count=0
            for row in range(group.childCount()):
                child=group.child(row)
                matches=query in (contest["title"]+" "+contest["id"]+" "+child.text(0)+" "+child.text(1)).casefold()
                matches=matches and matches_stars(child.data(2,Qt.ItemDataRole.UserRole),self.star_filter.currentData())
                child.setHidden(not matches)
                count+=int(matches)
            group.setHidden(count==0)
            visible+=count
        self.summary.setText(f"{len(self.contests)} contest · {visible} đề" if visible else "Không tìm thấy đề phù hợp." if self.contests else "Bản cài đặt này chưa có đề đi kèm.")
        self.selection_changed()

    def selection_changed(self, *_):
        item=self.tree.currentItem()
        enabled = item is not None and not item.isHidden()
        group = enabled and item.parent() is None
        if group:
            enabled = bool(item.data(0,Qt.ItemDataRole.UserRole).get("package"))
        elif enabled:
            enabled = not item.parent().isHidden()
        self.open_button.setEnabled(enabled)
        self.open_button.setText("Mở bộ đề" if group else "Mở đề")

    def choose(self):
        if not self.open_button.isEnabled():
            return
        item=self.tree.currentItem()
        data=item.data(0,Qt.ItemDataRole.UserRole)
        self.selected_path=data["package"] if item.parent() is None else data
        self.accept()
