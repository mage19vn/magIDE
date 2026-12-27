"""TLS transport for MagIDE LAN contests."""

from __future__ import annotations

import datetime
import hashlib
import hmac
import ipaddress
import json
import os
import socket
import socketserver
import ssl
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

ALLOWED_ACTIONS: frozenset[str] = frozenset(
    {
        "join",
        "state",
        "manifest",
        "checkpoint",
        "restore",
        "submit",
        "history",
        "exit",
    }
)

MAX_REQUEST_LINE_BYTES = 2048
MAX_HEADER_BYTES = 16 * 1024
MAX_HEADER_LINES = 64
MAX_BODY_BYTES = 2 * 1024 * 1024
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_TOKEN_LENGTH = 512
MAX_CONCURRENT_CONNECTIONS = 64
DEFAULT_TIMEOUT = 15.0

RATE_WINDOW_SECONDS = 60.0
RATE_LIMIT_DEFAULT = 120
RATE_LIMIT_JOIN = 20
MAX_RATE_BUCKETS = 1024

_CERT_FILENAME = "exam_tls_cert.pem"
_KEY_FILENAME = "exam_tls_key.pem"
_CERT_VALIDITY_DAYS = 365
_CERT_RENEW_MARGIN = datetime.timedelta(days=1)


def _has_control_chars(value: str) -> bool:
    return any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value)


def _normalize_pin(pin: str) -> str:
    if not isinstance(pin, str):
        raise ValueError("Mã ghim chứng chỉ không hợp lệ.")
    cleaned = pin.strip().replace(":", "").lower()
    if len(cleaned) != 64:
        raise ValueError("Mã ghim chứng chỉ phải gồm đúng 64 ký tự hex SHA-256.")
    try:
        bytes.fromhex(cleaned)
    except ValueError as exc:
        raise ValueError("Mã ghim chứng chỉ phải gồm đúng 64 ký tự hex SHA-256.") from exc
    return cleaned


def _cert_pin_sha256(cert_der: bytes) -> str:
    return hashlib.sha256(cert_der).hexdigest()


def _write_atomic(path: Path, data: bytes, *, private: bool = False) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        fd = os.open(
            tmp,
            os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
            0o600 if private else 0o644,
        )
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
        except Exception:
            raise
        os.replace(tmp, path)
        if private:
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _build_san_entries(host: str) -> list[x509.GeneralName]:
    entries: list[x509.GeneralName] = [
        x509.DNSName("localhost"),
        x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
        x509.IPAddress(ipaddress.IPv6Address("::1")),
    ]
    raw = host.strip().strip("[]")
    if not raw or raw in {"0.0.0.0", "::", "localhost", "127.0.0.1", "::1"}:
        return entries
    try:
        ip_obj = ipaddress.ip_address(raw)
    except ValueError:
        entries.append(x509.DNSName(raw))
    else:
        if not ip_obj.is_unspecified:
            entries.append(x509.IPAddress(ip_obj))
    return entries


def _load_valid_cert_key(cert_path: Path, key_path: Path) -> tuple[bytes, str] | None:
    if not cert_path.is_file() or not key_path.is_file():
        return None
    try:
        cert_pem = cert_path.read_bytes()
        key_pem = key_path.read_bytes()
        cert = x509.load_pem_x509_certificate(cert_pem)
        key = serialization.load_pem_private_key(key_pem, password=None)
    except Exception:
        return None

    now = datetime.datetime.now(datetime.timezone.utc)
    if cert.not_valid_before_utc > now or cert.not_valid_after_utc <= now + _CERT_RENEW_MARGIN:
        return None

    try:
        pub_cert = cert.public_key().public_bytes(
            serialization.Encoding.DER,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        pub_key = key.public_key().public_bytes(
            serialization.Encoding.DER,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    except Exception:
        return None
    if not hmac.compare_digest(pub_cert, pub_key):
        return None

    der = cert.public_bytes(serialization.Encoding.DER)
    return der, _cert_pin_sha256(der)


def _ensure_tls_identity(root: Path, host: str) -> tuple[Path, Path, str]:
    root.mkdir(parents=True, exist_ok=True)
    cert_path = root / _CERT_FILENAME
    key_path = root / _KEY_FILENAME

    existing = _load_valid_cert_key(cert_path, key_path)
    if existing is not None:
        return cert_path, key_path, existing[1]

    private_key = ec.generate_private_key(ec.SECP256R1())
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "MagIDE Exam LAN")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(hours=1))
        .not_valid_after(now + datetime.timedelta(days=_CERT_VALIDITY_DAYS))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),
            critical=False,
        )
        .add_extension(
            x509.SubjectAlternativeName(_build_san_entries(host)),
            critical=False,
        )
        .sign(private_key, hashes.SHA256())
    )

    cert_pem = cert.public_bytes(serialization.Encoding.PEM)
    key_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    _write_atomic(key_path, key_pem, private=True)
    _write_atomic(cert_path, cert_pem, private=False)
    der = cert.public_bytes(serialization.Encoding.DER)
    return cert_path, key_path, _cert_pin_sha256(der)


