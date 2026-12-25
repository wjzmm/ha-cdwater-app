"""成都水费验证码 OCR sidecar：HTTP 包装 ddddocr，给 HA cdwater 集成调用.

POST /ocr    body=验证码图片字节 → {"text": "西木"}
GET  /health → {"status": "ok"}
"""

import hmac
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import ddddocr

PORT = 18420

_ocr = ddddocr.DdddOcr(show_ad=False, beta=True)
_lock = threading.Lock()  # onnxruntime 推理非线程安全，串行执行


class Handler(BaseHTTPRequestHandler):
    timeout = 8

    def _reply(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._reply(200, {"status": "ok"})
        else:
            self._reply(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/ocr":
            self._reply(404, {"error": "not found"})
            return
        supplied = self.headers.get("Authorization", "").encode("latin1")
        if not hmac.compare_digest(supplied, ("Bearer " + SERVICE_KEY).encode("ascii")):
            self._reply(403, {"error": "unauthorized"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if not 0 < length <= 1024 * 1024:
            self._reply(413, {"error": "invalid size"})
            return
        img = self.rfile.read(length)
        if len(img) != length or not img.startswith(b"BM"):
            self._reply(400, {"error": "invalid format"})
            return
        try:
            with _lock:
                text = _ocr.classification(img)
            self._reply(200, {"text": text})
        except Exception:  # noqa: BLE001
            self._reply(500, {"error": "image unavailable"})

    def log_message(self, fmt, *args):  # 安静模式，只记错误
        pass


if __name__ == "__main__":
    print(f"cdwater-ocr listening on :{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
