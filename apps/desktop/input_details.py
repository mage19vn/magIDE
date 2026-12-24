"""Inline inspector shared by the two projections of the input recipe."""

from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QMenu, QPushButton, QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget,
)

from .input_model import labels
from .icons import icon
from .math_input import HELP


def _button(text, callback):
    button = QPushButton(text)
    button.setAutoDefault(False)
    button.clicked.connect(lambda: callback())
    return button


def _combo():
    box = QComboBox()
    box.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    box.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    return box


class InputDetails(QScrollArea):
    def __init__(self, model, parent=None):
        super().__init__(parent)
        self.model = model
        self._shape = None
        self._columns = 0
        self._cells = []
        self._widgets = {}
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.rebuild()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()

    def _arrange(self):
        # Reflow in place so dragging the splitter never commits an edit.
        width = self.viewport().width()
        columns = min(4, max(1, width // max(160, self.fontMetrics().horizontalAdvance("M") * 12)))
        if not self._cells or self._columns == columns:
            return
        for i in range(self._columns):
            self._grid.setColumnStretch(i, 0)
        self._columns = columns
        for i in range(columns):
            self._grid.setColumnStretch(i, 1)
        for index, cell in enumerate(self._cells):
            self._grid.removeWidget(cell)
            self._grid.addWidget(cell, *divmod(index, columns))

    def _cell(self, title, widget, key):
        group = QWidget()
        layout = QVBoxLayout(group)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        if title:
            label = QLabel(title)
            label.setObjectName("readerCaption")
            label.setBuddy(widget)
            layout.addWidget(label)
        else:
            layout.addStretch()
        layout.addWidget(widget)
        self._cells.append(group)
        self._widgets[key] = widget
        widget.setObjectName("input_" + key)
        return group

    def _edit(self, key, value):
        if self._id == self.model.selected:
            self.model.edit(self._id, key, value)
            # Rejected changes may not emit a model notification.
            self.rebuild()

    def _text(self, title, key, placeholder="", expression=False):
        line = QLineEdit()
        line.setMaxLength(1024 * 1024 + 1)
        line.setPlaceholderText(placeholder)
        self._cell(title, line, key)
        if expression:
            line.setToolTip(HELP)
            if self._sources:
                action = line.addAction(
                    icon("forward"),
                    QLineEdit.ActionPosition.TrailingPosition,
                )
                action.setToolTip("Chọn biến tham chiếu")
                menu = QMenu(line)
                for name in self._sources:
                    menu.addAction(name, lambda checked=False, name=name: self._edit(key, name))
                action.triggered.connect(lambda: menu.popup(line.mapToGlobal(line.rect().bottomLeft())))

        def commit():
            if not line.isModified() or self._widgets.get(key) is not line:
                return
            line.setModified(False)
            value = line.text()
            if key.startswith("prefix."):
                self.model.prefix(self._id, int(key.split(".")[1]), value)
                self.rebuild()
            elif key == "budget":
                value = value.strip()
                self._edit(key, int(value) if value.isdecimal() and len(value) <= 7 else value or None)
            else:
                self._edit(key, value)

        line.editingFinished.connect(commit)
        return line

    def _choice(self, title, key, choices):
        box = _combo()
        for value, text in choices.items():
            box.addItem(text, value)
        self._cell(title, box, key)
        box.activated.connect(lambda: self._edit(key, box.currentData()))
        return box

    def _check(self, title, key):
        box = QCheckBox(title)
        self._cell("", box, key)
        if key == "weight":
            box.clicked.connect(lambda on: self._edit(key, dict(min=1, max=100) if on else None))
        else:
            box.clicked.connect(lambda on: self._edit(key, on))
        return box

    def _fields(self, field, column):
        kind = field["type"]
        self._text("Tên cột" if column else "Tên biến", "name")
        if not column:
            self._choice("Kiểu dữ liệu", "type", labels)
        if kind in ("string", "array", "permutation"):
            self._text("Độ dài", "length", expression=True)
        if kind == "matrix":
            self._text("Số hàng", "rows", expression=True)
            self._text("Số cột", "cols", expression=True)
        if kind in ("tree", "graph"):
            self._text("Số đỉnh", "vertices", expression=True)
            if kind == "graph":
                self._text("Số cạnh", "edges", expression=True)
                self._check("DAG", "dag").setToolTip("Đồ thị có hướng không chu trình")
                self._check("Có hướng", "directed").setEnabled(not field.get("dag"))
                self._check("Liên thông", "connected")
            self._check("Trọng số", "weight")
            if "weight" in field:
                self._text("Trọng số nhỏ nhất", "weight.min", expression=True)
                self._text("Trọng số lớn nhất", "weight.max", expression=True)
        if kind in ("repeat", "records"):
            self._text("Số lần lặp" if kind == "repeat" else "Số dòng", "count", expression=True)
        if kind in ("int", "array", "matrix"):
            self._text("Nhỏ nhất", "min", expression=True)
            self._text("Lớn nhất", "max", expression=True)
        if kind == "int" and not column:
            self._choice("Vai trò", "role", {"value": "Giá trị", "size": "Kích thước"})
            self._text("Tổng tối đa", "budget", "Không giới hạn").setToolTip(
                "Tổng giá trị trong Input, từ 0 đến 10^6. Để trống để bỏ giới hạn."
            )
        if kind == "string":
            self._text("Bảng chữ cái", "alphabet")
        if kind == "permutation":
            self._text("Bắt đầu từ", "start")
        if kind in ("array", "matrix"):
            self._choice("Thứ tự", "order", {
                "any": "Theo nhóm test", "ascending": "Tăng dần", "descending": "Giảm dần",
            })
            self._check("Không trùng", "unique")
        if kind in ("int", "array", "string", "permutation") and not column:
            self._choice("Vị trí", "join_previous", {False: "Dòng mới", True: "Nối dòng trước"})
        self._text("Mô tả", "description", "Tuỳ chọn")

    def _children(self, fields):
        box = _combo()
        box.addItem("Chọn biến con" if self._kind == "repeat" else "Chọn cột")
        for child in fields:
            box.addItem(child["name"], child["_id"])
        box.setEnabled(bool(fields))
        box.activated.connect(lambda i: self.model.select(box.itemData(i)) if i else None)
        return box

    def _nested(self, layout, field):
        uid = self._id
        if self._kind == "repeat":
            row = QHBoxLayout()
            row.addWidget(self._children(field["fields"]), 1)
            add = QToolButton()
            add.setText("+ Biến con")
            add.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            menu = QMenu(add)
            for kind, title in labels.items():
                menu.addAction(title, lambda checked=False, kind=kind: self.model.add_child(uid, kind))
            add.setMenu(menu)
            row.addWidget(add)
            layout.addLayout(row)
        elif self._kind == "records":
            variants = field["variants"]
            for index, variant in enumerate(variants):
                key = f"prefix.{index}"
                self._text(f"Tiền tố {index + 1}", key, "Tuỳ chọn")
                group = self._cells.pop()
                row = QHBoxLayout()
                row.setSpacing(4)
                row.addWidget(group, 1)
                columns = self._children(variant["fields"])
                columns.setItemText(0, "  ".join(c["name"] for c in variant["fields"]) or "Chưa có cột")
                columns.setToolTip("Chọn một cột để sửa giá trị và thứ tự")
                row.addWidget(columns, 2, Qt.AlignmentFlag.AlignBottom)
                create = QToolButton()
                create.setText("+ Cột")
                create.clicked.connect(lambda checked=False, i=index: self.model.add_child(uid, "int", i))
                row.addWidget(create, 0, Qt.AlignmentFlag.AlignBottom)
                remove = QToolButton()
                remove.setText("×")
                remove.clicked.connect(lambda checked=False, i=index: self.model.remove_variant(uid, i))
                remove.setToolTip(f"Xoá dạng truy vấn {index + 1}")
                remove.setEnabled(len(variants) > 1)
                row.addWidget(remove, 0, Qt.AlignmentFlag.AlignBottom)
                layout.addLayout(row)
            add = _button("+ Dạng truy vấn", lambda: self.model.add_variant(uid))
            add.setEnabled(len(variants) < 16)
            layout.addWidget(add, 0, Qt.AlignmentFlag.AlignLeft)

    def rebuild(self):
        uid = self.model.selected
        field = self.model.get(uid) if uid else None
        sources = tuple(f["name"] for f in self.model.sources(uid)) if field else ()
        column = bool(field and self.model.is_column(uid))
        if field:
            def children(block):
                return tuple((f["_id"], f["name"]) for f in block.get("fields", []))
            shape = (uid, field["type"], column, sources, "weight" in field, field.get("dag"),
                     children(field), tuple(map(children, field.get("variants", []))))
        else:
            shape = ()
        if self._shape != shape:
            self._shape = shape
            self._id = uid
            self._sources = sources
            self._cells = []
            self._widgets = {}
            self._columns = 0
            old = self.takeWidget()
            if old:
                old.deleteLater()
            host = QWidget()
            layout = QVBoxLayout(host)
            layout.setContentsMargins(4, 4, 4, 4)
            layout.setSpacing(6)
            if field:
                self._kind = field["type"]
                self._grid = QGridLayout()
                self._grid.setSpacing(6)
                layout.addLayout(self._grid)
                self._fields(field, column)
                self._nested(layout, field)
                self._arrange()
            else:
                hint = QLabel("Thêm hoặc chọn một biến để chỉnh cấu hình.")
                hint.setWordWrap(True)
                layout.addWidget(hint)
            layout.addStretch()
            self.setWidget(host)
        if field:
            self._sync(field)

    def _sync(self, field):
        values = dict(role="value", order="any", join_previous=False, start=1)
        values.update(field)
        values.update(field.get("math", {}))
        values["budget"] = self.model.budgets.get(field["name"], "")
        if field.get("dag"):
            values["directed"] = True
        for key, value in field.get("weight", {}).items():
            values[f"weight.{key}"] = field.get("math", {}).get(key, value)
        for i, variant in enumerate(field.get("variants", [])):
            values[f"prefix.{i}"] = variant.get("prefix", "")
        for key, widget in self._widgets.items():
            value = values.get(key, "")
            with QSignalBlocker(widget):
                if isinstance(widget, QComboBox):
                    widget.setCurrentIndex(widget.findData(value))
                    widget.setToolTip(widget.currentText())
                elif isinstance(widget, QCheckBox):
                    widget.setChecked(bool(value))
                elif widget.text() != str(value):
                    widget.setText(str(value))
                    widget.setCursorPosition(0)
