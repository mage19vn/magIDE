"""Versioned, allowlisted AI metadata; credentials never enter QSettings."""
import ctypes
from ctypes import wintypes
import ipaddress
import json
import os
from pathlib import Path
import sys
import uuid
from urllib.parse import urlsplit

from PySide6.QtCore import QSettings, QStandardPaths


PRESETS = {
    "groq": ("Groq · nhanh, có công cụ Agent", "https://api.groq.com/openai/v1"),
    "openai": ("OpenAI / API tương thích", "https://api.openai.com/v1"),
    "responses": ("OpenAI · Responses", "https://api.openai.com/v1"),
    "anthropic": ("Claude · Messages", "https://api.anthropic.com/v1"),
    "gemini": ("Gemini · API tương thích", "https://generativelanguage.googleapis.com/v1beta/openai"),
    "ollama": ("Ollama local", "http://localhost:11434"),
    "custom": ("Endpoint tùy chỉnh · OpenAI-compatible", ""),
}

GROQ_ENDPOINT = PRESETS["groq"][1]
GROQ_MODEL = "openai/gpt-oss-120b"
GROQ_MODELS = [GROQ_MODEL, "openai/gpt-oss-20b", "llama-3.3-70b-versatile"]


def normalize_endpoint(endpoint, adapter):
    endpoint=endpoint.rstrip("/")
    url=urlsplit(endpoint)
    if url.hostname=="console.groq.com":
        raise ValueError("Đây là trang quản lý/tài liệu Groq. Endpoint API phải là https://api.groq.com/openai/v1.")
    if url.hostname=="api.groq.com":
        if url.scheme!="https" or url.netloc.lower() not in ("api.groq.com","api.groq.com:443") or url.query or url.fragment:
            raise ValueError("Dùng endpoint Groq chính thức: https://api.groq.com/openai/v1.")
        if adapter not in ("openai","responses"):
            raise ValueError("Groq cần Chat Completions tương thích OpenAI hoặc Responses, không dùng Claude/Ollama.")
        suffix="/responses" if adapter=="responses" else "/chat/completions"
        if url.path in ("","/openai","/openai/v1","/openai/v1"+suffix):return GROQ_ENDPOINT
        raise ValueError("Đường dẫn Groq không khớp giao thức đã chọn. Chọn preset Groq hoặc endpoint https://api.groq.com/openai/v1.")
    return endpoint


def is_groq(profile):
    return profile.get("endpoint", "").rstrip("/") in (GROQ_ENDPOINT, GROQ_ENDPOINT+"/chat/completions")


def validate_profile(value, *, strict_endpoint=True):
    if not isinstance(value, dict):
        raise ValueError("Cấu hình AI phải là một đối tượng.")
    result = {key: str(value.get(key, "")).strip() for key in
              ("id", "name", "endpoint", "model", "credential_ref")}
    if not result["id"]:
        result["id"] = uuid.uuid4().hex
    result["adapter"] = value.get("adapter", "openai")
    if result["adapter"] not in ("openai", "ollama", "responses", "anthropic"):
        raise ValueError("Chưa hỗ trợ giao thức AI này.")
    if not result["name"] or not result["model"]:
        raise ValueError("Nhập tên AI và ID model.")
    endpoint = normalize_endpoint(result["endpoint"],result["adapter"]) if strict_endpoint else result["endpoint"].rstrip("/")
    url = urlsplit(endpoint)
    if not url.hostname or url.username or url.password or url.query or url.fragment:
        raise ValueError("Endpoint phải là URL gốc, không chứa khóa, tài khoản hoặc query.")
    try:
        local = ipaddress.ip_address(url.hostname).is_loopback
    except ValueError:
        local = url.hostname.lower() == "localhost"
    if url.scheme != "https" and not (url.scheme == "http" and local):
        raise ValueError("Dùng HTTPS cho cloud hoặc HTTP localhost cho AI local.")
    result["endpoint"] = endpoint
    result["enabled"] = value.get("enabled", True) is True
    for key, default, low, high in (("timeout", 90, 5, 600), ("max_tokens", 4096, 64, 32768)):
        try:
            result[key] = max(low, min(high, int(value.get(key, default))))
        except (TypeError, ValueError):
            raise ValueError("Timeout và giới hạn đầu ra phải là số nguyên.") from None
    result["stream"] = value.get("stream", True) is True
    result["tools"] = value.get("tools", True) is True
    result["token_parameter"] = value.get("token_parameter", "max_tokens")
    if result["token_parameter"] not in ("max_tokens", "max_completion_tokens"):
        raise ValueError("Tham số giới hạn đầu ra chưa được hỗ trợ.")
    return result


