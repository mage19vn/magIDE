"""Model/view test management for teacher drafts."""
from .ui_config import ui_caption, ui_text, ui_value
from copy import deepcopy

from PySide6.QtCore import QAbstractTableModel, QItemSelectionModel, QModelIndex, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFileDialog, QHBoxLayout, QHeaderView,
    QLabel, QMenu, QPushButton, QTableView, QVBoxLayout,
)

from .author_dialogs import TestDialog
from .author_model import import_pairs
from .statement_view import NoticeLabel


from .window_controls import AppDialog as QDialog


class TestTableModel(QAbstractTableModel):
    HEADERS = ["Chọn / Test", "Ví dụ", "Input", "Output", "Trạng thái"]
    selection_requested = Signal(str, bool)

    def __init__(self, owner, parent=None):
        super().__init__(parent)
        self.owner = owner
        self.checked_ids = set()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.owner.draft.tests)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else 5

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.HEADERS[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        test = self.owner.draft.tests[index.row()]
        status = self.owner.draft.status(test)
        if role == Qt.ItemDataRole.CheckStateRole and index.column() == 0:
            return Qt.CheckState.Checked if test["id"] in self.checked_ids else Qt.CheckState.Unchecked
        if role == Qt.ItemDataRole.CheckStateRole and index.column() == 1:
            return Qt.CheckState.Checked if test["visibility"] == "sample" else Qt.CheckState.Unchecked
        if role == Qt.ItemDataRole.ForegroundRole and index.column() == 4:
            return QColor(ui_value('author_tests.color.1') if status == "ready" else ui_value('author_tests.color.2'))
        if role == Qt.ItemDataRole.ToolTipRole:
            return "Chọn test để xóa hoặc tạo Output · " + test["id"] if index.column() == 0 else "Đánh dấu ví dụ cho học sinh; không phải chọn để xóa." if index.column() == 1 else "Output cũ sau khi sửa Input/lời giải hoặc chưa được xác nhận." if status == "stale" else None
        if role == Qt.ItemDataRole.DisplayRole:
            return [test["id"], "", f"{len(test['input'].encode('utf-8'))} B",
                    f"{len(test['answer'].encode('utf-8'))} B" if "answer" in test else "—",
                    {"ready": "Sẵn sàng", "stale": "Cần cập nhật/duyệt", "missing": "Thiếu Output"}[status]][index.column()]
        return None

    def flags(self, index):
        flags = super().flags(index)
        if index.isValid() and index.column() in (0, 1):
            flags |= Qt.ItemFlag.ItemIsUserCheckable
        return flags

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if self.owner.busy or not index.isValid() or index.column() not in (0, 1) or role != Qt.ItemDataRole.CheckStateRole:
            return False
        checked = value == Qt.CheckState.Checked or value == Qt.CheckState.Checked.value
        test = self.owner.draft.tests[index.row()]
        if index.column() == 0:
            self.selection_requested.emit(test["id"], checked)
            return True
        if checked and test["visibility"] != "sample" and sum(t["visibility"] == "sample" for t in self.owner.draft.tests) >= 3:
            self.owner.notify("Đã có 3 ví dụ; bỏ chọn một ví dụ trước khi chọn test khác.")
            return False
        test["visibility"] = "sample" if checked else "private"
        self.owner.mark_modified()
        self.dataChanged.emit(index, index)
        return True

    def refresh(self):
        self.beginResetModel()
        self.endResetModel()


class TestFilter(QSortFilterProxyModel):
    def __init__(self, owner, parent=None):
        super().__init__(parent)
        self.owner = owner
        self.mode = "all"

    def filterAcceptsRow(self, row, parent):
        test = self.owner.draft.tests[row]
        return (self.mode == "all" or self.mode == "sample" and test["visibility"] == "sample"
                or self.mode == self.owner.draft.status(test))


class TestSelectionTable(QTableView):
    """Toggle the selection checkbox without Qt first replacing the row selection."""
    def mousePressEvent(self, event):
        index = self.indexAt(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and index.isValid() and index.column() == 0 and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            checked = index.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Checked
            self.model().setData(index, Qt.CheckState.Unchecked if checked else Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
            self.setFocus(); event.accept(); return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        index = self.indexAt(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and index.isValid() and index.column() == 0:
            event.accept(); return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        index = self.indexAt(event.position().toPoint())
        if index.isValid() and index.column() == 0:
            event.accept(); return
        super().mouseDoubleClickEvent(event)


class TestManager(QDialog):
    allows_autosave = True

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self._busy = owner.busy
        self.setWindowTitle(ui_text("Bộ test · " + owner.draft.document["title"]))
        self.resize(ui_value('author_tests.TestManager.__init__.resize.1.0'), ui_value('author_tests.TestManager.__init__.resize.1.1'))
        layout = QVBoxLayout(self)
        title = QLabel(ui_text(ui_value('author_tests.TestManager.__init__.QLabel.1.0')))
        title.setObjectName("dialogHeading")
        layout.addWidget(title)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        row = QHBoxLayout()
        self.filter = QComboBox()
        for title, key in [("Tất cả test", "all"), ("3 ví dụ cho học sinh", "sample"), ("Thiếu Output", "missing"),
                           ("Output cần cập nhật/duyệt", "stale"), ("Đã sẵn sàng", "ready")]:
            self.filter.addItem(title, key)
        row.addWidget(self.filter)
        for title, callback in [("Thêm thủ công…", self.add_test), ("Nhập file .in/.out…", self.import_files)]:
            button = QPushButton(ui_text(title)); button.clicked.connect(callback); row.addWidget(button)
        self.edit_button = QPushButton(ui_text(ui_value('author_tests.TestManager.__init__.QPushButton.1.0')));self.edit_button.clicked.connect(self.edit_test);row.addWidget(self.edit_button)
        row.addStretch()
        layout.addLayout(row)
        row=QHBoxLayout()
        self.selection_label=QLabel();row.addWidget(self.selection_label,1)
        self.select_all_button=QPushButton(ui_text(ui_value('author_tests.TestManager.__init__.QPushButton.2.0')));self.select_all_button.setToolTip(ui_text(ui_value('author_tests.TestManager.__init__.setToolTip.1.0')))
        self.select_all_button.clicked.connect(self.select_visible);row.addWidget(self.select_all_button)
        self.clear_selection_button=QPushButton(ui_text(ui_value('author_tests.TestManager.__init__.QPushButton.3.0')));self.clear_selection_button.clicked.connect(self.clear_selection);row.addWidget(self.clear_selection_button)
        self.delete_button=QPushButton(ui_text(ui_value('author_tests.TestManager.__init__.QPushButton.4.0')));self.delete_button.setToolTip(ui_text(ui_value('author_tests.TestManager.__init__.setToolTip.2.0')))
        self.delete_button.clicked.connect(self.delete_tests);row.addWidget(self.delete_button)
        layout.addLayout(row)
        self.model = TestTableModel(owner, self)
        self.proxy = TestFilter(owner, self)
        self.proxy.setSourceModel(self.model)
        self.table = TestSelectionTable()
        self.table.setModel(self.proxy)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 5):
            self.table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.table.doubleClicked.connect(lambda _: self.edit_test())
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.test_menu)
        layout.addWidget(self.table, 1)
        self.table.selectionModel().selectionChanged.connect(self.update_selection_state)
        self.model.selection_requested.connect(self.select_test)
        self.delete_shortcut=QShortcut(QKeySequence(Qt.Key.Key_Delete),self.table)
        self.delete_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.delete_shortcut.activated.connect(self.delete_tests)
        self.message = NoticeLabel()
        layout.addWidget(self.message)
        hint = QLabel(ui_text(ui_value('author_tests.TestManager.__init__.QLabel.4.0')))
        hint.setWordWrap(True); layout.addWidget(hint)
        row = QHBoxLayout()
        self.answers_button = QPushButton(ui_text(ui_value('author_tests.TestManager.__init__.QPushButton.5.0')))
        self.answers_button.setObjectName("primaryButton")
        self.answers_button.clicked.connect(self.make_answers)
        row.addWidget(self.answers_button)
        self.raw_button = QPushButton(ui_text(ui_value('author_tests.TestManager.__init__.QPushButton.6.0')))
        self.raw_button.clicked.connect(owner.export_raw_tests)
        row.addWidget(self.raw_button)
        self.stop_button = QPushButton(ui_text(ui_value('author_tests.TestManager.__init__.QPushButton.7.0')))
        self.stop_button.clicked.connect(owner.cancel_requested)
        self.stop_button.setEnabled(False)
        row.addWidget(self.stop_button)
        row.addStretch()
        close = QPushButton(ui_text(ui_value('author_tests.TestManager.__init__.QPushButton.8.0'))); close.clicked.connect(self.reject); row.addWidget(close)
        layout.addLayout(row)
        self.filter.currentIndexChanged.connect(self.change_filter)
        self.refresh()
        self.set_busy(owner.busy)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)

    def change_filter(self):
        self.table.clearSelection()
        self.proxy.mode = self.filter.currentData()
        self.proxy.invalidate()
        self.update_selection_state()

    def selected_ids(self):
        return [test["id"] for test in self.owner.draft.tests if test["id"] in self.model.checked_ids]

    def update_selection_state(self, *_):
        ids=set()
        for index in self.table.selectionModel().selectedRows():
            row=self.proxy.mapToSource(index).row()
            if 0<=row<len(self.owner.draft.tests):ids.add(self.owner.draft.tests[row]["id"])
        if ids!=self.model.checked_ids:
            self.model.checked_ids=ids
            if self.model.rowCount():self.model.dataChanged.emit(self.model.index(0,0),self.model.index(self.model.rowCount()-1,0),[Qt.ItemDataRole.CheckStateRole])
        count=len(ids);visible=self.proxy.rowCount()
        self.selection_label.setText(ui_caption(self.selection_label, f"Đã chọn {count} / {visible} test đang hiển thị"))
        self.delete_button.setText(ui_caption(self.delete_button, f"Xóa {count} test đã chọn" if count else "Xóa test đã chọn"))
        self.delete_button.setEnabled(not self._busy and count>0)
        self.delete_shortcut.setEnabled(not self._busy and count>0)
        self.clear_selection_button.setEnabled(not self._busy and count>0)
        self.select_all_button.setEnabled(not self._busy and visible>count)
        self.edit_button.setEnabled(not self._busy and count==1)

    def select_test(self, identity, checked):
        if self._busy or self.owner.busy:return
        for row,test in enumerate(self.owner.draft.tests):
            if test["id"]==identity:
                index=self.proxy.mapFromSource(self.model.index(row,0))
                if index.isValid():
                    flag=QItemSelectionModel.SelectionFlag.Select if checked else QItemSelectionModel.SelectionFlag.Deselect
                    self.table.selectionModel().select(index,flag|QItemSelectionModel.SelectionFlag.Rows)
                    self.table.selectionModel().setCurrentIndex(index,QItemSelectionModel.SelectionFlag.NoUpdate)
                break

    def select_visible(self):
        if not self._busy and not self.owner.busy:self.table.selectAll()

    def clear_selection(self):
        if not self._busy and not self.owner.busy:self.table.clearSelection()

    def refresh(self):
        selected=set(self.model.checked_ids)
        selection=self.table.selectionModel();selection.blockSignals(True)
        self.model.refresh()
        for row,test in enumerate(self.owner.draft.tests):
            if test["id"] in selected:
                index=self.proxy.mapFromSource(self.model.index(row,0))
                if index.isValid():selection.select(index,QItemSelectionModel.SelectionFlag.Select|QItemSelectionModel.SelectionFlag.Rows)
        selection.blockSignals(False)
        self.update_selection_state()
        draft = self.owner.draft
        samples = sum(t["visibility"] == "sample" for t in draft.tests)
        ready = sum(draft.ready(t) for t in draft.tests)
        self.summary.setText(ui_caption(self.summary, f"{len(draft.tests)} test · {ready} sẵn sàng · {samples}/3 ví dụ học sinh"))

    def add_test(self):
        dialog = TestDialog(parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.owner.add_manual_test(dialog.values())
            self.refresh()

    def edit_test(self):
        ids = self.selected_ids()
        if len(ids)!=1 or self._busy or self.owner.busy:
            return
        test = next(t for t in self.owner.draft.tests if t["id"] == ids[0])
        dialog = TestDialog(test, self, ready=self.owner.draft.ready(test))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.owner.replace_test(dialog.values())
            self.refresh()

    def import_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Chọn các file Input; Output cùng tên được ghép tự động", "", "Input (*.in *.inp *.txt);;Tất cả (*)")
        if paths:
            try:
                tests = import_pairs(paths)
                self.owner.draft.add_tests(tests)
                self.owner.mark_modified()
                self.owner.notify(f"Đã nhập {len(tests)} test. File không có Output được giữ ở trạng thái thiếu.")
                self.refresh()
            except (OSError, ValueError) as error:
                self.message.setText(ui_caption(self.message, str(error)))

    def delete_tests(self):
        if self._busy or self.owner.busy:return
        ids = set(self.selected_ids())
        if ids:
            self.owner.draft.document["tests"] = [t for t in self.owner.draft.tests if t["id"] not in ids]
            self.owner.mark_modified(); self.refresh()
            self.message.setText(ui_caption(self.message, f"Đã xóa {len(ids)} test."))

    def test_menu(self, point):
        menu = QMenu(ui_text(self))
        up = menu.addAction(ui_text(ui_value('author_tests.TestManager.test_menu.addAction.1.0')), ui_text(lambda: self.move_test(-1)))
        down = menu.addAction(ui_text(ui_value('author_tests.TestManager.test_menu.addAction.2.0')), ui_text(lambda: self.move_test(1)))
        up.setEnabled(not self.owner.busy and len(self.selected_ids()) == 1)
        down.setEnabled(up.isEnabled())
        menu.addSeparator()
        menu.addAction(ui_text(ui_value('author_tests.TestManager.test_menu.addAction.3.0')),ui_text(self.select_visible)).setEnabled(self.select_all_button.isEnabled())
        menu.addAction(ui_text(ui_value('author_tests.TestManager.test_menu.addAction.4.0')),ui_text(self.clear_selection)).setEnabled(self.clear_selection_button.isEnabled())
        menu.addAction(ui_text(self.delete_button.text()),ui_text(self.delete_tests)).setEnabled(self.delete_button.isEnabled())
        menu.exec(self.table.viewport().mapToGlobal(point))

    def move_test(self, direction):
        ids = self.selected_ids()
        if len(ids) != 1:
            return
        tests = self.owner.draft.tests
        index = next(i for i, test in enumerate(tests) if test["id"] == ids[0])
        target = index + direction
        if 0 <= target < len(tests):
            tests[index], tests[target] = tests[target], tests[index]
            self.owner.mark_modified(); self.refresh()
            mapped = self.proxy.mapFromSource(self.model.index(target, 0))
            if mapped.isValid():
                self.table.selectRow(mapped.row())

    def make_answers(self):
        ids = self.selected_ids()
        if not ids:
            ids = [t["id"] for t in self.owner.draft.tests if not self.owner.draft.ready(t)]
        self.owner.request_answers(ids)

    def set_busy(self, busy):
        self._busy=busy
        self.filter.setEnabled(not busy)
        self.table.setEnabled(not busy)
        self.answers_button.setEnabled(not busy)
        self.raw_button.setEnabled(not busy)
        self.stop_button.setEnabled(busy)
        for button in self.findChildren(QPushButton):
            if button not in (self.stop_button,) and button.text() != "Đóng":
                button.setEnabled(not busy)
        self.update_selection_state()
