"""Cancellable native Qt HTTP streaming; no SDK, browser cookies or redirects."""
import json
import re

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from .protocol import Decoder, encode


MAX_RESPONSE = 2 * 1024 * 1024


def http_failure(status, payload=b"", retry=""):
    """Only allowlisted error codes, never echo server text, prompts or credentials."""
    code=""
    try:
        value=json.loads(payload);error=value.get("error",{})
        if isinstance(error,dict):
            candidate=error.get("code") or error.get("type")
            if candidate in ("model_not_found","model_decommissioned","model_not_supported","invalid_api_key","invalid_request_error","not_found_error","rate_limit_exceeded"):
                code=candidate
    except (ValueError,TypeError,AttributeError):pass
    categories={400:"Model hoặc tham số công cụ chưa phù hợp; kiểm tra cấu hình AI",401:"Khóa API không hợp lệ",403:"Không có quyền dùng model",404:"Không tìm thấy endpoint/model; kiểm tra URL API và ID model",429:"Hết quota hoặc quá nhiều request"}
    message=categories.get(int(status or 0),"Lỗi kết nối AI")
    if code in ("model_not_found","model_decommissioned","model_not_supported"):
        message="Model không tồn tại, đã ngừng hoặc tài khoản chưa có quyền. Dùng Lấy danh sách model trong cấu hình Groq rồi chọn ID được trả về"
    hint=" Thử lại sau "+retry+" giây." if int(status or 0)==429 and retry.isdigit() and len(retry)<=8 else ""
    return message+f" · HTTP {status or '?'}"+(" · "+code if code else "")+"."+hint


class ChatRequest(QObject):
    delta = Signal(str)
    completed = Signal(str, object)
    failed = Signal(str)

    def __init__(self, manager, profile, key, messages, parent=None, *, tools=()):
        super().__init__(parent)
        self.profile = profile
        self.text = ""
        self.usage = {}
        self.buffer = bytearray()
        self.total = 0
        self.ended = False
        self.terminal = False
        self.truncated = False
        self.streaming = profile.get("stream", True)
        self.ollama = profile["adapter"] == "ollama"
        self.decoder = Decoder(profile["adapter"])
        self.tool_calls = []
        self.native_output = []
        endpoint, headers, body = encode(profile, messages, tools)
        request = QNetworkRequest(QUrl(endpoint))
        request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        request.setTransferTimeout(profile["timeout"] * 1000)
        if key:
            request.setRawHeader(b"x-api-key" if profile["adapter"] == "anthropic" else b"Authorization",
                                 key.encode("utf-8") if profile["adapter"] == "anthropic" else ("Bearer " + key).encode("utf-8"))
        for name, value in headers.items(): request.setRawHeader(name.encode("ascii"), value.encode("ascii"))
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        if len(payload) > 2 * 1024 * 1024:
            raise ValueError("Hội thoại công cụ vượt 2 MiB; bắt đầu một lượt nhỏ hơn.")
        self.reply = manager.post(request, payload)
        self.reply.readyRead.connect(self.read)
        self.reply.finished.connect(self.finish)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self.fail("Hết thời gian chờ AI."))
        self.timer.start(profile["timeout"] * 1000)

    def read(self):
        if self.ended:
            return
        data = bytes(self.reply.readAll())
        self.total += len(data)
        if self.total > MAX_RESPONSE:
            self.fail("Phản hồi AI vượt 2 MiB; giảm giới hạn đầu ra.")
            return
        self.buffer.extend(data)
        status = self.reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if status and int(status) >= 300:
            return
        if self.streaming:
            while b"\n" in self.buffer and not self.ended:
                line, _, rest = self.buffer.partition(b"\n")
                self.buffer = bytearray(rest)
                self.consume(line.strip())

    def consume(self, line):
        if not line:
            return
        if not self.ollama:
            if not line.startswith(b"data:"):
                return
            line = line[5:].strip()
            if line == b"[DONE]":
                self.decoder.terminal = True
                return
        try:
            value = json.loads(line)
            content = self.decoder.consume(value)
            self.text = self.decoder.text
            if content:
                self.delta.emit(content)
        except (ValueError, KeyError, TypeError, AttributeError):
            self.fail("Phản hồi AI không đúng định dạng đã chọn.")

    def finish(self):
        if self.ended:
            return
        self.read()
        if self.ended:
            return
        status = self.reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if not status or not 200 <= int(status) < 300:
            retry=bytes(self.reply.rawHeader("Retry-After")).decode("ascii",errors="ignore")
            self.fail(http_failure(status,bytes(self.buffer),retry))
            return
        if self.reply.error() != QNetworkReply.NetworkError.NoError:
            self.fail("Kết nối AI bị ngắt; phản hồi chưa hoàn tất.")
            return
        if self.buffer.strip():
            if not self.streaming:
                self.consume(bytes(self.buffer) if self.ollama else b"data: " + bytes(self.buffer))
            else:
                self.consume(bytes(self.buffer).strip())
        if self.ended:
            return
        self.text, self.usage = self.decoder.text, self.decoder.usage
        try:
            self.tool_calls = self.decoder.finalized_calls()
            self.native_output = self.decoder.native
        except (ValueError, TypeError, KeyError):
            self.fail("Yêu cầu công cụ chưa hoàn tất hoặc sai JSON; chưa thực thi.")
            return
        if (not self.text.strip() and not self.tool_calls) or not self.decoder.terminal or self.decoder.truncated:
            self.fail("Phản hồi rỗng, chưa hoàn tất hoặc chạm giới hạn đầu ra; không dùng làm bản sửa.")
            return
        self.ended = True
        self.timer.stop()
        self.reply.deleteLater()
        self.completed.emit(self.text, self.usage)
        self.deleteLater()

    def fail(self, message):
        if self.ended:
            return
        self.ended = True
        self.timer.stop()
        self.reply.abort()
        self.reply.deleteLater()
        self.failed.emit(message)
        self.deleteLater()

    def cancel(self):
        self.fail("Đã dừng yêu cầu AI.")


