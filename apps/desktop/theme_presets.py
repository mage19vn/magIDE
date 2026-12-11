"""Data-only theme samples; the same config schema works in the UI and by hand."""
from copy import deepcopy
from dataclasses import dataclass
import json
from pathlib import Path
import uuid

from .ui_config import UIConfig, DEFAULT_PATH, merge_json

MAX_PRESET = 4 * 1024 * 1024


@dataclass
class ThemePreset:
    identifier: str
    name: str
    description: str
    patch: dict

    def preview(self, current):
        candidate = UIConfig()
        if not candidate.load_data(merge_json(current, self.patch)) or candidate.errors:
            raise ValueError('; '.join(candidate.errors))
        return candidate.data


def parse_preset(source, fallback='custom'):
    if not isinstance(source, dict): raise ValueError('Mẫu phải là JSON object.')
    metadata = source.get('_preset', {})
    if not isinstance(metadata, dict): raise ValueError('_preset phải là object.')
    identifier = metadata.get('id', fallback)
    name = metadata.get('name', fallback)
    description = metadata.get('description', 'Mẫu JSON của người dùng.')
    if any(not isinstance(v, str) or not v.strip() or len(v) > 300 for v in (identifier, name, description)):
        raise ValueError('Tên/mã/mô tả mẫu cần là chuỗi không rỗng, tối đa 300 ký tự.')
    candidate = UIConfig()
    if not candidate.load_data(source) or candidate.errors:
        raise ValueError('; '.join(candidate.errors))
    patch = deepcopy(source)
    patch['_preset'] = dict(id=identifier, name=name, description=description)
    return ThemePreset(identifier, name, description, patch)


def read_preset(path):
    path = Path(path)
    with path.open('rb') as stream: raw = stream.read(MAX_PRESET+1)
    if len(raw) > MAX_PRESET: raise ValueError('Mẫu JSON vượt giới hạn 4 MiB.')
    return parse_preset(json.loads(raw.decode('utf-8-sig')), path.stem)


def user_presets_folder(config):
    return config.path.with_name(config.path.stem + '.themes') if config.path else None


def load_presets(config):
    presets, errors = [], []
    builtin = DEFAULT_PATH.with_name('presets.json')
    try:
        for source in json.loads(builtin.read_text(encoding='utf-8')):
            presets.append(parse_preset(source))
    except (OSError, ValueError, RecursionError) as error:
        errors.append(str(error))
    folder = user_presets_folder(config)
    if folder and folder.is_dir():
        for path in sorted(folder.glob('*.json')):
            try:
                presets.append(read_preset(path))
            except (OSError, ValueError, RecursionError) as error:
                errors.append(path.name + ': ' + str(error))
    return presets, errors


def import_preset(path, config):
    preset = read_preset(path)
    folder = user_presets_folder(config)
    if folder is None: raise ValueError('Mở/lưu file cấu hình giao diện trước khi thêm mẫu.')
    # Use an owned filename; the JSON's id/name never controls filesystem paths.
    preset.identifier = 'user-' + uuid.uuid4().hex
    preset.patch['_preset']['id'] = preset.identifier
    preset.patch.setdefault('_ai_guide', deepcopy(config.defaults['_ai_guide']))
    destination = folder / (preset.identifier + '.json')
    UIConfig._write_json(destination, preset.patch)
    return preset
