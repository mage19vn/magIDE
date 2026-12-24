"""Numeric rules are attached to fields, including nested fields and query columns."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QPushButton, QTableWidget, QToolButton, QVBoxLayout)

from .author_dialogs import dialog_buttons
from .generation_model import walk
from .input_model import InputBuilderModel
from .statement_view import NoticeLabel
from .window_controls import AppDialog

COMPARE = {"=":"=", "!=":"≠", "<":"<", "<=":"≤", ">":">", ">=":"≥"}
FILTER = {"multiple":"Chia hết cho", "even":"Chẵn", "odd":"Lẻ"}
SUM = {"sum=":"Tổng =", "sum<=":"Tổng ≤", "sum>=":"Tổng ≥"}


def combo():
    box=QComboBox()
    box.setFocusPolicy(Qt.StrongFocus)
    box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    return box


class RuleDialog(AppDialog):
    def __init__(self, model, parent=None):
        super().__init__(parent)
        self.model=model
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("Ràng buộc Input")
        self.resize(850,460)
        layout=QVBoxLayout(self)
        title=QLabel("Ràng buộc Input")
        title.setObjectName("dialogHeading")
        layout.addWidget(title)
        hint=QLabel("Tất cả điều kiện phải đúng. Với dãy và ma trận, chọn Tổng để áp dụng cho toàn bộ phần tử. "
                    "Điều kiện khác áp dụng cho từng giá trị, kể cả trọng số và cột truy vấn.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.targets={f["_id"]:model.context[f["_id"]]+f["name"] for f in model.rows
                      if f["type"] in ("int","array","matrix") or "weight" in f or f.get("rules")}
        self.grid=QTableWidget(0,5)
        self.grid.setHorizontalHeaderLabels(["Biến / cột","Vế trái","Điều kiện","Giá trị / biểu thức",""])
        header=self.grid.horizontalHeader()
        header.setMinimumSectionSize(40)
        for i in range(4):
            header.setSectionResizeMode(i,QHeaderView.Stretch)
        self.grid.setColumnWidth(4,44)
        self.grid.verticalHeader().setDefaultSectionSize(38)
        layout.addWidget(self.grid)
        row=QHBoxLayout()
        add=QPushButton("+ Thêm điều kiện")
        add.setEnabled(bool(self.targets))
        add.clicked.connect(lambda:self.add(model.selected))
        row.addWidget(add)
        row.addStretch()
        self.count=QLabel()
        row.addWidget(self.count)
        layout.addLayout(row)
        guide=QLabel("Vế phải có thể dùng số nguyên đã khai báo trước. Ví dụ chọn m ≤ 100000 / n. "
                     "Với số nguyên, có thể sửa vế trái thành n * m để kiểm tra sau khi sinh. "
                     "Ưu tiên cận trực tiếp cho điều kiện hiếm. Miền nâng cao dùng số nguyên 64 bit.")
        guide.setObjectName("readerCaption")
        guide.setWordWrap(True)
        layout.addWidget(guide)
        self.error=NoticeLabel()
        layout.addWidget(self.error)
        for f in model.rows:
            for rule in f.get("rules",[]):
                self.add(f["_id"],rule)
        if not self.targets:
            self.error.setText("Hãy thêm số nguyên, dãy, ma trận, cột truy vấn hoặc bật trọng số.")
        elif not self.grid.rowCount():
            self.add(model.selected)
        dialog_buttons(self,layout)

    def add(self, uid, rule=None):
        rule=rule or {}
        target,op,rhs=combo(),combo(),combo()
        lhs=QLineEdit()
        rhs.setEditable(True)
        rhs.setInsertPolicy(QComboBox.NoInsert)
        rhs.lineEdit().setPlaceholderText("Số hoặc biến")
        for key,name in self.targets.items():
            target.addItem(name,key)
        target.setCurrentIndex(max(0,target.findData(uid)))
        remove=QToolButton()
        remove.setText("×")
        remove.setToolTip("Bỏ điều kiện")
        grid=self.grid
        i=grid.rowCount()
        grid.insertRow(i)
        for j,w in enumerate((target,lhs,op,rhs,remove)):
            grid.setCellWidget(i,j,w)
        def drop():
            grid.removeRow(grid.indexAt(target.pos()).row())
            self.count.setText(f"{grid.rowCount()} điều kiện")
        def operators():
            f=self.model.get(target.currentData())
            ops=dict(COMPARE)
            if lhs.text().strip()==f["name"]:
                ops.update(FILTER)
                if f["type"] in ("matrix","array"):
                    ops.update(SUM)
            current=op.currentData()
            op.clear()
            for key,text in ops.items():
                op.addItem(text,key)
            op.setCurrentIndex(max(0,op.findData(current)))
        def change():
            key=target.currentData()
            f=self.model.get(key)
            lhs.setReadOnly(f["type"]!="int")
            lhs.setText(f["name"])
            operators()
            rhs.clear()
            rhs.addItems([v["name"] for v in self.model.sources(key)])
            rhs.setEditText("")
        remove.clicked.connect(drop)
        target.currentIndexChanged.connect(change)
        lhs.textChanged.connect(operators)
        op.currentIndexChanged.connect(lambda:rhs.setEnabled(op.currentData() not in ("even","odd")))
        change()
        if "lhs" in rule:
            lhs.setText(rule["lhs"])
        op.setCurrentIndex(max(0,op.findData(rule.get("op",">="))))
        rhs.setEditText(str(rule.get("rhs","")) if rhs.isEnabled() else "")
        self.count.setText(f"{grid.rowCount()} điều kiện")
        if not rule:grid.scrollToBottom()

    def accept(self):
        fields,budgets,_=self.model.snapshot()
        targets={f["_id"]:f for f in walk(fields)}
        for f in targets.values():
            f.pop("rules",None)
        for i in range(self.grid.rowCount()):
            target,lhs,op,rhs=(self.grid.cellWidget(i,j) for j in range(4))
            f=targets[target.currentData()]
            value=rhs.currentText().strip() if rhs.isEnabled() else "2"
            rule=dict(op=op.currentData(),rhs=value)
            if lhs.text().strip()!=f["name"]:
                rule["lhs"]=lhs.text().strip()
            f.setdefault("rules",[]).append(rule)
        check=InputBuilderModel(fields,budgets)
        for uid,message in check.errors.items():
            if uid in self.targets and targets[uid].get("rules"):
                self.error.setText(message)
                return
        self.model.replace(fields,budgets)
        super().accept()
