"""Consistent rounded stroke icons, rendered by Qt's bundled SVG image plugin."""
from functools import lru_cache

from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QFileIconProvider
from .theme_tokens import colors
from .ui_config import ui_config, ui_value


PATHS = {
    "undo": '<path d="M9 4 3 10l6 6M3 10h11a6 6 0 0 1 6 6v3"/>',
    "redo": '<path d="m15 4 6 6-6 6m6-6H10a6 6 0 0 0-6 6v3"/>',
    'more': '<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
    'wrap': '<path d="M4 6h16M4 11h12a4 4 0 0 1 0 8h-4m3-3-3 3 3 3M4 16h3"/>',

    'panels':'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
    'globe':'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c-5 5-5 13 0 18m0-18c5 5 5 13 0 18"/>',
    'back':'<path d="m14 5-7 7 7 7"/>',
    'forward':'<path d="m10 5 7 7-7 7"/>',
    'external':'<path d="M14 3h7v7m0-7L10 14M10 3H4v17h17v-6"/>',
    "folder": '<path d="M3 7V5a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/>',
    "file": '<path d="M6 3h8l4 4v14H6zM14 3v5h4M9 12h6M9 16h6"/>',
    "save": '<path d="M5 3h12l4 4v14H3V3h2zm2 0v6h10V3M7 21v-8h10v8"/>',
    "play": '<path d="m8 4 12 8-12 8V4z"/>',
    "stop": '<rect x="5" y="5" width="14" height="14" rx="3"/>',
    "debug": '<path d="M8 8h8v8a4 4 0 0 1-8 0V8zm2-4h4l2 4M4 10h4m8 0h4M4 15h4m8 0h4M5 21l4-3m6 0 4 3M12 9v10"/>',
    "input": '<path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/>',
    "output": '<path d="M12 16V4m-5 5 5-5 5 5M4 16v5h16v-5"/>',
    "statement": '<path d="M6 3h9l4 4v14H6zM14 3v5h5M9 12h7M9 16h7"/>',
    "terminal": '<path d="m5 6 6 6-6 6m8 0h6"/>',
    "settings": '<path d="M4 7h16M4 17h16"/><circle cx="9" cy="7" r="3"/><circle cx="15" cy="17" r="3"/>',
    "template": '<rect x="3" y="3" width="18" height="18" rx="4"/><path d="M3 9h18M9 9v12m4-8 2 2-2 2m4-4 2 2-2 2"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "refresh": '<path d="M20 7a9 9 0 1 0 1 7M20 3v5h-5"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
    "close": '<path d="m6 6 12 12M6 18 18 6"/>',
    "minus": '<path d="M5 12h14"/>',
    "core": '<path d="m12 3 9 5-9 5-9-5 9-5zM3 12l9 5 9-5M3 16l9 5 9-5"/>',
    "code": '<path d="m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16"/>',
    "copy": '<rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 8V3H3v13h5"/>',
    "expand": '<path d="M9 3H3v6m12-6h6v6M3 15v6h6m12-6v6h-6"/>',
    "collapse": '<path d="M3 9h6V3m12 6h-6V3M9 21v-6H3m12 6v-6h6"/>',
}


_icon_names = {}

def icon(name, color=None):
    custom = ui_config().icon_path(name)
    if custom and custom.is_file():
        result = QIcon(str(custom))
        if not result.isNull():
            _icon_names[result.cacheKey()] = name
            return result
    if name in ("code", "app"):
        from .branding import app_icon
        result = app_icon()
    else:
        result = _render_icon(name, color or colors()["muted"])
    _icon_names[result.cacheKey()] = name
    return result

def refresh_icons(app):
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QAbstractButton
    for widget in app.allWidgets():
        objects = widget.findChildren(QAction)
        if isinstance(widget, QAbstractButton):
            objects.append(widget)
        for obj in objects:
            name = _icon_names.get(obj.icon().cacheKey())
            if name:
                obj.setIcon(icon(name, colors()["accent" if name == "play" else "muted"]))

@lru_cache(maxsize=128)
def _render_icon(name, color):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" '
           'viewBox="0 0 24 24" fill="none" stroke="' + color + '" stroke-width="1.7" '
           'stroke-linecap="round" stroke-linejoin="round">' + PATHS[name] + '</svg>')
    pixmap = QPixmap()
    pixmap.loadFromData(svg.encode(), "SVG")
    return QIcon(pixmap)


class FileIcons(QFileIconProvider):
    def icon(self, info):
        if hasattr(info, "isDir"):
            if info.isDir():
                return icon("folder", ui_value('icons.color.2'))
            if info.suffix().lower() in ("cpp", "cc", "h", "hpp", "py"):
                return icon("code", ui_value('icons.color.3'))
        return icon("file", ui_value('icons.color.1'))
