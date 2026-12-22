# -*- coding: utf-8 -*-
"""Small authenticated file gateway for writing response blobs to the NAS."""
import hmac
import json
import logging
import os
import secrets
import sys
import threading
import time
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from logging.handlers import RotatingFileHandler

ROOT = os.path.normpath(os.getenv(
    "NAS_GATEWAY_ROOT",
    r"\\192.168.40.3\home\lingxing-Zenyth-Auto-DB",
))
HOST = os.getenv("NAS_GATEWAY_HOST", "0.0.0.0")
PORT = int(os.getenv("NAS_GATEWAY_PORT", "7799"))
TOKEN_FILE = os.getenv(
    "NAS_GATEWAY_TOKEN_FILE",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "nas_gateway.token"),
)
MAX_BYTES = int(os.getenv("NAS_GATEWAY_MAX_BYTES", str(128 * 1024 * 1024)))

LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)
_formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
_stream_handler = logging.StreamHandler() if sys.stderr is not None else None
if _stream_handler is not None:
    _stream_handler.setFormatter(_formatter)
_log_file = os.path.join(LOG_DIR, "nas_gateway.log")
try:
    _file_handler = RotatingFileHandler(
        _log_file,
        maxBytes=10 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    _file_handler.setFormatter(_formatter)
except OSError:
    _file_handler = None
logging.basicConfig(level=logging.INFO, handlers=[h for h in (_stream_handler, _file_handler) if h])
logger = logging.getLogger("nas_gateway")


def _load_token():
    os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
    if os.path.exists(TOKEN_FILE):
        token = open(TOKEN_FILE, "r", encoding="ascii").read().strip()
        if token:
            return token
    token = secrets.token_hex(32)
    with open(TOKEN_FILE, "w", encoding="ascii", newline="\n") as handle:
        handle.write(token + "\n")
    try:
        os.chmod(TOKEN_FILE, 0o600)
    except OSError:
        pass
    return token


TOKEN = _load_token()
PATH_LOCK = threading.Lock()


def _safe_path(relative):
    relative = str(relative or "").replace("\\", "/").strip("/")
    if not relative or "\x00" in relative:
        raise ValueError("missing path")
    full = os.path.abspath(os.path.join(ROOT, relative.replace("/", os.sep)))
    root = os.path.abspath(ROOT)
    if os.path.commonpath([root, full]) != root:
        raise ValueError("invalid path")
    return full


class FileHandler(BaseHTTPRequestHandler):
    server_version = "LingXingNasGateway/1.0"

    def log_message(self, fmt, *args):
        logger.info("%s - %s", self.address_string(), fmt % args)

    def _json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self):
        provided = (self.headers.get("X-NAS-Token") or "").strip()
        if not provided or not hmac.compare_digest(provided, TOKEN):
            self._json(401, {"success": False, "message": "unauthorized"})
            return False
        return True

    def _path_from_request(self):
        parsed = urllib.parse.urlsplit(self.path)
        relative = (urllib.parse.parse_qs(parsed.query).get("path") or [""])[0]
        return relative, _safe_path(relative)

    def do_GET(self):
        if not self._authorized():
            return
        if self.path == "/health":
            self._json(200, {"ok": True, "root": ROOT})
            return
        try:
            relative, full = self._path_from_request()
            if not os.path.isfile(full):
                self._json(404, {"success": False, "message": "not_found"})
                return
            size = os.path.getsize(full)
            self.send_response(200)
            self.send_header("Content-Type", "application/gzip")
            self.send_header("Content-Length", str(size))
            self.end_headers()
            with open(full, "rb") as handle:
                while True:
                    chunk = handle.read(1024 * 1024)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
        except Exception as exc:
            logger.exception("GET failed")
            self._json(500, {"success": False, "message": str(exc)})

    def do_HEAD(self):
        if not self._authorized():
            return
        try:
            _, full = self._path_from_request()
            if not os.path.isfile(full):
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Length", str(os.path.getsize(full)))
            self.end_headers()
        except Exception:
            self.send_response(400)
            self.end_headers()

    def do_PUT(self):
        if not self._authorized():
            return
        temp_path = ""
        try:
            relative, full = self._path_from_request()
            length = int(self.headers.get("Content-Length") or "-1")
            if length < 0 or length > MAX_BYTES:
                raise ValueError("invalid content length")
            remaining = length
            chunks = []
            while remaining:
                chunk = self.rfile.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise IOError("request body ended early")
                chunks.append(chunk)
                remaining -= len(chunk)
            payload = b"".join(chunks)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            temp_path = f"{full}.tmp-{uuid.uuid4().hex}"
            with PATH_LOCK:
                with open(temp_path, "wb") as handle:
                    handle.write(payload)
                    handle.flush()
                    try:
                        os.fsync(handle.fileno())
                    except OSError:
                        pass
                os.replace(temp_path, full)
                temp_path = ""
            self._json(200, {
                "success": True,
                "path": relative,
                "size": len(payload),
            })
        except Exception as exc:
            logger.exception("PUT failed")
            self._json(500, {"success": False, "message": str(exc)})
        finally:
            if temp_path:
                try:
                    os.unlink(temp_path)
                except OSError:
                    pass

    def do_DELETE(self):
        if not self._authorized():
            return
        try:
            _, full = self._path_from_request()
            with PATH_LOCK:
                if os.path.isfile(full):
                    os.unlink(full)
            self._json(200, {"success": True})
        except Exception as exc:
            logger.exception("DELETE failed")
            self._json(500, {"success": False, "message": str(exc)})


def main():
    logger.info("Starting NAS gateway root=%s listen=%s:%s", ROOT, HOST, PORT)
    server = ThreadingHTTPServer((HOST, PORT), FileHandler)
    server.daemon_threads = True
    server.serve_forever()


if __name__ == "__main__":
    main()
