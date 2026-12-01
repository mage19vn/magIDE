"""Pet preferences, activities and offline responses. Credentials stay outside profiles."""
from pathlib import Path
import json
import random
import re
import unicodedata

from PySide6.QtCore import QIODevice, QSaveFile, QSettings, QStandardPaths


ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
SKINS = {
    "strawberry": ("Dâu sữa", 4, 4),
    "moon": ("Mây tím", 4, 4),
    "round": ("Bò sữa tròn", 4, 3),
    "pixel": ("Bò pixel", 4, 3),
    "ink": ("Nét vẽ tay", 4, 3),
}
THEMES = {
    "strawberry": dict(name="Sữa dâu", bg="#fff8f6", surface="#ffffff", soft="#f9e7e8", line="#edcdd1", text="#59464c", muted="#927a82", accent="#c36e86", selection="#f4dce4"),
    "lavender": dict(name="Mây tím", bg="#faf8ff", surface="#ffffff", soft="#eee9f8", line="#dbd1ec", text="#514b65", muted="#8a80a0", accent="#8c79b3", selection="#e8e0f5"),
    "matcha": dict(name="Trà matcha", bg="#f7faf1", surface="#ffffff", soft="#e9efdf", line="#ccdabb", text="#4c5945", muted="#839276", accent="#7a956b", selection="#dee9d2"),
    "vanilla": dict(name="Kem vani", bg="#fffaf1", surface="#ffffff", soft="#f5ead4", line="#e7d6b9", text="#62523f", muted="#a18d72", accent="#b3915d", selection="#f0dfbf"),
    "night": dict(name="Đêm dịu", bg="#292735", surface="#33303f", soft="#41394d", line="#5b4c65", text="#eee4ed", muted="#b8a4ba", accent="#d19bb4", selection="#59435a"),
}
# Activity keys stay stable in saved preferences; all have distinct poses/effects/timing.
ACTIVITIES = {
    "idle": ("Ngồi chơi", 5.0), "walk": ("Đi, leo rồi rơi", 12.0),
    "graze": ("Gặm cỏ", 5.5), "hearts": ("Thả tim", 4.0),
    "lick": ("Liếm màn hình", 3.5), "jump": ("Nhảy lên", 3.0),
    "sleep": ("Ngủ một chút", 9.0), "yawn": ("Ngáp ngủ", 3.5),
    "wave": ("Vẫy tay", 3.0), "dance": ("Nhảy múa", 5.0),
    "spin": ("Xoay một vòng", 3.0), "shy": ("Núp ngại ngùng", 4.0),
    "hug": ("Ôm một trái tim", 4.0), "read": ("Đọc sách", 7.0),
    "stars": ("Ngắm sao", 5.0), "bubbles": ("Chơi bong bóng", 5.0),
    "stretch": ("Vươn vai", 4.0), "sneeze": ("Hắt xì", 2.5),
    "celebrate": ("Tung hoa giấy", 4.0), "flower": ("Ngửi hoa", 5.0),
    "sit": ("Ngồi ngoan", 6.0), "float": ("Bay cùng bóng", 6.0),
    "blush": ("Má hồng", 4.0), "rain": ("Mưa nhỏ xíu", 5.0),
}
DEFAULTS = dict(skin="strawberry", theme="strawberry", font="Segoe Print", size=166, speed=62,
                wander=True, always_on_top=True, cloud=True, reduced_motion=False,
                random_actions=True, quiet_fullscreen=False, startup=False, visible=True,
                notifications=False, notification_body=True, notification_seconds=8,
                notification_exclude="", recipient="bạn nhỏ", sender="", gift_message="",
                reminders=False, reminder_minutes=45, save_chat=False, screen="", route=0.0,
                x=None, y=None, respect_taskbar=True,
                water_enabled=True, eyes_enabled=True, love_enabled=True,
                water_minutes=30, eyes_minutes=20, love_minutes=45,
                telegram_enabled=False, telegram_chat_id="", telegram_seconds=12,
                telegram_actions=True, sharing_requests=False, chat_font="Segoe UI", notify_on_open=True)

SHARING_SESSION_SECONDS=10*60