def _create_server_ssl_context(cert_path: Path, key_path: Path) -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    return ctx


def _create_client_ssl_context() -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


class _RateLimiter:
    """Thread-safe sliding-window per-IP rate limiter with bounded memory."""

    def __init__(
        self,
        *,
        window_seconds: float = RATE_WINDOW_SECONDS,
        default_limit: int = RATE_LIMIT_DEFAULT,
        join_limit: int = RATE_LIMIT_JOIN,
        max_buckets: int = MAX_RATE_BUCKETS,
    ) -> None:
        self._window = window_seconds
        self._default_limit = default_limit
        self._join_limit = join_limit
        self._max_buckets = max_buckets
        self._lock = threading.Lock()
        self._buckets: dict[tuple[str, bool], deque[float]] = {}

    def allow(self, ip: str, *, is_join: bool) -> bool:
        now = time.monotonic()
        cutoff = now - self._window
        key = (ip, is_join)
        limit = self._join_limit if is_join else self._default_limit

        with self._lock:
            if len(self._buckets) >= self._max_buckets and key not in self._buckets:
                self._prune_locked(cutoff)
                if len(self._buckets) >= self._max_buckets:
                    return False

            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = deque()
                self._buckets[key] = bucket

            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= limit:
                return False

            bucket.append(now)
            return True

    def _prune_locked(self, cutoff: float) -> None:
        expired = [k for k, dq in self._buckets.items() if not dq or dq[-1] <= cutoff]
        for k in expired:
            del self._buckets[k]
        if len(self._buckets) >= self._max_buckets:
            # Drop oldest buckets if still over capacity.
            oldest = sorted(self._buckets.items(), key=lambda item: item[1][-1])
            for k, _ in oldest[: max(1, len(oldest) // 4)]:
                del self._buckets[k]


class _HttpError(Exception):
    def __init__(self, status: int, reason: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.reason = reason
        self.message = message


def _read_bounded_headers(rfile: Any) -> dict[str, str]:
    headers: dict[str, str] = {}
    total_bytes = 0
    for _ in range(MAX_HEADER_LINES + 1):
        line = rfile.readline(MAX_HEADER_BYTES + 1)
        if not line:
            raise _HttpError(400, "Bad Request", "Kết nối bị đóng khi đang đọc header.")
        total_bytes += len(line)
        if total_bytes > MAX_HEADER_BYTES:
            raise _HttpError(400, "Bad Request", "Header yêu cầu vượt quá giới hạn.")
        if not line.endswith(b"\n"):
            raise _HttpError(400, "Bad Request", "Dòng header quá dài.")
        if line in (b"\r\n", b"\n"):
            return headers
        decoded = line.decode("latin-1").rstrip("\r\n")
        if ":" not in decoded:
            raise _HttpError(400, "Bad Request", "Header HTTP không hợp lệ.")
        name, value = decoded.split(":", 1)
        name_key = name.strip().lower()
        val_str = value.strip()
        if not name_key or _has_control_chars(name_key) or _has_control_chars(val_str):
            raise _HttpError(400, "Bad Request", "Header HTTP chứa ký tự không hợp lệ.")
        if name_key in headers:
            if name_key in {"content-length", "transfer-encoding", "authorization", "content-type"}:
                raise _HttpError(400, "Bad Request", "Header HTTP bị trùng lặp.")
            headers[name_key] = f"{headers[name_key]}, {val_str}"
        else:
            headers[name_key] = val_str
    raise _HttpError(400, "Bad Request", "Số lượng header vượt quá giới hạn.")


def _parse_content_length(headers: dict[str, str]) -> int:
    if "transfer-encoding" in headers:
        raise _HttpError(400, "Bad Request", "Không hỗ trợ Transfer-Encoding.")
    raw = headers.get("content-length")
    if raw is None:
        return 0
    if not raw.isdigit():
        raise _HttpError(400, "Bad Request", "Content-Length không hợp lệ.")
    length = int(raw)
    if length < 0:
        raise _HttpError(400, "Bad Request", "Content-Length không hợp lệ.")
    return length


def _read_exact(rfile: Any, length: int, *, timeout_msg: str) -> bytes:
    if length == 0:
        return b""
    chunks: list[bytes] = []
    remaining = length
    while remaining > 0:
        chunk = rfile.read(min(remaining, 65536))
        if not chunk:
            raise _HttpError(400, "Bad Request", timeout_msg)
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _send_json_response(
    sock: ssl.SSLSocket,
    status: int,
    reason: str,
    payload: dict[str, Any],
) -> None:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    head = (
        f"HTTP/1.1 {status} {reason}\r\n"
        "Content-Type: application/json; charset=utf-8\r\n"
        f"Content-Length: {len(body)}\r\n"
        "Cache-Control: no-store\r\n"
        "X-Content-Type-Options: nosniff\r\n"
        "Connection: close\r\n"
        "\r\n"
    ).encode("ascii")
    sock.sendall(head + body)


class _ExamTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = MAX_CONCURRENT_CONNECTIONS

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_class: type[socketserver.BaseRequestHandler],
        *,
        address_family: int,
        store: Any,
        ssl_context: ssl.SSLContext,
        rate_limiter: _RateLimiter,
    ) -> None:
        self.address_family = address_family
        self.store = store
        self.ssl_context = ssl_context
        self.rate_limiter = rate_limiter
        self._conn_sem = threading.BoundedSemaphore(MAX_CONCURRENT_CONNECTIONS)
        super().__init__(server_address, handler_class)

    def process_request(self, request: socket.socket, client_address: Any) -> None:
        if not self._conn_sem.acquire(blocking=False):
            self.shutdown_request(request)
            return
        thread = threading.Thread(
            target=self._bounded_process_request_thread,
            args=(request, client_address),
            daemon=True,
        )
        try:
            thread.start()
        except Exception:
            self._conn_sem.release()
            self.shutdown_request(request)
            raise

    def _bounded_process_request_thread(self, request: socket.socket, client_address: Any) -> None:
        try:
            self.process_request_thread(request, client_address)
        finally:
            self._conn_sem.release()

    def handle_error(self, request: Any, client_address: Any) -> None:
        # Suppress noisy tracebacks from broken client TLS/TCP connections.
        return


class _ExamRequestHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        server: _ExamTCPServer = self.server  # type: ignore[assignment]
        raw_sock: socket.socket = self.request
        raw_sock.settimeout(DEFAULT_TIMEOUT)
        client_ip = str(self.client_address[0]) if self.client_address else ""

        tls_sock: ssl.SSLSocket | None = None
        try:
            tls_sock = server.ssl_context.wrap_socket(raw_sock, server_side=True)
            tls_sock.settimeout(DEFAULT_TIMEOUT)
        except (ssl.SSLError, OSError):
            return

        rfile = None
        try:
            rfile = tls_sock.makefile("rb")
            self._serve_one(server, tls_sock, rfile, client_ip)
        except _HttpError as exc:
            try:
                _send_json_response(tls_sock, exc.status, exc.reason, {"error": exc.message})
            except OSError:
                pass
        except (ssl.SSLError, OSError):
            pass
        finally:
            if rfile is not None:
                try:
                    rfile.close()
                except OSError:
                    pass
            if tls_sock is not None:
                try:
                    tls_sock.close()
                except OSError:
                    pass

    def _serve_one(
        self,
        server: _ExamTCPServer,
        tls_sock: ssl.SSLSocket,
        rfile: Any,
        client_ip: str,
    ) -> None:
        req_line = rfile.readline(MAX_REQUEST_LINE_BYTES + 1)
        if not req_line:
            return
        if len(req_line) > MAX_REQUEST_LINE_BYTES or not req_line.endswith(b"\n"):
            raise _HttpError(400, "Bad Request", "Dòng yêu cầu HTTP không hợp lệ.")
        parts = req_line.decode("latin-1").rstrip("\r\n").split(" ")
        if len(parts) != 3:
            raise _HttpError(400, "Bad Request", "Dòng yêu cầu HTTP không hợp lệ.")
        method, path, version = parts
        if version not in {"HTTP/1.0", "HTTP/1.1"}:
            raise _HttpError(400, "Bad Request", "Phiên bản HTTP không được hỗ trợ.")
        if method != "POST":
            raise _HttpError(405, "Method Not Allowed", "Chỉ hỗ trợ phương thức POST.")

        if not path.startswith("/v1/"):
            raise _HttpError(404, "Not Found", "Đường dẫn API không tồn tại.")
        action = path[4:]
        if action not in ALLOWED_ACTIONS:
            raise _HttpError(404, "Not Found", "Hành động không được phép.")

        headers = _read_bounded_headers(rfile)

        if not server.rate_limiter.allow(client_ip, is_join=(action == "join")):
            raise _HttpError(429, "Too Many Requests", "Quá nhiều yêu cầu. Vui lòng thử lại sau.")

        content_type = headers.get("content-type")
        if content_type is not None:
            media_type = content_type.split(";", 1)[0].strip().lower()
            if media_type and media_type != "application/json":
                raise _HttpError(415, "Unsupported Media Type", "Chỉ chấp nhận application/json.")

        token = ""
        auth = headers.get("authorization")
        if auth is not None:
            scheme, sep, value = auth.partition(" ")
            if not sep or scheme.lower() != "bearer":
                raise _HttpError(401, "Unauthorized", "Header xác thực không hợp lệ.")
            token = value.strip()
            if not token or len(token) > MAX_TOKEN_LENGTH or any(ch.isspace() for ch in token):
                raise _HttpError(401, "Unauthorized", "Token xác thực không hợp lệ.")

        content_length = _parse_content_length(headers)
        if content_length > MAX_BODY_BYTES:
            raise _HttpError(413, "Payload Too Large", "Nội dung yêu cầu vượt quá giới hạn.")

        raw_body = _read_exact(
            rfile,
            content_length,
            timeout_msg="Nội dung yêu cầu bị cắt cụt.",
        )

        if raw_body:
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
                raise _HttpError(400, "Bad Request", "Dữ liệu JSON không hợp lệ.") from exc
            if not isinstance(data, dict):
                raise _HttpError(400, "Bad Request", "Dữ liệu JSON phải là đối tượng.")
        else:
            data = {}

        try:
            result = server.store.handle(action, token, data)
        except PermissionError as exc:
            msg = str(exc) or "Không có quyền truy cập."
            raise _HttpError(401, "Unauthorized", msg) from exc
        except ValueError as exc:
            msg = str(exc) or "Yêu cầu không hợp lệ."
            raise _HttpError(400, "Bad Request", msg) from exc
        except Exception as exc:
            raise _HttpError(500, "Internal Server Error", "Lỗi máy chủ nội bộ.") from exc

        if not isinstance(result, dict):
            raise _HttpError(500, "Internal Server Error", "Phản hồi máy chủ không hợp lệ.")

        _send_json_response(tls_sock, 200, "OK", result)


class ExamServer:
    """Threaded TLS server exposing only student exam POST /v1/<action> endpoints."""

    def __init__(self, store: Any, root: Path | str) -> None:
        self._store = store
        self._root = Path(root)
        self._lock = threading.Lock()
        self._server: _ExamTCPServer | None = None
        self._thread: threading.Thread | None = None
        self._pin: str = ""

    @property
    def pin(self) -> str:
        with self._lock:
            return self._pin

    def start(self, host: str, port: int) -> int:
        if not isinstance(host, str) or not host.strip() or _has_control_chars(host):
            raise ValueError("Địa chỉ máy chủ không hợp lệ.")
        if isinstance(port, bool) or not isinstance(port, int) or not (0 <= port <= 65535):
            raise ValueError("Cổng máy chủ không hợp lệ.")

        bind_host = host.strip()
        with self._lock:
            if self._server is not None:
                raise RuntimeError("Máy chủ thi đang chạy.")

            cert_path, key_path, pin = _ensure_tls_identity(self._root, bind_host)
            ssl_context = _create_server_ssl_context(cert_path, key_path)
            address_family = socket.AF_INET6 if ":" in bind_host else socket.AF_INET
            rate_limiter = _RateLimiter()

            tcp_server = _ExamTCPServer(
                (bind_host, port),
                _ExamRequestHandler,
                address_family=address_family,
                store=self._store,
                ssl_context=ssl_context,
                rate_limiter=rate_limiter,
            )
            actual_port = int(tcp_server.server_address[1])
            thread = threading.Thread(
                target=tcp_server.serve_forever,
                kwargs={"poll_interval": 0.25},
                name="exam-tls-server",
                daemon=True,
            )
            self._server = tcp_server
            self._thread = thread
            self._pin = pin
            thread.start()
            return actual_port

    def stop(self) -> None:
        with self._lock:
            server = self._server
            thread = self._thread
            self._server = None
            self._thread = None

        if server is None:
            return
        try:
            server.shutdown()
        except Exception:
            pass
        try:
            server.server_close()
        except Exception:
            pass
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=3.0)


def _read_bounded_response(rfile: Any) -> tuple[int, dict[str, Any]]:
    status_line = rfile.readline(MAX_REQUEST_LINE_BYTES + 1)
    if not status_line:
        raise OSError("Máy chủ đóng kết nối mà không phản hồi.")
    if len(status_line) > MAX_REQUEST_LINE_BYTES or not status_line.endswith(b"\n"):
        raise OSError("Phản hồi HTTP từ máy chủ không hợp lệ.")
    parts = status_line.decode("latin-1").rstrip("\r\n").split(" ", 2)
    if len(parts) < 2 or not parts[0].startswith("HTTP/") or not parts[1].isdigit():
        raise OSError("Phản hồi HTTP từ máy chủ không hợp lệ.")
    status = int(parts[1])

    try:
        headers = _read_bounded_headers(rfile)
    except _HttpError as exc:
        raise OSError(exc.message) from exc

    if "transfer-encoding" in headers:
        raise OSError("Không hỗ trợ Transfer-Encoding từ máy chủ.")

    content_length_raw = headers.get("content-length")
    if content_length_raw is not None:
        if not content_length_raw.isdigit():
            raise OSError("Content-Length phản hồi không hợp lệ.")
        length = int(content_length_raw)
        if length > MAX_RESPONSE_BYTES:
            raise OSError("Phản hồi từ máy chủ vượt quá giới hạn kích thước.")
        try:
            raw_body = _read_exact(
                rfile,
                length,
                timeout_msg="Phản hồi từ máy chủ bị cắt cụt.",
            )
        except _HttpError as exc:
            raise OSError(exc.message) from exc
    else:
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = rfile.read(min(65536, MAX_RESPONSE_BYTES - total + 1))
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_RESPONSE_BYTES:
                raise OSError("Phản hồi từ máy chủ vượt quá giới hạn kích thước.")
            chunks.append(chunk)
        raw_body = b"".join(chunks)

    if not raw_body:
        return status, {}
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise OSError("Máy chủ trả về dữ liệu JSON không hợp lệ.") from exc
    if not isinstance(payload, dict):
        raise OSError("Máy chủ trả về dữ liệu không phải đối tượng JSON.")
    return status, payload


class SessionRevoked(PermissionError):
    """The pinned host rejected the credentials."""


def call(
    host: str,
    port: int,
    pin: str,
    action: str,
    token: str = "",
    data: dict[str, Any] | None = None,
    *,
    timeout: float = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    """Perform a blocking certificate-pinned POST /v1/<action> call."""
    if not isinstance(host, str) or not host.strip() or _has_control_chars(host):
        raise ValueError("Địa chỉ máy chủ không hợp lệ.")
    if isinstance(port, bool) or not isinstance(port, int) or not (1 <= port <= 65535):
        raise ValueError("Cổng máy chủ không hợp lệ.")
    expected_pin = _normalize_pin(pin)
    if not isinstance(action, str) or action not in ALLOWED_ACTIONS:
        raise ValueError("Hành động không được phép.")
    if not isinstance(token, str) or len(token) > MAX_TOKEN_LENGTH or _has_control_chars(token):
        raise ValueError("Token xác thực không hợp lệ.")
    if any(ch.isspace() for ch in token):
        raise ValueError("Token xác thực không hợp lệ.")

    payload_obj = {} if data is None else data
    if not isinstance(payload_obj, dict):
        raise ValueError("Dữ liệu gửi đi phải là đối tượng JSON.")
    try:
        body = json.dumps(payload_obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("Không thể mã hóa dữ liệu JSON.") from exc
    if len(body) > MAX_BODY_BYTES:
        raise ValueError("Nội dung yêu cầu vượt quá giới hạn kích thước.")

    clean_host = host.strip()
    host_header = f"[{clean_host}]:{port}" if ":" in clean_host and not clean_host.startswith("[") else f"{clean_host}:{port}"
    dial_host = clean_host.strip("[]")

    ssl_ctx = _create_client_ssl_context()
    raw_sock: socket.socket | None = None
    tls_sock: ssl.SSLSocket | None = None
    rfile = None
    try:
        raw_sock = socket.create_connection((dial_host, port), timeout=timeout)
        raw_sock.settimeout(timeout)
        tls_sock = ssl_ctx.wrap_socket(raw_sock, server_hostname=None)
        tls_sock.settimeout(timeout)

        # Verify certificate SHA-256 pin strictly BEFORE sending any HTTP bytes.
        peer_der = tls_sock.getpeercert(binary_form=True)
        if not peer_der:
            raise PermissionError("Máy chủ không cung cấp chứng chỉ TLS.")
        actual_pin = _cert_pin_sha256(peer_der)
        if not hmac.compare_digest(actual_pin, expected_pin):
            raise PermissionError("Chứng chỉ máy chủ không khớp mã ghim (pin).")

        header_lines = [
            f"POST /v1/{action} HTTP/1.1",
            f"Host: {host_header}",
            "Content-Type: application/json; charset=utf-8",
            f"Content-Length: {len(body)}",
            "Connection: close",
        ]
        if token:
            header_lines.append(f"Authorization: Bearer {token}")
        req_bytes = ("\r\n".join(header_lines) + "\r\n\r\n").encode("ascii") + body
        tls_sock.sendall(req_bytes)

        rfile = tls_sock.makefile("rb")
        status, response = _read_bounded_response(rfile)
    except PermissionError:
        raise
    except ValueError:
        raise
    except ssl.SSLError as exc:
        raise OSError(f"Lỗi kết nối TLS: {exc}") from exc
    except OSError as exc:
        raise OSError(f"Lỗi kết nối tới máy chủ thi: {exc}") from exc
    finally:
        if rfile is not None:
            try:
                rfile.close()
            except OSError:
                pass
        if tls_sock is not None:
            try:
                tls_sock.close()
            except OSError:
                pass
        elif raw_sock is not None:
            try:
                raw_sock.close()
            except OSError:
                pass

    if status == 200:
        return response
    err_msg = response.get("error") if isinstance(response.get("error"), str) else ""
    if status in (401, 403):
        raise SessionRevoked(err_msg or "Không có quyền truy cập.")
    if status in (400, 404, 405, 411, 413, 415, 429):
        raise ValueError(err_msg or "Yêu cầu bị máy chủ từ chối.")
    raise OSError(err_msg or f"Máy chủ trả về lỗi HTTP {status}.")