class Transport(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.manager = QNetworkAccessManager(self)

    def start(self, profile, key, messages, *, tools=()):
        return ChatRequest(self.manager, profile, key, messages, self, tools=tools)

    def models(self,profile,key):
        return ModelRequest(self.manager,profile,key,self)


class ModelRequest(QObject):
    completed=Signal(object)
    failed=Signal(str)

    def __init__(self,manager,profile,key,parent=None):
        super().__init__(parent)
        from .profiles import normalize_endpoint
        endpoint=normalize_endpoint(profile["endpoint"],profile["adapter"])
        if endpoint.endswith("/chat/completions"):endpoint=endpoint[:-len("/chat/completions")]
        self.ended=False;self.buffer=bytearray()
        request=QNetworkRequest(QUrl(endpoint+"/models"))
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        request.setTransferTimeout(30000)
        if key:request.setRawHeader(b"Authorization",("Bearer "+key).encode("utf-8"))
        self.reply=manager.get(request);self.reply.readyRead.connect(self.read);self.reply.finished.connect(self.finish)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(lambda:self.fail("Hết thời gian lấy danh sách model."));self.timer.start(30000)

    def read(self):
        if self.ended:return
        self.buffer.extend(bytes(self.reply.readAll()))
        if len(self.buffer)>1024*1024:self.fail("Danh sách model vượt 1 MiB.")

    def finish(self):
        if self.ended:return
        self.read()
        if self.ended:return
        status=self.reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if not status or not 200<=int(status)<300:
            self.fail(http_failure(status,bytes(self.buffer)));return
        if self.reply.error()!=QNetworkReply.NetworkError.NoError:
            self.fail("Kết nối bị ngắt khi lấy danh sách model.");return
        try:
            value=json.loads(self.buffer);items=value.get("data")
            if not isinstance(items,list) or len(items)>2048:raise ValueError()
            models=sorted({entry["id"] for entry in items if isinstance(entry,dict) and isinstance(entry.get("id"),str) and re.fullmatch(r"[A-Za-z0-9_./:-]{1,200}",entry["id"])})
            if not models:raise ValueError()
        except (ValueError,TypeError,AttributeError):
            self.fail("Dịch vụ không trả về danh sách model hợp lệ.");return
        self.ended=True;self.timer.stop();self.reply.deleteLater();self.completed.emit(models);self.deleteLater()

    def fail(self,message):
        if self.ended:return
        self.ended=True;self.timer.stop();self.reply.abort();self.reply.deleteLater();self.failed.emit(message);self.deleteLater()

    def cancel(self):self.fail("Đã dừng lấy danh sách model.")
