"""Recipient-local sharing decisions, sealed to the Windows account and computer.

This file is deliberately separate from portable config, gift defaults and exports.
Loading a decision never starts a capture source.
"""
import base64
import ctypes
from ctypes import wintypes
import hashlib
import json
from pathlib import Path
import platform
import sys

from PySide6.QtCore import QIODevice, QSaveFile
from PySide6.QtWidgets import QApplication


def connection_scope(token, chat_id):
    return hashlib.sha256(json.dumps([token, str(chat_id)], separators=(",", ":")).encode()).hexdigest()


def protect(data, *, decrypt=False):
    """DPAPI current-user protection; extra entropy prevents roaming to another PC."""
    if sys.platform != "win32":
        raise OSError("Remembered sharing consent requires Windows account protection")

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]

    def blob(value):
        buffer = ctypes.create_string_buffer(value)
        return Blob(len(value), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte))), buffer

    incoming, keep_input = blob(data)
    entropy, keep_entropy = blob(("BayMo.SharingConsent.v1:" + platform.node().casefold()).encode())
    output = Blob()
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    if decrypt:
        function = crypt.CryptUnprotectData
        function.restype = wintypes.BOOL
        function.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob), ctypes.c_void_p,
                             ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
        ok = function(ctypes.byref(incoming), None, ctypes.byref(entropy), None, None, 1, ctypes.byref(output))
    else:
        function = crypt.CryptProtectData
        function.restype = wintypes.BOOL
        function.argtypes = [ctypes.POINTER(Blob), wintypes.LPCWSTR, ctypes.POINTER(Blob), ctypes.c_void_p,
                             ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
        ok = function(ctypes.byref(incoming), "Bầy Mo · local sharing consent", ctypes.byref(entropy),
                      None, None, 1, ctypes.byref(output))
    if not ok:
        raise OSError("Windows could not protect the local sharing decision")
    try:
        return ctypes.string_at(output.data, output.size)
    finally:
        kernel.LocalFree(ctypes.cast(output.data, ctypes.c_void_p))


def source_identity(kind, selection):
    if kind == "screen" and selection in QApplication.screens():
        return {key: getattr(selection, method)() for key, method in
                [("name", "name"), ("manufacturer", "manufacturer"), ("model", "model"), ("serial", "serialNumber")]}
    if kind == "camera" and isinstance(selection, bytes) and selection:
        return {"id": base64.b64encode(selection).decode("ascii")}
    return None


def resolve_source(kind, identity, cameras):
    if not isinstance(identity, dict):
        return None
    if kind == "screen":
        matches = [screen for screen in QApplication.screens() if source_identity(kind, screen) == identity]
        return matches[0] if len(matches) == 1 else None
    if kind == "camera":
        try:
            wanted = base64.b64decode(identity["id"], validate=True)
            return next((device for device, _ in cameras() if device == wanted), None)
        except (KeyError, ValueError, TypeError, OSError, RuntimeError, ImportError):
            return None
    return None


class ConsentStore:
    MAGIC = b"BayMoConsent1\x00"

    def __init__(self, directory, *, crypt=protect):
        self.path = Path(directory) / "sharing-consent.dat"
        self.crypt = crypt

    def load(self):
        try:
            if self.path.stat().st_size > 65536:
                return {}
            data = self.path.read_bytes()
            if not data.startswith(self.MAGIC):
                return {}
            value = json.loads(self.crypt(data[len(self.MAGIC):], decrypt=True))
            if (not isinstance(value, dict) or value.get("version") != 1 or
                    type(value.get("decided")) is not bool or not isinstance(value.get("scope"), str) or
                    not isinstance(value.get("sources"), dict) or any(key not in ("screen", "camera") for key in value["sources"])):
                return {}
            return value
        except (OSError, ValueError, TypeError, UnicodeError):
            return {}

    def save(self, scope, sources, *, decided=True):
        value = {"version": 1, "scope": scope, "decided": decided, "sources": sources}
        data = self.MAGIC + self.crypt(json.dumps(value, ensure_ascii=False).encode("utf-8"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        output = QSaveFile(str(self.path))
        if not output.open(QIODevice.OpenModeFlag.WriteOnly):
            raise OSError("Could not save the local sharing decision")
        if output.write(data) != len(data) or not output.commit():
            output.cancelWriting()
            raise OSError("Could not save the local sharing decision")
