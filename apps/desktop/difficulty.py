"""Shared 0..6 star scale; missing ratings remain distinct from introductory 0 stars."""
from .ui_config import ui_text
DESCRIPTIONS = (
    "Nhập/xuất và phép tính trực tiếp", "Làm quen", "Cơ bản", "Vận dụng",
    "Khó", "Rất khó", "Thử thách",
)


def validate_stars(value):
    if value is not None and (type(value) is not int or not 0 <= value <= 6):
        raise ValueError("Độ khó phải là số nguyên từ 0 đến 6 sao.")
    return value


def stars_text(value):
    validate_stars(value)
    return "Chưa xếp sao" if value is None else "★" * value + "☆" * (6 - value) + f" · {value} sao"


def add_star_options(combo, *, filtering=False):
    combo.addItem("Tất cả mức sao" if filtering else "Chưa xếp sao", "all" if filtering else None)
    if filtering:
        combo.addItem("Chưa xếp sao", "unrated")
    for value, description in enumerate(DESCRIPTIONS):
        combo.addItem(f"{value} sao · {description}", value)
    combo.setAccessibleName(ui_text("Lọc độ khó theo sao" if filtering else "Độ khó từ 0 đến 6 sao"))


def matches_stars(value, selection):
    return selection == "all" or (value is None if selection == "unrated" else value == selection)
