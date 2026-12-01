"""Two-way private Telegram relay. Qt networking stays on the GUI event loop."""
from collections import deque
import hashlib
import json
from pathlib import Path
import re
import time
import uuid

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QHttpMultiPart, QHttpPart, QNetworkAccessManager, QNetworkReply, QNetworkRequest

from .model import atomic_json
from .commands import BOT_COMMANDS, parse_command


TOKEN_PATTERN = re.compile(r"\d{5,20}:[A-Za-z0-9_-]{20,200}\Z")
MAX_RESPONSE = 1024 * 1024


def allowed_reply(update, chat_id, *, include_commands=False):
    """Only text/media captions from the chosen human in a private chat."""
    message = update.get("message") if isinstance(update, dict) else None
    if not isinstance(message, dict):
        return None
    chat, sender = message.get("chat", {}), message.get("from", {})
    if not isinstance(chat, dict) or not isinstance(sender, dict):
        return None
    if chat.get("type") != "private" or str(chat.get("id")) != chat_id:
        return None
    if str(sender.get("id")) != chat_id or sender.get("is_bot") is not False:
        return None
    text = message.get("text") or message.get("caption")
    if not isinstance(text, str) or not text.strip() or (not include_commands and text.lstrip().startswith("/")):
        return None
    return text.strip()[:3000]


