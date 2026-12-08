"""Teacher-facing forms: structured inputs, generation groups, reference code and manual tests."""
from copy import deepcopy
import json
from pathlib import Path
import re
import unicodedata
import uuid

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialogButtonBox, QFileDialog, QFormLayout,
    QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
    QPlainTextEdit, QProgressBar, QPushButton, QSpinBox, QSplitter, QStackedWidget,
    QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)
from PySide6.QtGui import QFont

from .author_model import (MAX_INTEGER_TEXT, compact_bound, compare_integer_bounds, default_groups,
                          digest, integer_bound_json, normalize_integer_bound, preset_fields)
from .editor import CodeEditor
from .statement_view import NoticeLabel
from .icons import icon

from .window_controls import AppDialog as QDialog


PATTERNS = [
    ("random", "Ngẫu nhiên", "Lấy giá trị trong miền đã khai báo."),
    ("min", "Biên nhỏ nhất", "Kích thước và dữ liệu ở cận dưới."),
    ("max", "Biên lớn nhất", "Kích thước và dữ liệu ở cận trên."),
    ("near_min", "Sát biên nhỏ", "Cận dưới + 1 nếu miền cho phép."),
    ("near_max", "Sát biên lớn", "Cận trên − 1 nếu miền cho phép."),
    ("zero", "Toàn số 0", "Chỉ dùng khi miền dữ liệu cho phép 0; biến kích thước vẫn hợp lệ."),
    ("equal", "Tất cả bằng nhau", "Một giá trị/ký tự được lặp lại; không dùng cho dãy không trùng."),
    ("ascending", "Tăng dần", "Dãy hoặc chuỗi được sắp tăng."),
    ("descending", "Giảm dần", "Dãy hoặc chuỗi được sắp giảm."),
    ("alternating", "Xen kẽ hai biên", "Xen kẽ min/max hoặc hai ký tự biên."),
    ("few_distinct", "Nhiều giá trị trùng", "Dữ liệu chỉ dùng một vài giá trị trong miền."),
    ("positive", "Toàn số dương", "Chỉ lấy giá trị > 0 trong miền; không đổi biến kích thước."),
    ("negative", "Toàn số âm", "Chỉ lấy giá trị < 0 trong miền."),
    ("nonzero", "Không có số 0", "Lấy ngẫu nhiên, loại số 0; vẫn giữ miền dữ liệu."),
    ("even", "Toàn số chẵn", "Chỉ lấy các số chia hết cho 2, hỗ trợ số âm và BigNum."),
    ("odd", "Toàn số lẻ", "Chỉ lấy số lẻ; dãy unique cần đủ số lẻ trong miền."),
    ("palindrome", "Đối xứng", "Dãy/chuỗi đọc xuôi và ngược giống nhau."),
    ("almost_ascending", "Gần tăng dần", "Sắp tăng rồi hoán đổi một cặp kề nhau khác giá trị, nếu có."),
    ("almost_descending", "Gần giảm dần", "Sắp giảm rồi hoán đổi một cặp kề nhau khác giá trị, nếu có."),
    ("mountain", "Dạng đỉnh núi", "Tăng rồi giảm; có thể có phần tử bằng nhau."),
    ("valley", "Dạng thung lũng", "Giảm rồi tăng; có thể có phần tử bằng nhau."),
    ("sparse_zero", "Nhiều số 0", "Khoảng 90% phần tử là 0; miền phải cho phép 0."),
    ("single_nonzero", "Chỉ một phần tử khác 0", "Mỗi dãy/chuỗi/ma trận có đúng một phần tử khác 0 khi không rỗng."),
    ("runs", "Các đoạn lặp", "Mỗi đoạn 3 phần tử/ký tự lặp cùng một giá trị."),
]

def folded(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold().replace("đ", "d")) if not unicodedata.combining(c))


def pattern_category(key):
    if key in ("positive", "negative", "nonzero", "even", "odd"):
        return "numeric"
    if key in ("min", "max", "near_min", "near_max", "zero"):
        return "boundary"
    return "structure" if key != "random" else "random"


def load_source(path):
    with Path(path).open("rb") as source:
        data = source.read(5 * 1024 * 1024 + 1)
    if len(data) > 5 * 1024 * 1024:
        raise ValueError("Mã nguồn vượt 5 MiB.")
    return data.decode("utf-8-sig")


def dialog_buttons(dialog, layout):
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
    buttons.button(QDialogButtonBox.StandardButton.Save).setText("Lưu")
    buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Hủy")
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    return buttons


