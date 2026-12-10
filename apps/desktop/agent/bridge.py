"""Explicit context snapshots and guarded one-undo document proposals."""
from ..ui_config import ui_value, ui_text
from dataclasses import dataclass
from copy import deepcopy
import difflib
import hashlib
import json
from pathlib import Path
import re
import weakref

from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QDialogButtonBox, QLabel, QPlainTextEdit, QVBoxLayout

from ..problem_editor import ProblemEditor
from ..problem_ui import public_problem


from ..window_controls import AppDialog as QDialog


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def content_revision(owner, target):
    # Markdown highlighting changes QTextDocument formatting revisions. The
    # teacher editor tracks actual draft edits separately, including edit/undo.
    return owner.revision if isinstance(owner, ProblemEditor) else target.document().revision()


@dataclass
class Snapshot:
    owner: object
    target: object
    source: str
    revision: int
    hash: str
    name: str
    scope: str
    owner_revision: int = 0


def build_context(window, choices):
    owner = window.editor
    teacher = isinstance(owner, ProblemEditor)
    target = owner.statement_editor if teacher else owner
    source = target.toPlainText()
    cursor = target.textCursor()
    scope = "selection" if cursor.hasSelection() else "full"
    name = "Đề Markdown" if teacher else Path(owner.property("filePath") or "Chưa đặt tên").name
    snapshot = Snapshot(weakref.ref(owner), weakref.ref(target), source, content_revision(owner, target), digest(source), name, scope, getattr(owner, "revision", 0))
    context = dict(role="teacher" if teacher else "student")
    if choices.get("document"):
        context["document"] = dict(name=name, language="markdown" if teacher else owner.language,
                                   scope=scope, hash=snapshot.hash,
                                   source=cursor.selectedText().replace("\u2029", "\n") if cursor.hasSelection() else source)
    if choices.get("problem"):
        problem = owner.draft.document if teacher else window.problem
        if problem:
            context["problem"] = public_problem(problem)
            if teacher:
                # No reference source, hidden tests, provenance or private answer is attached implicitly.
                settings = owner.draft.payload.get("generator_settings", {}).get("nocode", {})
                context["generator"] = {key: settings[key] for key in ("fields", "groups", "seed", "budgets") if key in settings}
    if choices.get("input"):
        context["input"] = window.input_box.toPlainText()
    if choices.get("results"):
        context["results"] = dict(summary=window.result_label.text(),
                                  note="Tóm tắt hiển thị; không đính kèm private test hoặc lời giải mẫu.")
        manual = getattr(window, "gam", None)
        if manual and manual.last_execution:
            context["results"]["gam_run"] = manual.last_execution
    if len(json.dumps(context, ensure_ascii=False).encode("utf-8")) > 192 * 1024:
        raise ValueError("Ngữ cảnh quá lớn (tối đa 192 KiB). Chọn vùng code nhỏ hơn hoặc bỏ bớt mục đính kèm.")
    return context, snapshot


def proposal(text):
    matches = list(re.finditer(r"```(magide-edit|magide-file|magide-generator)\s*\n(.*?)\n```", text, re.S))
    if not matches:
        raise ValueError("AI chưa gửi bản sửa có cấu trúc. Hãy yêu cầu bản đầy đủ với khối magide-edit hoặc magide-file.")
    if len(matches) != 1:
        raise ValueError("Có nhiều đề xuất cùng lúc. Yêu cầu AI trả đúng một bản để tránh chọn nhầm.")
    match = matches[0]
    try:
        value = json.loads(match.group(2))
        if not isinstance(value, dict):
            raise ValueError()
        if match.group(1) == "magide-generator":
            if not isinstance(value.get("recipe"), str) or not isinstance(value.get("parameters", {}), dict):
                raise ValueError()
            return match.group(1), value
        if not isinstance(value.get("source"), str) or len(value["source"].encode("utf-8")) > 192 * 1024 or "\x00" in value["source"]:
            raise ValueError()
        if match.group(1) == "magide-file" and value.get("language") not in ("python", "cpp"):
            raise ValueError()
    except (ValueError, TypeError):
        raise ValueError("Bản sửa không đúng JSON/source hoặc vượt 192 KiB. Chưa thay đổi tài liệu.") from None
    return match.group(1), value


