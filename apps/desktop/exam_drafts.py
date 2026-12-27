"""Durable SQLite drafts and submission outbox for LAN exams."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sqlite3
import threading
import time
import uuid


def _require_text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} không hợp lệ.")
    return value


def _require_int(value: object, label: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{label} phải là số nguyên >= {minimum}.")
    return value


def _normalize_received(value: object) -> int | float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Thời gian biên nhận không hợp lệ.")
    number = float(value)
    return int(number) if number.is_integer() else number


def _session_digest(exam_id: str, sid: str, pin: str) -> str:
    payload = json.dumps([exam_id, sid, pin], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


class Drafts:
    """Thread-safe, per-session durable SQLite store for drafts and submission outbox."""

    def __init__(self, root: Path | str, session: dict) -> None:
        if not isinstance(session, dict):
            raise ValueError("Thông tin phiên thi không hợp lệ.")
        exam_id = _require_text(session.get("exam_id"), "Mã kỳ thi")
        sid = _require_text(session.get("sid"), "Mã sinh viên")
        raw_pin = session.get("pin", "")
        if not isinstance(raw_pin, str):
            raise ValueError("Mã ghim chứng chỉ không hợp lệ.")
        pin = raw_pin.strip().lower()

        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.exam_id = exam_id
        self.sid = sid
        self.pin = pin
        self.session_key = _session_digest(exam_id, sid, pin)
        self.db_path = self.root / f"drafts-{self.session_key}.sqlite3"

        self._lock = threading.RLock()
        self._closed = False
        self._conn = sqlite3.connect(
            str(self.db_path),
            timeout=30.0,
            check_same_thread=False,
        )
        self._conn.row_factory = sqlite3.Row
        self._init_db()

    def _ensure_open(self) -> None:
        if self._closed:
            raise ValueError("Kho bản nháp đã được đóng.")

    def _init_db(self) -> None:
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=FULL")
            self._conn.execute("PRAGMA busy_timeout=30000")
            with self._conn:
                self._conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS meta (
                        key TEXT PRIMARY KEY,
                        value TEXT NOT NULL
                    )
                    """
                )
                self._conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS drafts (
                        problem_id TEXT PRIMARY KEY,
                        language TEXT NOT NULL,
                        source TEXT NOT NULL,
                        revision INTEGER NOT NULL,
                        cursor INTEGER NOT NULL DEFAULT 0,
                        stdin TEXT NOT NULL DEFAULT '',
                        updated_at REAL NOT NULL
                    )
                    """
                )
                self._conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS outbox (
                        submission_id TEXT PRIMARY KEY,
                        problem_id TEXT NOT NULL,
                        language TEXT NOT NULL,
                        source TEXT NOT NULL,
                        created_at REAL NOT NULL,
                        acked INTEGER NOT NULL DEFAULT 0,
                        status TEXT,
                        received REAL
                    )
                    """
                )
                self._conn.executemany(
                    "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                    [
                        ("schema_version", "1"),
                        ("exam_id", self.exam_id),
                        ("sid", self.sid),
                        ("pin", self.pin),
                    ],
                )

    def mark_expired(self, expired):
        with self._lock, self._conn:
            self._conn.execute("INSERT OR REPLACE INTO meta VALUES ('expired', ?)", (str(int(expired)),))

    def expired(self):
        with self._lock:
            return self._conn.execute("SELECT 1 FROM meta WHERE key='expired' AND value='1'").fetchone() is not None

    def cache(self, key, value):
        with self._lock, self._conn:
            self._conn.execute("INSERT OR REPLACE INTO meta VALUES (?,?)",
                               ("cache." + key, json.dumps(value, ensure_ascii=False)))

    def cached(self, key):
        with self._lock:
            row = self._conn.execute("SELECT value FROM meta WHERE key=?", ("cache." + key,)).fetchone()
            return json.loads(row[0]) if row else None

    def save(
        self,
        problem_id: str,
        language: str,
        source: str,
        cursor: int = 0,
        stdin: str = "",
    ) -> int:
        problem_id = _require_text(problem_id, "Mã bài")
        language = _require_text(language, "Ngôn ngữ")
        if not isinstance(source, str):
            raise ValueError("Mã nguồn phải là chuỗi ký tự.")
        cursor = _require_int(cursor, "Vị trí con trỏ", minimum=0)
        if not isinstance(stdin, str):
            raise ValueError("Dữ liệu đầu vào phải là chuỗi ký tự.")

        with self._lock:
            self._ensure_open()
            now = time.time()
            with self._conn:
                row = self._conn.execute(
                    "SELECT revision FROM drafts WHERE problem_id = ?",
                    (problem_id,),
                ).fetchone()
                revision = (int(row["revision"]) + 1) if row is not None else 1
                self._conn.execute(
                    """
                    INSERT INTO drafts (problem_id, language, source, revision, cursor, stdin, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(problem_id) DO UPDATE SET
                        language = excluded.language,
                        source = excluded.source,
                        revision = excluded.revision,
                        cursor = excluded.cursor,
                        stdin = excluded.stdin,
                        updated_at = excluded.updated_at
                    """,
                    (problem_id, language, source, revision, cursor, stdin, now),
                )
            return revision

    def load(self) -> list[dict]:
        with self._lock:
            self._ensure_open()
            rows = self._conn.execute(
                """
                SELECT problem_id, language, source, revision, cursor, stdin
                FROM drafts
                ORDER BY problem_id ASC
                """
            ).fetchall()
            return [
                {
                    "problem_id": row["problem_id"],
                    "language": row["language"],
                    "source": row["source"],
                    "revision": int(row["revision"]),
                    "cursor": int(row["cursor"]),
                    "stdin": row["stdin"],
                }
                for row in rows
            ]

    def merge(self, drafts: list[dict]) -> None:
        if not isinstance(drafts, list):
            raise ValueError("Danh sách bản nháp không hợp lệ.")
        validated = []
        for item in drafts:
            if not isinstance(item, dict):
                raise ValueError("Bản nháp từ máy chủ không hợp lệ.")
            problem_id = _require_text(item.get("problem_id"), "Mã bài")
            language = _require_text(item.get("language"), "Ngôn ngữ")
            source = item.get("source")
            if not isinstance(source, str):
                raise ValueError("Mã nguồn từ máy chủ không hợp lệ.")
            revision = _require_int(item.get("revision"), "Phiên bản bản nháp", minimum=0)
            has_cursor = "cursor" in item and item["cursor"] is not None
            cursor = _require_int(item["cursor"], "Vị trí con trỏ", minimum=0) if has_cursor else None
            has_stdin = "stdin" in item and item["stdin"] is not None
            if has_stdin and not isinstance(item["stdin"], str):
                raise ValueError("Dữ liệu đầu vào từ máy chủ không hợp lệ.")
            stdin = item["stdin"] if has_stdin else None
            validated.append((problem_id, language, source, revision, cursor, stdin))

        with self._lock:
            self._ensure_open()
            now = time.time()
            with self._conn:
                for problem_id, language, source, revision, cursor, stdin in validated:
                    row = self._conn.execute(
                        "SELECT revision, cursor, stdin FROM drafts WHERE problem_id = ?",
                        (problem_id,),
                    ).fetchone()
                    if row is None:
                        self._conn.execute(
                            """
                            INSERT INTO drafts (problem_id, language, source, revision, cursor, stdin, updated_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                problem_id,
                                language,
                                source,
                                revision,
                                0 if cursor is None else cursor,
                                "" if stdin is None else stdin,
                                now,
                            ),
                        )
                    elif revision > int(row["revision"]):
                        self._conn.execute(
                            """
                            UPDATE drafts
                            SET language = ?, source = ?, revision = ?, cursor = ?, stdin = ?, updated_at = ?
                            WHERE problem_id = ?
                            """,
                            (
                                language,
                                source,
                                revision,
                                int(row["cursor"]) if cursor is None else cursor,
                                row["stdin"] if stdin is None else stdin,
                                now,
                                problem_id,
                            ),
                        )

    def enqueue(self, problem_id: str, language: str, source: str) -> str:
        problem_id = _require_text(problem_id, "Mã bài")
        language = _require_text(language, "Ngôn ngữ")
        if not isinstance(source, str):
            raise ValueError("Mã nguồn phải là chuỗi ký tự.")

        submission_id = uuid.uuid4().hex
        with self._lock:
            self._ensure_open()
            with self._conn:
                self._conn.execute(
                    """
                    INSERT INTO outbox (submission_id, problem_id, language, source, created_at, acked)
                    VALUES (?, ?, ?, ?, ?, 0)
                    """,
                    (submission_id, problem_id, language, source, time.time()),
                )
        return submission_id

    def pending(self) -> list[dict]:
        with self._lock:
            self._ensure_open()
            rows = self._conn.execute(
                """
                SELECT problem_id, language, source, submission_id
                FROM outbox
                WHERE acked = 0
                ORDER BY created_at ASC, rowid ASC
                """
            ).fetchall()
            return [
                {
                    "problem_id": row["problem_id"],
                    "language": row["language"],
                    "source": row["source"],
                    "submission_id": row["submission_id"],
                }
                for row in rows
            ]

    def ack(self, receipt: dict) -> None:
        if not isinstance(receipt, dict):
            raise ValueError("Biên nhận bài nộp không hợp lệ.")
        submission_id = _require_text(receipt.get("submission_id"), "Mã bài nộp")
        status = _require_text(receipt.get("status"), "Trạng thái biên nhận")
        received = _normalize_received(receipt.get("received"))

        with self._lock:
            self._ensure_open()
            with self._conn:
                cursor = self._conn.execute(
                    """
                    UPDATE outbox
                    SET acked = 1, status = ?, received = ?
                    WHERE submission_id = ?
                    """,
                    (status, received, submission_id),
                )
                if cursor.rowcount == 0:
                    raise ValueError("Không tìm thấy bài nộp trong hàng đợi cục bộ.")

    def receipts(self) -> list[dict]:
        with self._lock:
            self._ensure_open()
            rows = self._conn.execute(
                """
                SELECT submission_id, problem_id, language, status, received
                FROM outbox
                WHERE acked = 1
                ORDER BY created_at ASC, rowid ASC
                """
            ).fetchall()
            return [
                {
                    "submission_id": row["submission_id"],
                    "problem_id": row["problem_id"],
                    "language": row["language"],
                    "status": row["status"],
                    "received": _normalize_received(row["received"]),
                }
                for row in rows
            ]

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._closed = True
                self._conn.close()

    def __enter__(self) -> Drafts:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
