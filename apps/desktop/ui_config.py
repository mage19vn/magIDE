"""User-owned presentation configuration; data only, never executable Python."""
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import re
import tempfile
from string import Formatter
from functools import lru_cache

DEFAULT_PATH = Path(__file__).with_name('ui') / 'defaults.json'
STYLESHEET_PATH = Path(__file__).with_name('theme.qss')


@lru_cache(maxsize=2)
def _read_defaults(path, modified_ns):
    # Preset previews create validators repeatedly; do not reparse the large
    # bundled configuration for every preview. Callers receive independent dicts.
    return json.loads(Path(path).read_text(encoding='utf-8'))


def merge_json(base, patch):
    """Merge JSON objects without mutating either input; arrays are replaced."""
    result = deepcopy(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = merge_json(result[key], value)
        else:
            result[key] = deepcopy(value)
    return result


class UIConfig:
    def __init__(self):
        self.defaults = deepcopy(_read_defaults(str(DEFAULT_PATH), DEFAULT_PATH.stat().st_mtime_ns))
        self.data = deepcopy(self.defaults)
        self.path = None
        self.errors = []

    def value(self, key):
        return self.data['values'][key]

    def load(self, path):
        """Load atomically. Bad JSON leaves the last usable configuration intact."""
        self.path = Path(path).expanduser().resolve()
        self.errors = []
        try:
            source = json.loads(self.path.read_text(encoding='utf-8-sig'))
            if not isinstance(source, dict) or source.get('version', 1) != 1:
                raise ValueError('Expected a version 1 JSON object')
        except (OSError, ValueError, RecursionError) as error:
            self.errors.append(str(error))
            return False
        return self.load_data(source)

    def load_data(self, source):
        self.errors = []
        if not isinstance(source, dict) or source.get('version', 1) != 1:
            self.errors.append('Expected a version 1 JSON object')
            return False
        result = deepcopy(self.defaults)
        def merge(target, incoming, prefix=''):
            for key, value in incoming.items():
                label = prefix + key
                if key not in target:
                    self.errors.append('Unknown setting: ' + label)
                    continue
                default = target[key]
                if isinstance(default, dict):
                    if isinstance(value, dict): merge(default, value, label + '.')
                    else: self.errors.append('Expected object: ' + label)
                elif self.valid(value, default, label):
                    target[key] = value
                else: self.errors.append('Invalid setting: ' + label)
        # Icons are paths supplied by the user; widget rules are validated when applied.
        icons = source.get('icons', {})
        if isinstance(icons, dict): result['icons'] = {k:v for k,v in icons.items() if isinstance(v,str)}
        labels = source.get('labels', {})
        if isinstance(labels,dict): result['labels'].update({k:v for k,v in labels.items() if isinstance(v,str)})
        else: self.errors.append('Expected object: labels')
        for key in ('_ai_guide', '_preset'):
            if key in source:
                if isinstance(source[key], (dict, str)):
                    result[key] = deepcopy(source[key])
                else: self.errors.append('Expected object or text: ' + key)
        incoming = {k:v for k,v in source.items() if k not in ('icons','labels','_ai_guide','_preset')}
        merge(result, incoming)
        self.data = result
        return True

    @staticmethod
    def valid(value, default, key):
        if key == 'popup.size_presets':
            return (isinstance(value,list) and 1<=len(value)<=20 and all(isinstance(v,dict)
                    and isinstance(v.get('label'),str) and type(v.get('width'))is int and 240<=v['width']<=8192
                    and type(v.get('height'))is int and 160<=v['height']<=8192 for v in value))
        if key in ('popup.dialog_buttons','popup.online_buttons'):
            return isinstance(value,list) and all(v in ('minimize','maximize','close') for v in value)
        if key == 'popup.screen_margin': return type(value)is int and 0<=value<=96
        if key == 'values.startup.duration_ms': return type(value)is int and 0<=value<=60000
        if key == 'appearance.theme': return value in (None, 'dark', 'light')
        if key == 'workspace.mode': return value in (None, 'floating', 'docked')
        if key == 'workspace.preset': return value in (None, 'code', 'solve', 'author', 'sublime', 'free')
        if key in ('workspace.split.code_percent', 'workspace.split.input_percent'):
            return type(value) is int and 20 <= value <= 80
        if key == 'workspace.split.drop_edge_percent': return type(value) is int and 10 <= value <= 35
        if key == 'workspace.split.max_groups': return type(value) is int and 2 <= value <= 16
        if key == 'editor_font.size': return value is None or type(value)is int and 8<=value<=96
        if key == 'editor_font.highlight_weight': return type(value) is int and 100 <= value <= 900
        if key == 'reader_font.size': return type(value)is int and 6<=value<=96
        if '.setPointSize' in key: return type(value)in(int,float) and math.isfinite(value) and 1<=value<=96
        if key.startswith('themes.'):
            return isinstance(value, str) and re.fullmatch(r'#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?', value) is not None
        if default is None:
            return value is None or isinstance(value, str) and bool(value.strip())
        if isinstance(default, bool): return type(value) is bool
        if type(default) in (int, float):
            return (type(value) is type(default) and math.isfinite(value)
                    and -1 <= value <= 16777215 and (not key.endswith('font_size') or 6 <= value <= 96)
                    and (not key.endswith('popup_duration_ms') or 0 <= value <= 2000))
        if isinstance(default, str): return isinstance(value, str)
        if key == 'widgets': return isinstance(value,list) and all(isinstance(rule,dict) for rule in value)
        if isinstance(default, list):
            return (isinstance(value,list) and len(value)==len(default)
                    and all(UIConfig.valid(v,d,key) for v,d in zip(value,default)))
        return False

    @staticmethod
    def _write_json(path, data, *, expected=None, check_existing=False):
        """Write the complete effective config without truncating existing files on failure."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(prefix=path.name+'.', suffix='.tmp', dir=path.parent)
        try:
            with os.fdopen(descriptor, 'w', encoding='utf-8', newline='\n') as stream:
                json.dump(data, stream, ensure_ascii=False, indent=2)
                stream.write('\n')
            if check_existing:
                current = path.read_bytes() if path.exists() else None
                if current != expected:
                    raise OSError('Config vừa được sửa bên ngoài; tải lại rồi chọn mẫu lần nữa.')
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary): os.unlink(temporary)

    def export(self, path):
        self._write_json(path, self.data)

    def write_patch(self, patch, *, backup=True):
        """Rebase a preset onto the file on disk, retaining manual/custom metadata."""
        if self.path is None: raise ValueError('Chưa có đường dẫn file cấu hình.')
        check = UIConfig()
        if not check.load_data(patch) or check.errors:
            raise ValueError('; '.join(check.errors))
        original = self.path.read_bytes() if self.path.exists() else None
        source = json.loads(original.decode('utf-8-sig')) if original is not None else {}
        if not isinstance(source, dict) or source.get('version', 1) != 1:
            raise ValueError('Config phải là JSON object, version 1.')
        updated = merge_json(source, patch)
        updated.setdefault('version', 1)
        updated.setdefault('_ai_guide', deepcopy(self.defaults['_ai_guide']))
        candidate = UIConfig()
        candidate.load_data(updated)
        if backup and original is not None:
            # Preserve the actual partial config, rather than an expanded default export.
            self._write_json(self.path.with_name(self.path.name + '.bak'), source)
        self._write_json(self.path, updated, expected=original, check_existing=True)
        self.data, self.errors = candidate.data, candidate.errors

    def ensure_ai_guide(self):
        if self.path is None or not self.path.is_file(): return
        try:
            source = json.loads(self.path.read_text(encoding='utf-8-sig'))
            if isinstance(source, dict) and '_ai_guide' not in source:
                self.write_patch({'_ai_guide': self.defaults['_ai_guide']}, backup=False)
        except (OSError, ValueError, RecursionError) as error:
            self.errors.append(str(error))

    def icon_path(self, name):
        value = self.data['icons'].get(name)
        if not value: return None
        path = Path(value).expanduser()
        return path if path.is_absolute() else (self.path.parent if self.path else DEFAULT_PATH.parent) / path

    def stylesheet(self):
        custom = self.path.with_suffix('.qss') if self.path else None
        if custom and custom.is_file():
            try: return custom.read_text(encoding='utf-8-sig')
            except (OSError, UnicodeError) as error: self.errors.append(str(error))
        return STYLESHEET_PATH.read_text(encoding='utf-8-sig')


_config = None


def ui_config():
    global _config
    if _config is None: _config = UIConfig()
    return _config


def ui_value(key):
    return ui_config().value(key)


def ui_text(value):
    """Map presentation strings without changing identifiers stored in models."""
    return ui_config().data['labels'].get(value,value) if isinstance(value,str) else value


def ui_caption(widget, value):
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QAbstractButton, QLabel
    return ui_text(value) if isinstance(widget,(QLabel,QAbstractButton,QAction)) else value


def ui_window_flags(flags, kind='dialog'):
    from PySide6.QtCore import Qt
    import sys
    if sys.platform == 'darwin':
        # Leave title bar and traffic lights to Cocoa, including native full screen.
        return Qt.WindowType(int(flags) & ~int(Qt.WindowType.FramelessWindowHint))
    hints={'minimize':Qt.WindowType.WindowMinimizeButtonHint,'maximize':Qt.WindowType.WindowMaximizeButtonHint,
           'close':Qt.WindowType.WindowCloseButtonHint}
    # Qt's IntFlag complement can truncate higher bits, including Customize.
    # Clear bits as integers and convert once, after the complete mask is ready.
    flags = int(flags) | int(Qt.WindowType.CustomizeWindowHint) | int(Qt.WindowType.WindowTitleHint)
    for hint in hints.values(): flags &= ~int(hint)
    flags &= ~int(Qt.WindowType.WindowContextHelpButtonHint)
    buttons=ui_config().data['popup'][kind+'_buttons']
    if buttons: flags |= int(Qt.WindowType.WindowSystemMenuHint)
    else: flags &= ~int(Qt.WindowType.WindowSystemMenuHint)
    for button in buttons: flags |= int(hints[button])
    return Qt.WindowType(flags)


def ui_format(key, **values):
    """Format extracted styles with named values, never evaluate config as code."""
    config = ui_config()
    template = config.value(key)
    try:
        for _, field, spec, conversion in Formatter().parse(template):
            if field is not None and (field not in values or '{' in spec or len(spec)>32):
                raise ValueError('Only the documented named fields are allowed')
        return template.format_map(values)
    except (ValueError,KeyError,IndexError,TypeError,AttributeError) as error:
        message=key+': '+str(error)
        if message not in config.errors: config.errors.append(message)
        return config.defaults['values'][key].format_map(values)


def initialize_ui(app, path=None, *, create=True):
    from PySide6.QtCore import QStandardPaths
    config = ui_config()
    if path is None:
        path = os.environ.get('MAGIDE_UI_CONFIG')
    if path is None:
        path = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericConfigLocation)) / 'MagIDE' / 'ui.json'
    config.path = Path(path).expanduser().resolve()
    if not config.path.exists() and create:
        try:
            config.export(config.path)
            style = config.path.with_suffix('.qss')
            if not style.exists(): style.write_text(STYLESHEET_PATH.read_text(encoding='utf-8'),encoding='utf-8')
            blockly_style = config.path.with_suffix('.blockly.css')
            if not blockly_style.exists():
                blockly_style.write_text((STYLESHEET_PATH.parent/'assets/blockly/workspace.css').read_text(encoding='utf-8'),encoding='utf-8')
        except OSError as error: config.errors.append(str(error))
    if config.path.exists() and config.load(config.path) and create:
        config.ensure_ai_guide()
    apply_ui(app)
    return config


def apply_ui(app):
    from PySide6.QtGui import QFont, QFontDatabase
    config = ui_config()
    appearance = config.data['appearance']
    font = QFont(appearance['font_family']) if appearance['font_family'] else QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont)
    font.setPointSize(appearance['font_size'])
    app.setFont(font)
    app.setProperty('popupAnimations', config.data['motion']['enabled'])
    if not hasattr(app, '_ui_config_rules'):
        app._ui_config_rules = _make_rules(app)
        app.installEventFilter(app._ui_config_rules)
    app._ui_config_rules.apply_all()


def _make_rules(app):
    """Rules cover widgets created lazily, including dialogs opened after reload."""
    from fnmatch import fnmatchcase
    from weakref import WeakKeyDictionary
    from PySide6.QtCore import QEvent, QObject, QSize, QRect, QMargins, Qt
    from PySide6.QtGui import QAction, QColor, QFont, QKeySequence
    from PySide6.QtWidgets import QWidget

    class Rules(QObject):
        def __init__(self):
            super().__init__(app)
            self.originals = WeakKeyDictionary()
            self.applying = False

        def eventFilter(self, obj, event):
            if not self.applying and event.type() in (QEvent.Type.Polish, QEvent.Type.Show):
                self.apply(obj)
            elif not self.applying and event.type() in (QEvent.Type.ActionAdded, QEvent.Type.ActionChanged):
                self.apply(event.action())
            return False

        def matches(self, obj, selector):
            if not isinstance(selector,dict) or not selector or set(selector)-{'class','name','ancestor','text'}: return False
            if 'class' in selector and (not isinstance(selector['class'],str) or not obj.inherits(selector['class'])): return False
            if 'name' in selector and (not isinstance(selector['name'],str) or not fnmatchcase(obj.objectName(),selector['name'])): return False
            if 'text' in selector:
                text = self.originals.get(obj,{}).get('text',obj.property('text'))
                if not isinstance(text,str) or not isinstance(selector['text'],str) or not fnmatchcase(text,selector['text']): return False
            if 'ancestor' in selector:
                parent = obj.parent()
                while parent is not None and parent.objectName() != selector['ancestor']: parent = parent.parent()
                if parent is None: return False
            return True

        def convert(self, obj, name, value):
            index = obj.metaObject().indexOfProperty(name)
            if index < 0: raise ValueError('Unknown Qt property: '+name)
            prop = obj.metaObject().property(index)
            if not prop.isWritable(): raise ValueError('Read-only Qt property: '+name)
            kind = prop.typeName()
            if kind in ('QSize','QRect','QMargins'):
                length = 2 if kind == 'QSize' else 4
                if not isinstance(value,list) or len(value)!=length or any(type(v)is not int or abs(v)>16777215 for v in value): raise ValueError('Invalid '+kind)
                if kind in ('QSize','QRect') and any(v<0 for v in value[-2:]): raise ValueError('Negative size')
                return {'QSize':QSize,'QRect':QRect,'QMargins':QMargins}[kind](*value)
            if kind == 'QFont':
                if not isinstance(value,dict): raise ValueError('Expected font object')
                font = QFont(obj.property(name))
                if 'family' in value:
                    if not isinstance(value['family'],str): raise ValueError('Invalid font family')
                    font.setFamily(value['family'])
                if 'size' in value:
                    if type(value['size']) not in (int,float) or not 6 <= value['size'] <= 96: raise ValueError('Font size must be 6–96')
                    font.setPointSizeF(value['size'])
                if 'bold' in value:
                    if type(value['bold']) is not bool: raise ValueError('Invalid bold value')
                    font.setBold(value['bold'])
                return font
            if kind == 'QColor':
                if not isinstance(value,str) or not QColor(value).isValid(): raise ValueError('Invalid color')
                return QColor(value)
            if kind == 'QKeySequence' and isinstance(value,str): return QKeySequence(value)
            if prop.isEnumType():
                if not isinstance(value,str): raise ValueError('Expected enum name')
                enum = prop.enumerator()
                number, ok = enum.keysToValue(value) if prop.isFlagType() else enum.keyToValue(value)
                if not ok: raise ValueError('Invalid enum value: '+value)
                return number
            if kind == 'bool' and type(value)is bool: return value
            if kind in ('int','uint') and type(value)is int and -1 <= value <= 16777215: return value
            if kind in ('double','float') and type(value)in(int,float) and math.isfinite(value): return value
            if kind == 'QString' and isinstance(value,str): return value
            raise ValueError('Unsupported value for '+name+' ('+kind+')')

        def apply(self, obj):
            if self.applying or not isinstance(obj,(QWidget,QAction)): return
            self.applying = True
            try:
                desired = {}
                layout_values = {}
                for rule in ui_config().data['widgets']:
                    if self.matches(obj,rule.get('selector')):
                        properties = rule.get('properties',{})
                        if isinstance(properties,dict): desired.update(properties)
                        layout = rule.get('layout',{})
                        if isinstance(layout,dict): layout_values.update(layout)
                previous = self.originals.setdefault(obj,{})
                for name in list(previous):
                    if name not in desired and not name.startswith('layout.'):
                        obj.setProperty(name,previous.pop(name))
                for name,value in desired.items():
                    try:
                        converted = self.convert(obj,name,value)
                        if name not in previous: previous[name] = obj.property(name)
                        if obj.property(name) != converted: obj.setProperty(name,converted)
                    except (ValueError,TypeError,OverflowError) as error:
                        message = obj.objectName()+': '+str(error)
                        if message not in ui_config().errors: ui_config().errors.append(message)
                if isinstance(obj,QWidget) and obj.layout():
                    layout = obj.layout()
                    for key in ('margins','spacing'):
                        name = 'layout.'+key
                        if key not in layout_values:
                            if name in previous:
                                original = previous.pop(name)
                                if key=='margins': layout.setContentsMargins(original)
                                else: layout.setSpacing(original)
                            continue
                        value = layout_values[key]
                        if key == 'margins' and isinstance(value,list) and len(value)==4 and all(type(v)is int and 0<=v<=4096 for v in value):
                            if name not in previous: previous[name]=layout.contentsMargins()
                            layout.setContentsMargins(*value)
                        elif key == 'spacing' and type(value)is int and 0<=value<=4096:
                            if name not in previous: previous[name]=layout.spacing()
                            layout.setSpacing(value)
                        else:
                            message='Invalid '+name
                            if message not in ui_config().errors: ui_config().errors.append(message)
            finally: self.applying = False

        def apply_all(self):
            objects = set(app.allWidgets())
            for widget in list(objects): objects.update(widget.findChildren(QAction))
            for obj in objects: self.apply(obj)
    return Rules()
