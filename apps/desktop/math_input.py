"""Exact, bounded integer arithmetic for author forms. Never executes Python source."""
from .ui_config import ui_caption, ui_text, ui_value
import ast
import re

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLineEdit

MAX_DIGITS = 1024 * 1024
MAX_BITS = MAX_DIGITS * 3322 // 1000
HELP = "Biểu thức số nguyên: 2^64-1, 10^5, (2+3)*4; + - * / %, ^, min/max và ngoặc."


def parse_math(text):
    text = str(text).strip().replace("−", "-").replace("×", "*").replace("÷", "/")
    if len(text) > 4096:
        raise ValueError("Biểu thức toán tối đa 4096 ký tự (số thập phân thuần vẫn theo quota 1 MiB).")
    if not text or not re.fullmatch(r"[A-Za-z0-9_+*/%^(),\s.-]+", text):
        raise ValueError(HELP)
    try:
        tree = ast.parse(text.replace("^", "**"), mode="eval").body
    except (SyntaxError, RecursionError, ValueError):
        raise ValueError("Biểu thức toán chưa hợp lệ. " + HELP) from None
    if sum(1 for _ in ast.walk(tree)) > 160:
        raise ValueError("Biểu thức có quá nhiều phép toán.")
    names = set()
    def check(node, depth=0):
        if depth > 24: raise ValueError("Biểu thức lồng quá sâu.")
        if isinstance(node, ast.Constant) and type(node.value) is int: return
        if isinstance(node, ast.Name) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,39}", node.id):
            names.add(node.id); return
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            check(node.operand, depth+1); return
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow)):
            check(node.left, depth+1); check(node.right, depth+1); return
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("min", "max") and len(node.args) == 2 and not node.keywords:
            for arg in node.args: check(arg, depth+1)
            return
        raise ValueError(HELP)
    check(tree)
    return text, tree, names


def _decimal(value):
    """Convert without the interpreter's 4300-digit global limit or changing it."""
    if value < 0: return "-" + _decimal(-value)
    if value.bit_length() < 12000: return str(value)
    half = (value.bit_length() * 30103 // 100000 + 1) // 2
    a, b = divmod(value, 10 ** half)
    return _decimal(a) + _decimal(b).zfill(half)


def normalize_math(text):
    text = str(text).strip().replace("−", "-").replace("×", "*").replace("÷", "/")
    power = re.fullmatch(r"([+-]?)10\s*\^\s*([0-9]{1,7})", text)
    if power:
        exponent = int(power[2])
        if exponent >= MAX_DIGITS: raise ValueError("Cận số vượt dung lượng Input 1 MiB.")
        return ("-" if power[1] == "-" else "") + "1" + "0" * exponent
    if re.fullmatch(r"[+-]?[0-9]+", text):
        if len(text) > MAX_DIGITS: raise ValueError("Cận số vượt dung lượng Input 1 MiB.")
        digits = text.lstrip("+-").lstrip("0") or "0"
        return ("-" if text.startswith("-") and digits != "0" else "") + digits
    _, tree, names = parse_math(text)
    if names: raise ValueError("Biểu thức hằng chưa có giá trị cho: " + ", ".join(sorted(names)))
    def evaluate(node):
        if isinstance(node, ast.Constant): value = node.value
        elif isinstance(node, ast.UnaryOp):
            value = evaluate(node.operand)
            if isinstance(node.op, ast.USub): value = -value
        elif isinstance(node, ast.Call):
            values = [evaluate(a) for a in node.args]
            value = (min if node.func.id == "min" else max)(values)
        else:
            a, b = evaluate(node.left), evaluate(node.right)
            if isinstance(node.op, ast.Add): value = a+b
            elif isinstance(node.op, ast.Sub): value = a-b
            elif isinstance(node.op, ast.Mult):
                if a and b and a.bit_length()+b.bit_length()-1 > MAX_BITS: raise ValueError("Kết quả toán vượt quota Input 1 MiB.")
                value = a*b
            elif isinstance(node.op, ast.Pow):
                if b < 0: raise ValueError("Số mũ phải là số nguyên không âm.")
                if abs(a) > 1 and (abs(a).bit_length()-1)*b > MAX_BITS: raise ValueError("Lũy thừa vượt quota Input 1 MiB.")
                value = pow(a,b)
            else:
                if b == 0: raise ValueError("Không được chia cho 0.")
                quotient = abs(a)//abs(b) * (-1 if (a<0)!=(b<0) else 1)
                value = a-b*quotient if isinstance(node.op, ast.Mod) else quotient
        if value.bit_length() > MAX_BITS: raise ValueError("Kết quả toán vượt quota Input 1 MiB.")
        return value
    result = _decimal(evaluate(tree))
    if len(result) > MAX_DIGITS: raise ValueError("Kết quả toán vượt quota Input 1 MiB.")
    return result


def bounded_math(text, minimum=0, maximum=100000):
    value = normalize_math(text)
    if len(value.lstrip("-")) > 20 or not minimum <= int(value) <= maximum:
        raise ValueError(f"Giá trị sau khi tính phải trong {minimum}…{maximum}.")
    return int(value)


class MathInput(QLineEdit):
    """Formula entry retaining the small numeric API used by the existing dialogs."""
    valueChanged = Signal()

    def __init__(self, minimum=0, maximum=100000, value=0, parent=None):
        super().__init__(str(value), parent)
        self.minimum, self.maximum = minimum, maximum
        self.setToolTip(ui_text(HELP)); self.setPlaceholderText(ui_text(ui_value('math_input.MathInput.__init__.setPlaceholderText.1.0')))
        self.textChanged.connect(self.valueChanged)

    def value(self): return bounded_math(self.text(), self.minimum, self.maximum)
    def setValue(self, value): self.setText(ui_caption(self, str(value)))
    def setRange(self, minimum, maximum): self.minimum, self.maximum = minimum, maximum
