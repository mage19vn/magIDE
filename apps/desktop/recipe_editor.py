"""Optional form-based composition of repeated input blocks and dependent records."""
from copy import deepcopy
import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (QCheckBox, QComboBox, QCompleter, QFormLayout, QHBoxLayout, QHeaderView,
    QInputDialog, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea, QSpinBox, QSplitter, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget)

from .author_dialogs import dialog_buttons
from .author_model import integer_bound_json, normalize_integer_bound
from .generation_model import apply_input_template, check_references, description, input_template, layout_text, scalar, variables_before, walk
from .math_input import HELP, MathInput, bounded_math, parse_math
from .statement_view import NoticeLabel

from .window_controls import AppDialog as QDialog


TYPES = [("int", "Số nguyên"), ("array", "Dãy số"), ("string", "Chuỗi"), ("matrix", "Ma trận"),
         ("permutation", "Hoán vị"), ("tree", "Cây"), ("graph", "Đồ thị / DAG"),
         ("repeat", "Khối lặp"), ("records", "Bảng dòng / truy vấn")]


def expression(text):
    text, _, names = parse_math(text)
    if names:
        if len(text) > 256: raise ValueError("Biểu thức phụ thuộc biến tối đa 256 ký tự.")
        return text
    return bounded_math(text)


def bound(text):
    if re.fullmatch(r"[+-]?[0-9]+", text.strip()): return integer_bound_json(normalize_integer_bound(text))
    cleaned, _, names = parse_math(text)
    if names:
        if len(cleaned)>256: raise ValueError("Biểu thức phụ thuộc biến tối đa 256 ký tự.")
        return cleaned
    return integer_bound_json(normalize_integer_bound(cleaned))


