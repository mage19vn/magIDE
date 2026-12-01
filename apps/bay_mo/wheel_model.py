"""Fair draws and clockwise wheel geometry, independent of Qt and animation."""
from bisect import bisect_right
from dataclasses import dataclass
import random
import re

MAX_ITEMS = 500
MAX_LABEL = 160
NUMBER_LIMIT = 1_000_000_000


@dataclass(frozen=True)
class Sector:
    label: str
    first: int
    count: int
    start: float
    span: float


class ExhaustedPool(ValueError):
    """All candidates have already been drawn."""


class WheelPool:
    def __init__(self, *, low=None, high=None, items=None, excluded=()):
        self.items = tuple(items) if items is not None else None
        self.low = low
        self.high = high
        if self.items is not None:
            if not 1 <= len(self.items) <= MAX_ITEMS:
                raise ValueError(f"Nhập từ 1 đến {MAX_ITEMS} lựa chọn khác nhau nhé.")
            self.count = len(self.items)
            self.excluded = ()
        else:
            if not isinstance(low, int) or not isinstance(high, int):
                raise ValueError("Nhập hai số nguyên cho khoảng quay nhé.")
            if not -NUMBER_LIMIT <= low <= high <= NUMBER_LIMIT:
                raise ValueError("Số bắt đầu cần nhỏ hơn hoặc bằng số kết thúc.")
            self.excluded = tuple(sorted(value for value in set(excluded) if low <= value <= high))
            self.count = high - low + 1 - len(self.excluded)
            if not self.count:
                raise ExhaustedPool("Đã quay hết số trong khoảng này. Nhập khoảng mới để quay tiếp nhé.")
            # Rank selection skips drawn numbers without materializing the range.
            self.skips = tuple(value - low - i for i, value in enumerate(self.excluded))
        # Large pools are grouped without allocating every number. Wedge area
        # follows the exact number of tickets, including an uneven last group.
        groups = self.count if self.count <= 24 else 12
        self.sectors = []
        for i in range(groups):
            first = i * self.count // groups
            end = (i + 1) * self.count // groups
            if end - first == 1:
                label = self.value(first)
            elif self.items is not None:
                label = f"Mục {first + 1}–{end}"
            else:
                label = f"{self.value(first)}…{self.value(end - 1)}"
            self.sectors.append(Sector(label, first, end - first,
                                       360 * first / self.count, 360 * (end - first) / self.count))
        self.starts = [s.first for s in self.sectors]

    @classmethod
    def from_text(cls, text):
        if len(text) > MAX_ITEMS * (MAX_LABEL + 2):
            raise ValueError(f"Danh sách quá dài; tối đa {MAX_ITEMS} mục, {MAX_LABEL} ký tự/mục.")
        # Newline, semicolon and comma all work for quick paste. Preserve the
        # original editor content and remove exact duplicates only in the pool.
        entries = [part.strip() for part in re.split(r"[\n,;]+", text) if part.strip()]
        if any(len(entry) > MAX_LABEL for entry in entries):
            raise ValueError(f"Mỗi lựa chọn tối đa {MAX_LABEL} ký tự; rút gọn mục dài một chút nhé.")
        unique = list(dict.fromkeys(entries))
        pool = cls(items=unique)
        pool.duplicates = len(entries) - len(unique)
        return pool

    def value(self, ticket):
        if not 0 <= ticket < self.count:
            raise IndexError(ticket)
        return self.items[ticket] if self.items is not None else str(self.low + ticket + bisect_right(self.skips, ticket))

    def sector_for(self, ticket):
        if not 0 <= ticket < self.count:
            raise IndexError(ticket)
        return bisect_right(self.starts, ticket) - 1

    def draw(self, current_angle, rng=None):
        rng = rng or random.SystemRandom()
        ticket = rng.randrange(self.count)
        index = self.sector_for(ticket)
        sector = self.sectors[index]
        # Stay away from dividers so the pointer never ambiguously lands on one.
        local = sector.start + sector.span * rng.uniform(.25, .75)
        target = current_angle + 360 * 7 + ((-local - current_angle) % 360)
        return ticket, index, target

    def sector_at(self, rotation):
        local = (-rotation) % 360
        for i, sector in enumerate(self.sectors):
            if local < sector.start + sector.span - 1e-8:
                return i
        return len(self.sectors) - 1