def generator_settings(value, original):
    from ..generation_model import RECIPES, coverage, defaults, recipe_fields, structured
    from ..math_input import bounded_math
    recipes = {r[0] for r in RECIPES} - {"custom"}
    recipe = value.get("recipe")
    if recipe not in recipes:
        raise ValueError("Mẫu sinh chưa hỗ trợ. Dùng mẫu có sẵn hoặc yêu cầu tạo file sinh cho cấu trúc riêng.")
    parameters = defaults()
    options = value.get("parameters", {})
    if not isinstance(options, dict) or set(options) - set(parameters):
        raise ValueError("Tham số bộ sinh không đúng mẫu.")
    for key, default in parameters.items():
        if key in options and isinstance(default, bool) and not isinstance(options[key], bool):
            raise ValueError("Tham số bật/tắt bộ sinh phải là boolean.")
    parameters.update(options)
    try:
        fields, budgets = recipe_fields(recipe, parameters)
        count = bounded_math(str(value.get("count", 10)), 1, 500)
        seed_text = str(value.get("seed", 2027))
        seed = bounded_math(seed_text, 0, 2**64 - 1)
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        raise ValueError("Cận/tham số bộ sinh không hợp lệ; chưa thay đổi bản soạn.") from None
    strategy = value.get("strategy", "balanced")
    if strategy not in ("balanced", "random", "stress"):
        raise ValueError("Nhóm phủ phải là balanced, random hoặc stress.")
    config = dict(fields=fields, groups=coverage(fields, strategy, count), seed=seed, total_count=count,
                  distribution="uniform", ui=dict(preset=recipe, parameters=parameters,
                                                    strategy=strategy, seed_expression=seed_text))
    if budgets: config["budgets"] = budgets
    if structured(fields, budgets): config["engine"] = "structured-v1"
    result = deepcopy(original)
    result.update(nocode=config, active_mode="nocode")
    return result


def apply_source(window, snapshot, source):
    owner, target = snapshot.owner(), snapshot.target()
    try:
        if not owner or not target or window.tabs.indexOf(owner) < 0:
            raise ValueError("Tài liệu gốc đã đóng. Không áp dụng lên tab khác.")
        if target.isReadOnly() or getattr(owner, "busy", False):
            raise ValueError("Tài liệu đang khóa hoặc chạy tác vụ. Đợi hoàn tất trước khi áp dụng.")
        if content_revision(owner, target) != snapshot.revision or digest(target.toPlainText()) != snapshot.hash:
            raise ValueError("Tài liệu đã thay đổi từ lúc gửi. Gửi lại ngữ cảnh mới trước khi sửa.")
        if snapshot.scope != "full":
            raise ValueError("Lượt này chỉ gửi vùng chọn. Bỏ vùng chọn và gửi toàn tài liệu để tạo bản sửa đầy đủ.")
        cursor = target.textCursor()
        cursor.beginEditBlock()
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.insertText(source.replace("\r\n", "\n").replace("\r", "\n"))
        cursor.endEditBlock()
        target.setTextCursor(cursor)
        window.tabs.setCurrentWidget(owner)
        window.schedule_autosave()
    except RuntimeError:
        raise ValueError("Tài liệu gốc không còn tồn tại.") from None


class ReviewDialog(QDialog):
    def __init__(self, snapshot, source, parent=None, *, new_file=False):
        super().__init__(parent)
        self.setWindowTitle(ui_text(ui_value('agent.bridge.ReviewDialog.__init__.setWindowTitle.1.0')))
        self.resize(ui_value('agent.bridge.ReviewDialog.__init__.resize.1.0'), ui_value('agent.bridge.ReviewDialog.__init__.resize.1.1'))
        layout = QVBoxLayout(self)
        label = QLabel(ui_text("Tạo một tab code mới; chưa chạy file này." if new_file else "Áp dụng đúng tài liệu gốc, kiểm tra revision; một lần Undo hoàn tác toàn bộ bản sửa."))
        label.setWordWrap(True); layout.addWidget(label)
        view = QPlainTextEdit(); view.setReadOnly(True); view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        old = "" if new_file else snapshot.source
        diff = "".join(difflib.unified_diff(old.splitlines(True), source.splitlines(True),
                                            fromfile=snapshot.name if not new_file else "Tệp mới", tofile="Đề xuất của Gam"))
        view.setPlainText(diff or "Không có thay đổi.")
        layout.addWidget(view, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Apply | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Apply).setText("Tạo tab mới" if new_file else "Áp dụng bản sửa")
        buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self.accept)
        buttons.rejected.connect(self.reject); layout.addWidget(buttons)