class SizePicker(QWidget):
    def __init__(self, names, value=10, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.mode = QComboBox()
        self.mode.addItem("Số cố định", None)
        for name in names:
            self.mode.addItem("Theo " + name, name)
        self.number = QSpinBox()
        self.number.setRange(0, 100000)
        self.number.setValue(value if isinstance(value, int) else 10)
        if isinstance(value, str):
            self.mode.setCurrentIndex(max(0, self.mode.findData(value)))
        self.number.setVisible(self.mode.currentData() is None)
        self.mode.currentIndexChanged.connect(lambda: self.number.setVisible(self.mode.currentData() is None))
        row.addWidget(self.mode, 1)
        row.addWidget(self.number)

    def value(self):
        return self.mode.currentData() if self.mode.currentData() is not None else self.number.value()


class FieldDialog(QDialog):
    def __init__(self, fields, index=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Trường dữ liệu Input")
        self.resize(520, 520)
        self.index = index
        self.fields = fields
        original = fields[index] if index is not None else dict(name="x", type="int", min=0, max=100)
        prior = fields[:index] if index is not None else fields
        names = [f["name"] for f in prior if f["type"] == "int"]
        layout = QVBoxLayout(self)
        heading = QLabel("Mỗi trường mô tả một phần Input")
        heading.setObjectName("dialogHeading")
        layout.addWidget(heading)
        self.form = QFormLayout()
        self.form.setVerticalSpacing(12)
        self.rows = {}
        layout.addLayout(self.form)
        self.name = QLineEdit(original["name"])
        self.kind = QComboBox()
        for label, key in [("Số nguyên", "int"), ("Dãy số nguyên", "array"), ("Chuỗi ký tự", "string"), ("Ma trận số nguyên", "matrix")]:
            self.kind.addItem(label, key)
        self.kind.setCurrentIndex(self.kind.findData(original["type"]))
        self.minimum = QLineEdit(str(original.get("min", 0)))
        self.maximum = QLineEdit(str(original.get("max", 100)))
        for bound in (self.minimum, self.maximum):
            bound.setMaxLength(MAX_INTEGER_TEXT)
            bound.setToolTip("Hỗ trợ BigNum, ví dụ 10^100 hoặc -10^100; lưu chính xác dạng thập phân.")
        self.length = SizePicker(names, original.get("length", 10))
        self.rows_picker = SizePicker(names, original.get("rows", 3))
        self.columns = SizePicker(names, original.get("cols", 3))
        self.alphabet = QLineEdit(original.get("alphabet", "abcdefghijklmnopqrstuvwxyz"))
        self.unique = QCheckBox("Các phần tử không trùng nhau")
        self.unique.setChecked(original.get("unique", False))
        self.order = QComboBox()
        for label, key in [("Không yêu cầu", "any"), ("Tăng dần", "ascending"), ("Giảm dần", "descending")]:
            self.order.addItem(label, key)
        self.order.setCurrentIndex(max(0, self.order.findData(original.get("order", "any"))))
        self.join = QCheckBox("Viết cùng dòng với trường trước (cách nhau bằng dấu cách)")
        self.join.setChecked(original.get("join_previous", False))
        for key, title, widget in [("name", "Tên (không dấu)", self.name), ("type", "Loại dữ liệu", self.kind),
                                   ("min", "Giá trị nhỏ nhất", self.minimum), ("max", "Giá trị lớn nhất", self.maximum),
                                   ("length", "Độ dài", self.length), ("rows", "Số hàng", self.rows_picker),
                                   ("cols", "Số cột", self.columns), ("alphabet", "Ký tự được phép", self.alphabet),
                                   ("unique", "Ràng buộc", self.unique), ("order", "Thứ tự", self.order), ("join", "Xuống dòng", self.join)]:
            label = QLabel(title)
            self.form.addRow(label, widget)
            self.rows[key] = (label, widget)
        self.message = NoticeLabel()
        layout.addWidget(self.message)
        hint = QLabel("Giá trị hỗ trợ BigNum, ví dụ 10^100. Độ dài tham chiếu số nguyên trước đó; kích thước tối đa 100000 phần tử, Input 1 MiB.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch()
        dialog_buttons(self, layout)
        self.kind.currentIndexChanged.connect(self.update_fields)
        self.update_fields()

    def update_fields(self):
        kind = self.kind.currentData()
        visible = dict(min=kind != "string", max=kind != "string", length=kind in ("array", "string"),
                       rows=kind == "matrix", cols=kind == "matrix", alphabet=kind == "string",
                       unique=kind == "array", order=kind == "array", join=kind == "int" and (self.index != 0 and bool(self.fields)))
        for key, show in visible.items():
            for widget in self.rows[key]:
                widget.setVisible(show)

    def values(self):
        kind = self.kind.currentData()
        name = self.name.text().strip()
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,39}", name):
            raise ValueError("Tên cần bắt đầu bằng chữ, dùng chữ không dấu/số/_, tối đa 40 ký tự.")
        if any(f["name"] == name for i, f in enumerate(self.fields) if i != self.index):
            raise ValueError("Tên trường đã có; chọn tên khác.")
        value = dict(name=name, type=kind)
        if kind != "string":
            lower, upper = normalize_integer_bound(self.minimum.text()), normalize_integer_bound(self.maximum.text())
            if compare_integer_bounds(lower, upper) > 0:
                raise ValueError("Giá trị nhỏ nhất phải ≤ giá trị lớn nhất.")
            value.update(min=integer_bound_json(lower), max=integer_bound_json(upper))
        if kind in ("array", "string"):
            value["length"] = self.length.value()
        if kind == "matrix":
            value.update(rows=self.rows_picker.value(), cols=self.columns.value())
        if kind == "string":
            value["alphabet"] = self.alphabet.text()
            if not value["alphabet"]:
                raise ValueError("Chọn ít nhất một ký tự cho chuỗi.")
        if kind == "array":
            value.update(unique=self.unique.isChecked(), order=self.order.currentData())
        if kind == "int" and self.index != 0 and bool(self.fields):
            value["join_previous"] = self.join.isChecked()
        return value

    def accept(self):
        try:
            self.values()
        except ValueError as error:
            self.message.setText(str(error))
            return
        super().accept()


class ReferenceDialog(QDialog):
    def __init__(self, draft, preferences, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Lời giải mẫu của giáo viên")
        self.resize(800, 650)
        self.pending = {s["language"]: deepcopy(s) for s in draft.document["solutions"]}
        self.active = draft.payload["reference_language"]
        self.loading = False
        layout = QVBoxLayout(self)
        title = QLabel("Lời giải dùng để tạo Output")
        title.setObjectName("dialogHeading")
        layout.addWidget(title)
        hint = QLabel("Lời giải này sẽ chạy cho từng Input. Khi sửa code, Output liên quan cần được tạo lại.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        row = QHBoxLayout()
        self.language = QComboBox()
        self.language.addItem("Python", "python")
        self.language.addItem("C++17", "cpp")
        self.language.setCurrentIndex(self.language.findData(self.active))
        row.addWidget(self.language)
        choose = QPushButton("Nạp từ file…")
        choose.setIcon(icon("folder"))
        choose.clicked.connect(self.import_source)
        row.addWidget(choose)
        row.addStretch()
        layout.addLayout(row)
        self.tabs = QTabWidget()
        self.code = CodeEditor()
        self.code.apply_preferences(preferences)
        self.code.setPlaceholderText("Dán hoặc nạp lời giải C++/Python đúng cho bài toán.")
        self.explanation = QPlainTextEdit()
        self.explanation.setPlaceholderText("Giải thích lời giải (Markdown, không bắt buộc).")
        self.tabs.addTab(self.code, "Mã nguồn")
        self.tabs.addTab(self.explanation, "Giải thích")
        layout.addWidget(self.tabs, 1)
        self.message = NoticeLabel()
        layout.addWidget(self.message)
        dialog_buttons(self, layout)
        self.language.currentIndexChanged.connect(self.change_language)
        self.load_active()

    def save_active(self):
        self.pending[self.active] = dict(language=self.active, source=self.code.toPlainText(), explanation_md=self.explanation.toPlainText())

    def load_active(self):
        solution = self.pending.get(self.active, {})
        self.code.set_language(self.active)
        self.code.setPlainText(solution.get("source", ""))
        self.explanation.setPlainText(solution.get("explanation_md", ""))

    def change_language(self):
        self.save_active()
        self.active = self.language.currentData()
        self.load_active()

    def import_source(self):
        path, _ = QFileDialog.getOpenFileName(self, "Chọn lời giải", "", "Code (*.py *.cpp *.cc *.cxx)")
        if path:
            try:
                source = load_source(path)
                self.language.setCurrentIndex(self.language.findData("python" if Path(path).suffix.lower() == ".py" else "cpp"))
                self.code.setPlainText(source)
            except (OSError, ValueError) as error:
                self.message.setText(str(error))

    def accept(self):
        self.save_active()
        if any(len(s["source"].encode("utf-8")) > 5 * 1024 * 1024 for s in self.pending.values()):
            self.message.setText("Lời giải vượt 5 MiB.")
            return
        super().accept()


class TestDialog(QDialog):
    def __init__(self, test=None, parent=None, *, ready=None, embedded=False):
        super().__init__(parent, Qt.WindowType.Widget if embedded else Qt.WindowType.Dialog)
        self.embedded = embedded
        self.setWindowTitle("Input / Output của test")
        self.resize(800, 580)
        self.original = deepcopy(test) if test else None
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.identity = QLineEdit(test["id"] if test else "manual-" + uuid.uuid4().hex[:12])
        self.identity.setReadOnly(test is not None)
        self.sample = QCheckBox("Dùng làm một trong 3 ví dụ cho học sinh")
        self.sample.setChecked(bool(test and test["visibility"] == "sample"))
        form.addRow("ID test", self.identity)
        form.addRow(self.sample)
        layout.addLayout(form)
        split = QSplitter()
        self.input = QPlainTextEdit()
        self.input.setPlaceholderText("Input (có thể rỗng).")
        self.output = QPlainTextEdit()
        self.output.setPlaceholderText("Output (để trống và chưa xác nhận nếu cần chạy lời giải mẫu).")
        for title, widget in [("Input", self.input), ("Output", self.output)]:
            host = QWidget(); column = QVBoxLayout(host)
            column.addWidget(QLabel(title)); column.addWidget(widget)
            widget.setFont(QFont("Consolas", 11))
            split.addWidget(host)
        layout.addWidget(split, 1)
        self.input.setPlainText(test["input"] if test else "")
        self.output.setPlainText(test.get("answer", "") if test else "")
        self.confirm = QCheckBox("Tôi đã kiểm tra đáp án thủ công (kể cả khi Output rỗng)")
        self.initially_confirmed = bool(test and "answer" in test) if ready is None else ready
        self.confirm.setChecked(self.initially_confirmed)
        layout.addWidget(self.confirm)
        self.input.textChanged.connect(lambda: self.confirm.setChecked(False))
        self.output.textChanged.connect(lambda: self.confirm.setChecked(False))
        self.message = NoticeLabel(); layout.addWidget(self.message)
        if not embedded:
            dialog_buttons(self, layout)

    def values(self):
        value = deepcopy(self.original) if self.original else {}
        value.update(id=self.identity.text().strip(), input=self.input.toPlainText(),
                     visibility="sample" if self.sample.isChecked() else "private")
        answer = self.output.toPlainText()
        if self.original:
            normalize = lambda text: text.replace("\r\n", "\n").replace("\r", "\n")
            if value["input"] == normalize(self.original["input"]):
                value["input"] = self.original["input"]
            if "answer" in self.original and answer == normalize(self.original["answer"]):
                answer = self.original["answer"]
        if self.confirm.isChecked():
            value["answer"] = answer
            unchanged = self.original and self.original["input"] == value["input"] and self.original.get("answer") == answer
            if not unchanged or not self.initially_confirmed or "answer_origin" not in value:
                value["answer_origin"] = dict(kind="manual", input_hash=digest(value["input"]))
        elif answer or (self.original and "answer" in self.original):
            value["answer"] = answer
            value["answer_origin"] = dict(kind="unconfirmed", input_hash="")
        else:
            value.pop("answer", None); value.pop("answer_origin", None)
        return value

    def keyPressEvent(self, event):
        if self.embedded:
            QWidget.keyPressEvent(self, event)
        else:
            super().keyPressEvent(event)

    def accept(self):
        value = self.values()
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value["id"]) or any(len(value.get(k, "").encode("utf-8")) > 1024 * 1024 for k in ("input", "answer")):
            self.message.setText("ID không hợp lệ hoặc Input/Output vượt 1 MiB.")
            return
        super().accept()


class SamplesDialog(QDialog):
    def __init__(self, draft, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Nhập tay 3 test mẫu cho học sinh")
        self.resize(880, 650)
        self.updates = []
        layout = QVBoxLayout(self)
        heading = QLabel("Test mẫu · giáo viên tự nhập"); heading.setObjectName("dialogHeading")
        layout.addWidget(heading)
        hint = QLabel("Nhập Input và Output cho tối đa 3 ví dụ. Xác nhận đáp án đã kiểm tra. Test sinh tự động sẽ nằm riêng trong bộ test chấm.")
        hint.setWordWrap(True); layout.addWidget(hint)
        tabs = QTabWidget(); layout.addWidget(tabs, 1)
        existing = [test for test in draft.tests if test["visibility"] == "sample"]
        self.forms = []
        for index in range(3):
            test = existing[index] if index < len(existing) else None
            form = TestDialog(test, self, ready=draft.ready(test) if test else False, embedded=True)
            form.layout().itemAt(0).layout().setRowVisible(form.identity, False)
            form.sample.setText("Dùng ví dụ này cho học sinh")
            form.input.textChanged.connect(lambda f=form: f.sample.setChecked(True))
            form.output.textChanged.connect(lambda f=form: f.sample.setChecked(True))
            tabs.addTab(form, f"Mẫu {index+1}")
            self.forms.append(form)
        self.message = NoticeLabel(); layout.addWidget(self.message)
        dialog_buttons(self, layout)

    def accept(self):
        from .author_model import ProblemDraft
        try:
            updates = [form.values() for form in self.forms if form.original or form.sample.isChecked()]
            ProblemDraft._check_tests(updates)
            self.updates = updates
        except ValueError as error:
            self.message.setText(str(error)); return
        super().accept()


class GenerationDialog(QDialog):
    allows_autosave = True
    requested = Signal(object)
    reference_requested = Signal()
    cancel_requested = Signal()
    settings_saved = Signal(object)

    def __init__(self, settings, preferences, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sinh test cho bài toán")
        self.resize(980, min(820, self.screen().availableGeometry().height() - 70))
        self.settings = deepcopy(settings)
        self.fields = deepcopy(settings["nocode"]["fields"])
        self.busy = False
        self.close_when_done = False
        self.preview_key = None
        layout = QVBoxLayout(self)
        title = QLabel("Thiết kế bộ test")
        title.setObjectName("dialogHeading")
        layout.addWidget(title)
        introduction = QHBoxLayout()
        introduction.addWidget(QLabel("Input hợp lệ → lời giải mẫu tạo Output → lưu cả lô vào bản soạn."), 1)
        self.reference_button = QPushButton("Lời giải mẫu…")
        self.reference_button.setIcon(icon("code"))
        self.reference_button.clicked.connect(self.reference_requested)
        introduction.addWidget(self.reference_button)
        layout.addLayout(introduction)
        self.modes = QTabWidget()
        layout.addWidget(self.modes, 1)
        nocode = QWidget(); no_layout = QVBoxLayout(nocode)
        steps = QHBoxLayout()
        self.pages = QStackedWidget()
        self.step_buttons = []
        for index, label in enumerate(("1. Cấu trúc Input", "2. Nhóm tình huống", "3. Xem trước")):
            button = QPushButton(label)
            button.setObjectName("authorStep")
            button.setCheckable(True)
            button.clicked.connect(lambda _=False, i=index: self.set_step(i))
            steps.addWidget(button); self.step_buttons.append(button)
        no_layout.addLayout(steps)
        no_layout.addWidget(self.pages, 1)
        structure = QWidget(); structure_layout = QVBoxLayout(structure)
        row = QHBoxLayout()
        self.preset = QComboBox()
        for label, key in [("Dãy số: n rồi n phần tử", "array"), ("Một số nguyên", "scalar"),
                           ("BigNum: số nguyên lớn đến 10^100 (tùy chỉnh)", "bigint"),
                           ("Chuỗi có độ dài n", "string"), ("Ma trận r × c", "matrix")]:
            self.preset.addItem(label, key)
        row.addWidget(self.preset, 1)
        apply = QPushButton("Dùng cấu trúc này")
        apply.clicked.connect(self.apply_preset)
        row.addWidget(apply); structure_layout.addLayout(row)
        self.field_list = QListWidget()
        structure_layout.addWidget(self.field_list, 1)
        row = QHBoxLayout()
        for label, callback in [("Thêm trường…", self.add_field), ("Sửa trường…", self.edit_field), ("Xóa trường", self.remove_field)]:
            button = QPushButton(label); button.clicked.connect(callback); row.addWidget(button)
        structure_layout.addLayout(row)
        note = QLabel("Mỗi trường tạo một dòng. Có thể ghép các số nguyên cùng dòng; độ dài dãy/chuỗi/ma trận tham chiếu biến đã khai báo trước.")
        note.setWordWrap(True); structure_layout.addWidget(note)
        self.pages.addWidget(structure)
        scenarios = QWidget(); scenario_layout = QVBoxLayout(scenarios)
        row = QHBoxLayout()
        row.addWidget(QLabel("Tổng test mới"))
        self.total_count = QSpinBox(); self.total_count.setRange(1, 500)
        old_total = sum(g["count"] for g in settings["nocode"].get("groups", default_groups()))
        self.total_count.setValue(settings["nocode"].get("total_count", old_total or 10))
        self.total_count.setToolTip("Không bao gồm 3 test mẫu đã nhập. Phần còn lại sau các nhóm tình huống sẽ tự sinh random.")
        row.addWidget(self.total_count)
        row.addWidget(QLabel("Seed tái lập"))
        self.seed = QLineEdit(str(settings["nocode"].get("seed", 2027)))
        self.seed.setToolTip("Cùng cấu hình và seed sẽ sinh lại cùng Input.")
        row.addWidget(self.seed); scenario_layout.addLayout(row)
        row = QHBoxLayout(); row.addWidget(QLabel("Phân bố random"))
        self.distribution = QComboBox()
        for title, key in [("Đều trong toàn miền", "uniform"), ("Thiên về hai biên", "boundary"),
                           ("Gần 0 / cận gần 0", "near_zero"), ("Tập trung quanh một cụm", "clustered")]:
            self.distribution.addItem(title, key)
        self.distribution.setCurrentIndex(max(0, self.distribution.findData(settings["nocode"].get("distribution", "uniform"))))
        row.addWidget(self.distribution, 1); scenario_layout.addLayout(row)
        row = QHBoxLayout()
        self.pattern_search = QLineEdit(); self.pattern_search.setPlaceholderText("Tìm tình huống: chẵn, đối xứng, gần tăng…")
        self.category = QComboBox()
        for title, key in [("Tất cả tình huống", "all"), ("Biên giá trị", "boundary"),
                           ("Tính chất số", "numeric"), ("Cấu trúc dãy / chuỗi", "structure")]:
            self.category.addItem(title, key)
        row.addWidget(self.pattern_search, 1); row.addWidget(self.category); scenario_layout.addLayout(row)
        self.groups = QTableWidget(len(PATTERNS), 4)
        self.groups.setHorizontalHeaderLabels(["Dùng", "Tình huống", "Số test", "Kích thước"])
        self.groups.verticalHeader().hide()
        self.groups.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col in (0, 2, 3):
            self.groups.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.groups.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.groups.setColumnWidth(3, 190)
        self.group_controls = []
        existing = {g["pattern"]: g for g in settings["nocode"].get("groups", default_groups())}
        for index, (key, label, hint) in enumerate(PATTERNS):
            config = existing.get(key)
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            check.setCheckState(Qt.CheckState.Checked if config else Qt.CheckState.Unchecked)
            self.groups.setItem(index, 0, check)
            item = QTableWidgetItem(label); item.setToolTip(hint)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.groups.setItem(index, 1, item)
            count = QSpinBox(); count.setRange(1, 500); count.setValue(config["count"] if config else 1); count.setFixedWidth(92)
            if key == "random":
                check.setFlags(Qt.ItemFlag.ItemIsEnabled)
                count.setRange(0, 500); count.setReadOnly(True)
                item.setText("Random · tự lấp phần còn lại")
                item.setToolTip("Tổng test mới trừ số test của các nhóm đã chọn. Không cần nhập số random riêng.")
            sizes = QComboBox()
            sizes.setMinimumWidth(170)
            for text, value in [("Theo nhóm biên", "auto"), ("Nhỏ nhất", "min"), ("Lớn nhất", "max"), ("Ngẫu nhiên", "random")]:
                sizes.addItem(text, value)
            sizes.setCurrentIndex(max(0, sizes.findData(config.get("size_mode", "auto") if config else "auto")))
            self.groups.setCellWidget(index, 2, count); self.groups.setCellWidget(index, 3, sizes)
            self.groups.setRowHeight(index, 43)
            self.group_controls.append((key, config.get("id", key) if config else key, check, count, sizes))
        scenario_layout.addWidget(self.groups, 1)
        self.group_summary = QLabel()
        self.group_summary.setObjectName("readerCaption")
        scenario_layout.addWidget(self.group_summary)
        self.groups.itemChanged.connect(self.update_group_summary)
        for _, _, _, count, _ in self.group_controls:
            count.valueChanged.connect(self.update_group_summary)
        self.total_count.valueChanged.connect(self.update_group_summary)
        self.update_group_summary()
        self.pattern_search.textChanged.connect(self.filter_patterns)
        self.category.currentIndexChanged.connect(self.filter_patterns)
        note = QLabel("Chọn số test cho các tình huống cần kiểm tra; phần còn lại tự random. Kích thước lớn nhất dùng để stress test. Nhóm không phù hợp miền/unique sẽ được báo trước khi sinh.")
        note.setWordWrap(True); scenario_layout.addWidget(note)
        self.pages.addWidget(scenarios)
        preview = QWidget(); preview_layout = QVBoxLayout(preview)
        self.preview_tabs = QTabWidget()
        preview_layout.addWidget(QLabel("Xem trước 3 Input đầu bằng cùng engine và seed sẽ dùng khi tạo bộ test."))
        preview_layout.addWidget(self.preview_tabs, 1)
        self.pages.addWidget(preview)
        self.modes.addTab(nocode, "NoCode · chọn cấu trúc và tình huống")
        file_page = QWidget(); file_layout = QVBoxLayout(file_page)
        file_form = QFormLayout()
        self.file_path = QLineEdit(settings["file"].get("path", ""))
        self.file_path.setReadOnly(True)
        file_row = QHBoxLayout(); file_row.addWidget(self.file_path, 1)
        choose = QPushButton("Chọn file…"); choose.clicked.connect(self.choose_generator); file_row.addWidget(choose)
        file_form.addRow("File sinh C++/Python", file_row)
        self.file_mode = QComboBox()
        self.file_mode.addItem("Mỗi lần chạy: stdout là một Input", "stdout")
        self.file_mode.addItem("Chạy một lần: tạo các file .in/.inp và .out/.ans", "folder")
        self.file_mode.setCurrentIndex(max(0, self.file_mode.findData(settings["file"].get("file_mode", "stdout"))))
        file_form.addRow("Cách nhận test", self.file_mode)
        self.file_count = QSpinBox(); self.file_count.setRange(1, 500); self.file_count.setValue(settings["file"].get("count", 10))
        file_form.addRow("Số test / trần số file Input", self.file_count)
        self.file_seed = QLineEdit(str(settings["file"].get("seed", 2027)))
        file_form.addRow("Seed", self.file_seed)
        file_layout.addLayout(file_form)
        hint = QLabel("File nhận argv: seed, index (1-based; index 0 khi sinh cả thư mục). Có MAGIDE_SEED, MAGIDE_INDEX, MAGIDE_OUTPUT_DIR. Chỉ chạy bản mã hiển thị dưới đây; thiếu Output sẽ dùng lời giải mẫu.")
        hint.setWordWrap(True); file_layout.addWidget(hint)
        self.file_code = CodeEditor(); self.file_code.apply_preferences(preferences); self.file_code.setReadOnly(True)
        self.file_code.set_language(settings["file"].get("language", "python"))
        self.file_code.setPlainText(settings["file"].get("source", ""))
        file_layout.addWidget(self.file_code, 1)
        self.modes.addTab(file_page, "Dùng file sinh")
        row = QHBoxLayout()
        row.addWidget(QLabel("Giới hạn mỗi lần chạy file/lời giải"))
        self.timeout = QSpinBox(); self.timeout.setRange(1, 60); self.timeout.setValue(settings.get("wall_ms", 3000) // 1000); self.timeout.setSuffix(" giây")
        row.addWidget(self.timeout); row.addStretch(); layout.addLayout(row)
        self.message = NoticeLabel(); layout.addWidget(self.message)
        self.progress = QProgressBar(); self.progress.setRange(0, 1); self.progress.setValue(0); layout.addWidget(self.progress)
        row = QHBoxLayout()
        self.preview_button = QPushButton("Xem trước 3 Input")
        self.preview_button.clicked.connect(self.request_preview)
        row.addWidget(self.preview_button)
        self.create_button = QPushButton("Tạo và lưu test")
        self.create_button.setObjectName("primaryButton")
        self.create_button.clicked.connect(self.request_create)
        row.addWidget(self.create_button)
        self.stop_button = QPushButton("Dừng sinh")
        self.stop_button.clicked.connect(self.cancel_requested)
        self.stop_button.setEnabled(False); row.addWidget(self.stop_button)
        row.addStretch()
        close = QPushButton("Đóng"); close.clicked.connect(self.reject); row.addWidget(close)
        layout.addLayout(row)
        self.modes.currentChanged.connect(self.mode_changed)
        self.refresh_fields(); self.set_step(0); self.mode_changed()
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)

    def set_step(self, index):
        self.pages.setCurrentIndex(index)
        for i, button in enumerate(self.step_buttons):
            button.setChecked(i == index)

    def update_group_summary(self, *_):
        if getattr(self, "_updating_groups", False):
            return
        self._updating_groups = True
        try:
            fixed = sum(count.value() for key, _, check, count, _ in self.group_controls if key != "random" and check.checkState() == Qt.CheckState.Checked)
            remaining = max(0, self.total_count.value() - fixed)
            _, _, check, count, _ = next(group for group in self.group_controls if group[0] == "random")
            count.setValue(remaining)
            check.setCheckState(Qt.CheckState.Checked if remaining else Qt.CheckState.Unchecked)
            self.group_summary.setText(f"{fixed} test tình huống + {remaining} random = {fixed+remaining}/{self.total_count.value()} test mới" +
                                       (" · nhóm đã chọn vượt tổng; tăng tổng hoặc giảm nhóm" if fixed > self.total_count.value() else " · test mẫu nhập riêng"))
        finally:
            self._updating_groups = False

    def filter_patterns(self, *_):
        query, category = folded(self.pattern_search.text()), self.category.currentData()
        for row, (key, label, hint) in enumerate(PATTERNS):
            show = key == "random" or ((category == "all" or pattern_category(key) == category) and query in folded(label + " " + hint))
            self.groups.setRowHidden(row, not show)

    def refresh_fields(self):
        self.field_list.clear()
        for field in self.fields:
            kind = field["type"]
            if kind == "int":
                description = f"Số nguyên [{compact_bound(field['min'])}, {compact_bound(field['max'])}]"
            elif kind == "string":
                description = f"Chuỗi · độ dài {field['length']} · ký tự: {field['alphabet']}"
            else:
                dimensions = f"{field['rows']} × {field['cols']}" if kind == "matrix" else str(field["length"])
                description = f"{'Ma trận' if kind == 'matrix' else 'Dãy'} · {dimensions} phần tử · [{compact_bound(field['min'])}, {compact_bound(field['max'])}]"
                if field.get("unique"):
                    description += " · không trùng"
            self.field_list.addItem(f"{field['name']}   —   {description}" + (" · cùng dòng trước" if field.get("join_previous") else ""))

    def apply_preset(self):
        self.fields = preset_fields(self.preset.currentData())
        self.refresh_fields(); self.preview_key = None

    def add_field(self):
        if len(self.fields) >= 32:
            self.message.setText("Tối đa 32 trường."); return
        dialog = FieldDialog(self.fields, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.fields.append(dialog.values()); self.refresh_fields(); self.preview_key = None

    def edit_field(self):
        index = self.field_list.currentRow()
        if index < 0:
            return
        dialog = FieldDialog(self.fields, index, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.fields[index] = dialog.values(); self.refresh_fields(); self.preview_key = None

    def remove_field(self):
        index = self.field_list.currentRow()
        if index >= 0:
            name = self.fields[index]["name"]
            if any(f.get(key) == name for f in self.fields[index+1:] for key in ("length", "rows", "cols")):
                self.message.setText("Trường khác đang dùng kích thước này; đổi tham chiếu trước khi xóa."); return
            self.fields.pop(index); self.refresh_fields(); self.preview_key = None

    @staticmethod
    def parse_seed(text):
        value = int(text)
        if not 0 <= value < 2**64:
            raise ValueError("Seed cần là số nguyên từ 0 đến 2^64−1.")
        return value

    def config(self):
        groups = [dict(id=identity, pattern=key, count=count.value(), size_mode=sizes.currentData())
                  for key, identity, check, count, sizes in self.group_controls if check.checkState() == Qt.CheckState.Checked]
        if not self.fields or not groups:
            raise ValueError("Thêm trường dữ liệu và chọn ít nhất một nhóm tình huống.")
        if sum(group["count"] for group in groups) != self.total_count.value():
            raise ValueError("Nhóm đã chọn vượt tổng test mới; tăng tổng hoặc giảm số test của nhóm.")
        return dict(seed=self.parse_seed(self.seed.text()), fields=deepcopy(self.fields), groups=groups,
                    total_count=self.total_count.value(), distribution=self.distribution.currentData())

    def settings_snapshot(self):
        value = deepcopy(self.settings)
        value["wall_ms"] = self.timeout.value() * 1000
        try:
            value["nocode"] = self.config()
        except ValueError:
            if self.modes.currentIndex() == 0:
                raise
        try:
            seed = self.parse_seed(self.file_seed.text())
        except ValueError:
            if self.modes.currentIndex() == 1:
                raise
            seed = value["file"].get("seed", 2027)
        value["file"].update(path=self.file_path.text(), source=self.file_code.toPlainText(), language=self.file_code.language,
                              file_mode=self.file_mode.currentData(), count=self.file_count.value(), seed=seed)
        return value

    def choose_generator(self):
        path, _ = QFileDialog.getOpenFileName(self, "Chọn file sinh", "", "File sinh (*.py *.cpp *.cc *.cxx)")
        if path:
            try:
                source = load_source(path)
                self.file_path.setText(path)
                self.file_code.set_language("python" if Path(path).suffix.lower() == ".py" else "cpp")
                self.file_code.setPlainText(source)
                self.settings["file"]["name"] = Path(path).name
            except (OSError, ValueError) as error:
                self.message.setText(str(error))

    def mode_changed(self):
        self.preview_button.setVisible(self.modes.currentIndex() == 0)
        self.message.clear()
        self.progress.setRange(0, 1); self.progress.setValue(0)

    def request_preview(self):
        try:
            config = self.config()
            self.settings_saved.emit(self.settings_snapshot())
            self.requested.emit(dict(mode="preview", config=config, wall_ms=self.timeout.value()*1000))
        except ValueError as error:
            self.message.setText(str(error))

    def request_create(self):
        try:
            settings = self.settings_snapshot()
            if self.modes.currentIndex() == 0:
                config = settings["nocode"]
                if self.preview_key != json.dumps(config, sort_keys=True):
                    self.message.setText("Xem trước 3 Input bằng cấu hình hiện tại trước khi tạo hàng loạt.")
                    self.request_preview(); return
                request = dict(mode="nocode", config=config)
            else:
                file = settings["file"]
                if not file["source"].strip():
                    raise ValueError("Chọn file sinh C++ hoặc Python trước.")
                request = dict(mode="file", generator=dict(language=file["language"], source=file["source"]),
                               file_mode=file["file_mode"], count=file["count"], seed=file["seed"])
            request["wall_ms"] = self.timeout.value()*1000
            self.settings_saved.emit(settings)
            self.requested.emit(request)
        except ValueError as error:
            self.message.setText(str(error))

    def set_busy(self, busy):
        self.busy = busy
        self.reference_button.setEnabled(not busy)
        self.modes.setEnabled(not busy)
        self.preview_button.setEnabled(not busy)
        self.create_button.setEnabled(not busy)
        self.stop_button.setEnabled(busy)
        self.timeout.setEnabled(not busy)
        if busy:
            self.message.setText("Đang xử lý; có thể Dừng sinh. Bộ test cũ chưa thay đổi.")
            self.progress.setRange(0, 0)

    def job_event(self, event, result):
        if event == "author_progress":
            total = result.get("total")
            if total:
                self.progress.setRange(0, total); self.progress.setValue(result.get("completed", 0))
            phase = result.get("phase")
            self.message.setText("Đang biên dịch " + result.get("label", "") if phase == "compile" else
                                 f"{'Sinh Input' if phase == 'generate' else 'Tạo Output'} · {result.get('completed', 0)}/{total or '?'}")
        elif event == "finished":
            self.set_busy(False)
            self.progress.setRange(0, 1); self.progress.setValue(1 if result.get("status") == "ok" else 0)
            if result.get("status") == "ok" and result.get("mode") == "preview":
                self.preview_tabs.clear()
                for preview in result["previews"]:
                    text = QPlainTextEdit(); text.setReadOnly(True); text.setFont(QFont("Consolas", 11))
                    suffix = f"\n\n[Preview thu gọn; Input đầy đủ {preview['bytes']} byte]" if preview["bytes"] > 4096 else ""
                    text.setPlainText(preview["input"] + suffix)
                    self.preview_tabs.addTab(text, preview["id"])
                self.preview_key = json.dumps(self.config(), sort_keys=True)
                self.set_step(2)
                self.message.setText(f"Cấu hình hợp lệ · sẽ tạo {result['count']} test. Bấm Tạo và lưu test khi đã kiểm tra Input.")
            elif result.get("status") == "ok":
                self.message.setText(f"Đã tạo và lưu {result.get('count', 0)} test vào bản soạn.")
                self.accept()
            else:
                self.message.setText(result.get("message", "Không tạo được test.") + ("\n" + result["diagnostic"] if result.get("diagnostic") else ""))
            if self.close_when_done:
                self.reject()

    def reject(self):
        if self.busy:
            self.close_when_done = True
            self.cancel_requested.emit()
            return
        try:
            self.settings_saved.emit(self.settings_snapshot())
        except ValueError:
            pass
        super().reject()
