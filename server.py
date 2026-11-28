import argparse
from contextlib import closing
import hashlib
import hmac
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
from pathlib import Path
import secrets
import sqlite3
from threading import Lock
import time
from urllib.parse import parse_qs, urlsplit

from event import ROOT, Conflict, initialize, insert_event, read_event, save_event, summaries, text_field, validate
from student import render_home, render_student
from competition_qa import QAError, answer


ASSETS = {"/ask.js": "text/javascript", "/style.css": "text/css", "/admin.css": "text/css", "/admin.js": "text/javascript",
          "/demand-surface.png": "image/png", "/admin": "text/html", "/admin/": "text/html"}
LOGIN_DURATION = 8 * 3600


class LocalServer(ThreadingHTTPServer):
    def __init__(self, port, database):
        super().__init__(("127.0.0.1", port), Handler)
        self.database = database
        self.sessions = {}
        self.lock = Lock()
        port = self.server_port
        self.hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        self.cookie = f"guide_admin_{port}"

    def sign_in(self):
        token = secrets.token_urlsafe(32)
        with self.lock:
            now = time.monotonic()
            self.sessions = {k: v for k, v in self.sessions.items() if v > now}
            self.sessions[token] = now + LOGIN_DURATION
        return token


class Handler(BaseHTTPRequestHandler):
    server_version = "CompetitionGuide/1"

    def reply(self, status, body, mime="application/json", cookie=None):
        if mime == "application/json":
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", mime if mime == "image/png" else mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if cookie is not None:
            age = LOGIN_DURATION if cookie else 0
            self.send_header("Set-Cookie", f"{self.server.cookie}={cookie}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}")
        self.end_headers()
        self.wfile.write(body)

    def token(self):
        cookies = SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie", ""))
        except CookieError:
            return ""
        key = self.server.cookie
        return cookies[key].value if key in cookies else ""

    def signed_in(self):
        with self.server.lock:
            return self.server.sessions.get(self.token(), 0) > time.monotonic()

    def dispatch(self):
        host = self.headers.get("Host", "")
        if host not in self.server.hosts:
            return self.reply(403, {"error": "请用本机地址打开网站。"})
        parsed = urlsplit(self.path)
        path = parsed.path
        detail = re.fullmatch(r"/events/([1-9][0-9]{0,17})/?", path)
        ask = re.fullmatch(r"/api/events/([1-9][0-9]{0,17})/ask", path)
        item = re.fullmatch(r"/api/events/([1-9][0-9]{0,17})", path)
        event_id = int(item[1]) if item else 1
        try:
            if self.command == "GET":
                if path in ASSETS:
                    filename = "admin.html" if path.rstrip("/") == "/admin" else path[1:]
                    return self.reply(200, (ROOT / filename).read_bytes(), ASSETS[path])
                with closing(sqlite3.connect(self.server.database)) as db:
                    if path in ("/", "/index.html"):
                        query = parse_qs(parsed.query).get("q", [""])[0].strip()
                        return self.reply(200, render_home(summaries(db, query), query), "text/html")
                    if detail:
                        return self.reply(200, render_student(read_event(db, int(detail[1]))), "text/html")
                    if path == "/api/session":
                        setup = not db.execute("SELECT 1 FROM administrator").fetchone()
                        return self.reply(200, {"setup": setup, "authenticated": self.signed_in()})
                    if item or path in ("/api/events", "/api/event"):
                        if not self.signed_in():
                            return self.reply(401, {"error": "请先登录管理员。"})
                        if path == "/api/events":
                            return self.reply(200, summaries(db))
                        return self.reply(200, read_event(db, event_id))
            else:
                if self.headers.get("Origin") != "http://" + host or self.headers.get_content_type() != "application/json":
                    return self.reply(403, {"error": "请从本机管理页提交。"})
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 1024 * 1024:
                    return self.reply(413, {"error": "提交内容过大或为空。"})
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ValueError("表单格式不正确。")
                if ask and self.command == "POST":
                    question = text_field(payload, "question", "问题", 600)
                    with closing(sqlite3.connect(self.server.database)) as db:
                        event = read_event(db, int(ask[1]))
                    return self.reply(200, answer(event, question))
                with closing(sqlite3.connect(self.server.database)) as db:
                    if self.command == "POST" and path in ("/api/setup", "/api/login"):
                        return self.authenticate(db, path, payload)
                    if self.command == "POST" and path == "/api/logout":
                        with self.server.lock:
                            self.server.sessions.pop(self.token(), None)
                        return self.reply(200, {"ok": True}, cookie="")
                    creating = self.command == "POST" and path == "/api/events"
                    editing = self.command == "PUT" and (item or path == "/api/event")
                    if creating or editing:
                        if not self.signed_in():
                            return self.reply(401, {"error": "登录已过期，请重新登录后再保存。"})
                        if path == "/api/event":
                            # The old single-event editor omits identity fields and resource roles.
                            previous = read_event(db, 1)
                            db.rollback()
                            for link, old in zip(payload.get("official", []), previous["official"]):
                                if isinstance(link, dict):
                                    link.setdefault("role", old["role"])
                            payload = {**previous, **payload}
                        data = validate(payload, creating)
                        with db:
                            if creating:
                                event_id = insert_event(db, data)
                                revision = 1
                            else:
                                revision = save_event(db, event_id, data)
                        return self.reply(201 if creating else 200, {"id": event_id, "revision": revision})
            return self.reply(404, {"error": "页面不存在。"})
        except QAError as error:
            self.reply(error.status, {"error": str(error)})
        except KeyError:
            self.reply(404, {"error": "没有找到这场赛事。"})
        except Conflict as error:
            self.reply(409, {"error": str(error)})
        except (ValueError, UnicodeError) as error:
            self.reply(400, {"error": str(error)})
        except sqlite3.Error:
            self.log_error("本地数据库无法完成当前请求")
            self.reply(503, {"error": "数据库暂时无法读写，请稍后重试。"})

    def authenticate(self, db, path, payload):
        password = payload.get("password")
        if not isinstance(password, str) or not 8 <= len(password) <= 128:
            raise ValueError("管理员密码长度应为 8 至 128 个字符。")
        def digest(salt):
            return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600000)
        if path == "/api/setup":
            salt = secrets.token_bytes(16)
            with db:
                created = db.execute("INSERT OR IGNORE INTO administrator VALUES (1, ?, ?)", (salt, digest(salt)))
                if not created.rowcount:
                    raise Conflict("管理员密码已经设置，请刷新后登录。")
        else:
            account = db.execute("SELECT salt, digest FROM administrator WHERE id=1").fetchone()
            if not account or not hmac.compare_digest(digest(account[0]), account[1]):
                return self.reply(401, {"error": "密码不正确，请重新输入。"})
        self.reply(200, {"ok": True}, cookie=self.server.sign_in())

    do_GET = dispatch
    do_POST = dispatch
    do_PUT = dispatch


def main():
    parser = argparse.ArgumentParser(description="本地竞赛查询平台")
    parser.add_argument("--port", type=int, default=8729)
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "guide.sqlite3")
    args = parser.parse_args()
    try:
        with LocalServer(args.port, args.db) as server:
            backup = initialize(args.db)
            if backup:
                print(f"升级前备份 {backup}", flush=True)
            url = f"http://127.0.0.1:{server.server_port}"
            print(f"学生页 {url}/\n管理页 {url}/admin\n数据库 {args.db.resolve()}\n按 Ctrl+C 停止。", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except OSError as error:
        parser.exit(1, f"启动失败，请检查端口 {args.port} 或数据库文件。{error}\n")


if __name__ == "__main__":
    main()