class TelegramRelay(QObject):
    received = Signal(str)
    delivery = Signal(str, bool, str)
    status_changed = Signal(str)
    discovered = Signal(object)
    command_received = Signal(str,str)
    connection_changed = Signal()
    ready = Signal()

    def __init__(self, parent=None, *, state_dir, test_mode=False, manager=None, clock=time.time):
        super().__init__(parent)
        self.manager = manager if manager is not None else QNetworkAccessManager(self)
        self.state_dir = Path(state_dir)
        self.test_mode = test_mode
        self.clock = clock
        self.active = False
        self.connected = False
        self.closed = False
        self.token = ""
        self.chat_id = ""
        self.signature = None
        self.epoch = 0
        self.offset = 0
        self.accept_after = 0
        self.requests = set()
        self.request_tags = {}
        self.queue = deque()
        self.sending = False
        self.failures = 0
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.poll)
        self.status = "Đường thư Telegram đang tắt."

    def set_status(self, text):
        self.status = text
        self.status_changed.emit(text)

    def mark_ready(self):
        if self.active and not self.connected:
            self.connected=True;self.ready.emit()

    @property
    def state_path(self):
        digest = hashlib.sha256((self.token+":"+self.chat_id).encode()).hexdigest()[:24]
        return self.state_dir / ("telegram-"+digest+".json")

    def configure(self, enabled, token, chat_id):
        token, chat_id = token.strip(), str(chat_id).strip()
        signature = (bool(enabled), token, chat_id)
        if signature == self.signature or self.closed:
            return
        self.signature = signature
        self.cancel("Kết nối đã đổi; thư chưa xác nhận gửi sẽ không tự gửi lại.")
        self.token, self.chat_id = token, chat_id
        self.offset = 0
        self.accept_after = int(self.clock())
        self.failures = 0
        if not enabled:
            self.set_status("Đường thư Telegram đang tắt.")
            return
        if not TOKEN_PATTERN.fullmatch(token):
            self.set_status("Điền token bot hợp lệ rồi lưu kết nối nhé.")
            return
        if not re.fullmatch(r"[1-9]\d{0,19}", chat_id):
            self.set_status("Điền Chat ID cá nhân của người nhận thư (số dương).")
            return
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            offset, after = data.get("offset"), data.get("accept_after")
            if type(offset) is int and offset >= 0 and type(after) is int and after > 0:
                self.offset, self.accept_after = offset, after
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        self.active = True
        self.set_status("Đang nối đường thư với Telegram…")
        if not self.test_mode:
            self.request("getWebhookInfo", {}, self.webhook_ready)

    def request(self, method, data, callback, *, token=None, photo=None, tag=None):
        if self.closed:
            return
        key = self.token if token is None else token.strip()
        if not TOKEN_PATTERN.fullmatch(key):
            callback(None, "Token bot chưa hợp lệ.", 401, 0)
            return
        request = QNetworkRequest(QUrl("https://api.telegram.org/bot"+key+"/"+method))
        if photo is None:request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        request.setTransferTimeout(23000)
        epoch = self.epoch
        if photo is None:
            reply = self.manager.post(request, json.dumps(data, ensure_ascii=False).encode("utf-8"))
        else:
            multipart=QHttpMultiPart(QHttpMultiPart.ContentType.FormDataType)
            for name,value in data.items():
                part=QHttpPart();part.setHeader(QNetworkRequest.KnownHeaders.ContentDispositionHeader,f'form-data; name="{name}"')
                part.setBody(str(value).encode("utf-8"));multipart.append(part)
            part=QHttpPart();part.setHeader(QNetworkRequest.KnownHeaders.ContentDispositionHeader,'form-data; name="photo"; filename="Mo-share.jpg"')
            part.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader,"image/jpeg");part.setBody(photo);multipart.append(part)
            reply=self.manager.post(request,multipart);multipart.setParent(reply)
        self.requests.add(reply)
        self.request_tags[reply]=tag
        payload = bytearray()
        oversized = [False]

        def read():
            chunk = bytes(reply.readAll())
            if len(payload)+len(chunk) > MAX_RESPONSE:
                oversized[0] = True
                reply.abort()
            else:
                payload.extend(chunk)

        def complete():
            read()
            self.requests.discard(reply)
            self.request_tags.pop(reply,None)
            code = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute) or 0
            transport_error = reply.error() != QNetworkReply.NetworkError.NoError
            reply.deleteLater()
            if self.closed or epoch != self.epoch:
                return
            try:
                value = json.loads(payload.decode("utf-8"))
            except (ValueError, UnicodeError):
                value = None
            if not oversized[0] and isinstance(value, dict) and value.get("ok") is True and not transport_error:
                callback(value.get("result"), "", int(code), 0)
                return
            # Never expose request URLs or raw server errors: both may contain credentials.
            code = value.get("error_code", code) if isinstance(value, dict) else code
            if type(code) is not int:code=0
            retry = value.get("parameters", {}).get("retry_after", 0) if isinstance(value, dict) and isinstance(value.get("parameters", {}), dict) else 0
            retry = max(0, min(3600, retry)) if type(retry) is int else 0
            messages = {400: "Không tìm thấy chat. Bạn đã bấm Start với bot và điền đúng Chat ID chưa?",
                        401: "Token bot không đúng hoặc đã bị thu hồi.",
                        403: "Bot bị chặn hoặc chưa được phép nhắn cho người nhận.",
                        409: "Bot đang được app khác đọc hoặc đã bật webhook. Hãy dùng bot riêng cho Bầy Mo.",
                        429: "Telegram yêu cầu chờ một chút trước khi gửi tiếp."}
            callback(None, messages.get(code, "Mạng chưa ổn định; Mo sẽ thử nối lại."), int(code or 0), retry)

        reply.readyRead.connect(read)
        reply.finished.connect(complete)

    def webhook_ready(self, result, error, code, retry):
        if not self.active:
            return
        if error:
            self.connected=False
            self.set_status(error)
            self.timer.start(max(5000, retry*1000))
        elif not isinstance(result, dict) or result.get("url"):
            self.active = False
            self.connected = False
            self.set_status("Bot đang có webhook. Mo không tự xóa webhook; hãy dùng bot riêng hoặc tự gỡ trước.")
        else:
            self.set_status("Đường thư đã nối. Bạn trả lời trong cuộc chat với bot là Mo nhận được.")
            self.mark_ready()
            self.poll()

    def poll(self):
        if not self.active or self.closed or self.test_mode:
            return
        self.request("getUpdates", {"offset": self.offset, "timeout": 15, "limit": 50,
                                    "allowed_updates": ["message"]}, self.accept_updates)

    def accept_updates(self, result, error="", code=200, retry=0):
        if not self.active or self.closed:
            return
        if error:
            self.connected=False
            self.failures += 1
            self.set_status(error)
            self.timer.start(max(retry*1000, 60000 if code in (401, 403, 409) else min(60000, 2000*2**min(self.failures, 5))))
            return
        if not isinstance(result, list):
            self.set_status("Telegram trả dữ liệu không hợp lệ; Mo sẽ nối lại.")
            self.timer.start(10000)
            return
        self.failures = 0
        self.mark_ready()
        incoming = []
        commands = []
        for update in result:
            identity = update.get("update_id") if isinstance(update, dict) else None
            if type(identity) is not int or identity < self.offset:
                continue
            self.offset = identity+1
            message = update.get("message", {})
            date = message.get("date", 0) if isinstance(message, dict) else 0
            text = allowed_reply(update, self.chat_id,include_commands=True)
            if text and type(date) is int and date >= self.accept_after:
                if text.startswith("/"):
                    # Delayed device commands must not execute hours later after reconnect.
                    if -5<=self.clock()-date<=30:
                        parsed=parse_command(text)
                        if parsed:commands.append(parsed)
                else:incoming.append(text)
        try:
            self.state_dir.mkdir(parents=True, exist_ok=True)
            atomic_json(self.state_path, {"offset": self.offset, "accept_after": self.accept_after})
        except OSError:
            self.set_status("Mo nhận được thư nhưng chưa lưu được mốc đọc; kiểm tra quyền thư mục dữ liệu.")
        else:
            self.set_status("Đường thư đang nối · Mo chờ lời nhắn từ người thương.")
        for text in incoming:
            self.received.emit(text)
        for command,argument in commands:
            if self.active and not self.closed:self.command_received.emit(command,argument)
        if not self.test_mode:
            self.timer.start(250)

    def send(self, identity, text, recipient, *, system=False):
        if not self.active or self.closed:
            self.delivery.emit(identity, False, "Chưa nối Telegram. Mở Cài đặt → Đường thư để điền token và Chat ID.")
            return False
        if len(self.queue) >= 12:
            self.delivery.emit(identity, False, "Mo đang mang nhiều thư quá, bạn chờ một chút rồi thử lại nha.")
            return False
        self.queue.append((identity, text[:3000] if system else text[:1500], recipient[:50],system))
        self.send_next()
        return True

    def send_next(self):
        if self.sending or not self.queue or not self.active or self.closed:
            return
        identity, text, recipient, system = self.queue[0]
        self.sending = True
        payload = {"chat_id": self.chat_id, "text": text if system else f"{recipient} nhắn qua Bầy Mo:\n\n{text}\n\nTrả lời tin này hoặc nhắn vào bot để Mo đưa thư lại nhé."}

        def sent(result, error, code, retry):
            if not self.queue or self.queue[0][0] != identity:
                return
            if error and code == 429:
                epoch=self.epoch
                QTimer.singleShot(max(1000, retry*1000), self, lambda:self.retry_send() if epoch==self.epoch else None)
                self.set_status(error)
                return
            self.queue.popleft()
            self.sending = False
            # On ambiguous network failure, no automatic resend: it may already be delivered.
            note = error or "Thư đã tới Telegram của người thương."
            if error and code not in (400, 401, 403, 409):
                note += " Mo chưa xác nhận được thư đã đến; kiểm tra trước khi gửi lại để tránh trùng."
            self.delivery.emit(identity, not error, note)
            if self.queue:
                QTimer.singleShot(1100, self, self.send_next)

        self.request("sendMessage", payload, sent)

    def notify(self,text):
        return self.send("system:"+uuid.uuid4().hex,text,"",system=True)

    def send_frame(self,jpeg,caption,callback,*,message_id=None,tag=None):
        if not self.active or self.closed:
            callback(None,"Đường thư đã tắt.",0,0);return
        if not jpeg or len(jpeg)>1024*1024:
            callback(None,"Ảnh chia sẻ không hợp lệ hoặc quá lớn.",0,0);return
        fields={"chat_id":self.chat_id}
        method="sendPhoto"
        if message_id is not None:
            method="editMessageMedia";fields["message_id"]=message_id
            fields["media"]=json.dumps({"type":"photo","media":"attach://photo","caption":caption[:900]},ensure_ascii=False)
        else:fields["caption"]=caption[:900]
        self.request(method,fields,callback,photo=jpeg,tag=tag)

    def cancel_tag(self,tag):
        for reply in tuple(self.requests):
            if self.request_tags.get(reply)==tag:reply.abort()

    def register_commands(self):
        if not self.active:return
        self.request("setMyCommands",{"commands":BOT_COMMANDS,"scope":{"type":"chat","chat_id":int(self.chat_id)}},
                     lambda result,error,code,retry:self.set_status(error or "Đã thêm menu lệnh vào cuộc chat Telegram của bạn."))

    def retry_send(self):
        self.sending = False
        self.send_next()

    def probe(self, token):
        def done(result, error, code, retry):
            if error:
                self.set_status(error)
            elif isinstance(result, dict):
                self.set_status("Đúng bot @"+str(result.get("username", ""))[:100]+". Bấm Start với bot trong Telegram rồi lưu Chat ID của bạn.")
        self.request("getMe", {}, done, token=token)

    def discover(self, token):
        if self.active:
            self.set_status("Tắt đường thư trước khi tìm Chat ID để không tranh lượt đọc với Mo.")
            return
        def done(result, error, code, retry):
            if error:
                self.set_status(error)
                return
            choices = {}
            for update in result if isinstance(result, list) else []:
                message = update.get("message", {}) if isinstance(update, dict) else {}
                chat = message.get("chat", {}) if isinstance(message, dict) else {}
                if isinstance(chat, dict) and chat.get("type") == "private" and type(chat.get("id")) is int:
                    choices[str(chat["id"])] = str(chat.get("first_name", "Bạn"))[:70]
            self.discovered.emit(choices)
            self.set_status("Chọn đúng Chat ID của bạn rồi lưu kết nối." if choices else "Chưa thấy chat. Bấm Start hoặc gửi một tin cho bot trong Telegram, rồi tìm lại nhé.")
        self.request("getUpdates", {"timeout": 0, "limit": 100, "allowed_updates": ["message"]}, done, token=token)

    def cancel(self, reason="Đường thư đã đóng."):
        self.epoch += 1
        self.active = False
        self.connected = False
        self.timer.stop()
        for reply in tuple(self.requests):
            reply.abort()
        self.requests.clear()
        self.request_tags.clear()
        pending = list(self.queue)
        self.queue.clear()
        self.sending = False
        for identity, *_ in pending:
            self.delivery.emit(identity, False, reason)
        self.connection_changed.emit()

    def close(self):
        if not self.closed:
            self.closed = True
            self.cancel()
