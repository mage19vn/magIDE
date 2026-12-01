"""Independent monotonic reminders; missed intervals never burst after sleep."""
import time
import random


KINDS = {
    "water": ("Một ngụm nước cho Mây", "Mây ơi, uống một ngụm nước nhỏ nha. Mo ngồi chờ Mây nè.", "wave"),
    "eyes": ("Mắt xinh nghỉ một chút", "Mây nhìn ra xa và nghỉ mắt một chút cùng Mo nha. Mình thả lỏng vai nữa nhé.", "stretch"),
    "love": ("Một chút thương gửi Mây", "Mo yêu Mây nhiều lắm. Gửi Mây một cái ôm thật mềm và một rổ tim nè.", "hearts"),
}


class ReminderSchedule:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.due = {}
        self.signature = None

    def configure(self, preferences):
        signature = tuple((key, preferences.get(key)) for key in
                          ("reminders", "water_enabled", "eyes_enabled", "love_enabled", "water_minutes", "eyes_minutes", "love_minutes"))
        if signature != self.signature:
            self.signature = signature
            self.due = {kind: self.clock()+preferences[kind+"_minutes"]*60 for kind in KINDS}

    def take(self, preferences, *, available=True):
        self.configure(preferences)
        now = self.clock()
        ready = [kind for kind in KINDS if now >= self.due[kind]]
        # Coalesce simultaneous timers, and discard missed repeats while hidden/quiet.
        candidates = [kind for kind in ready if preferences["reminders"] and preferences[kind+"_enabled"]]
        for kind in ready:
            self.due[kind] = now+preferences[kind+"_minutes"]*60
        if not available or not candidates:
            return None
        for kind in candidates[1:]:
            self.due[kind] = now+35
        return candidates[0]


def fallback(kind, recipient):
    title, text, action = KINDS[kind]
    alternatives={
        "water":[text,"Mây uống nước chưa nè? Mo mang một lời nhắc bé xíu tới rồi chạy đi chơi tiếp thôi.","Tạm đặt tay xuống, nhấp một ngụm nước cùng Mo nha Mây."],
        "eyes":[text,"Mây ơi, mắt mình làm việc chăm rồi. Nhìn ra xa một chút rồi chớp mắt nhẹ nhàng nhé.","Cho mắt xinh của Mây nghỉ một chút nha. Mo trông màn hình hộ cho."],
        "love":[text,"Mây ơi, có một người thương Mây nhiều lắm. Mo được nhờ mang tim tới nè.","Gửi Mây một cái ôm nho nhỏ. Mây luôn xứng đáng được yêu thương và nghỉ ngơi đó.","Mo yêu Mây. Còn người tặng Mo thì thương Mây nhiều hơn cả một cánh đồng cỏ luôn."],
    }
    text=random.choice(alternatives[kind])
    return title.replace("Mây", recipient), text.replace("Mây", recipient), action