class NodeDialog(QDialog):
    def __init__(self, original=None, parent=None, only_integer=False, available=None, previous=None):
        super().__init__(parent)
        self.original = deepcopy(original)
        self.available = available
        self.only_integer = only_integer
        node = original or scalar("x", 0, 100)
        self.setWindowTitle("Mô tả biến sinh")
        self.resize(650, 720)
        layout = QVBoxLayout(self)
        title = QLabel("Biến này sinh dữ liệu gì?"); title.setObjectName("dialogHeading"); layout.addWidget(title)
        scroll=QScrollArea();scroll.setWidgetResizable(True)
        host=QWidget();self.form=QFormLayout(host);self.form.setVerticalSpacing(12);scroll.setWidget(host);layout.addWidget(scroll,1)
        self.name = QLineEdit(node["name"])
        self.meaning = QLineEdit(node.get("description", "")); self.meaning.setMaxLength(160)
        self.meaning.setPlaceholderText("Ví dụ: số học sinh, điểm số, danh sách cạnh…")
        self.kind = QComboBox()
        for key, label in TYPES:
            if not only_integer or key == "int": self.kind.addItem(label, key)
        self.kind.setCurrentIndex(max(0, self.kind.findData(node["type"])))
        self.kind.setEnabled(original is None and not only_integer)
        formulas = node.get("math", {})
        self.minimum = QLineEdit(str(formulas.get("min", node.get("min", node.get("weight", {}).get("min", 0)))))
        self.maximum = QLineEdit(str(formulas.get("max", node.get("max", node.get("weight", {}).get("max", 100)))))
        for widget in (self.minimum, self.maximum): widget.setMaxLength(1024*1024)
        self.length = QLineEdit(str(formulas.get("length", node.get("length", "n"))))
        self.rows = QLineEdit(str(formulas.get("rows", node.get("rows", "r")))); self.cols = QLineEdit(str(formulas.get("cols", node.get("cols", "c"))))
        self.alphabet = QLineEdit(node.get("alphabet", "abcdefghijklmnopqrstuvwxyz"))
        self.vertices = QLineEdit(str(formulas.get("vertices", node.get("vertices", "n")))); self.edges = QLineEdit(str(formulas.get("edges", node.get("edges", "m"))))
        self.count = QLineEdit(str(formulas.get("count", node.get("count", "t" if node["type"] == "repeat" else "q"))))
        self.start = QLineEdit(str(formulas.get("start", node.get("start", 1))))
        self.unique = QCheckBox("Không trùng phần tử"); self.unique.setChecked(node.get("unique", False))
        self.placement = QComboBox()
        self.placement.addItem("Bắt đầu dòng mới", False)
        self.placement.addItem("Nối vào cuối dòng trước (cách bằng dấu cách)", True)
        self.placement.setCurrentIndex(int(node.get("join_previous", False)))
        self.placement.setEnabled(not only_integer and (previous is not None or available is None))
        if only_integer:
            self.placement.clear(); self.placement.addItem("Một cột trong dòng này", False)
        self.role = QComboBox()
        self.role.addItem("Giá trị dữ liệu", "value"); self.role.addItem("Kích thước / số lượng", "size")
        self.role.setCurrentIndex(int(node.get("role") == "size"))
        self.weighted = QCheckBox("Có trọng số"); self.weighted.setChecked("weight" in node)
        self.directed = QCheckBox("Có hướng"); self.directed.setChecked(node.get("directed", False))
        self.connected = QCheckBox("Liên thông (yếu nếu có hướng)"); self.connected.setChecked(node.get("connected", False))
        self.dag = QCheckBox("Không có chu trình (DAG)"); self.dag.setChecked(node.get("dag", False))
        self.order = QComboBox()
        for label, key in [("Bất kỳ", "any"), ("Tăng", "ascending"), ("Giảm", "descending")]: self.order.addItem(label, key)
        self.order.setCurrentIndex(max(0, self.order.findData(node.get("order", "any"))))
        self.widgets = dict(minimum=self.minimum, maximum=self.maximum, length=self.length, rows=self.rows, cols=self.cols,
                            alphabet=self.alphabet, vertices=self.vertices, edges=self.edges, count=self.count, start=self.start,
                            unique=self.unique, placement=self.placement, role=self.role, weighted=self.weighted, directed=self.directed,
                            connected=self.connected, dag=self.dag, order=self.order)
        self.form.addRow("Tên biến", self.name); self.form.addRow("Ý nghĩa (tùy chọn)", self.meaning); self.form.addRow("Sinh dạng", self.kind)
        titles = dict(minimum="Giá trị nhỏ nhất", maximum="Giá trị lớn nhất", length="Độ dài", rows="Hàng", cols="Cột",
                      alphabet="Ký tự cho phép", vertices="Số đỉnh", edges="Số cạnh", count="Số lần / số dòng", start="Giá trị bắt đầu", placement="Vị trí trong Input", role="Vai trò", order="Thứ tự phần tử")
        for key, widget in self.widgets.items(): self.form.addRow(titles.get(key, ""), widget)
        self.reference_hint = QLabel(); self.reference_hint.setWordWrap(True)
        if available is None:
            self.reference_hint.setText("Độ dài / cận có thể dùng biến đã khai báo trước. Ví dụ: n, n-1, min(n,100).")
        else:
            self.reference_hint.setText("Có thể dùng: " + (" · ".join(f"{name} ({description(f)})" for name, f in available.items()) or "chưa có biến trước; nhập số cố định.") )
        self.form.addRow(self.reference_hint)
        for widget in (self.minimum, self.maximum, self.length, self.rows, self.cols, self.vertices, self.edges, self.count):
            widget.setPlaceholderText("Ví dụ: 2^64-1, 10^5, n^2")
            widget.setToolTip(HELP + " Có thể dùng biến trước.")
            if available:
                widget.setCompleter(QCompleter(list(available), widget))
        self.summary = QLabel(); self.summary.setWordWrap(True); self.summary.setTextFormat(Qt.TextFormat.PlainText)
        self.summary.setObjectName("readerCaption"); layout.addWidget(self.summary)
        self.example = QLabel(); self.example.setWordWrap(True); self.example.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.example)
        self.message = NoticeLabel(); layout.addWidget(self.message); dialog_buttons(self, layout)
        for widget in (self.name, self.meaning, self.minimum, self.maximum, self.length, self.rows, self.cols, self.alphabet, self.vertices, self.edges, self.count, self.start):
            widget.textChanged.connect(self.describe)
        for widget in (self.placement, self.role, self.order): widget.currentIndexChanged.connect(self.describe)
        for widget in (self.unique, self.directed, self.connected, self.dag): widget.toggled.connect(self.describe)
        self.kind.currentIndexChanged.connect(self.refresh); self.weighted.toggled.connect(self.refresh); self.refresh()

    def refresh(self):
        kind = self.kind.currentData()
        visible = dict(minimum=kind in ("int", "array", "matrix") or kind in ("tree", "graph") and self.weighted.isChecked(),
                       maximum=kind in ("int", "array", "matrix") or kind in ("tree", "graph") and self.weighted.isChecked(),
                       length=kind in ("array", "string", "permutation"), rows=kind=="matrix", cols=kind=="matrix",
                       alphabet=kind=="string", vertices=kind in ("tree", "graph"), edges=kind=="graph",
                       count=kind in ("repeat", "records"), start=kind=="permutation", unique=kind=="array", placement=kind=="int", role=kind=="int",
                       weighted=kind in ("tree", "graph"), directed=kind=="graph", connected=kind=="graph", dag=kind=="graph", order=kind=="array")
        for key, show in visible.items(): self.form.setRowVisible(self.widgets[key], show)
        self.describe()

    def describe(self, *_):
        try:
            value = self.values()
            meaning = (self.meaning.text().strip() + ": ") if self.meaning.text().strip() else ""
            self.summary.setText(meaning + value["name"] + " — " + description(value))
            kind = value["type"]
            if self.only_integer:
                example = "Biến này là một cột; mỗi dòng sinh lại giá trị. Cận có thể dùng các cột bên trái."
            elif kind == "int":
                example = ("Cuối dòng trước: … " if value.get("join_previous") else "Một dòng: ") + value["name"]
                if value.get("role") == "size": example += ". Biến này điều khiển kích thước; biến khác vẫn cần khai báo độ dài / số lần lặp bằng tên này."
            else:
                example = "Khuôn Input:\n" + layout_text([value])
                if kind == "repeat": example += "\nCác biến con được sinh mới trong mỗi lần lặp."
                if kind == "records": example += "\nMỗi dòng chọn một loại; các cột cách nhau bằng dấu cách."
            self.example.setText(example)
        except ValueError as error:
            self.summary.setText(str(error)); self.example.clear()

    def values(self):
        name, kind = self.name.text().strip(), self.kind.currentData()
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,39}", name): raise ValueError("Tên bắt đầu bằng chữ, dùng chữ không dấu/số/_, tối đa 40 ký tự.")
        value = deepcopy(self.original) if self.original else {}
        value.update(name=name, type=kind)
        if self.meaning.text().strip(): value["description"] = self.meaning.text().strip()
        else: value.pop("description", None)
        if kind in ("int", "array", "matrix"): value.update(min=bound(self.minimum.text()), max=bound(self.maximum.text()))
        if kind == "int":
            if not self.only_integer: value["join_previous"] = bool(self.placement.currentData())
            if self.role.currentData() == "size": value["role"] = "size"
            else: value.pop("role", None)
        if kind in ("array", "string", "permutation"): value["length"] = expression(self.length.text())
        if kind == "array": value.update(unique=self.unique.isChecked(), order=self.order.currentData())
        if kind == "matrix": value.update(rows=expression(self.rows.text()), cols=expression(self.cols.text()))
        if kind == "string":
            value["alphabet"] = self.alphabet.text()
            if not value["alphabet"]: raise ValueError("Chọn ký tự cho chuỗi.")
        if kind == "permutation": value["start"] = integer_bound_json(normalize_integer_bound(self.start.text()))
        if kind in ("tree", "graph"):
            value["vertices"] = expression(self.vertices.text())
            if self.weighted.isChecked(): value["weight"] = dict(min=bound(self.minimum.text()), max=bound(self.maximum.text()))
            else: value.pop("weight", None)
        if kind == "graph": value.update(edges=expression(self.edges.text()), directed=self.directed.isChecked(), connected=self.connected.isChecked(), dag=self.dag.isChecked())
        if kind == "repeat": value.update(count=expression(self.count.text()), fields=deepcopy(self.original.get("fields", [])) if self.original else [scalar("x",0,100)])
        if kind == "records": value.update(count=expression(self.count.text()), variants=deepcopy(self.original.get("variants", [])) if self.original else [dict(prefix="", fields=[scalar("l",1,"n"),scalar("r","l","n")])])
        math = {}
        for key, widget in dict(min=self.minimum, max=self.maximum, length=self.length, rows=self.rows, cols=self.cols,
                                vertices=self.vertices, edges=self.edges, count=self.count, start=self.start).items():
            target = value.get("weight", {}) if kind in ("tree", "graph") and key in ("min", "max") else value
            if key in target and str(target[key]) != widget.text().strip(): math[key] = widget.text().strip()
        if math: value["math"] = math
        else: value.pop("math", None)
        return value

    def accept(self):
        try:
            value = self.values()
            if self.available is not None:
                # Only validate this declaration here; nested declarations are checked by the composer.
                shallow = dict(value)
                if shallow["type"] == "repeat": shallow["fields"] = []
                if shallow["type"] == "records": shallow["variants"] = []
                check_references([shallow], self.available)
        except ValueError as error: self.message.setText(str(error)); return
        super().accept()