def clean_preferences(values):
    result = dict(DEFAULTS)
    for key, default in DEFAULTS.items():
        value = values.get(key, default)
        if isinstance(default, bool): result[key] = value is True or str(value).lower() == "true"
        elif isinstance(default, int):
            try: result[key] = int(value)
            except (TypeError, ValueError): pass
        elif isinstance(default, float):
            try: result[key] = float(value)
            except (TypeError, ValueError): pass
        elif default is None:
            try: result[key] = int(value) if value is not None else None
            except (TypeError, ValueError): pass
        elif isinstance(value, str): result[key] = value[:2000]
    for key, low, high in [("size", 96, 250), ("speed", 15, 180), ("notification_seconds", 3, 25), ("reminder_minutes", 5, 180),
                          ("water_minutes", 1, 1440), ("eyes_minutes", 1, 1440), ("love_minutes", 1, 1440), ("telegram_seconds", 3, 60)]:
        result[key] = max(low, min(high, result[key]))
    if result["skin"] not in SKINS: result["skin"] = DEFAULTS["skin"]
    if result["theme"] not in THEMES: result["theme"] = DEFAULTS["theme"]
    if result["font"] not in ("Segoe Print", "Comic Sans MS", "Segoe UI", "Nunito"): result["font"] = "Segoe Print"
    if result["chat_font"] not in ("Segoe Print", "Comic Sans MS", "Segoe UI", "Nunito"):result["chat_font"]="Segoe UI"
    result["route"] = max(0.0, min(1.0, result["route"]))
    result["recipient"] = result["recipient"].strip()[:50] or "bạn nhỏ"
    result["sender"] = result["sender"].strip()[:60]
    # The pet is always an overlay; explicit Hide/Exit remains available locally.
    result["always_on_top"]=True;result["quiet_fullscreen"]=False
    return result


class Preferences:
    def __init__(self, settings=None):
        self.settings = settings if settings is not None else QSettings("BayMoGift", "BayMo")
        self.values = clean_preferences({key: self.settings.value(key, value) for key, value in DEFAULTS.items()})

    def set(self, key, value):
        if key not in DEFAULTS: raise ValueError("Tùy chọn không tồn tại.")
        self.values = clean_preferences(dict(self.values, **{key: value}))
        self.settings.setValue(key, self.values[key]); self.settings.sync()

    def save(self):
        for key, value in self.values.items(): self.settings.setValue(key, value)
        self.settings.sync()


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.lower().replace("đ", "d")) if unicodedata.category(c) != "Mn")


def respond(text, recipient="bạn nhỏ", rng=None):
    rng = rng or random
    value = " "+re.sub(r"[^a-z0-9\s]", " ", normalize(text))+" "
    groups = [
        (("yeu", "thuong", "tim", "hon", "love"), "hearts", [f"Mo gửi {recipient} một rổ tim nè.", "Có một chú bò đang thương bạn thật nhiều."]),
        (("om", "hug", "co don"), "hug", ["Lại đây Mo ôm một cái. Cứ nghỉ ở đây một chút nha.", "Một cái ôm mềm xíu, dành riêng cho bạn."]),
        (("buon", "khoc", "met", "stress"), "rain", ["Ngày khó một chút thì mình đi chậm lại nhé. Mo ngồi cạnh bạn nè.", "Bạn không cần vui ngay đâu. Mo ở đây, mình thở nhẹ một chút nha."]),
        (("ngu", "ngap", "khuya"), "sleep", ["Mo cuộn tròn ngủ cạnh bạn nhé. Nhớ giữ ấm đó.", "Mình nghỉ mắt một chút thôi, việc còn lại để lát nữa nha."]),
        (("co", "an", "doi", "grass"), "graze", ["Mo tìm được một bụi cỏ ngon rồi. Bạn cũng nhớ ăn đúng bữa nhé."]),
        (("nhay", "jump"), "jump", ["Một, hai, ba… Mo nhảy lên đây!", "Nhảy một chút cho ngày nhẹ hơn nè."]),
        (("liem", "lick"), "lick", ["Mo lau một góc màn hình bằng chiếc lưỡi bé xíu nè."]),
        (("mua", "dance", "nhac"), "dance", ["Mo có một điệu múa vụng về muốn tặng bạn."]),
        (("sach", "hoc", "lam viec"), "read", ["Bạn làm việc nhé, Mo đọc sách bên cạnh. Nhớ nghỉ tay một chút đó."]),
        (("hoa", "flower"), "flower", ["Tặng bạn một bông hoa nhỏ. Chúc hôm nay dịu dàng với bạn."]),
        (("chao", "hello", "hi", "mo oi"), "wave", [f"Mo đây nè, {recipient} ơi!", "Chào bạn, hôm nay mình đi chơi cùng nhau nha."]),
    ]
    for words, action, answers in groups:
        if any(" "+word+" " in value for word in words): return action, rng.choice(answers)
    return rng.choice([("wave", f"Mo nghe {recipient} gọi nè. Mình bấm một trò ở dưới chơi cùng nhau nhé."),
                       ("blush", "Mo không giỏi trò chuyện dài, nhưng giỏi ngồi cạnh bạn và làm mấy trò nhỏ xíu."),
                       ("hearts", "Mo gửi bạn một chút dễ thương để ngày bớt mệt nha.")])


def atomic_json(path, data):
    target = QSaveFile(str(path))
    payload = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    if not target.open(QIODevice.OpenModeFlag.WriteOnly) or target.write(payload) != len(payload) or not target.commit():
        target.cancelWriting(); raise OSError("Không lưu được dữ liệu Bầy Mo.")
