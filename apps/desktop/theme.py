"""Load the stylesheet with absolute asset paths, including in portable builds."""
from pathlib import Path
from PySide6.QtGui import QColor, QPalette
from .theme_tokens import colors, events, select_theme, theme_name
from .ui_config import ui_config


def load_theme(name=None):
    root = Path(__file__).resolve().parent
    source = ui_config().stylesheet() + '\n' + (root / 'assets/settings.qss').read_text(encoding='utf-8')
    source = source.replace("@ASSETS@", (root / "assets").as_posix())
    for key, value in colors(name).items():
        source = source.replace("@" + key.upper() + "@", value)
    if (name or theme_name()) == 'light':
        for filename in ("chevron-down", "chevron-up", "close", "check"):
            source = source.replace("/" + filename + ".svg", "/" + filename + "-light.svg")
    return source

def apply_theme(app, name):
    name = select_theme(name)
    tokens = colors()
    palette = QPalette()
    for role, token in [("Window", "surface"), ("WindowText", "text"), ("Base", "bg"),
                        ("AlternateBase", "surface"), ("Text", "text"), ("Button", "surface"),
                        ("ButtonText", "text"), ("Highlight", "selection"), ("HighlightedText", "text"),
                        ("ToolTipBase", "raised"), ("ToolTipText", "text"), ("Link", "link"),
                        ("PlaceholderText", "muted")]:
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(tokens[token]))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(tokens["disabled"]))
    app.setPalette(palette)
    app.setStyleSheet(load_theme(name))
    from .icons import refresh_icons
    refresh_icons(app)
    events.changed.emit(name)
