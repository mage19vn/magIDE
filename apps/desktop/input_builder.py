"""Two native projections and one shared property editor for NoCode."""
from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex, QSettings
from PySide6.QtGui import QColor, QDrag, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QStyledItemDelegate,
    QMenu, QSplitter, QStackedWidget, QTabBar, QTableView, QToolButton, QVBoxLayout, QWidget)

from .icons import icon
from .author_model import compact_bound
from .input_details import InputDetails
from .input_graph import GraphView
from .input_model import dimensions, labels
from .theme_tokens import colors


def setting():
    return QSettings("MagIDE", "InputBuilder")


def restore(split, name, sizes):
    saved = setting().value(name)
    if not saved or not split.restoreState(saved):
        split.setSizes(sizes)
    split.setChildrenCollapsible(False)
    split.splitterMoved.connect(lambda: setting().setValue(name, split.saveState()))


class Variables(QAbstractTableModel):
    headers = ("STT", "Tên", "Kiểu dữ liệu", "Kích thước", "Cận dưới", "Cận trên")

    def __init__(self, model):
        super().__init__()
        self.doc = model

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.doc.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(self.headers)

    def headerData(self, section, orientation, role):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.headers[section]

    def key(self, index):
        field = self.doc.rows[index.row()]
        key = (None, "name", None, dimensions.get(field["type"]), "min", "max")[index.column()]
        return key if key in field else None

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or index.row() >= self.rowCount():
            return
        field = self.doc.rows[index.row()]
        uid, kind = field["_id"], field["type"]
        error = self.doc.errors.get(uid)
        if role == Qt.ForegroundRole and error:
            return QColor(colors()["error"])
        if role == Qt.ToolTipRole:
            return error or field.get("description") or self.data(index)
        if role == Qt.TextAlignmentRole and index.column()==0:
            return Qt.AlignCenter
        if role not in (Qt.DisplayRole, Qt.EditRole):
            return
        key = self.key(index)
        if role == Qt.EditRole:
            return str(field[key]) if key else None
        if index.column()==0:
            return ("! " if error else "") + f"{index.row()+1:02}"
        if index.column()==1:
            return self.doc.context[uid]+field["name"]+(f"  [{len(field['rules'])}]" if field.get("rules") else "")
        if index.column()==2:
            return "Cột" if self.doc.is_column(uid) else "DAG" if field.get("dag") else labels[kind]
        if index.column()==3:
            if kind=="matrix":
                return f"{field['rows']} × {field['cols']}"
            if kind=="graph":
                return f"{field['vertices']} / {field['edges']}"
            if kind=="records":
                return f"{field['count']} dòng"
        return compact_bound(field[key]) if key else "1" if index.column()==3 else "—"

    def flags(self, index):
        if not index.isValid():
            return Qt.ItemIsDropEnabled
        flags = super().flags(index) | Qt.ItemIsDragEnabled
        return flags | Qt.ItemIsEditable if self.key(index) else flags

    def setData(self, index, value, role=Qt.EditRole):
        if role==Qt.EditRole and self.key(index):
            return self.doc.edit(self.doc.rows[index.row()]["_id"], self.key(index), value)
        return False

    def supportedDropActions(self):
        return Qt.MoveAction


class CellEditor(QStyledItemDelegate):
    def createEditor(self,parent,option,index):
        line = super().createEditor(parent,option,index)
        line.setMaxLength(1024*1024+1)
        line.setFrame(False)
        return line