class SecretStore:
    """Windows Credential Manager, with a nonpersistent backend for tests/other OS."""
    def __init__(self, *, memory=False, vault_dir=None):
        self.memory = memory or sys.platform != "win32"
        self.values = {}
        self.storage_modes = {}
        self.notice = ""
        self.vault_dir = Path(vault_dir) if vault_dir else Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)) / "gam" / "credentials"
        if self.memory:
            return
        class Credential(ctypes.Structure):
            _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD),
                        ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR),
                        ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD),
                        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)), ("Persist", wintypes.DWORD),
                        ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
                        ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR)]
        self.Credential = Credential
        self.api = ctypes.WinDLL("Advapi32.dll", use_last_error=True)
        self.api.CredWriteW.argtypes = [ctypes.POINTER(Credential), wintypes.DWORD]
        self.api.CredWriteW.restype = wintypes.BOOL
        self.api.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                      ctypes.POINTER(ctypes.POINTER(Credential))]
        self.api.CredReadW.restype = wintypes.BOOL
        self.api.CredFree.argtypes = [ctypes.c_void_p]
        self.api.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        class Blob(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]
        self.Blob = Blob
        self.crypto = ctypes.WinDLL("Crypt32.dll", use_last_error=True)
        self.crypto.CryptProtectData.argtypes = [ctypes.POINTER(Blob), wintypes.LPCWSTR, ctypes.c_void_p,
                                                 ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
        self.crypto.CryptUnprotectData.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                                                   ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
        self.kernel = ctypes.WinDLL("Kernel32.dll", use_last_error=True)
        self.kernel.LocalFree.argtypes = [ctypes.c_void_p]
        self.kernel.LocalFree.restype = ctypes.c_void_p

    def _path(self, reference):
        import hashlib
        return self.vault_dir / (hashlib.sha256(reference.encode("utf-8")).hexdigest() + ".bin")

    def _crypt(self, value, decrypt=False):
        buffer = (ctypes.c_ubyte * len(value)).from_buffer_copy(value)
        source, target = self.Blob(len(value), buffer), self.Blob()
        if decrypt:
            ok = self.crypto.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target))
        else:
            ok = self.crypto.CryptProtectData(ctypes.byref(source), "MagIDE Gam", None, None, None, 1, ctypes.byref(target))
        if not ok:
            raise OSError("Windows không cung cấp kho mã hóa cho phiên đăng nhập này.")
        try:
            return ctypes.string_at(target.data, target.size)
        finally:
            self.kernel.LocalFree(target.data)

    def put(self, reference, secret):
        if len(secret.encode("utf-8")) > 2500:
            raise ValueError("Khóa truy cập quá dài.")
        if self.memory:
            self.values[reference] = secret
            self.storage_modes[reference] = "session"
            return
        blob = secret.encode("utf-8")
        buffer = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
        record = self.Credential(Type=1, TargetName="MagIDE/Gam/" + reference,
                                 CredentialBlobSize=len(blob), CredentialBlob=buffer,
                                 Persist=2, UserName="MagIDE")
        if self.api.CredWriteW(ctypes.byref(record), 0):
            self.storage_modes[reference] = "credential_manager"
            return
        try:
            encrypted = self._crypt(blob)
            self.vault_dir.mkdir(parents=True, exist_ok=True)
            from ..problem_ui import atomic_write
            atomic_write(self._path(reference), encrypted)
            self.storage_modes[reference] = "dpapi"
        except OSError:
            self.values[reference] = secret
            self.storage_modes[reference] = "session"
            self.notice = "Windows không mở được kho khóa. Khóa chỉ giữ trong phiên này; mở lại app cần nhập lại. Không lưu khóa dạng chữ thường."

    def get(self, reference):
        if not reference:
            return ""
        if reference in self.values or self.memory:
            return self.values.get(reference, "")
        record = ctypes.POINTER(self.Credential)()
        if not self.api.CredReadW("MagIDE/Gam/" + reference, 1, 0, ctypes.byref(record)):
            code = ctypes.get_last_error()
            path = self._path(reference)
            if path.is_file():
                try:
                    if path.stat().st_size > 65536:
                        raise OSError()
                    return self._crypt(path.read_bytes(), decrypt=True).decode("utf-8")
                except (OSError, ValueError):
                    raise OSError("Không giải mã được khóa trên tài khoản Windows này; nhập lại khóa.") from None
            if code in (1168, 1312):
                return ""
            raise OSError("Không đọc được khóa từ Windows Credential Manager; nhập lại khóa.")
        try:
            return ctypes.string_at(record.contents.CredentialBlob,
                                    record.contents.CredentialBlobSize).decode("utf-8")
        finally:
            self.api.CredFree(record)

    def delete(self, reference):
        self.values.pop(reference, None)
        self.storage_modes.pop(reference, None)
        if not self.memory and reference:
            self._path(reference).unlink(missing_ok=True)
            if not self.api.CredDeleteW("MagIDE/Gam/" + reference, 1, 0) and ctypes.get_last_error() not in (1168, 1312):
                raise OSError("Không xóa được khóa truy cập.")