class RecipeDialog(QDialog):
    def __init__(self, fields, budgets, parent=None):
        super().__init__(parent)
        self.fields = deepcopy(fields); self.budgets = deepcopy(budgets);self.template_dirty=False
        self.setWindowTitle("Biến & bố cục Input"); self.resize(1000, 720)
        layout = QVBoxLayout(self)
        title = QLabel("Khai báo biến → sắp vào Input"); title.setObjectName("dialogHeading"); layout.addWidget(title)
        hint = QLabel("Mỗi biến sinh theo quy tắc riêng. Thứ tự bên trái là thứ tự sinh; khuôn bên phải cho biết các biến nằm trên dòng nào.")
        hint.setWordWrap(True); layout.addWidget(hint)
        row = QHBoxLayout()
        self.add_button = QPushButton("Thêm biến…"); self.add_button.clicked.connect(self.add); row.addWidget(self.add_button)
        root_add = QPushButton("Thêm cuối Input…"); root_add.clicked.connect(lambda: self.add(at_end=True)); row.addWidget(root_add)
        for title, callback in [("Sửa…", self.edit), ("Xóa", self.remove), ("↑", lambda:self.move(-1)), ("↓", lambda:self.move(1))]:
            button = QPushButton(title); button.clicked.connect(callback); row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)
        self.destination = QLabel(); self.destination.setWordWrap(True); layout.addWidget(self.destination)
        splitter = QSplitter(Qt.Orientation.Horizontal); layout.addWidget(splitter, 1)
        self.tree = QTreeWidget(); self.tree.setHeaderLabels(["Biến / khối", "Quy tắc sinh"])
        self.tree.setColumnWidth(0, 165)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tree.itemDoubleClicked.connect(lambda *_:self.edit()); splitter.addWidget(self.tree)
        right = QWidget(); right_layout = QVBoxLayout(right); right_layout.setContentsMargins(12, 0, 0, 0)
        right_layout.addWidget(QLabel("Khuôn Input · tự viết tên biến và xuống dòng"))
        self.layout_view = QPlainTextEdit()
        self.layout_view.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        right_layout.addWidget(self.layout_view, 1)
        self.layout_view.textChanged.connect(self.template_edited)
        apply_layout=QPushButton("Áp dụng khuôn vừa viết");apply_layout.clicked.connect(self.apply_template);right_layout.addWidget(apply_layout)
        template_hint=QLabel("Ví dụ: n m rồi xuống dòng a. Khối lặp viết cases: rồi thụt lề biến con.");template_hint.setWordWrap(True);right_layout.addWidget(template_hint)
        self.selected_description = QLabel(); self.selected_description.setWordWrap(True)
        self.selected_description.setTextFormat(Qt.TextFormat.PlainText); right_layout.addWidget(self.selected_description)
        self.line_mode = QComboBox(); self.line_mode.addItem("Bắt đầu dòng mới", False); self.line_mode.addItem("Cùng dòng trước", True)
        self.line_mode.currentIndexChanged.connect(self.set_line_mode); right_layout.addWidget(self.line_mode)
        self.variant_button = QPushButton("Thêm loại dòng truy vấn…"); self.variant_button.clicked.connect(self.add_variant)
        right_layout.addWidget(self.variant_button)
        splitter.addWidget(right); splitter.setSizes([520, 400]); splitter.setChildrenCollapsible(False)
        self.tree.currentItemChanged.connect(self.selection_changed)
        row = QHBoxLayout(); row.addWidget(QLabel("Tổng qua mọi case"))
        self.budget_name = QComboBox(); self.budget_name.setEditable(True)
        self.budget_limit = MathInput(0,1000000,100000)
        row.addWidget(self.budget_name); row.addWidget(self.budget_limit)
        set_budget=QPushButton("Đặt ngân sách"); set_budget.clicked.connect(self.set_budget); row.addWidget(set_budget)
        clear_budget=QPushButton("Bỏ ngân sách"); clear_budget.clicked.connect(self.clear_budget); row.addWidget(clear_budget)
        layout.addLayout(row)
        self.budget_summary = QLabel(); self.budget_summary.setWordWrap(True); layout.addWidget(self.budget_summary)
        self.message = NoticeLabel(); layout.addWidget(self.message); dialog_buttons(self,layout); self.refresh()

    def get(self, path):
        value=self.fields
        for part in path: value=value[part]
        return value

    def current(self):
        item=self.tree.currentItem()
        return item.data(0,Qt.ItemDataRole.UserRole) if item else None

    def refresh(self, select=None):
        selected = select or (self.current()[0] if self.current() else None)
        self.tree.blockSignals(True)
        self.tree.clear()
        selected_item = None
        def populate(fields, parent, prefix=()):
            nonlocal selected_item
            for index, field in enumerate(fields):
                path=prefix+(index,)
                item=QTreeWidgetItem([field["name"],description(field)])
                item.setData(0,Qt.ItemDataRole.UserRole,(path,"node"))
                item.setToolTip(1, description(field)); item.setToolTip(0, field.get("description", field["name"]))
                if path == selected: selected_item = item
                (parent.addChild(item) if parent else self.tree.addTopLevelItem(item))
                if field["type"]=="repeat": populate(field["fields"],item,path+("fields",))
                if field["type"]=="records":
                    for j,variant in enumerate(field["variants"]):
                        row=QTreeWidgetItem(["Dòng "+(variant.get("prefix") or "không tiền tố")," ".join(c["name"] for c in variant["fields"])])
                        row.setData(0,Qt.ItemDataRole.UserRole,(path+("variants",j),"variant")); item.addChild(row)
                        if path+("variants",j) == selected: selected_item = row
                        populate(variant["fields"],row,path+("variants",j,"fields"))
        populate(self.fields,None); self.tree.expandAll()
        self.tree.setCurrentItem(selected_item or self.tree.topLevelItem(0)); self.tree.blockSignals(False)
        if not self.template_dirty:
            self.layout_view.blockSignals(True);self.layout_view.setPlainText(input_template(self.fields));self.layout_view.blockSignals(False)
        self.selection_changed()
        current=self.budget_name.currentText(); self.budget_name.clear()
        names=sorted({f["name"] for f in walk(self.fields) if f["type"]=="int"})
        self.budget_name.addItems(names)
        self.budget_name.setCurrentText(current if current in names else "n" if "n" in names else names[0] if names else "")
        self.budget_summary.setText(" · ".join(f"sum({k}) ≤ {v}" for k,v in self.budgets.items()) or "Chưa đặt ngân sách tổng; giới hạn dung lượng vẫn được kiểm tra.")
        try:
            check_references(self.fields); self.message.clear()
        except ValueError as error: self.message.setText(str(error))

    def selection_changed(self, *_):
        current = self.current()
        self.line_mode.blockSignals(True); self.line_mode.setEnabled(False); self.variant_button.setEnabled(False)
        if not current:
            self.add_button.setText("Thêm biến…"); self.destination.setText("Biến mới sẽ được thêm vào cuối Input.")
            self.selected_description.setText("Ví dụ: khai báo n là số nguyên, rồi khai báo a là dãy có độ dài n.")
        else:
            path, kind = current; value = self.get(path)
            if kind == "variant":
                self.add_button.setText("Thêm cột…"); self.destination.setText("Cột mới được thêm bên phải trong loại dòng đang chọn.")
                self.selected_description.setText("Mỗi dòng: " + " ".join([value.get("prefix", "")] + [c["name"] for c in value["fields"]]).strip() + "\nCác cột sinh từ trái sang phải; cột sau có thể dùng cột trước làm cận.")
                self.variant_button.setEnabled(True)
            else:
                name = value["name"]
                meaning = value.get("description", "")
                self.selected_description.setText((meaning + "\n" if meaning else "") + name + " — " + description(value))
                if value["type"] == "repeat":
                    self.add_button.setText("Thêm vào khối…"); self.destination.setText(f"Biến mới được thêm bên trong {name}, sinh mới mỗi lần lặp. Chọn biến con để sửa hoặc đổi thứ tự.")
                elif value["type"] == "records":
                    self.add_button.setText("Thêm loại dòng…"); self.destination.setText(f"Thêm một loại dòng vào {name}. Chọn loại dòng để thêm cột, ví dụ: 1 p x hoặc 2 l r.")
                    self.variant_button.setEnabled(True)
                else:
                    self.add_button.setText("Thêm cột…" if "variants" in path else "Thêm biến sau…")
                    self.destination.setText(f"Biến mới được chèn ngay sau {name} trong cùng " + ("loại dòng." if "variants" in path else "khối. Dùng Thêm cuối Input để thêm ở ngoài khối."))
                if value["type"] == "int":
                    self.line_mode.setCurrentIndex(int(value.get("join_previous", False)))
                    self.line_mode.setEnabled(path[-1] > 0 and "variants" not in path)
                    if "variants" in path: self.selected_description.setText(self.selected_description.text() + "\nMột cột trong dòng truy vấn; luôn cùng dòng với các cột khác.")
        self.line_mode.blockSignals(False)

    def template_edited(self):
        self.template_dirty=True

    def apply_template(self):
        try:
            fields=apply_input_template(self.fields,self.layout_view.toPlainText())
        except ValueError as error:self.message.setText(str(error));return False
        self.fields=fields;self.template_dirty=False;self.refresh();return True

    def set_line_mode(self, *_):
        current = self.current()
        if current and self.line_mode.isEnabled():
            path, kind = current
            if kind == "node" and self.get(path)["type"] == "int":
                self.get(path)["join_previous"] = self.line_mode.currentData(); self.refresh()

    def add(self, _checked=False, at_end=False):
        current=None if at_end else self.current(); target=self.fields; only_integer=False
        prefix=(); index=len(target)
        if current:
            path,kind=current; value=self.get(path)
            if kind=="variant": target=value["fields"]; only_integer=True; prefix=path+("fields",); index=len(target)
            elif value["type"]=="repeat": target=value["fields"]; prefix=path+("fields",); index=len(target)
            elif value["type"]=="records": self.add_variant(); return
            else:
                target=self.get(path[:-1])
                only_integer="variants" in path; prefix=path[:-1]; index=path[-1]+1
        insertion=prefix+(index,)
        available=variables_before(self.fields,insertion)
        dialog=NodeDialog(parent=self,only_integer=only_integer,available=available,previous=target[index-1] if index else None)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            value=dialog.values()
            if any(f["name"]==value["name"] for f in target): self.message.setText("Tên trường trùng trong cùng khối.");return
            target.insert(index,value);self.refresh(select=insertion)

    def edit(self):
        current=self.current()
        if not current:return
        path,kind=current; value=self.get(path)
        if kind=="variant":
            text,ok=QInputDialog.getText(self,"Tiền tố dòng","Tiền tố (có thể để trống)",text=value.get("prefix",""))
            if ok:value["prefix"]=text.strip();self.refresh()
            return
        siblings=self.get(path[:-1])
        dialog=NodeDialog(value,self,only_integer="variants" in path,available=variables_before(self.fields,path),previous=siblings[path[-1]-1] if path[-1] else None)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            candidate=dialog.values(); siblings=self.get(path[:-1])
            if any(i!=path[-1] and f["name"]==candidate["name"] for i,f in enumerate(siblings)):self.message.setText("Tên trường bị trùng.");return
            siblings[path[-1]]=candidate;self.refresh()

    def add_variant(self):
        current=self.current()
        if not current:self.message.setText("Chọn bảng dòng / truy vấn trước.");return
        path,kind=current
        if kind=="variant":path=path[:-2]
        value=self.get(path)
        if value.get("type")!="records":self.message.setText("Chọn bảng dòng / truy vấn trước.");return
        prefix,ok=QInputDialog.getText(self,"Thêm loại dòng","Tiền tố, ví dụ 1 hoặc 2 (có thể trống)")
        if ok:value["variants"].append(dict(prefix=prefix.strip(),fields=[]));self.refresh()

    def remove(self):
        current=self.current()
        if not current:return
        path,kind=current; siblings=self.get(path[:-1])
        if kind=="variant" and len(siblings)==1:self.message.setText("Bảng cần ít nhất một loại dòng.");return
        siblings.pop(path[-1]);self.start_block_on_new_line(siblings);self.refresh()

    @staticmethod
    def start_block_on_new_line(fields):
        # Moving/removing a leading variable must not join a case to the previous case/header.
        if fields and fields[0].get("type") == "int" and fields[0].get("join_previous"):
            fields[0]["join_previous"] = False

    def move(self,direction):
        current=self.current()
        if not current:return
        path,_=current; siblings=self.get(path[:-1]);index=path[-1];target=index+direction
        if 0<=target<len(siblings):
            siblings[index],siblings[target]=siblings[target],siblings[index]
            self.start_block_on_new_line(siblings);self.refresh(select=path[:-1]+(target,))

    def set_budget(self):
        name=self.budget_name.currentText().strip()
        if name not in {f["name"] for f in walk(self.fields) if f["type"]=="int"}:self.message.setText("Chọn biến số nguyên đã có trong cấu trúc.");return
        try: value=self.budget_limit.value()
        except ValueError as error:self.message.setText(str(error));return
        self.budgets[name]=value if self.budget_limit.text().strip().isdigit() else self.budget_limit.text().strip();self.refresh()

    def clear_budget(self):
        self.budgets.pop(self.budget_name.currentText().strip(),None);self.refresh()

    def accept(self):
        if not self.fields:self.message.setText("Thêm ít nhất một thành phần Input.");return
        if self.template_dirty and not self.apply_template():return
        try: check_references(self.fields)
        except ValueError as error: self.message.setText(str(error));return
        super().accept()
