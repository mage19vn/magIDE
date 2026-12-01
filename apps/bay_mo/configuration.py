"""Portable first-run defaults and opt-in service credentials, outside the bundle."""
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import sys

from .model import DEFAULTS, ROOT, atomic_json


TEMPLATE = {
    "preferences": {"recipient": "Mây", "skin": "strawberry", "theme": "strawberry",
                    "font": "Segoe Print", "size": 166, "speed": 62,
                    "wander": True, "cloud": True, "random_actions": True,
                    "quiet_fullscreen": False, "always_on_top": True, "startup": False,
                    "notifications": False, "save_chat": False,
                    "reminders": True, "water_enabled": True, "water_minutes": 30,
                    "eyes_enabled": True, "eyes_minutes": 20,
                    "love_enabled": True, "love_minutes": 45},
    "telegram": {"enabled": False, "bot_token": "", "chat_id": ""},
}


def portable_dir():
    return Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else ROOT.parents[1]


def read_env(path):
    """Small .env reader: literal values only, never shell interpolation/evaluation."""
    try:
        if path.stat().st_size > 65536:
            return {}
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        return {}
    result = {}
    for line in lines:
        line = line.strip()
        if line.startswith("export "):
            line = line[7:].strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*", key):
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        else:
            value = value.split(" #", 1)[0].rstrip()
        result[key] = value
    return result


class PortableConfig:
    def __init__(self, directory=None, *, environ=None):
        self.directory = Path(directory) if directory is not None else portable_dir()
        self.path = self.directory / "config.json"
        self.environ = os.environ if environ is None else environ
        self.values = deepcopy(TEMPLATE)
        self.status = ""
        self.reload()

    def reload(self):
        self.values = deepcopy(TEMPLATE)
        self.status = "Đã nạp cấu hình ban đầu."
        try:
            if self.path.exists():
                if self.path.stat().st_size > 131072:
                    raise ValueError()
                data = json.loads(self.path.read_text(encoding="utf-8-sig"))
                if not isinstance(data, dict):
                    raise ValueError()
                for section in self.values:
                    if section in data:
                        if not isinstance(data[section], dict):
                            raise ValueError()
                        self.values[section].update(data[section])
        except (OSError, ValueError, TypeError):
            self.values = deepcopy(TEMPLATE)
            self.status = "config.json không hợp lệ; Mo dùng cài đặt mặc định."
        environment = {**read_env(self.directory / ".env"), **self.environ}
        for section, key, variable in [
            ("telegram", "bot_token", "TELEGRAM_BOT_TOKEN"),
            ("telegram", "chat_id", "TELEGRAM_CHAT_ID"),
        ]:
            if variable in environment:
                self.values[section][key] = environment[variable]
        self.environment_keys = set(environment)
        return self

    def initial_preferences(self):
        result = dict(self.values["preferences"])
        result.update(telegram_enabled=self.values["telegram"]["enabled"], telegram_chat_id=self.chat_id)
        return result

    @property
    def telegram_token(self):
        value = self.values["telegram"].get("bot_token")
        return value.strip()[:512] if isinstance(value, str) else ""

    @property
    def chat_id(self):
        value = str(self.values["telegram"].get("chat_id", "")).strip()
        return value if re.fullmatch(r"[1-9]\d*", value) else ""

    def save_connections(self, *, bot_token, preferences):
        # Preserve the user's other initial defaults; do not copy live chat/profile data.
        try:
            data = json.loads(self.path.read_text(encoding="utf-8-sig")) if self.path.exists() else deepcopy(TEMPLATE)
            if not isinstance(data, dict):
                raise ValueError()
        except (OSError, ValueError):
            raise ValueError("Sửa config.json hợp lệ trước khi lưu kết nối để không mất cấu hình cũ.")
        for section in ("telegram",):
            if not isinstance(data.get(section), dict):
                data[section] = {}
        data["telegram"].update(enabled=preferences["telegram_enabled"], bot_token=bot_token.strip(), chat_id=preferences["telegram_chat_id"])
        self.directory.mkdir(parents=True, exist_ok=True)
        atomic_json(self.path, data)
        self.reload()
