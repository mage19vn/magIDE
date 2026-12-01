"""Opt-in, local-only Windows notification compatibility reader. Never modifies the store."""
from dataclasses import dataclass
import os
from pathlib import Path
import sqlite3
import time
from contextlib import closing
import xml.etree.ElementTree as ET

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal, Slot


@dataclass(frozen=True)
class Notification:
    identity: int
    app: str
    title: str
    body: str


def notification_path():
    return Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Notifications" / "wpndatabase.db"


def app_name(identifier):
    value = str(identifier or "Thông báo Windows")
    known = {"whatsapp": "WhatsApp", "msteams": "Microsoft Teams", "outlook": "Outlook", "telegram": "Telegram",
             "chrome": "Chrome", "firefox": "Firefox", "msedge": "Microsoft Edge", "zalo": "Zalo", "explorer": "Windows"}
    for key, label in known.items():
        if key in value.lower(): return label
    value = value.split("!")[0].split("_")[0]
    return value.rsplit(".", 1)[-1][:45] or "Thông báo Windows"


def parse_payload(payload):
    if not isinstance(payload, (str, bytes, bytearray, memoryview)): return None
    if len(payload) > 65536: return None
    if isinstance(payload, memoryview): payload = bytes(payload)
    try:
        root = ET.fromstring(payload)
        if root.tag.rsplit("}",1)[-1] not in ("toast", "visual", "binding"): return None
        parts = ["".join(node.itertext()).strip() for node in root.iter() if node.tag.rsplit("}",1)[-1] == "text"]
        parts = [text[:800] for text in parts if text]
        if not parts: return None
        return parts[0][:180], "\n".join(parts[1:])[:1000]
    except (ET.ParseError, ValueError, TypeError): return None


class NotificationStore:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else notification_path()
        self.last_order = None

    def poll(self):
        if not self.path.is_file(): return [], "Máy này chưa có kho thông báo Windows tương thích."
        try:
            with closing(sqlite3.connect(self.path.resolve().as_uri()+"?mode=ro", uri=True, timeout=.15)) as connection:
                connection.execute("PRAGMA query_only=ON")
                columns = {row[1] for row in connection.execute('PRAGMA table_info("Notification")')}
                handlers = {row[1] for row in connection.execute('PRAGMA table_info("NotificationHandler")')}
                if not {"Order", "HandlerId", "Type", "Payload"}.issubset(columns) or not {"RecordId", "PrimaryId"}.issubset(handlers):
                    return [], "Phiên bản kho thông báo này chưa được hỗ trợ."
                newest = connection.execute('SELECT MAX("Order") FROM Notification').fetchone()[0] or 0
                if self.last_order is None or newest < self.last_order:
                    self.last_order = newest
                    return [], "Đang lắng nghe thông báo mới · chỉ đọc cục bộ."
                self.last_order = max(self.last_order, newest - 200)
                arrival = 'n."ArrivalTime"' if "ArrivalTime" in columns else "0"
                rows = connection.execute('SELECT n."Order", h."PrimaryId", n."Type", n."Payload", '+arrival+
                    ' FROM Notification n LEFT JOIN NotificationHandler h ON n."HandlerId"=h."RecordId" WHERE n."Order">? ORDER BY n."Order" LIMIT 32', (self.last_order,)).fetchall()
            notifications = []
            now = time.time()
            for order, source, kind, payload, arrived in rows:
                self.last_order = max(self.last_order, order)
                if str(kind).lower() not in ("toast", "toastcondensed"): continue
                if arrived:
                    try:
                        timestamp = float(arrived)/10_000_000 - 11644473600
                        if timestamp < now - 120 or timestamp > now + 120: continue
                    except (ValueError, TypeError, OverflowError): continue
                parsed = parse_payload(payload)
                if not parsed or "baymo" in str(source).lower() or "bay mo" in str(source).lower(): continue
                notifications.append(Notification(order, app_name(source), *parsed))
            return notifications, "Đang lắng nghe thông báo mới · chỉ đọc cục bộ."
        except sqlite3.Error:
            return [], "Windows đang giữ kho thông báo; Mo sẽ thử lại tự động."
        except (OSError, ValueError, TypeError, OverflowError):
            return [], "Chưa đọc được thông báo từ tài khoản Windows này."


class WorkerSignals(QObject):
    done = Signal(int, object, str)


class ReadWorker(QRunnable):
    def __init__(self, store, epoch):
        super().__init__(); self.store = store; self.epoch=epoch; self.signals = WorkerSignals()

    def run(self):
        try:rows,status=self.store.poll()
        except Exception:rows,status=[],"Kho thông báo này chưa tương thích; Mo sẽ thử lại sau."
        self.signals.done.emit(self.epoch, rows, status)


class NotificationReader(QObject):
    received = Signal(object)
    status_changed = Signal(str)

    def __init__(self, parent=None, path=None):
        super().__init__(parent)
        self.path = path; self.store = None; self.enabled = False; self.busy = False; self.epoch = 0
        self.pool = QThreadPool(self); self.pool.setMaxThreadCount(1)
        self.timer = QTimer(self); self.timer.setInterval(3500); self.timer.timeout.connect(self.poll)

    def set_enabled(self, value):
        if value == self.enabled: return
        self.enabled = value; self.epoch += 1; self.busy = False
        if value:
            self.store = NotificationStore(self.path); self.timer.start(); self.poll()
        else:
            self.timer.stop(); self.status_changed.emit("Đang tắt đọc thông báo Windows.")

    def poll(self):
        if not self.enabled or self.busy: return
        self.busy = True
        epoch = self.epoch; worker = ReadWorker(self.store, epoch)
        worker.signals.done.connect(self.complete)
        self.pool.start(worker)

    @Slot(int, object, str)
    def complete(self, epoch, rows, status):
        if epoch != self.epoch or not self.enabled: return
        self.busy = False; self.status_changed.emit(status)
        for row in rows: self.received.emit(row)

    def close(self):
        self.set_enabled(False); self.pool.waitForDone(1000)
