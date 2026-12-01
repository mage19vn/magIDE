"""Standalone Windows updater. Packaged separately so Qt/Python can be replaced."""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import logging
from pathlib import Path
import re
import subprocess
import sys


def wait_for_parent(pid, timeout_ms=120000):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE only
    if not handle:
        if ctypes.get_last_error() == 87:  # The parent has already exited.
            return
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if kernel.WaitForSingleObject(handle, timeout_ms) != 0:
            raise RuntimeError("MagIDE chưa thoát. Đóng MagIDE và thử cập nhật lại.")
    finally:
        kernel.CloseHandle(handle)


def verify_installer(path, size, digest):
    if not path.is_absolute() or not re.fullmatch(r"MagIDE-Setup-\d+\.\d+\.\d+-windows-x64\.exe", path.name):
        raise ValueError("Đường dẫn bộ cài không hợp lệ.")
    if not re.fullmatch(r"[0-9a-f]{64}", digest) or path.stat().st_size != size:
        raise ValueError("Bộ cài không khớp dung lượng đã xác minh.")
    with path.open("rb") as file:
        if file.read(2) != b"MZ":
            raise ValueError("Tệp tải về không phải bộ cài Windows.")
        file.seek(0)
        if hashlib.file_digest(file, "sha256").hexdigest() != digest:
            raise ValueError("Bộ cài đã thay đổi. Mở lại MagIDE và tải lại bản cập nhật.")


def installer_command(path):
    return [str(path), "/SP-", "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
            "/NOCLOSEAPPLICATIONS", "/MAGIDEUPDATE=1", f"/LOG={path.parent / 'setup.log'}"]


def run_update(args, *, wait=wait_for_parent, run=subprocess.run):
    path = args.installer
    verify_installer(path, args.size, args.sha256)
    logging.info("Waiting for MagIDE PID %s", args.parent_pid)
    wait(args.parent_pid)
    # Check again after waiting; a downloaded installer must never be trusted by name alone.
    verify_installer(path, args.size, args.sha256)
    logging.info("Starting %s", path.name)
    result = run(installer_command(path), cwd=path.parent, check=False)
    logging.info("Installer exited: %s", result.returncode)
    if result.returncode != 0:
        raise RuntimeError(f"Bộ cài kết thúc với mã {result.returncode}. Xem {path.parent / 'setup.log'}.\n"
                           "Bạn có thể mở lại MagIDE để thử lại.")
    # Keep setup.log/updater.log for diagnosis, remove only this attempt's installer.
    path.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--parent-pid", required=True, type=int)
    parser.add_argument("--installer", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--size", required=True, type=int)
    args = parser.parse_args(argv)
    if sys.platform != "win32":
        raise SystemExit("Windows updater only")
    logging.basicConfig(filename=args.installer.parent / "updater.log", encoding="utf-8",
                        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        run_update(args)
    except Exception as error:
        logging.exception("Update failed")
        ctypes.windll.user32.MessageBoxW(None, str(error), "Không cập nhật được MagIDE", 0x10)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
