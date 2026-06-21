import json
import os
import re
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import db

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


def json_response(handler, data, status=200):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def read_body(handler):
    length = int(handler.headers.get("Content-Length", 0))
    if length == 0:
        return {}
    raw = handler.rfile.read(length)
    return json.loads(raw.decode("utf-8"))


class Handler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):
        pass

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/" or path == "/index.html":
            self._serve_file("/index.html")
            return

        if path.startswith("/api/"):
            self._handle_api_get(path, qs)
            return

        self._serve_file(path)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/"):
            self._handle_api_post(path)
        else:
            json_response(self, {"error": "Not Found"}, 404)

    def do_PUT(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/"):
            self._handle_api_put(path)
        else:
            json_response(self, {"error": "Not Found"}, 404)

    def do_DELETE(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/"):
            self._handle_api_delete(path)
        else:
            json_response(self, {"error": "Not Found"}, 404)

    def _serve_file(self, path):
        if path == "/":
            path = "/index.html"
        filepath = os.path.join(STATIC_DIR, path.lstrip("/"))
        if not os.path.isfile(filepath):
            json_response(self, {"error": "Not Found"}, 404)
            return
        ext = os.path.splitext(filepath)[1]
        content_type = MIME_TYPES.get(ext, "application/octet-stream")
        with open(filepath, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _handle_api_get(self, path, qs):
        if path == "/api/members":
            data = db.list_members()
            json_response(self, data)
        elif path == "/api/trainings":
            page = int(qs.get("page", ["1"])[0])
            data = db.list_trainings(page=page)
            json_response(self, data)
        elif path == "/api/trainings/attendance":
            tid = int(qs.get("training_id", ["0"])[0])
            data = db.get_training_attendance(tid)
            json_response(self, data)
        elif path == "/api/stats/member":
            mid = int(qs.get("member_id", ["0"])[0])
            year = int(qs.get("year", ["2026"])[0])
            month = int(qs.get("month", ["1"])[0])
            data = db.member_monthly_stats(mid, year, month)
            json_response(self, data)
        elif path == "/api/stats/position":
            year = int(qs.get("year", ["2026"])[0])
            month = int(qs.get("month", ["1"])[0])
            data = db.position_monthly_stats(year, month)
            json_response(self, data)
        else:
            json_response(self, {"error": "Not Found"}, 404)

    def _handle_api_post(self, path):
        body = read_body(self)
        try:
            if path == "/api/members":
                nid = db.add_member(
                    body.get("nickname", ""),
                    body.get("phone", ""),
                    body.get("position", "划手"),
                    body.get("status", "在队"),
                )
                json_response(self, {"id": nid})
            elif path == "/api/trainings":
                tid = db.add_training(
                    body.get("train_date", ""),
                    body.get("time_slot", "早训"),
                    body.get("duration_min", 60),
                    body.get("location", ""),
                )
                json_response(self, {"id": tid})
            elif path == "/api/attendance/checkin":
                result = db.checkin(
                    body.get("member_id"),
                    body.get("training_id"),
                )
                json_response(self, result, 200 if result["ok"] else 400)
            elif path == "/api/attendance/cancel":
                db.cancel_checkin(body.get("member_id"), body.get("training_id"))
                json_response(self, {"ok": True})
            else:
                json_response(self, {"error": "Not Found"}, 404)
        except ValueError as e:
            json_response(self, {"ok": False, "msg": str(e)}, 400)

    def _handle_api_put(self, path):
        body = read_body(self)
        try:
            m = re.match(r"^/api/members/(\d+)$", path)
            if m:
                mid = int(m.group(1))
                db.update_member(
                    mid,
                    body.get("nickname", ""),
                    body.get("phone", ""),
                    body.get("position", "划手"),
                    body.get("status", "在队"),
                )
                json_response(self, {"ok": True})
                return
            m = re.match(r"^/api/trainings/(\d+)$", path)
            if m:
                tid = int(m.group(1))
                db.update_training(
                    tid,
                    body.get("train_date", ""),
                    body.get("time_slot", "早训"),
                    body.get("duration_min", 60),
                    body.get("location", ""),
                )
                json_response(self, {"ok": True})
                return
            json_response(self, {"error": "Not Found"}, 404)
        except ValueError as e:
            json_response(self, {"ok": False, "msg": str(e)}, 400)

    def _handle_api_delete(self, path):
        m = re.match(r"^/api/members/(\d+)$", path)
        if m:
            mid = int(m.group(1))
            db.delete_member(mid)
            json_response(self, {"ok": True})
            return
        m = re.match(r"^/api/trainings/(\d+)$", path)
        if m:
            tid = int(m.group(1))
            db.delete_training(tid)
            json_response(self, {"ok": True})
            return
        json_response(self, {"error": "Not Found"}, 404)


def main():
    db.init_db()
    server = HTTPServer(("0.0.0.0", 4918), Handler)
    print("Dragon Boat Server running on http://localhost:4918")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
        print("\nServer stopped.")


if __name__ == "__main__":
    main()
