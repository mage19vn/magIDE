"""Secure, atomic persistence for the student exam session marker."""

from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import stat
from typing import Any

MARKER_FILENAME = "exam_session.marker"
_MAGIC = b"MGJEXS1\x00"
_MODE_DPAPI = b"D"
_MODE_POSIX = b"P"
_DPAPI_ENTROPY = b"MagIDE-ExamSession-v1"
_CRYPTPROTECT_UI_FORBIDDEN = 0x1
_MAX_MARKER_BYTES = 1024 * 1024


def _marker_path(root: Path) -> Path:
    return Path(root) / MARKER_FILENAME


def _reject_json_constant(value: str) -> Any:
    raise ValueError(f"Dữ liệu phiên thi không hợp lệ: {value}")


def _encode_session(session: Any) -> bytes:
    if not isinstance(session, dict):
        raise ValueError("Phiên thi phải là một đối tượng dict hợp lệ.")
    try:
        return json.dumps(
            session,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("Không thể tuần tự hóa dữ liệu phiên thi.") from exc


def _decode_session(raw: bytes) -> dict[str, Any]:
    try:
        text = raw.decode("utf-8")
        data = json.loads(text, parse_constant=_reject_json_constant)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise ValueError("Tệp phiên thi bị hỏng hoặc không hợp lệ.") from exc
    if not isinstance(data, dict):
        raise ValueError("Nội dung tệp phiên thi không hợp lệ.")
    return data


def _dpapi_call(data: bytes, *, protect: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class _DATA_BLOB(ctypes.Structure):
        _fields_ = [
            ("cbData", wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_ubyte)),
        ]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    def _make_blob(buf: bytes) -> tuple[_DATA_BLOB, Any]:
        if not buf:
            return _DATA_BLOB(0, ctypes.POINTER(ctypes.c_ubyte)()), None
        raw_buf = ctypes.create_string_buffer(buf, len(buf))
        ptr = ctypes.cast(raw_buf, ctypes.POINTER(ctypes.c_ubyte))
        return _DATA_BLOB(len(buf), ptr), raw_buf

    in_blob, _in_ref = _make_blob(data)
    entropy_blob, _ent_ref = _make_blob(_DPAPI_ENTROPY)
    out_blob = _DATA_BLOB()

    try:
        if protect:
            crypt32.CryptProtectData.argtypes = [
                ctypes.POINTER(_DATA_BLOB),
                wintypes.LPCWSTR,
                ctypes.POINTER(_DATA_BLOB),
                ctypes.c_void_p,
                ctypes.c_void_p,
                wintypes.DWORD,
                ctypes.POINTER(_DATA_BLOB),
            ]
            crypt32.CryptProtectData.restype = wintypes.BOOL
            ok = crypt32.CryptProtectData(
                ctypes.byref(in_blob),
                "MagIDE Exam Session",
                ctypes.byref(entropy_blob),
                None,
                None,
                _CRYPTPROTECT_UI_FORBIDDEN,
                ctypes.byref(out_blob),
            )
            if not ok:
                err = ctypes.get_last_error()
                raise OSError(err, "Không thể bảo vệ phiên thi bằng Windows DPAPI.")
        else:
            crypt32.CryptUnprotectData.argtypes = [
                ctypes.POINTER(_DATA_BLOB),
                ctypes.POINTER(wintypes.LPWSTR),
                ctypes.POINTER(_DATA_BLOB),
                ctypes.c_void_p,
                ctypes.c_void_p,
                wintypes.DWORD,
                ctypes.POINTER(_DATA_BLOB),
            ]
            crypt32.CryptUnprotectData.restype = wintypes.BOOL
            ok = crypt32.CryptUnprotectData(
                ctypes.byref(in_blob),
                None,
                ctypes.byref(entropy_blob),
                None,
                None,
                _CRYPTPROTECT_UI_FORBIDDEN,
                ctypes.byref(out_blob),
            )
            if not ok:
                raise ValueError("Tệp phiên thi không hợp lệ hoặc không thể giải mã.")

        if not out_blob.pbData or out_blob.cbData == 0:
            raise ValueError("Dữ liệu DPAPI của phiên thi không hợp lệ.")
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        if out_blob.pbData:
            kernel32.LocalFree(out_blob.pbData)


def _fsync_dir(directory: Path) -> None:
    if os.name == "nt":
        return
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    try:
        dir_fd = os.open(directory, flags)
    except OSError:
        return
    try:
        os.fsync(dir_fd)
    except OSError:
        pass
    finally:
        os.close(dir_fd)


def save_session(root: Path, session: dict[str, Any]) -> None:
    """Persist the student exam session marker atomically under ``root``."""
    payload = _encode_session(session)
    if os.name == "nt":
        blob = _MAGIC + _MODE_DPAPI + _dpapi_call(payload, protect=True)
    else:
        blob = _MAGIC + _MODE_POSIX + payload

    if len(blob) > _MAX_MARKER_BYTES:
        raise ValueError("Dữ liệu phiên thi vượt quá kích thước cho phép.")

    root_dir = Path(root)
    if not root_dir.exists():
        if os.name == "nt":
            root_dir.mkdir(parents=True, exist_ok=True)
        else:
            root_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    target = _marker_path(root_dir)
    if target.is_symlink() or target.is_dir():
        raise ValueError("Đường dẫn tệp phiên thi không hợp lệ.")

    tmp_path = root_dir / f".{MARKER_FILENAME}.{secrets.token_hex(12)}.tmp"
    flags = (
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_BINARY", 0)
        | getattr(os, "O_NOFOLLOW", 0)
    )
    fd = os.open(tmp_path, flags, 0o600)
    try:
        if os.name != "nt" and hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as handle:
            fd = -1
            handle.write(blob)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
        _fsync_dir(root_dir)
    except Exception:
        if fd != -1:
            os.close(fd)
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def load_session(root: Path) -> dict[str, Any] | None:
    """Load and validate the student exam session marker, or return ``None`` if absent."""
    target = _marker_path(root)
    try:
        lst = os.lstat(target)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise ValueError("Không thể đọc tệp phiên thi.") from exc

    if not stat.S_ISREG(lst.st_mode):
        raise ValueError("Tệp phiên thi không hợp lệ.")
    if lst.st_size == 0 or lst.st_size > _MAX_MARKER_BYTES:
        raise ValueError("Kích thước tệp phiên thi không hợp lệ.")
    if os.name != "nt" and (lst.st_mode & 0o077):
        raise ValueError("Quyền truy cập tệp phiên thi không an toàn.")

    flags = (
        os.O_RDONLY
        | getattr(os, "O_BINARY", 0)
        | getattr(os, "O_NOFOLLOW", 0)
    )
    try:
        fd = os.open(target, flags)
    except OSError as exc:
        raise ValueError("Không thể mở tệp phiên thi.") from exc

    try:
        fst = os.fstat(fd)
        if not stat.S_ISREG(fst.st_mode):
            raise ValueError("Tệp phiên thi không hợp lệ.")
        if fst.st_size == 0 or fst.st_size > _MAX_MARKER_BYTES:
            raise ValueError("Kích thước tệp phiên thi không hợp lệ.")
        if os.name != "nt" and (fst.st_mode & 0o077):
            raise ValueError("Quyền truy cập tệp phiên thi không an toàn.")
        with os.fdopen(fd, "rb") as handle:
            fd = -1
            blob = handle.read(_MAX_MARKER_BYTES + 1)
    finally:
        if fd != -1:
            os.close(fd)

    if len(blob) == 0 or len(blob) > _MAX_MARKER_BYTES:
        raise ValueError("Tệp phiên thi không hợp lệ.")

    header_len = len(_MAGIC) + 1
    if len(blob) <= header_len or not blob.startswith(_MAGIC):
        raise ValueError("Định dạng tệp phiên thi không hợp lệ.")

    mode = blob[len(_MAGIC) : header_len]
    body = blob[header_len:]
    if os.name == "nt":
        if mode != _MODE_DPAPI:
            raise ValueError("Định dạng mã hóa tệp phiên thi không hợp lệ.")
        payload = _dpapi_call(body, protect=False)
    else:
        if mode != _MODE_POSIX:
            raise ValueError("Định dạng tệp phiên thi không hợp lệ.")
        payload = body

    return _decode_session(payload)


def clear_session(root: Path) -> None:
    """Remove the student exam session marker if it exists."""
    root_dir = Path(root)
    target = _marker_path(root_dir)
    if target.is_dir() and not target.is_symlink():
        raise ValueError("Đường dẫn tệp phiên thi không hợp lệ.")
    target.unlink(missing_ok=True)
    _fsync_dir(root_dir)
