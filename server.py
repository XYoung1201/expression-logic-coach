from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from urllib.parse import unquote, urlsplit

from coach_engine import Coach


WEB_ROOT = Path(__file__).resolve().parent / "web"
MAX_PAYLOAD_BYTES = 96 * 1024
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".webmanifest": "application/manifest+json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".webp": "image/webp",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
}
CONTENT_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
    "media-src 'self' blob:; "
    "object-src 'none'; base-uri 'self'; form-action 'self'"
)


class CoachRequestHandler(BaseHTTPRequestHandler):
    server_version = "ExpressionCoach"
    sys_version = ""
    timeout = 15

    def log_message(self, format, *args):
        # Exercise text and request paths do not belong in access logs.
        pass

    def finish_response(self, status, body, content_type, cache="no-store"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy", CONTENT_POLICY)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def json_response(self, status, body):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.finish_response(status, data, CONTENT_TYPES[".json"])

    def request_path(self):
        try:
            return urlsplit(self.path).path
        except ValueError:
            return ""

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = self.request_path()
        if path == "/api/health":
            self.json_response(200, {"ok": True})
        elif path == "/api/providers":
            coach = self.server.coach
            self.json_response(200, {"providers": coach.providers(), "default": coach.default_provider()})
        elif path == "/api/training":
            self.json_response(200, self.server.coach.training())
        elif path == "/api/course":
            from course_library import get_course
            self.json_response(200, get_course())
        else:
            self.send_asset(path)

    def send_asset(self, raw_path):
        try:
            path = unquote(raw_path, errors="strict")
            segments = path.removeprefix("/").split("/")
            if path == "/":
                segments = ["index.html"]
            if (
                not path.startswith("/")
                or any(not segment or segment.startswith(".") for segment in segments)
                or "\\" in path
            ):
                raise ValueError()
            target = self.server.web_root.joinpath(*segments).resolve()
            content_type = CONTENT_TYPES.get(target.suffix.lower())
            if not target.is_relative_to(self.server.web_root) or not content_type:
                raise ValueError()
            body = target.read_bytes()
        except (OSError, RuntimeError, ValueError):
            self.json_response(404, {"error": "找不到请求的页面或资源。"})
            return

        cache = "public, max-age=3600" if target.suffix.lower() in (
            ".svg", ".webp", ".png", ".jpg", ".jpeg", ".woff2", ".ico"
        ) else "no-cache"
        self.finish_response(200, body, content_type, cache)

    def allows_coach_origin(self):
        fetch_site = self.headers.get("Sec-Fetch-Site")
        if fetch_site and fetch_site not in ("same-origin", "none"):
            return False
        origin = self.headers.get("Origin")
        if not origin or fetch_site == "same-origin":
            return True
        try:
            parsed = urlsplit(origin)
            return (
                parsed.scheme in ("http", "https")
                and parsed.netloc.lower() == self.headers.get("Host", "").lower()
            )
        except ValueError:
            return False

    def do_POST(self):
        if self.request_path() != "/api/coach":
            self.json_response(404, {"error": "找不到该接口。"})
            return
        if not self.allows_coach_origin():
            self.json_response(403, {"error": "请从本站的练习页面提交。"})
            return
        if self.headers.get_content_type() != "application/json":
            self.json_response(415, {"error": "请求须使用 application/json。"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or self.headers.get("Transfer-Encoding"):
            self.json_response(400, {"error": "缺少有效的训练请求内容。"})
            return
        if length > MAX_PAYLOAD_BYTES:
            self.json_response(413, {"error": "训练请求过长，请缩短答复后重试。"})
            return

        try:
            body = self.rfile.read(length)
        except TimeoutError:
            self.json_response(408, {"error": "接收训练内容超时，请重试。"})
            return
        if len(body) != length:
            self.json_response(400, {"error": "训练请求未完整送达。"})
            return
        try:
            data = json.loads(body.decode("utf-8"))
        except (ValueError, RecursionError):
            self.json_response(400, {"error": "训练请求须为有效的 UTF-8 JSON。"})
            return

        try:
            result = self.server.coach.run(data)
        except ValueError as exc:
            self.json_response(400, {"error": str(exc)})
            return
        self.json_response(200, result)


class QuietServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        # The default prints a traceback; request bodies (answers, a visitor's key) stay out of logs.
        print("Expression Coach: a request failed.", flush=True)


def make_server(host, port, *, web_root=WEB_ROOT, coach=None):
    web_root = Path(web_root).resolve()
    if coach is None:
        with (web_root / "catalog.json").open(encoding="utf-8") as catalog_file:
            coach = Coach(json.load(catalog_file))
    httpd = QuietServer((host, port), CoachRequestHandler)
    httpd.web_root = web_root
    httpd.coach = coach
    return httpd


if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "3000"))
    with make_server(host, port) as server:
        print(f"Expression Coach is listening on http://{host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