class TableView(QTableView):
    def __init__(self, model):
        super().__init__()
        self.doc = model
        self.variables = Variables(model)
        self.setModel(self.variables)
        self.setItemDelegate(CellEditor(self))
        self.setSelectionBehavior(self.SelectionBehavior.SelectRows)
        self.setSelectionMode(self.SelectionMode.SingleSelection)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDragDropOverwriteMode(False)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(max(31,self.fontMetrics().height()+12))
        self.horizontalHeader().setMinimumSectionSize(45)
        self.setColumnWidth(0,46)
        for i in range(1,6):
            self.horizontalHeader().setSectionResizeMode(i,QHeaderView.Interactive)
        self.selectionModel().currentRowChanged.connect(self.picked)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        # Keep headers readable, scroll horizontally if a splitter is narrowed.
        width = self.viewport().width()-46
        for i,weight in enumerate((.24,.2,.2,.18,.18),1):
            self.setColumnWidth(i,max(self.horizontalHeader().sectionSizeHint(i)+6,int(width*weight)))

    def picked(self, index):
        if index.isValid() and index.row()<len(self.doc.rows):
            self.doc.select(self.doc.rows[index.row()]["_id"])

    def startDrag(self,actions):
        # The model moves the whole field atomically. Never clear source cells.
        drag = QDrag(self)
        drag.setMimeData(self.variables.mimeData(self.selectedIndexes()))
        drag.exec(Qt.MoveAction)

    def dropEvent(self,event):
        if event.source() is not self:
            return
        uid = self.doc.selected
        group = self.doc.groups[uid]
        idx = self.indexAt(event.position().toPoint())
        target = len(group)
        if idx.isValid():
            row = self.doc.rows[idx.row()]
            if self.doc.groups[row["_id"]] is not group:
                self.doc.warning.emit("Chỉ sắp xếp các trường trong cùng một khối.")
                return
            target = group.index(row) + (event.position().y() > self.visualRect(idx).center().y())
        origin = group.index(self.doc.get(uid))
        if self.doc.move(target-origin-(target>origin)):
            event.acceptProposedAction()

    def keyPressEvent(self,event):
        key = event.key()
        if key==Qt.Key_Delete:
            self.doc.remove()
        elif key==Qt.Key_Insert:
            self.doc.add(after=self.doc.selected)
        elif key in (Qt.Key_Up,Qt.Key_Down) and event.modifiers()==Qt.AltModifier:
            self.doc.move(1 if key==Qt.Key_Down else -1)
        elif key in (Qt.Key_Return,Qt.Key_Enter) and self.currentIndex().flags() & Qt.ItemIsEditable:
            self.edit(self.currentIndex())
        else:
            super().keyPressEvent(event)


