"""Portable compact submission metadata. Never stores source, output or diagnostics."""
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import time
import zlib
import os
import sys

MAGIC = b'MGP1\n'
MAX_SIZE = 32 * 1024 * 1024
KEY = re.compile(r'[0-9a-f]{32}')
STATUSES = ('unfinished', 'AC', 'WA', 'TLE', 'RE', 'CE', 'OLE', 'cancelled', 'data_error', 'system_error')
LABELS = {'unfinished': 'Chưa hoàn tất', 'cancelled': 'Đã hủy',
          'data_error': 'Lỗi gói đề', 'system_error': 'Lỗi công cụ'}


def problem_key(document):
    explicit = document.get('progress_key')
    if isinstance(explicit, str) and KEY.fullmatch(explicit):
        return explicit
    # Public identity: independent of encoding, location, private tests and solutions.
    identity = {name: document.get(name) for name in ('id', 'title', 'statement_md', 'checker', 'io')}
    data = json.dumps(identity, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return hashlib.blake2s(data, digest_size=16).hexdigest()


def sidecar_path(package):
    package = Path(package).resolve()
    if sys.platform == 'darwin':
        from PySide6.QtCore import QStandardPaths
        bundle = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[2])).resolve()
        # PyInstaller places data in Resources with symlinks from Frameworks.
        # Resolving a package follows those links, so consider the whole Contents.
        if bundle.name in ('Frameworks', 'Resources', 'MacOS') and bundle.parent.name == 'Contents':
            bundle = bundle.parent
        bundled = getattr(sys, 'frozen', False) and package.is_relative_to(bundle)
        if bundled or not os.access(package.parent, os.W_OK):
            # Bundle-relative keys survive moving /Applications/MagIDE.app.
            identity = str(package.parent.relative_to(bundle)) if bundled else str(package.parent)
            key = hashlib.sha256(identity.encode('utf-8')).hexdigest()[:24]
            root = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
            return root / 'progress' / (key + '.mgp')
    return package.parent / 'magide-progress.mgp'


def status_label(status):
    return LABELS.get(status, status)


def summarize(entry):
    flags, rows = entry
    history = [dict(time=r[0], verdict=STATUSES[r[1]], passed=r[2], total=r[3],
                    language='python' if r[4] == 1 else 'cpp') for r in rows]
    history.sort(key=lambda r: r['time'])
    last = history[-1] if history else None
    return dict(attempts=len(rows), accepted=bool(flags & 1),
                verdict='AC' if flags & 1 else last['verdict'] if last else None,
                last_verdict=last['verdict'] if last else None, history=history)


class ProgressStore:
    def __init__(self, path):
        self.path = Path(path)

    def _read(self):
        if not self.path.exists(): return {}
        with self.path.open('rb') as stream:
            data = stream.read(MAX_SIZE + 1)
        if len(data) > MAX_SIZE or not data.startswith(MAGIC):
            raise ValueError('File tiến độ không hợp lệ hoặc quá lớn.')
        try:
            decoder = zlib.decompressobj()
            raw = decoder.decompress(data[len(MAGIC):], MAX_SIZE + 1)
            if len(raw) > MAX_SIZE or not decoder.eof or decoder.unused_data:
                raise ValueError('Dữ liệu tiến độ bị hỏng hoặc quá lớn.')
            records = json.loads(raw)
        except (zlib.error, UnicodeError, RecursionError) as error:
            raise ValueError('Không đọc được file tiến độ.') from error
        if not isinstance(records, dict): raise ValueError('Sai định dạng tiến độ.')
        for key, entry in records.items():
            if (not KEY.fullmatch(key) or not isinstance(entry, list) or len(entry) != 2
                    or type(entry[0]) is not int or entry[0] not in (0, 1) or not isinstance(entry[1], list)):
                raise ValueError('Sai bản ghi tiến độ.')
            for row in entry[1]:
                if (not isinstance(row, list) or len(row) != 5 or any(type(n) is not int for n in row)
                        or not 0 <= row[0] <= 253402300799 or not 0 <= row[1] < len(STATUSES)
                        or not 0 <= row[2] <= row[3] <= 500 or row[4] not in (1, 2)):
                    raise ValueError('Sai bản ghi bài nộp.')
            if any(row[1] == 1 for row in entry[1]): entry[0] |= 1
        return records

    def summaries(self, keys):
        records = self._read()
        return {key: summarize(records.get(key, [0, []])) for key in keys}

    def get(self, key):
        return self.summaries([key])[key]

    def _update(self, key, change):
        from PySide6.QtCore import QIODevice, QLockFile, QSaveFile
        if not isinstance(key, str) or not KEY.fullmatch(key): raise ValueError('Key bài không hợp lệ.')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(self.path) + '.lock')
        if not lock.tryLock(1000): raise OSError('File tiến độ đang được cửa sổ khác sử dụng.')
        try:
            records = self._read()
            entry = records.setdefault(key, [0, []])
            result = change(entry)
            raw = json.dumps(records, separators=(',', ':'), ensure_ascii=True).encode('ascii')
            if len(raw) > MAX_SIZE: raise ValueError('File tiến độ vượt giới hạn 32 MiB.')
            data = MAGIC + zlib.compress(raw, 9)
            file = QSaveFile(str(self.path))
            if not file.open(QIODevice.OpenModeFlag.WriteOnly): raise OSError(file.errorString())
            if file.write(data) != len(data) or not file.commit():
                message = file.errorString()
                file.cancelWriting()
                raise OSError(message)
            return result
        finally:
            lock.unlock()

    def begin(self, key, language, total):
        if language not in ('python', 'cpp') or type(total) is not int or not 0 <= total <= 500:
            raise ValueError('Ngôn ngữ hoặc số test không hợp lệ.')
        def change(entry):
            entry[1].append([int(time.time()), 0, 0, total, 1 if language == 'python' else 2])
            return len(entry[1])-1
        return self._update(key, change)

    def finish(self, key, index, result, language):
        status = result.get('verdict') if result.get('status') == 'completed' else result.get('status')
        code = STATUSES.index(status) if status in STATUSES else STATUSES.index('system_error')
        total = result.get('total', 0)
        total = max(0, min(500, total)) if type(total) is int else 0
        passed = result.get('passed', 0)
        passed = max(0, min(total, passed)) if type(passed) is int else 0
        def change(entry):
            if index is None:
                entry[1].append([int(time.time()), 0, 0, total, 1 if language == 'python' else 2])
                slot = len(entry[1])-1
            else:
                slot = index
                if not 0 <= slot < len(entry[1]) or entry[1][slot][1] != 0:
                    raise ValueError('Bài nộp không khớp bản ghi đang chấm.')
            entry[1][slot][1:4] = [code, passed, total]
            if code == 1: entry[0] |= 1
            return summarize(entry)
        return self._update(key, change)

    def export_to(self, destination, key):
        if Path(destination).resolve() == self.path.resolve(): return
        source = self._read().get(key)
        if source is None: return
        def merge(entry):
            available = Counter(tuple(row) for row in entry[1])
            for row in source[1]:
                signature = tuple(row)
                if available[signature]: available[signature] -= 1
                else: entry[1].append(deepcopy(row))
            entry[0] |= source[0]
        ProgressStore(destination)._update(key, merge)
