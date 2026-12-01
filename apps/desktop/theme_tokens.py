"""Shared native/editor/Markdown/Blockly colors, independent of document content."""
from PySide6.QtCore import QObject, Signal

PALETTES = {
    "dark": dict(bg="#1e1f22", surface="#25262a", raised="#2b2d31", line="#383b40",
                 text="#d6d8dc", muted="#a2a7af", accent="#6ba5ce", selection="#303f4b",
                 keyword="#8eb7df", number="#c7b091", comment="#91a08b", string="#a6c69a",
                 success="#8bc99e", warning="#dfba82", error="#ee939c", debug="#493e2d",
                 disabled="#717780", link="#8ebcde"),
    "light": dict(bg="#ffffff", surface="#f4f4f5", raised="#e9eaec", line="#d0d3d7",
                  text="#272c34", muted="#59636f", accent="#266f9e", selection="#dce9f3",
                  keyword="#215d8c", number="#85551c", comment="#557049", string="#386c37",
                  success="#2b713e", warning="#87540e", error="#ac283d", debug="#f4e8cc",
                  disabled="#787d85", link="#215d8c"),
}
_current = "dark"

class ThemeEvents(QObject):
    changed = Signal(str)

events = ThemeEvents()

def theme_name():
    return _current

def colors(name=None):
    return PALETTES.get(name or _current, PALETTES["dark"])

def select_theme(name):
    global _current
    _current = name if name in PALETTES else "dark"
    return _current