class InputBuilder(QWidget):
    def __init__(self, model):
        super().__init__()
        self.model = model
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        self.tools = QHBoxLayout()
        self.tools.setSpacing(3)
        layout.addLayout(self.tools)
        self.tabs = QTabBar()
        self.tabs.setUsesScrollButtons(False)
        for title in ("Bảng biến","Sơ đồ liên kết"):
            self.tabs.addTab(title)
        self.tools.addWidget(self.tabs)
        self.tools.addStretch()
        self.rules_button=self.button("Ràng buộc","Điều kiện bắt buộc của từng biến",self.edit_rules)
        self.add_menu = QMenu(self)
        for kind, title in labels.items():
            self.add_menu.addAction(title, lambda checked=False,k=kind:model.add(k))
        self.button("+ Thêm", "Thêm biến ở cuối", menu=self.add_menu)
        self.up=self.button("↑", "Đưa lên trong Input (Alt+↑)", lambda:model.move(-1))
        self.down=self.button("↓", "Đưa xuống trong Input (Alt+↓)", lambda:model.move(1))
        self.actions = QMenu(self)
        self.actions.aboutToShow.connect(self.populate)
        self.button("•••","Chèn, nhân bản hoặc xóa", menu=self.actions)
        self.undo = self.button("undo","Hoàn tác (Ctrl+Z)",model.history)
        self.redo = self.button("redo","Làm lại (Ctrl+Y)",lambda:model.history(True))
        for seq,btn in (("Ctrl+Z",self.undo),("Ctrl+Y",self.redo),("Ctrl+Shift+Z",self.redo)):
            shortcut = QShortcut(QKeySequence(seq),self)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(btn.click)
        self.table = TableView(model)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(lambda p:self.actions.popup(self.table.viewport().mapToGlobal(p)))
        self.graph = GraphView(model)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.table)
        self.stack.addWidget(self.graph)
        self.details = InputDetails(model)
        self.split = QSplitter()
        self.split.addWidget(self.stack)
        self.split.addWidget(self.details)
        layout.addWidget(self.split)
        self.split.splitterMoved.connect(lambda:setting().setValue(
            f"panels{self.tabs.currentIndex()}", self.split.saveState()))
        self.tabs.setCurrentIndex(int(setting().value("mode",0)))
        self.tabs.currentChanged.connect(self.switch)
        model.selection.connect(self.highlight)
        model.changed.connect(self.rebuild)
        self.switch(self.tabs.currentIndex())

    def edit_rules(self):
        from .input_rules import RuleDialog
        RuleDialog(self.model,self).exec()

    def button(self,text,hint,callback=None,menu=None):
        btn = QToolButton()
        if text in ("undo","redo"):
            btn.setIcon(icon(text))
        else:
            btn.setText(text)
        btn.setAccessibleName(hint)
        btn.setToolTip(hint)
        if menu:
            btn.setMenu(menu)
            btn.setPopupMode(QToolButton.InstantPopup)
        else:
            btn.clicked.connect(lambda:callback())
        self.tools.addWidget(btn)
        return btn

    def resizeEvent(self,event):
        super().resizeEvent(event)
        for btn in (self.up,self.down,self.undo,self.redo):
            btn.setVisible(self.width()>=625)

    def populate(self):
        m = self.model
        uid = m.selected
        self.actions.clear()
        if uid:
            for before,caption in ((True,"Chèn trước"),(False,"Chèn sau")):
                insert = self.actions.addMenu(caption)
                for kind,title in labels.items():
                    if kind=="int" or not m.is_column(uid):
                        insert.addAction(title, lambda checked=False,k=kind,b=before:m.add(k,after=uid,before_row=b))
            self.actions.addAction("Đưa lên",lambda:m.move(-1))
            self.actions.addAction("Đưa xuống",lambda:m.move(1))
            self.actions.addAction("Nhân bản",lambda:m.add(after=uid,clone=uid))
            self.actions.addAction("Xóa biến",m.remove)
            self.actions.addSeparator()
        self.actions.addAction("Hoàn tác",lambda:m.history()).setEnabled(bool(m.past))
        self.actions.addAction("Làm lại",lambda:m.history(True)).setEnabled(bool(m.future))
        self.actions.addAction("Tạo từ đầu",lambda:m.replace([],{}))

    def switch(self,index):
        setting().setValue("mode",index)
        self.stack.setCurrentIndex(index)
        self.split.setOrientation(Qt.Horizontal if index else Qt.Vertical)
        state = setting().value(f"panels{index}")
        if not state or not self.split.restoreState(state):
            self.split.setSizes([365,270] if index else [185,175])
        self.split.setChildrenCollapsible(False)
        self.rebuild()

    def rebuild(self):
        count=sum(len(f.get("rules",[])) for f in self.model.rows)
        self.rules_button.setText(f"Ràng buộc ({count})" if count else "Ràng buộc")
        self.undo.setEnabled(bool(self.model.past))
        self.redo.setEnabled(bool(self.model.future))
        if self.tabs.currentIndex():
            self.graph.rebuild()
        else:
            self.table.variables.beginResetModel()
            self.table.variables.endResetModel()
        self.highlight()

    def highlight(self):
        if self.tabs.currentIndex():
            self.graph.highlight()
        elif self.model.selected:
            row = self.model.rows.index(self.model.get(self.model.selected))
            if self.table.currentIndex().row()!=row:
                self.table.setCurrentIndex(self.table.variables.index(row,1))
        self.details.rebuild()
