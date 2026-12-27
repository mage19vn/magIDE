"""Durable SQLite persistence and authoritative rules for LAN exams."""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import re
import secrets
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_MAX_SOURCE_BYTES = 512_000
_MAX_STD_STRING = 512
_STUDENT_ACTIONS = frozenset(
    {"join", "state", "manifest", "checkpoint", "restore", "submit", "history", "exit"}
)
_CONTROL_ACTIONS = frozenset(
    {"start", "pause", "resume", "extend", "finish", "release", "reissue"}
)
_COMMON_WEAK_PASSWORDS = frozenset(
    {
        "password",
        "password123",
        "password1234",
        "1234567890",
        "123456789012",
        "qwerty12345",
        "qwertyuiop",
        "admin12345",
        "letmein123",
        "matkhau123",
        "matkhau1234",
    }
)


def _hash_password(password: str, salt: bytes | None = None) -> str:
    if salt is None:
        salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt.hex()}${digest.hex()}"


def _verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, n_str, r_str, p_str, salt_hex, digest_hex = encoded.split("$")
        if scheme != "scrypt":
            return False
        n = int(n_str)
        r = int(r_str)
        p = int(p_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (ValueError, TypeError):
        return False
    actual = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=len(expected),
    )
    return hmac.compare_digest(actual, expected)


def _validate_strong_password(password: Any) -> str:
    if not isinstance(password, str):
        raise ValueError("Mật khẩu phải là chuỗi ký tự.")
    if len(password.strip()) < 10:
        raise ValueError("Mật khẩu quá yếu: cần ít nhất 10 ký tự.")
    if password.strip().lower() in _COMMON_WEAK_PASSWORDS:
        raise ValueError("Mật khẩu quá phổ biến, vui lòng chọn mật khẩu mạnh hơn.")
    has_lower = any(ch.islower() for ch in password)
    has_upper = any(ch.isupper() for ch in password)
    has_digit = any(ch.isdigit() for ch in password)
    has_other = any(not ch.isalnum() for ch in password)
    classes = sum((has_lower, has_upper, has_digit, has_other))
    unique_chars = len(set(password))
    if classes >= 3 and unique_chars >= 5:
        return password
    if len(password) >= 14 and classes >= 2 and unique_chars >= 6:
        return password
    raise ValueError(
        "Mật khẩu quá yếu: cần ít nhất 3 nhóm ký tự (chữ thường, chữ hoa, số, ký hiệu) hoặc cụm mật khẩu dài từ 14 ký tự."
    )


def _normalize_code(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())


def _generate_one_time_code() -> str:
    raw = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(10))
    return f"{raw[:5]}-{raw[5:]}"


def _hash_code(exam_id: str, sid: str, code: str) -> str:
    normalized = _normalize_code(code)
    payload = f"code:{exam_id}:{sid}:{normalized}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _hash_token(token: str) -> str:
    return hashlib.sha256(f"token:{token}".encode("utf-8")).hexdigest()


