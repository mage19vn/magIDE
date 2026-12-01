"""Atomic draft snapshots; a lock keeps running windows' drafts separate."""
import json
from pathlib import Path
import uuid

from PySide6.QtCore import QIODevice, QLockFile, QSaveFile


class RecoveryStore:
    def __init__(self, root):
        self.root = Path(root)
        self.identity = uuid.uuid4().hex
        self.path = self.root / (self.identity + ".json")
        self.lock = QLockFile(str(self.path.with_suffix(".lock")))
        self.claims = []
        self.errors = []
        self.ready = False
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            if not self.lock.tryLock(0):
                raise OSError(self.lock.error().name)
            self.ready = True
        except OSError as error:
            self.errors.append(f"Không mở được thư mục bản nháp: {error}")

    def recover(self):
        if not self.ready:
            return []
        documents = []
        for path in sorted(self.root.glob("*.json")):
            if path == self.path:
                continue
            claim = QLockFile(str(path.with_suffix(".lock")))
            if not claim.tryLock(0):
                continue  # Another running window still owns this snapshot.
            try:
                with path.open("rb") as source:
                    data = source.read()
                content = json.loads(data.decode("utf-8"))
                if not isinstance(content, dict) or content.get("version") != 1 or not isinstance(content.get("documents"), list):
                    raise ValueError("Định dạng bản nháp không hợp lệ")
                records = content["documents"]
                for record in records:
                    if not isinstance(record, dict) or not all(isinstance(record.get(key), str) for key in
                                                              ("source", "path", "disk_hash", "language", "line_ending")):
                        raise ValueError("Dữ liệu bản nháp không hợp lệ")
                    if record["language"] not in ("cpp", "python") or record["line_ending"] not in ("LF", "CRLF"):
                        raise ValueError("Ngôn ngữ hoặc kiểu xuống dòng không hợp lệ")
                    if not isinstance(record.get("cursor", 0), int):
                        raise ValueError("Vị trí con trỏ không hợp lệ")
                    if record.get("kind", "code") not in ("code", "problem"):
                        raise ValueError("Loại bản nháp không hợp lệ")
                documents.extend(records)
                self.claims.append((path, claim))
            except (OSError, ValueError) as error:
                self.errors.append(f"Không đọc được bản nháp {path.name}: {error}")
                claim.unlock()
        return documents

    def write(self, documents):
        if not self.ready:
            raise OSError("Thư mục bản nháp không khả dụng")
        if documents:
            data = json.dumps({"version": 1, "documents": documents}, ensure_ascii=False).encode("utf-8")
            file = QSaveFile(str(self.path))
            if not file.open(QIODevice.OpenModeFlag.WriteOnly):
                raise OSError(file.errorString())
            if file.write(data) != len(data) or not file.commit():
                message = file.errorString()
                file.cancelWriting()
                raise OSError(message)
        else:
            self.path.unlink(missing_ok=True)
        # Keep original snapshots until their replacement is safely committed.
        pending = []
        for path, claim in self.claims:
            try:
                path.unlink(missing_ok=True)
                claim.unlock()
            except OSError:
                pending.append((path, claim))
        self.claims = pending

    def close(self):
        for _, claim in self.claims:
            claim.unlock()
        self.claims.clear()
        self.lock.unlock()
