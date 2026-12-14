"""At most one Rust worker per contest; bounded IPC and cached, fully validated metadata."""
import json
import hashlib
from collections import OrderedDict
from copy import deepcopy
import os
from pathlib import Path
import queue
import subprocess
import tempfile
import threading

from .package_io import MAX_MGJ
from .submission_progress import problem_key

MAX_REPLY = 16 * 1024 * 1024
_CACHE = OrderedDict()
_CACHE_LOCK = threading.Lock()
MAX_CACHED_PROBLEMS = 64


class ProblemInspector:
    def __init__(self, core):
        self.core = Path(core).resolve()
        stat = self.core.stat()
        self.core_identity = (str(self.core), stat.st_mtime_ns, stat.st_size)
        self.process = None
        self.folder = None
        self.reader = None
        self.responses = queue.Queue(maxsize=2)
        self.sequence = 0

    def __enter__(self):
        self.folder = tempfile.TemporaryDirectory(prefix='magide-inspect-')
        return self

    def _start(self):
        try:
            self.process = subprocess.Popen([str(self.core)], stdin=subprocess.PIPE,
                                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            self.reader = threading.Thread(target=self._read, daemon=True)
            self.reader.start()
            hello = self.request('hello')
            if 'problem_inspect' not in hello.get('capabilities', []):
                raise ValueError('Core cũ chưa hỗ trợ mở bộ đề nhanh. Hãy build/cập nhật core cùng phiên bản ứng dụng.')
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def _read(self):
        try:
            while True:
                line = self.process.stdout.readline(MAX_REPLY + 1)
                if not line or len(line) > MAX_REPLY or not line.endswith(b'\n'):
                    self.responses.put(ValueError('Core kiểm tra đề đã dừng hoặc trả dữ liệu quá lớn.'))
                    return
                self.responses.put(json.loads(line))
        except (OSError, ValueError) as error:
            self.responses.put(ValueError(f'Không đọc được kết quả kiểm tra đề: {error}'))

    def request(self, method, params=None):
        self.sequence += 1
        identifier = str(self.sequence)
        data = dict(protocol_version=1, request_id=identifier, method=method, params=params or {})
        try:
            self.process.stdin.write(json.dumps(data).encode('utf-8') + b'\n')
            self.process.stdin.flush()
            response = self.responses.get(timeout=60)
        except (OSError, queue.Empty) as error:
            raise ValueError('Core kiểm tra đề không phản hồi trong thời gian cho phép.') from error
        if isinstance(response, Exception):
            raise response
        if response.get('request_id') != identifier or response.get('event') == 'failed':
            raise ValueError(response.get('result', {}).get('message', 'Phản hồi kiểm tra đề không hợp lệ.'))
        return response['result']

    def inspect(self, package):
        if len(package) > MAX_MGJ:
            raise ValueError('Gói đề vượt giới hạn dung lượng.')
        key = (self.core_identity, hashlib.sha256(package).digest())
        with _CACHE_LOCK:
            if key in _CACHE:
                _CACHE.move_to_end(key)
                return deepcopy(_CACHE[key])
        if self.process is None:
            self._start()
        path = Path(self.folder.name) / 'problem.mgj'
        path.write_bytes(package)
        info = self.request('problem_inspect', {'path': str(path)})['problem']
        identity = info.pop('_identity')
        info['progress_key'] = problem_key(identity)
        with _CACHE_LOCK:
            _CACHE[key] = deepcopy(info)
            while len(_CACHE) > MAX_CACHED_PROBLEMS:
                _CACHE.popitem(last=False)
        return info

    def __exit__(self, *_):
        if self.process is not None:
            try:
                self.process.stdin.close()
                self.process.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                self.process.kill()
                self.process.wait(timeout=2)
            if self.reader:
                self.reader.join(timeout=2)
            self.process.stdout.close()
        if self.folder:
            self.folder.cleanup()