def _validate_safe_id(value: Any, label: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{label} không hợp lệ.")
    cleaned = value.strip()
    if not cleaned or cleaned in {".", ".."} or not _SAFE_ID_RE.match(cleaned):
        raise ValueError(f"{label} không hợp lệ: chỉ dùng chữ, số, '.', '_' hoặc '-'.")
    return cleaned


def _validate_problem(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("Định dạng đề bài không hợp lệ.")
    pid = _validate_safe_id(raw.get("id"), "Mã bài tập")
    title = raw.get("title")
    if not isinstance(title, str) or not title.strip():
        raise ValueError(f"Bài tập '{pid}' thiếu tiêu đề.")
    statement_md = raw.get("statement_md")
    if not isinstance(statement_md, str):
        raise ValueError(f"Bài tập '{pid}' thiếu nội dung đề (statement_md).")
    languages = raw.get("languages")
    if not isinstance(languages, (list, tuple)) or not languages:
        raise ValueError(f"Bài tập '{pid}' thiếu danh sách ngôn ngữ hợp lệ.")
    clean_languages: list[str] = []
    seen_langs: set[str] = set()
    for lang in languages:
        if not isinstance(lang, str) or not lang.strip():
            raise ValueError(f"Ngôn ngữ không hợp lệ trong bài tập '{pid}'.")
        item = lang.strip()
        key = item.lower()
        if key not in seen_langs:
            seen_langs.add(key)
            clean_languages.append(item)
    tests = raw.get("tests")
    if not isinstance(tests, (list, tuple)):
        raise ValueError(f"Bài tập '{pid}' thiếu danh sách test mẫu.")
    clean_tests: list[dict[str, Any]] = []
    for test in tests:
        if not isinstance(test, dict):
            raise ValueError(f"Test mẫu không hợp lệ trong bài tập '{pid}'.")
        if test.get("sample") is False or test.get("is_sample") is False:
            raise ValueError(f"Bài tập '{pid}' chỉ được phép chứa test mẫu công khai.")
        if test.get("hidden") or test.get("visibility", "sample") != "sample":
            raise ValueError(f"Bài tập '{pid}' không được phép chứa test ẩn.")
        clean_tests.append({k: test[k] for k in ("id", "input", "answer", "output", "visibility")
                            if isinstance(test.get(k), str)})

    public_dict = {}
    limits = raw.get("limits")
    if isinstance(limits, dict):
        public_dict["limits"] = {k: limits[k] for k in ("wall_ms", "memory_mib", "output_bytes")
                                 if type(limits.get(k)) is int}
    public_dict["id"] = pid
    public_dict["title"] = title.strip()
    public_dict["statement_md"] = statement_md
    public_dict["languages"] = clean_languages
    public_dict["tests"] = clean_tests
    return public_dict


def _validate_non_bool_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} phải là số nguyên.")
    return value


def _validate_source(source: Any) -> str:
    if not isinstance(source, str):
        raise ValueError("Mã nguồn phải là chuỗi ký tự.")
    if len(source.encode("utf-8")) > _MAX_SOURCE_BYTES:
        raise ValueError("Mã nguồn vượt quá giới hạn dung lượng cho phép.")
    return source


def _validate_uuid_hex(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("Mã bài nộp không hợp lệ.")
    cleaned = value.strip().lower()
    if len(cleaned) != 32:
        raise ValueError("Mã bài nộp phải là chuỗi UUID hex gồm 32 ký tự.")
    try:
        parsed = uuid.UUID(hex=cleaned)
    except ValueError as exc:
        raise ValueError("Mã bài nộp phải là chuỗi UUID hex hợp lệ.") from exc
    return parsed.hex


class ExamStore:
    """Thread-safe, SQLite-backed store for MagIDE LAN exams."""

    def __init__(
        self,
        root: Path | str,
        *,
        _clock: Callable[[], float] | None = None,
    ) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / "exam_store.sqlite3"
        self._clock = _clock or time.time
        self._lock = threading.RLock()
        self._grade_versions: dict[tuple[str, str], str] = {}
        self._conn = sqlite3.connect(
            str(self.db_path),
            timeout=10.0,
            isolation_level=None,
            check_same_thread=False,
        )
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> ExamStore:
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def _begin(self) -> None:
        self._conn.execute("BEGIN IMMEDIATE")

    def _commit(self) -> None:
        self._conn.execute("COMMIT")

    def _rollback(self) -> None:
        if self._conn.in_transaction:
            self._conn.execute("ROLLBACK")

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=FULL")
            self._conn.execute("PRAGMA foreign_keys=ON")
            self._conn.execute("PRAGMA busy_timeout=5000")
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS exams (
                    exam_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    duration_seconds INTEGER NOT NULL,
                    remaining_seconds REAL NOT NULL,
                    status TEXT NOT NULL,
                    released INTEGER NOT NULL DEFAULT 0,
                    is_current INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL,
                    started_at REAL,
                    deadline_at REAL,
                    finished_at REAL
                );

                CREATE TABLE IF NOT EXISTS exam_problems (
                    exam_id TEXT NOT NULL,
                    position INTEGER NOT NULL,
                    problem_id TEXT NOT NULL,
                    languages_json TEXT NOT NULL,
                    public_json TEXT NOT NULL,
                    PRIMARY KEY (exam_id, problem_id),
                    FOREIGN KEY (exam_id) REFERENCES exams (exam_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS students (
                    exam_id TEXT NOT NULL,
                    sid TEXT NOT NULL,
                    name TEXT NOT NULL,
                    code_hash TEXT NOT NULL,
                    code_used INTEGER NOT NULL DEFAULT 0,
                    token_hash TEXT UNIQUE,
                    last_seen INTEGER NOT NULL DEFAULT 0,
                    exited_at INTEGER,
                    PRIMARY KEY (exam_id, sid),
                    FOREIGN KEY (exam_id) REFERENCES exams (exam_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS exit_grants (
                    exam_id TEXT NOT NULL, sid TEXT NOT NULL, PRIMARY KEY(exam_id,sid)
                );
                CREATE TABLE IF NOT EXISTS drafts (
                    exam_id TEXT NOT NULL,
                    sid TEXT NOT NULL,
                    problem_id TEXT NOT NULL,
                    language TEXT NOT NULL,
                    source TEXT NOT NULL,
                    revision INTEGER NOT NULL,
                    updated_at REAL NOT NULL,
                    PRIMARY KEY (exam_id, sid, problem_id),
                    FOREIGN KEY (exam_id, sid) REFERENCES students (exam_id, sid) ON DELETE CASCADE,
                    FOREIGN KEY (exam_id, problem_id) REFERENCES exam_problems (exam_id, problem_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS submissions (
                    submission_id TEXT PRIMARY KEY,
                    exam_id TEXT NOT NULL,
                    sid TEXT NOT NULL,
                    problem_id TEXT NOT NULL,
                    language TEXT NOT NULL,
                    source TEXT NOT NULL,
                    received INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    score REAL,
                    verdict TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY (exam_id, sid) REFERENCES students (exam_id, sid) ON DELETE CASCADE,
                    FOREIGN KEY (exam_id, problem_id) REFERENCES exam_problems (exam_id, problem_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_submissions_exam_sid
                    ON submissions (exam_id, sid);
                CREATE INDEX IF NOT EXISTS idx_exams_current
                    ON exams (is_current);
                """
            )

    def _now(self) -> float:
        return float(self._clock())

    def _get_current_exam_row(self) -> sqlite3.Row | None:
        return self._conn.execute(
            "SELECT * FROM exams WHERE is_current = 1 LIMIT 1"
        ).fetchone()

    def _sync_exam_locked(self, row: sqlite3.Row, now: float) -> tuple[str, int, sqlite3.Row]:
        status = str(row["status"])
        if status == "running":
            deadline = row["deadline_at"]
            if deadline is None:
                rem_float = max(0.0, float(row["remaining_seconds"]))
            else:
                rem_float = float(deadline) - now
            if rem_float <= 0.0:
                self._conn.execute(
                    """
                    UPDATE exams
                    SET status = 'finished',
                        remaining_seconds = 0,
                        deadline_at = NULL,
                        finished_at = COALESCE(finished_at, ?)
                    WHERE exam_id = ?
                    """,
                    (now, row["exam_id"]),
                )
                row = self._conn.execute(
                    "SELECT * FROM exams WHERE exam_id = ?", (row["exam_id"],)
                ).fetchone()
                return "finished", 0, row
            return "running", max(0, int(math.ceil(rem_float))), row
        if status == "finished":
            return "finished", 0, row
        rem_int = max(0, int(math.ceil(float(row["remaining_seconds"]))))
        return status, rem_int, row

    def _load_problems(self, exam_id: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT public_json
            FROM exam_problems
            WHERE exam_id = ?
            ORDER BY position ASC
            """,
            (exam_id,),
        ).fetchall()
        return [json.loads(r["public_json"]) for r in rows]

    def _resolve_problem_language(
        self, exam_id: str, problem_id: Any, language: Any
    ) -> tuple[str, str]:
        if not isinstance(problem_id, str) or not problem_id.strip():
            raise ValueError("Mã bài tập không hợp lệ.")
        pid = problem_id.strip()
        row = self._conn.execute(
            """
            SELECT languages_json
            FROM exam_problems
            WHERE exam_id = ? AND problem_id = ?
            """,
            (exam_id, pid),
        ).fetchone()
        if row is None:
            raise ValueError("Bài tập không tồn tại trong kỳ thi hiện tại.")
        if not isinstance(language, str) or not language.strip():
            raise ValueError("Ngôn ngữ lập trình không hợp lệ.")
        lang_input = language.strip()
        allowed = json.loads(row["languages_json"])
        for candidate in allowed:
            if candidate.lower() == lang_input.lower():
                return pid, candidate
        raise ValueError("Ngôn ngữ này không được phép cho bài tập đã chọn.")

    def _require_student_by_token(
        self, exam_id: str, token: Any, now: float
    ) -> sqlite3.Row:
        if not isinstance(token, str) or not token.strip():
            raise PermissionError("Thiếu mã phiên đăng nhập.")
        token_hash = _hash_token(token.strip())
        student = self._conn.execute(
            """
            SELECT * FROM students
            WHERE exam_id = ? AND token_hash = ?
            """,
            (exam_id, token_hash),
        ).fetchone()
        if student is None or student["exited_at"] is not None:
            raise PermissionError("Phiên đăng nhập không hợp lệ hoặc đã bị thu hồi.")
        self._conn.execute(
            """
            UPDATE students
            SET last_seen = ?
            WHERE exam_id = ? AND sid = ?
            """,
            (int(now), exam_id, student["sid"]),
        )
        return student

    # ------------------------------------------------------------------
    # Teacher local authentication
    # ------------------------------------------------------------------

    def initialized(self) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM meta WHERE key = 'teacher_password_hash'"
            ).fetchone()
            return row is not None

    def authenticate(self, password: str) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM meta WHERE key = 'teacher_password_hash'"
            ).fetchone()
            if row is None:
                valid = _validate_strong_password(password)
                encoded = _hash_password(valid)
                self._begin()
                try:
                    existing = self._conn.execute(
                        "SELECT value FROM meta WHERE key = 'teacher_password_hash'"
                    ).fetchone()
                    if existing is None:
                        self._conn.execute(
                            "INSERT INTO meta (key, value) VALUES ('teacher_password_hash', ?)",
                            (encoded,),
                        )
                        self._commit()
                        return True
                    self._commit()
                    return _verify_password(password, existing["value"])
                except Exception:
                    self._rollback()
                    raise
            if not isinstance(password, str) or not password:
                return False
            return _verify_password(password, row["value"])

    # ------------------------------------------------------------------
    # Teacher local admin API
    # ------------------------------------------------------------------

    def create(
        self,
        title: str,
        seconds: int,
        problems: list[dict[str, Any]],
        roster: dict[str, str],
        *,
        save_packages: Callable[[str], None] | None = None,
    ) -> dict[str, str]:
        if not isinstance(title, str) or not title.strip():
            raise ValueError("Tiêu đề kỳ thi không được để trống.")
        clean_title = title.strip()
        if len(clean_title) > _MAX_STD_STRING:
            raise ValueError("Tiêu đề kỳ thi quá dài.")

        duration = _validate_non_bool_int(seconds, "Thời lượng kỳ thi")
        if duration <= 0:
            raise ValueError("Thời lượng kỳ thi phải lớn hơn 0 giây.")

        if not isinstance(problems, (list, tuple)) or not problems:
            raise ValueError("Cần ít nhất một bài tập cho kỳ thi.")
        clean_problems: list[dict[str, Any]] = []
        seen_pids: set[str] = set()
        for raw_problem in problems:
            prob = _validate_problem(raw_problem)
            if prob["id"] in seen_pids:
                raise ValueError(f"Trùng mã bài tập: {prob['id']}.")
            seen_pids.add(prob["id"])
            clean_problems.append(prob)

        if not isinstance(roster, dict) or not roster:
            raise ValueError("Danh sách thí sinh không được để trống.")
        clean_roster: dict[str, str] = {}
        for raw_sid, raw_name in roster.items():
            if not isinstance(raw_sid, str) or not raw_sid.strip():
                raise ValueError("Mã thí sinh không hợp lệ.")
            sid = raw_sid.strip()
            if len(sid) > 128:
                raise ValueError(f"Mã thí sinh '{sid}' quá dài.")
            if sid in clean_roster:
                raise ValueError(f"Trùng mã thí sinh: {sid}.")
            if not isinstance(raw_name, str) or not raw_name.strip():
                raise ValueError(f"Thí sinh '{sid}' thiếu họ tên.")
            name = raw_name.strip()
            if len(name) > _MAX_STD_STRING:
                raise ValueError(f"Tên thí sinh '{sid}' quá dài.")
            clean_roster[sid] = name

        with self._lock:
            now = self._now()
            exam_id = f"exam-{int(now)}-{secrets.token_hex(4)}"
            codes: dict[str, str] = {}
            self._begin()
            try:
                prev = self._get_current_exam_row()
                if prev is not None:
                    prev_status, _, prev_row = self._sync_exam_locked(prev, now)
                    if prev_status != "finished":
                        raise ValueError("Hãy kết thúc ca hiện tại trước khi tạo ca mới.")
                    self._conn.execute(
                        "UPDATE exams SET is_current = 0 WHERE exam_id = ?",
                        (prev_row["exam_id"],),
                    )

                self._conn.execute(
                    """
                    INSERT INTO exams (
                        exam_id, title, duration_seconds, remaining_seconds,
                        status, released, is_current, created_at
                    ) VALUES (?, ?, ?, ?, 'waiting', 0, 1, ?)
                    """,
                    (exam_id, clean_title, duration, float(duration), now),
                )

                for pos, prob in enumerate(clean_problems):
                    self._conn.execute(
                        """
                        INSERT INTO exam_problems (
                            exam_id, position, problem_id, languages_json, public_json
                        ) VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            exam_id,
                            pos,
                            prob["id"],
                            json.dumps(prob["languages"], ensure_ascii=False),
                            json.dumps(prob, ensure_ascii=False),
                        ),
                    )

                for sid, name in clean_roster.items():
                    code = _generate_one_time_code()
                    codes[sid] = code
                    self._conn.execute(
                        """
                        INSERT INTO students (exam_id, sid, name, code_hash, code_used)
                        VALUES (?, ?, ?, ?, 0)
                        """,
                        (exam_id, sid, name, _hash_code(exam_id, sid, code)),
                    )

                if save_packages is not None:
                    save_packages(exam_id)
                self._commit()
                return codes
            except Exception:
                self._rollback()
                raise

    def control(self, action: str, sid: str = "", seconds: int = 0) -> Any:
        if not isinstance(action, str):
            raise ValueError("Thao tác điều khiển không hợp lệ.")
        act = action.strip().lower()
        if act not in _CONTROL_ACTIONS:
            raise ValueError(f"Thao tác điều khiển không hợp lệ: {action}.")

        with self._lock:
            now = self._now()
            self._begin()
            try:
                exam = self._get_current_exam_row()
                if exam is None:
                    raise ValueError("Chưa có kỳ thi hiện tại.")
                status, remaining, exam = self._sync_exam_locked(exam, now)
                exam_id = exam["exam_id"]

                if act == "start":
                    if status != "waiting":
                        raise ValueError("Chỉ có thể bắt đầu kỳ thi đang ở trạng thái chờ.")
                    rem = float(exam["remaining_seconds"])
                    if rem <= 0:
                        raise ValueError("Thời lượng kỳ thi không hợp lệ.")
                    self._conn.execute(
                        """
                        UPDATE exams
                        SET status = 'running',
                            started_at = ?,
                            deadline_at = ?
                        WHERE exam_id = ?
                        """,
                        (now, now + rem, exam_id),
                    )
                    self._commit()
                    return {
                        "exam_id": exam_id,
                        "status": "running",
                        "remaining": max(0, int(math.ceil(rem))),
                    }

                if act == "pause":
                    if status != "running":
                        raise ValueError("Chỉ có thể tạm dừng kỳ thi đang diễn ra.")
                    rem = max(0.0, float(exam["deadline_at"]) - now)
                    self._conn.execute(
                        """
                        UPDATE exams
                        SET status = 'paused',
                            remaining_seconds = ?,
                            deadline_at = NULL
                        WHERE exam_id = ?
                        """,
                        (rem, exam_id),
                    )
                    self._commit()
                    return {
                        "exam_id": exam_id,
                        "status": "paused",
                        "remaining": max(0, int(math.ceil(rem))),
                    }

                if act == "resume":
                    if status != "paused":
                        raise ValueError("Chỉ có thể tiếp tục kỳ thi đang tạm dừng.")
                    rem = float(exam["remaining_seconds"])
                    if rem <= 0:
                        raise ValueError("Thời gian thi đã hết, không thể tiếp tục.")
                    self._conn.execute(
                        """
                        UPDATE exams
                        SET status = 'running',
                            deadline_at = ?
                        WHERE exam_id = ?
                        """,
                        (now + rem, exam_id),
                    )
                    self._commit()
                    return {
                        "exam_id": exam_id,
                        "status": "running",
                        "remaining": max(0, int(math.ceil(rem))),
                    }

                if act == "extend":
                    delta = _validate_non_bool_int(seconds, "Số giây gia hạn")
                    if delta <= 0:
                        raise ValueError("Số giây gia hạn phải lớn hơn 0.")
                    if status == "finished":
                        raise ValueError("Kỳ thi đã kết thúc, không thể gia hạn.")
                    if status == "running":
                        new_deadline = float(exam["deadline_at"]) + delta
                        self._conn.execute(
                            """
                            UPDATE exams
                            SET deadline_at = ?,
                                duration_seconds = duration_seconds + ?
                            WHERE exam_id = ?
                            """,
                            (new_deadline, delta, exam_id),
                        )
                        new_remaining = max(0, int(math.ceil(new_deadline - now)))
                    else:
                        new_rem = float(exam["remaining_seconds"]) + delta
                        self._conn.execute(
                            """
                            UPDATE exams
                            SET remaining_seconds = ?,
                                duration_seconds = duration_seconds + ?
                            WHERE exam_id = ?
                            """,
                            (new_rem, delta, exam_id),
                        )
                        new_remaining = max(0, int(math.ceil(new_rem)))
                    self._commit()
                    return {
                        "exam_id": exam_id,
                        "status": status,
                        "remaining": new_remaining,
                    }

                if act == "finish":
                    if status != "finished":
                        self._conn.execute(
                            """
                            UPDATE exams
                            SET status = 'finished',
                                remaining_seconds = 0,
                                deadline_at = NULL,
                                finished_at = ?
                            WHERE exam_id = ?
                            """,
                            (now, exam_id),
                        )
                    self._commit()
                    return {
                        "exam_id": exam_id,
                        "status": "finished",
                        "remaining": 0,
                    }

                if act == "release":
                    if sid:
                        if not self._conn.execute("SELECT 1 FROM students WHERE exam_id=? AND sid=?", (exam_id,sid)).fetchone():
                            raise ValueError("Không tìm thấy thí sinh.")
                        self._conn.execute("INSERT OR IGNORE INTO exit_grants VALUES (?,?)", (exam_id,sid))
                    else:
                        self._conn.execute("UPDATE exams SET released = 1 WHERE exam_id = ?", (exam_id,))
                    self._commit()
                    return {
                        "exam_id": exam_id,
                        "status": status,
                        "remaining": remaining,
                        "released": True,
                    }

                # act == "reissue"
                if not isinstance(sid, str) or not sid.strip():
                    raise ValueError("Cần chỉ định mã thí sinh để cấp lại mã.")
                clean_sid = sid.strip()
                student = self._conn.execute(
                    "SELECT * FROM students WHERE exam_id = ? AND sid = ?",
                    (exam_id, clean_sid),
                ).fetchone()
                if student is None:
                    raise ValueError("Không tìm thấy thí sinh trong danh sách thi.")
                old_hash = student["code_hash"]
                self._conn.execute("DELETE FROM exit_grants WHERE exam_id=? AND sid=?", (exam_id,clean_sid))
                new_code = _generate_one_time_code()
                new_hash = _hash_code(exam_id, clean_sid, new_code)
                while new_hash == old_hash:
                    new_code = _generate_one_time_code()
                    new_hash = _hash_code(exam_id, clean_sid, new_code)
                self._conn.execute(
                    """
                    UPDATE students
                    SET code_hash = ?,
                        exited_at = NULL,
                        code_used = 0,
                        token_hash = NULL
                    WHERE exam_id = ? AND sid = ?
                    """,
                    (new_hash, exam_id, clean_sid),
                )
                self._commit()
                return new_code
            except Exception:
                self._rollback()
                raise

    def dashboard(self) -> dict[str, Any]:
        with self._lock:
            now = self._now()
            self._begin()
            try:
                exam = self._get_current_exam_row()
                if exam is None:
                    raise ValueError("Chưa có kỳ thi hiện tại.")
                status, remaining, exam = self._sync_exam_locked(exam, now)
                exam_id = exam["exam_id"]

                student_rows = self._conn.execute(
                    """
                    SELECT sid, name, last_seen
                    FROM students
                    WHERE exam_id = ?
                    ORDER BY sid ASC
                    """,
                    (exam_id,),
                ).fetchall()

                counts: dict[str, int] = {}
                best_per_problem: dict[tuple[str, str], float] = {}
                sub_rows = self._conn.execute(
                    """
                    SELECT sid, problem_id, status, score
                    FROM submissions
                    WHERE exam_id = ?
                    """,
                    (exam_id,),
                ).fetchall()
                for sub in sub_rows:
                    s_sid = sub["sid"]
                    counts[s_sid] = counts.get(s_sid, 0) + 1
                    if sub["status"] == "accepted" and sub["score"] is not None:
                        key = (s_sid, sub["problem_id"])
                        val = float(sub["score"])
                        prev = best_per_problem.get(key)
                        if prev is None or val > prev:
                            best_per_problem[key] = val

                totals: dict[str, float] = {}
                for (s_sid, _pid), val in best_per_problem.items():
                    totals[s_sid] = totals.get(s_sid, 0.0) + val

                students = [
                    {
                        "sid": row["sid"],
                        "name": row["name"],
                        "last_seen": int(row["last_seen"] or 0),
                        "count": int(counts.get(row["sid"], 0)),
                        "score": round(float(totals.get(row["sid"], 0.0)), 4),
                    }
                    for row in student_rows
                ]
                students.sort(key=lambda item: (-item["score"], item["sid"]))

                problems = self._load_problems(exam_id)
                self._commit()
                return {
                    "exam_id": exam_id,
                    "title": exam["title"],
                    "status": status,
                    "remaining": remaining,
                    "students": students,
                    "problems": problems,
                }
            except Exception:
                self._rollback()
                raise

    def submissions(self) -> list[dict[str, Any]]:
        with self._lock:
            exam = self._get_current_exam_row()
            if exam is None:
                return []
            rows = self._conn.execute(
                """
                SELECT sid, problem_id, submission_id, language, source,
                       received, status, score, verdict
                FROM submissions
                WHERE exam_id = ?
                ORDER BY received DESC, rowid DESC
                """,
                (exam["exam_id"],),
            ).fetchall()
            return [
                {
                    "sid": r["sid"],
                    "problem_id": r["problem_id"],
                    "submission_id": r["submission_id"],
                    "language": r["language"],
                    "source": r["source"],
                    "received": int(r["received"]),
                    "status": r["status"],
                    "score": None if r["score"] is None else float(r["score"]),
                    "verdict": r["verdict"] or "",
                }
                for r in rows
            ]

    def grade(self, submission_id: str, score: float | int, verdict: str) -> None:
        if not isinstance(submission_id, str) or not submission_id.strip():
            raise ValueError("Mã bài nộp không hợp lệ.")
        clean_id = submission_id.strip().lower()
        if isinstance(score, bool) or not isinstance(score, (int, float)):
            raise ValueError("Điểm số phải là số trong khoảng từ 0 đến 100.")
        score_val = float(score)
        if not math.isfinite(score_val) or score_val < 0.0 or score_val > 100.0:
            raise ValueError("Điểm số phải nằm trong khoảng từ 0 đến 100.")
        if not isinstance(verdict, str):
            raise ValueError("Nhận xét kết quả không hợp lệ.")
        clean_verdict = verdict.strip()

        with self._lock:
            self._begin()
            try:
                exam = self._get_current_exam_row()
                if exam is None:
                    raise ValueError("Chưa có kỳ thi hiện tại.")
                cur = self._conn.execute(
                    """
                    UPDATE submissions
                    SET score = ?, verdict = ?
                    WHERE exam_id = ? AND submission_id = ?
                    RETURNING sid
                    """,
                    (score_val, clean_verdict, exam["exam_id"], clean_id),
                )
                student = cur.fetchone()
                if student is None:
                    raise ValueError("Không tìm thấy bài nộp.")
                self._commit()
                self._grade_versions[exam["exam_id"], student["sid"]] = secrets.token_hex(8)
            except Exception:
                self._rollback()
                raise

    def review(self, submission_id: str, accept: bool) -> None:
        if not isinstance(submission_id, str) or not submission_id.strip():
            raise ValueError("Mã bài nộp không hợp lệ.")
        if not isinstance(accept, bool):
            raise ValueError("Trạng thái duyệt bài phải là đúng hoặc sai.")
        clean_id = submission_id.strip().lower()
        new_status = "accepted" if accept else "rejected"

        with self._lock:
            self._begin()
            try:
                exam = self._get_current_exam_row()
                if exam is None:
                    raise ValueError("Chưa có kỳ thi hiện tại.")
                cur = self._conn.execute(
                    """
                    UPDATE submissions
                    SET status = ?
                    WHERE exam_id = ? AND submission_id = ?
                    """,
                    (new_status, exam["exam_id"], clean_id),
                )
                if cur.rowcount == 0:
                    raise ValueError("Không tìm thấy bài nộp.")
                self._commit()
            except Exception:
                self._rollback()
                raise

    # ------------------------------------------------------------------
    # Student remote RPC handler (allowlist only)
    # ------------------------------------------------------------------

    def handle(
        self, action: str, token: str = "", data: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        if not isinstance(action, str):
            raise PermissionError("Thao tác không được phép.")
        act = action.strip().lower()
        if act not in _STUDENT_ACTIONS:
            raise PermissionError("Thao tác không được phép.")
        payload = {} if data is None else data
        if not isinstance(payload, dict):
            raise ValueError("Dữ liệu yêu cầu không hợp lệ.")

        with self._lock:
            now = self._now()
            self._begin()
            try:
                exam = self._get_current_exam_row()
                if exam is None:
                    raise ValueError("Hiện chưa có kỳ thi nào đang mở.")
                status, remaining, exam = self._sync_exam_locked(exam, now)
                exam_id = exam["exam_id"]

                if act == "join":
                    raw_sid = payload.get("sid")
                    raw_code = payload.get("code")
                    if not isinstance(raw_sid, str) or not raw_sid.strip():
                        raise PermissionError("Mã thí sinh hoặc mã đăng nhập không đúng.")
                    if not isinstance(raw_code, str) or not raw_code.strip():
                        raise PermissionError("Mã thí sinh hoặc mã đăng nhập không đúng.")
                    sid = raw_sid.strip()
                    student = self._conn.execute(
                        "SELECT * FROM students WHERE exam_id = ? AND sid = ?",
                        (exam_id, sid),
                    ).fetchone()
                    if student is None or int(student["code_used"]) != 0:
                        raise PermissionError("Mã thí sinh hoặc mã đăng nhập không đúng.")
                    candidate_hash = _hash_code(exam_id, sid, raw_code)
                    if not hmac.compare_digest(candidate_hash, student["code_hash"]):
                        raise PermissionError("Mã thí sinh hoặc mã đăng nhập không đúng.")
                    new_token = secrets.token_urlsafe(32)
                    self._conn.execute(
                        """
                        UPDATE students
                        SET code_used = 1,
                            token_hash = ?,
                            last_seen = ?
                        WHERE exam_id = ? AND sid = ?
                        """,
                        (_hash_token(new_token), int(now), exam_id, sid),
                    )
                    self._commit()
                    return {
                        "token": new_token,
                        "exam_id": exam_id,
                        "sid": student["sid"],
                        "name": student["name"],
                        "title": exam["title"],
                    }

                student = self._require_student_by_token(exam_id, token, now)
                sid = student["sid"]
                can_exit = status == "finished" or bool(exam["released"]) or bool(self._conn.execute(
                    "SELECT 1 FROM exit_grants WHERE exam_id=? AND sid=?", (exam_id,sid)).fetchone())

                version = self._grade_versions.get((exam_id, sid), "")
                response = {"grade_version": version}
                if act == "state":
                    response.update({
                        "status": status,
                        "remaining": remaining,
                        "exam_id": exam_id,
                        "can_exit": can_exit,
                    })
                    if payload.get("grade_version", version) == version:
                        self._commit()
                        return response

                if act == "manifest":
                    if status == "waiting":
                        raise ValueError("Kỳ thi chưa bắt đầu, chưa thể tải đề bài.")
                    problems = self._load_problems(exam_id)
                    self._commit()
                    return {"problems": problems}

                if act == "checkpoint":
                    if status == "waiting":
                        raise ValueError("Kỳ thi chưa bắt đầu, chưa thể lưu bản nháp.")
                    pid, lang = self._resolve_problem_language(
                        exam_id, payload.get("problem_id"), payload.get("language")
                    )
                    source = _validate_source(payload.get("source"))
                    revision = _validate_non_bool_int(
                        payload.get("revision"), "Số phiên bản bản nháp"
                    )
                    if revision < 0:
                        raise ValueError("Số phiên bản bản nháp không được âm.")
                    existing = self._conn.execute(
                        """
                        SELECT revision FROM drafts
                        WHERE exam_id = ? AND sid = ? AND problem_id = ?
                        """,
                        (exam_id, sid, pid),
                    ).fetchone()
                    if existing is None:
                        self._conn.execute(
                            """
                            INSERT INTO drafts (
                                exam_id, sid, problem_id, language, source, revision, updated_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?)
                            """,
                            (exam_id, sid, pid, lang, source, revision, now),
                        )
                    elif revision > int(existing["revision"]):
                        self._conn.execute(
                            """
                            UPDATE drafts
                            SET language = ?, source = ?, revision = ?, updated_at = ?
                            WHERE exam_id = ? AND sid = ? AND problem_id = ?
                            """,
                            (lang, source, revision, now, exam_id, sid, pid),
                        )
                    self._commit()
                    return {}

                if act == "restore":
                    rows = self._conn.execute(
                        """
                        SELECT problem_id, language, source, revision
                        FROM drafts
                        WHERE exam_id = ? AND sid = ?
                        ORDER BY problem_id ASC
                        """,
                        (exam_id, sid),
                    ).fetchall()
                    self._commit()
                    return {
                        "drafts": [
                            {
                                "problem_id": r["problem_id"],
                                "language": r["language"],
                                "source": r["source"],
                                "revision": int(r["revision"]),
                            }
                            for r in rows
                        ]
                    }

                if act == "submit":
                    if status == "waiting":
                        raise ValueError("Kỳ thi chưa bắt đầu, chưa thể nộp bài.")
                    pid, lang = self._resolve_problem_language(
                        exam_id, payload.get("problem_id"), payload.get("language")
                    )
                    source = _validate_source(payload.get("source"))
                    submission_id = _validate_uuid_hex(payload.get("submission_id"))
                    dup = self._conn.execute(
                        "SELECT * FROM submissions WHERE submission_id = ?",
                        (submission_id,),
                    ).fetchone()
                    if dup is not None:
                        if dup["exam_id"] != exam_id or dup["sid"] != sid:
                            raise PermissionError("Mã bài nộp không thuộc về bạn.")
                        if (
                            dup["problem_id"] != pid
                            or dup["language"] != lang
                            or dup["source"] != source
                        ):
                            raise ValueError("Mã bài nộp bị trùng lặp với nội dung khác.")
                        self._commit()
                        return {
                            "submission_id": dup["submission_id"],
                            "status": dup["status"],
                            "received": int(dup["received"]),
                        }
                    if status == "paused":
                        raise ValueError("Kỳ thi đang tạm dừng, hãy gửi lại khi tiếp tục.")
                    sub_status = "accepted" if status == "running" else "late"
                    received = int(now)
                    self._conn.execute(
                        """
                        INSERT INTO submissions (
                            submission_id, exam_id, sid, problem_id,
                            language, source, received, status, score, verdict
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, '')
                        """,
                        (
                            submission_id,
                            exam_id,
                            sid,
                            pid,
                            lang,
                            source,
                            received,
                            sub_status,
                        ),
                    )
                    self._commit()
                    return {
                        "submission_id": submission_id,
                        "status": sub_status,
                        "received": received,
                    }

                if act in ("history", "state"):
                    rows = self._conn.execute(
                        """
                        SELECT submission_id, problem_id, status, received,
                               score, verdict, language
                        FROM submissions
                        WHERE exam_id = ? AND sid = ?
                        ORDER BY received DESC, rowid DESC
                        """,
                        (exam_id, sid),
                    ).fetchall()
                    self._commit()
                    return {
                        **response,
                        "submissions": [
                            {
                                "submission_id": r["submission_id"],
                                "problem_id": r["problem_id"],
                                "status": r["status"],
                                "received": int(r["received"]),
                                "score": None if r["score"] is None else float(r["score"]),
                                "verdict": r["verdict"] or "",
                                "language": r["language"],
                            }
                            for r in rows
                        ]
                    }

                # act == "exit"
                if not can_exit:
                    raise ValueError(
                        "Chưa thể thoát kỳ thi khi giáo viên chưa cho phép hoặc chưa hết giờ."
                    )
                self._conn.execute(
                    """
                    UPDATE students
                    SET exited_at = ?
                    WHERE exam_id = ? AND sid = ?
                    """,
                    (int(now), exam_id, sid),
                )
                self._commit()
                return {}
            except Exception:
                self._rollback()
                raise
