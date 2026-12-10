"""Shared native/editor/Markdown/Blockly colors, independent of document content."""
from PySide6.QtCore import QObject, Signal
from .ui_config import ui_config

PALETTES = ui_config().defaults['themes']
_current = "dark"

class ThemeEvents(QObject):
    changed = Signal(str)

events = ThemeEvents()

def theme_name():
    return _current

def colors(name=None):
    palettes = ui_config().data['themes']
    return palettes.get(name or _current, palettes["dark"])

def select_theme(name):
    global _current
    _current = name if name in PALETTES else "dark"
    return _current
