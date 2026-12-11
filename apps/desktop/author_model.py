"""Editable problem drafts and answer provenance, separate from exported judge packages."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import uuid
from math import isfinite
from .math_input import normalize_math
from .difficulty import validate_stars
from .submission_progress import problem_key, KEY

MAX_JSON = 16 * 1024 * 1024
MAX_INTEGER_TEXT = 1024 * 1024


def normalize_integer_bound(text):
    return normalize_math(text)


def compare_integer_bounds(left, right):
    left_negative, right_negative = left.startswith("-"), right.startswith("-")
    if left_negative != right_negative:
        return -1 if left_negative else 1
    a, b = left.lstrip("-"), right.lstrip("-")
    comparison = (len(a) > len(b)) - (len(a) < len(b)) or (a > b) - (a < b)
    return -comparison if left_negative else comparison


def integer_bound_json(text):
    # Keep old configs byte-compatible; large bounds never pass through a JSON float or Python's digit guard.
    if len(text.lstrip("-")) <= 19:
        value = int(text)
        if -(2**63) <= value < 2**63:
            return value
    return text


def compact_bound(value):
    text = str(value)
    return text if len(text) <= 40 else text[:20] + "…" + text[-8:] + f" ({len(text.lstrip('-'))} chữ số)"


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def default_groups():
    return [dict(id="min", pattern="min", count=1, size_mode="auto"),
            dict(id="max", pattern="max", count=1, size_mode="auto"),
            dict(id="random", pattern="random", count=8, size_mode="auto")]


def preset_fields(kind):
    if kind == "bigint":
        return [dict(name="n", type="int", min="0", max="1" + "0" * 100)]
    if kind == "scalar":
        return [dict(name="n", type="int", min=1, max=10**18)]
    if kind == "string":
        return [dict(name="n", type="int", min=1, max=30),
                dict(name="s", type="string", length="n", alphabet="abcdefghijklmnopqrstuvwxyz")]
    if kind == "matrix":
        return [dict(name="r", type="int", min=1, max=5),
                dict(name="c", type="int", min=1, max=5, join_previous=True),
                dict(name="a", type="matrix", rows="r", cols="c", min=-100, max=100)]
    return [dict(name="n", type="int", min=1, max=20),
            dict(name="a", type="array", length="n", min=-100, max=100, unique=False, order="any")]


def default_document():
    return dict(format="magide.problem", schema_version=1, kind="judge", id="bai_moi", title="Đề mới", difficulty_stars=None,
                progress_key=uuid.uuid4().hex,
                statement_md="## Mô tả\n\nViết nội dung bài toán tại đây.\n\n## Input\n\nMô tả dữ liệu vào.\n\n## Output\n\nMô tả kết quả cần in.\n",
                languages=["cpp", "python"], limits=dict(wall_ms=1000, memory_mib=256, output_bytes=8388608),
                checker=dict(type="tokens", version=1), io=dict(mode="stdio"), solutions=[], tests=[])


class ProblemDraft:
    def __init__(self, payload=None):
        if payload is None:
            payload = dict(format="magide.author", schema_version=1, document=default_document(),
                           reference_language="python", batch_number=0,
                           generator_settings=dict(nocode=dict(seed=2027, fields=preset_fields("array"), groups=default_groups()),
                                                   file=dict(language="python", source="", path="", name="", file_mode="stdout", count=10, seed=2027)))
        if not isinstance(payload, dict) or payload.get("format") != "magide.author" or payload.get("schema_version") != 1:
            raise ValueError("Không hỗ trợ phiên bản bản soạn đề này.")
        settings=payload.get('generator_settings',{})
        if isinstance(settings,dict)and isinstance(settings.get('blockly'),dict)and isinstance(settings['blockly'].get('workspace'),dict):
            from .blockly.codec import pack
            try:
                blocks=dict(settings['blockly'],workspace=pack(settings['blockly']['workspace']))
                payload=dict(payload,generator_settings=dict(settings,blockly=blocks))
            except(ValueError,RecursionError):pass  # Preserve unsupported data; the Blockly editor diagnoses it without executing it.
        self.payload = deepcopy(payload)
        self.document = self.payload.get("document")
        self._cached_tests = None
        self._input_hashes = {}
        self._solutions_key = None
        self._source_hashes = set()
        if not isinstance(self.document, dict):
            raise ValueError("Bản soạn thiếu dữ liệu đề.")
        for key in ("id", "title", "statement_md"):
            if not isinstance(self.document.get(key), str):
                raise ValueError(f"Trường {key} trong bản soạn không hợp lệ.")
        if not isinstance(self.document.get("tests"), list) or len(self.document["tests"]) > 500:
            raise ValueError("Bản soạn hỗ trợ tối đa 500 test.")
        if not isinstance(self.document.get("solutions"), list):
            raise ValueError("Danh sách lời giải không hợp lệ.")
        self.document.setdefault('progress_key', problem_key(self.document))
        if not isinstance(self.document['progress_key'], str) or not KEY.fullmatch(self.document['progress_key']):
            raise ValueError('progress_key phải gồm 32 ký tự hex thường.')
        for solution in self.document["solutions"]:
            if not isinstance(solution, dict) or solution.get("language") not in ("cpp", "python") or not isinstance(solution.get("source"), str):
                raise ValueError("Lời giải trong bản soạn không hợp lệ.")
        validate_stars(self.document.get("difficulty_stars"))
        self._check_tests(self.tests)
        defaults = ProblemDraft().payload if payload.get("generator_settings") is None else None
        if defaults:
            self.payload["generator_settings"] = defaults["generator_settings"]
        from .blockly.model import defaults as blockly_defaults
        self.payload["generator_settings"].setdefault("blockly",blockly_defaults())
        self.payload.setdefault("reference_language", "python")
        self.payload.setdefault("batch_number", 0)
        if self.payload["reference_language"] not in ("cpp", "python") or not isinstance(self.payload["batch_number"], int) or not 0 <= self.payload["batch_number"] < 10**11:
            raise ValueError("Ngôn ngữ lời giải hoặc số hiệu lô không hợp lệ.")
        self.sync_batch_number()

    def sync_batch_number(self):
        # Public packages omit authoring settings but retain stable test IDs.
        batches = [int(match.group(1)) for test in self.tests
                   if (match := re.match(r"b(\d+)-", test["id"]))]
        self.payload["batch_number"] = max([self.payload.get("batch_number", 0)] + batches)
        if self.payload["batch_number"] >= 10**11:
            raise ValueError("Số hiệu lô trong ID test vượt giới hạn.")

    @classmethod
    def from_json(cls, text):
        if len(text.encode("utf-8")) > MAX_JSON:
            raise ValueError("Bản soạn vượt 16 MiB.")
        value = json.loads(text)
        if isinstance(value, dict) and value.get("format") == "magide.problem":
            return cls.from_package(value)
        return cls(value)

    @classmethod
    def from_package(cls, document):
        if document.get("schema_version") != 1 or document.get("kind") not in ("judge", "statement"):
            raise ValueError("Không hỗ trợ định dạng gói đề này.")
        draft = cls()
        draft.document = deepcopy(document)
        draft.payload["document"] = draft.document
        draft.document["kind"] = "judge"
        for key in ("package_hash", "file_hash", "memory_enforced"):
            draft.document.pop(key, None)
        draft._check_tests(draft.tests)
        for test in draft.tests:
            if "answer" in test and "answer_origin" not in test:
                test["answer_origin"] = dict(kind="manual", input_hash=digest(test["input"]))
        authoring = draft.document.pop("authoring", None)
        if isinstance(authoring, dict):
            settings = authoring.get("generator_settings")
            if isinstance(settings, dict):
                draft.payload["generator_settings"] = deepcopy(settings)
            draft.payload["reference_language"] = authoring.get("reference_language", "python")
            draft.payload["batch_number"] = authoring.get("batch_number", 0)
        elif draft.document["solutions"]:
            draft.payload["reference_language"] = draft.document["solutions"][0]["language"]
        return cls(draft.payload)

    @property
    def tests(self):
        return self.document["tests"]

    @staticmethod
    def _check_tests(tests):
        seen = set()
        for test in tests:
            if not isinstance(test, dict) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", test.get("id", "")):
                raise ValueError("ID test cần 1–64 chữ/số/_/-, không trùng nhau.")
            if test["id"] in seen:
                raise ValueError("ID test bị trùng.")
            seen.add(test["id"])
            if test.get("visibility") not in ("sample", "private") or not isinstance(test.get("input"), str):
                raise ValueError("Input hoặc loại test không hợp lệ.")
            for key in ("input", "answer"):
                if key in test and (not isinstance(test[key], str) or len(test[key].encode("utf-8")) > 1024 * 1024):
                    raise ValueError("Input/Output cần là văn bản UTF-8, tối đa 1 MiB.")

    def serialize(self):
        value = json.dumps(self.payload, ensure_ascii=False, indent=2)
        if len(value.encode("utf-8")) > MAX_JSON:
            raise ValueError("Bản soạn vượt 16 MiB, giảm số lượng hoặc kích thước test.")
        return value

    def reference(self):
        language = self.payload.get("reference_language", "python")
        return next((deepcopy(s) for s in self.document["solutions"] if s["language"] == language), dict(language=language, source=""))

    def set_reference(self, language, source, explanation=""):
        if language not in ("cpp", "python") or len(source.encode("utf-8")) > 5 * 1024 * 1024:
            raise ValueError("Lời giải cần C++17/Python, tối đa 5 MiB.")
        remaining = [s for s in self.document["solutions"] if s["language"] != language]
        if source.strip():
            remaining.append(dict(language=language, source=source, explanation_md=explanation))
        self.document["solutions"] = remaining
        self.payload["reference_language"] = language

    def ready(self, test):
        if not isinstance(test.get("answer"), str):
            return False
        origin = test.get("answer_origin")
        if origin is None:
            return True
        if self._cached_tests is not self.tests:
            self._cached_tests = self.tests
            self._input_hashes.clear()
        cached = self._input_hashes.get(test["id"])
        if cached is None or cached[0] != test["input"]:
            cached = (test["input"], digest(test["input"]))
            self._input_hashes[test["id"]] = cached
        if not isinstance(origin, dict) or origin.get("input_hash") != cached[1]:
            return False
        if origin.get("kind") == "reference":
            key = tuple(solution["source"] for solution in self.document["solutions"])
            if key != self._solutions_key:
                self._solutions_key = key
                self._source_hashes = {digest(source) for source in key}
            return origin.get("source_hash") in self._source_hashes
        return True

    def status(self, test):
        return "ready" if self.ready(test) else "stale" if "answer" in test else "missing"

    def add_tests(self, tests, auto_samples=True):
        combined = self.tests + deepcopy(tests)
        if len(combined) > 500:
            raise ValueError("Tổng số test vượt 500; xóa bớt test hoặc giảm số lượng sinh.")
        self._check_tests(combined)
        samples = sum(t["visibility"] == "sample" for t in self.tests)
        for test in combined[len(self.tests):]:
            if auto_samples and samples < 3:
                test["visibility"] = "sample"
                samples += 1
            else:
                test["visibility"] = "private"
        # Check before commit so failures never partially alter the current test set.
        candidate = deepcopy(self.payload)
        candidate["document"]["tests"] = combined
        if len(json.dumps(candidate, ensure_ascii=False).encode("utf-8")) > MAX_JSON:
            raise ValueError("Bộ test làm bản soạn vượt 16 MiB.")
        self.document["tests"] = combined

    def apply_answers(self, tests):
        updates = {test["id"]: test for test in tests}
        candidate = deepcopy(self.tests)
        for test in candidate:
            if test["id"] in updates:
                new = updates[test["id"]]
                if new["input"] != test["input"]:
                    raise ValueError("Input đã đổi trong lúc tạo Output; chưa áp dụng kết quả.")
                for key in ("answer", "answer_origin"):
                    test[key] = deepcopy(new[key])
        self._check_tests(candidate)
        self.document["tests"] = candidate

    def package(self):
        document = deepcopy(self.document)
        document["format"] = "magide.problem"
        document["schema_version"] = 1
        document["kind"] = "judge"
        settings = deepcopy(self.payload["generator_settings"])
        if isinstance(settings.get("file"), dict):
            settings["file"].pop("path", None)
        if isinstance(settings.get("validator"), dict):
            settings["validator"].pop("path", None)
        document["authoring"] = dict(generator_settings=settings, reference_language=self.payload["reference_language"],
                                     batch_number=self.payload["batch_number"])
        return document

    def export_issues(self):
        issues = []
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", self.document["id"]):
            issues.append("Mã bài cần 1–64 chữ không dấu/số/_/-.")
        if not self.document["title"].strip() or not self.document["statement_md"].strip():
            issues.append("Điền tên bài và nội dung Markdown.")
        if self.document.get("checker", {}).get("type") == "float":
            tolerances=[self.document["checker"].get(key) for key in ("absolute_tolerance", "relative_tolerance")]
            if any(type(value) not in (int,float) or not isfinite(value) or not 0 <= value <= 1 for value in tolerances) or not any(tolerances):
                issues.append("Chấm số thực cần sai số hợp lệ trong 0..1; ít nhất một sai số phải dương.")
        if sum(t["visibility"] == "sample" for t in self.tests) != 3:
            issues.append("Chọn đúng 3 test mẫu trong bảng test.")
        pending = sum(not self.ready(t) for t in self.tests)
        if pending:
            issues.append(f"Còn {pending} test thiếu Output hoặc Output đã cũ.")
        return issues


def import_pairs(paths):
    tests = []
    for source in paths:
        path = Path(source)
        with path.open("rb") as source:
            data = source.read(1024 * 1024 + 1)
        if len(data) > 1024 * 1024:
            raise ValueError(f"{path.name} vượt 1 MiB.")
        text = data.decode("utf-8")
        test = dict(id="manual-" + uuid.uuid4().hex[:12], input=text, visibility="private",
                    provenance=dict(engine="manual-file", file=path.name))
        companions = [p for p in path.parent.iterdir() if p.is_file() and p.stem.casefold() == path.stem.casefold()
                      and p.suffix.casefold() in (".out", ".ans")]
        if len(companions) > 1:
            raise ValueError(f"{path.stem} có nhiều Output (.out/.ans); giữ lại một tệp.")
        if companions:
            with companions[0].open("rb") as source:
                answer = source.read(1024 * 1024 + 1)
            if len(answer) > 1024 * 1024:
                raise ValueError("Output vượt 1 MiB.")
            test["answer"] = answer.decode("utf-8")
            test["answer_origin"] = dict(kind="manual", input_hash=digest(text))
        tests.append(test)
    return tests