class ProfileStore:
    def __init__(self, settings=None, secrets=None, *, environ=None):
        self.settings = settings if settings is not None else QSettings("Mage", "MagIDE-PySide6")
        self.secrets = secrets if secrets is not None else SecretStore()
        self.environ = os.environ if environ is None else environ
        self.profiles = []
        try:
            values = json.loads(self.settings.value("gam/profiles", "[]"))
            if isinstance(values, list):
                for value in values:
                    try:
                        # Normalize valid aliases, but keep old bad routes editable.
                        try:profile = validate_profile(value)
                        except ValueError:profile = validate_profile(value,strict_endpoint=False)
                        if not self.find(profile["id"]):
                            self.profiles.append(profile)
                    except (TypeError, ValueError):
                        continue
        except (ValueError, TypeError):
            pass

    def find(self, identifier):
        return next((p for p in self.profiles if p["id"] == identifier), None)

    def ensure_default(self):
        if self.profiles:return None
        return self.save(dict(name="Groq · Gam",adapter="openai",endpoint=GROQ_ENDPOINT,
                              model=GROQ_MODEL,max_tokens=8192,token_parameter="max_completion_tokens",tools=True))

    def key_for(self,profile):
        key=self.secrets.get(profile.get("credential_ref", ""))
        if not key and not profile.get("credential_ref") and is_groq(profile):
            key=str(self.environ.get("GROQ_API_KEY", "")).strip()
        return key

    def save(self, value, secret=None):
        profile = validate_profile(value)
        old = self.find(profile["id"])
        if old:
            try:old_endpoint=normalize_endpoint(old["endpoint"],old["adapter"])
            except ValueError:old_endpoint=old["endpoint"]
            if old_endpoint!=profile["endpoint"]:profile["credential_ref"] = ""
        if not old and profile["credential_ref"] and any(p["credential_ref"] == profile["credential_ref"] and p["endpoint"] != profile["endpoint"] for p in self.profiles):
            profile["credential_ref"] = ""
        if secret is not None:
            # New references make key updates transactional w.r.t. metadata save.
            profile["credential_ref"] = uuid.uuid4().hex if secret else ""
            if secret:
                self.secrets.put(profile["credential_ref"], secret)
        self.profiles = [profile if p["id"] == profile["id"] else p for p in self.profiles]
        if not old:
            self.profiles.append(profile)
        self.persist()
        if old and old["credential_ref"] != profile["credential_ref"]:
            self._release_key(old["credential_ref"])
        return profile

    def persist(self):
        self.settings.setValue("gam/profiles", json.dumps(self.profiles, ensure_ascii=False))
        self.settings.sync()

    def remove(self, identifier):
        old = self.find(identifier)
        self.profiles = [p for p in self.profiles if p["id"] != identifier]
        self.persist()
        if old:
            self._release_key(old["credential_ref"])

    def _release_key(self, reference):
        if reference and not any(p["credential_ref"] == reference for p in self.profiles):
            self.secrets.delete(reference)

    def export_data(self):
        return dict(format="magide.ai", version=1,
                    profiles=[{k: v for k, v in p.items() if k != "credential_ref"} for p in self.profiles])

    def import_data(self, value):
        if not isinstance(value, dict) or value.get("format") != "magide.ai" or value.get("version") != 1:
            raise ValueError("Không đúng định dạng cấu hình AI MagIDE.")
        values = value.get("profiles")
        if not isinstance(values, list) or len(values) > 1000:
            raise ValueError("Danh sách cấu hình AI không hợp lệ.")
        profiles = [validate_profile(dict(v, id=uuid.uuid4().hex, credential_ref="", enabled=False)) for v in values]
        self.profiles.extend(profiles)
        self.persist()
        return profiles
