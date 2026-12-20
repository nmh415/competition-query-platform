import argparse
import catalogue_sync
import key_store
import trial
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

from event import ROOT, Conflict, initialize, insert_event, public_event, read_event, save_event, summaries, text_field, validate
from benefits import contact_email, save_contact, make_benefits
from student import render_home, render_student
from competition_qa import QAError, answer
import plans
import practice
import reschedule
from selection import selection_options, recommend


CAMPUS_ASSETS = {"/home.css": "text/css", "/home.js": "text/javascript",
              "/campus.svg": "image/svg+xml", "/plane.svg": "image/svg+xml",
              "/campus.css": "text/css",
              "/stickers.svg": "image/svg+xml"}
ASSETS = {**CAMPUS_ASSETS, "/desktop_ui.js": "text/javascript", "/desktop_ui.css": "text/css",
          "/practice.js": "text/javascript", "/practice.css": "text/css",
          "/plans.js": "text/javascript", "/plans.css": "text/css",
          "/selection.js": "text/javascript", "/selection.css": "text/css", "/compass.svg": "image/svg+xml",
          "/settings.js": "text/javascript", "/app.png": "image/png", "/ask.js": "text/javascript", "/style.css": "text/css", "/admin.css": "text/css", "/admin.js": "text/javascript",
          "/demand-surface.png": "image/png", "/admin": "text/html", "/admin/": "text/html"}
LOGIN_DURATION = 8 * 3600


class LocalServer(ThreadingHTTPServer):
    def __init__(self, port, database, desktop=False):
        super().__init__(("127.0.0.1", port), Handler)
        self.database = database
        self.sync = catalogue_sync.Sync(database, catalogue_sync.site()) if desktop else None
        self.launch_code = secrets.token_urlsafe(32) if desktop else None
        self.desktop_token = secrets.token_urlsafe(32) if desktop else None
        self.window_cookie = f"window_{self.server_port}"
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
        if mime == "text/html" and self.server.desktop_token:
            shared = b'<link rel="stylesheet" href="/campus.css">' if b'class="masthead"' in body else b""
            extras = shared + (b'<link rel="stylesheet" href="/desktop_ui.css">'
                      b'<script src="/desktop_ui.js" defer></script>')
            body = body.replace('<a href="/admin">赛事管理</a>'.encode(), b"")
            body = body.replace(b"</head>", extras + b"</head>", 1)
        elif mime == "text/html" and b'class="masthead"' in body:
            # Both clients share the visual theme, with separate navigation scripts.
            extras = (b'<link rel="stylesheet" href="/campus.css">'
                      b'<script src="/campus.js" defer></script>')
            body = body.replace(b"</head>", extras + b"</head>", 1)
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
        try:
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # Changing pages can cancel background status requests mid-response.
            self.close_connection = True

    def log_request(self, *args):
        if not self.server.desktop_token:
            super().log_request(*args)

    def token(self, name=None):
        cookies = SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie", ""))
        except CookieError:
            return ""
        key = name or self.server.cookie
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
        desktop = bool(self.server.desktop_token)
        if desktop:
            with self.server.lock:
                code = self.server.launch_code
                if code and self.command == "GET" and path == "/start/" + code:
                    self.server.launch_code = None
                    self.send_response(303)
                    self.send_header("Location", "/")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Referrer-Policy", "no-referrer")
                    self.send_header("Set-Cookie", f"{self.server.window_cookie}={self.server.desktop_token}; Path=/; HttpOnly; SameSite=Strict")
                    self.end_headers()
                    return
            token = self.token(self.server.window_cookie)
            if not token.isascii() or not hmac.compare_digest(token, self.server.desktop_token):
                return self.reply(403, {"error": "请从桌面应用打开。"})
            admin_route = (path.startswith("/admin") or path in ("/api/setup", "/api/login", "/api/logout",
                    "/api/session", "/api/benefits", "/api/contact", "/api/event", "/api/events") or re.fullmatch(r"/api/events/[0-9]+",path))
            if admin_route and self.command == "GET":
                return self.reply(403, {"error":"公共赛事仅可在云端管理。"})
            if path == "/api/sync" and self.command == "GET":
                return self.reply(200, self.server.sync.status())
        detail = re.fullmatch(r"/events/([1-9][0-9]{0,17})/?", path)
        ask = re.fullmatch(r"/api/events/([1-9][0-9]{0,17})/ask", path)
        item = re.fullmatch(r"/api/events/([1-9][0-9]{0,17})", path)
        exercise = re.fullmatch(r"/api/practice/([1-9][0-9]{0,17})", path)
        adjustment = re.fullmatch(r"/api/plans/([1-9][0-9]{0,17})/(preview|restore|confirm)", path)
        plan = re.fullmatch(r"/api/plans/([1-9][0-9]{0,17})", path)
        event_id = int(item[1]) if item else 1
        try:
            if self.command == "GET":
                if path in ("/practice", "/practice/"):
                    return self.reply(200, (ROOT / "practice.html").read_bytes(), "text/html")
                if path == "/api/practice":
                    return self.reply(200, practice.library(self.server.database))
                if exercise:
                    with closing(sqlite3.connect(self.server.database)) as db:
                        return self.reply(200, practice.record(db, int(exercise[1])))
                if path in ("/plans", "/plans/"):
                    return self.reply(200, (ROOT / "plans.html").read_bytes(), "text/html")
                if path == "/api/plans":
                    return self.reply(200, plans.library(self.server.database))
                if plan:
                    with closing(sqlite3.connect(self.server.database)) as db:
                        return self.reply(200, plans.get_plan(db, int(plan[1])))
                if path in ("/select", "/select/"):
                    return self.reply(200, (ROOT / "selection.html").read_bytes(), "text/html")
                if path == "/api/selection/options":
                    return self.reply(200, selection_options(self.server.database))
                if desktop and path == "/settings":
                    return self.reply(200, (ROOT / "settings.html").read_bytes(), "text/html")
                if desktop and path == "/api/trial":
                    return self.reply(200, trial.send())
                if desktop and path == "/api/trial-mode":
                    return self.reply(200, {"preferred": trial.preferred()})
                if desktop and path == "/api/settings":
                    return self.reply(200, key_store.status())
                if not desktop and path == "/campus.js":
                    return self.reply(200, (ROOT / "campus.js").read_bytes(), "text/javascript")
                if path in ASSETS:
                    filename = "admin.html" if path.rstrip("/") == "/admin" else path[1:]
                    return self.reply(200, (ROOT / filename).read_bytes(), ASSETS[path])
                with closing(sqlite3.connect(self.server.database)) as db:
                    if path in ("/", "/index.html"):
                        query = parse_qs(parsed.query).get("q", [""])[0].strip()
                        db.execute("BEGIN")
                        page = render_home(summaries(db, query), query, desktop, contact_email(db))
                        if desktop:
                            has_version = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cloud_catalogue'").fetchone()
                            version = db.execute("SELECT version FROM cloud_catalogue").fetchone()[0] if has_version else 0
                            page = page.replace("</head>", f'<meta name="catalogue-version" content="{version}"></head>')
                        return self.reply(200, page, "text/html")
                    if detail:
                        return self.reply(200, render_student(public_event(read_event(db, int(detail[1]))), contact_email(db)), "text/html")
                    if path == "/api/session":
                        setup = not db.execute("SELECT 1 FROM administrator").fetchone()
                        return self.reply(200, {"setup": setup, "authenticated": self.signed_in()})
                    if path == "/api/contact":
                        if not self.signed_in():
                            return self.reply(401, {"error": "请先登录管理员。"})
                        return self.reply(200, {"email": contact_email(db)})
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
                if desktop and admin_route:
                    return self.reply(403, {"error":"公共赛事仅可在云端管理。"})
                if desktop and path == "/api/sync" and self.command == "POST":
                    self.server.sync.check()
                    return self.reply(200, self.server.sync.status())
                if desktop and path == "/api/trial-mode" and self.command == "POST":
                    return self.reply(200, trial.set_mode(payload))
                if desktop and path == "/api/settings" and self.command == "POST":
                    return self.reply(200, key_store.update(payload))
                if path == "/api/practice" and self.command == "POST":
                    return self.reply(201, practice.generate(self.server.database, payload, desktop))
                if exercise and self.command == "POST":
                    return self.reply(200, practice.grade(self.server.database, int(exercise[1]), payload, desktop))
                if path == "/api/plans" and self.command == "POST":
                    return self.reply(201, plans.generate(self.server.database, payload, desktop))
                if adjustment and self.command == "POST":
                    result = reschedule.handle(self.server.database, int(adjustment[1]), adjustment[2], payload, desktop)
                    return self.reply(200, result)
                if plan and self.command == "POST":
                    with closing(sqlite3.connect(self.server.database)) as db:
                        return self.reply(200, plans.edit(db, int(plan[1]), payload))
                if exercise and self.command == "PUT":
                    with closing(sqlite3.connect(self.server.database)) as db:
                        return self.reply(200, practice.remove(db, int(exercise[1]), payload))
                if plan and self.command == "PUT":
                    with closing(sqlite3.connect(self.server.database)) as db:
                        return self.reply(200, plans.check_in(db, int(plan[1]), payload))
                if path == "/api/selection" and self.command == "POST":
                    return self.reply(200, recommend(self.server.database, payload, desktop))
                if ask and self.command == "POST":
                    question = text_field(payload, "question", "问题", 600)
                    with closing(sqlite3.connect(self.server.database)) as db:
                        event = public_event(read_event(db, int(ask[1])))
                    return self.reply(200, answer(event, question, desktop))
                with closing(sqlite3.connect(self.server.database)) as db:
                    if self.command == "POST" and path in ("/api/setup", "/api/login"):
                        return self.authenticate(db, path, payload)
                    if self.command == "POST" and path == "/api/logout":
                        with self.server.lock:
                            self.server.sessions.pop(self.token(), None)
                        return self.reply(200, {"ok": True}, cookie="")
                    if self.command == "POST" and path in ("/api/contact", "/api/benefits"):
                        if not self.signed_in():
                            return self.reply(401, {"error": "请先登录管理员。"})
                        if path == "/api/benefits":
                            source_id = payload.get("eventId")
                            layout = "general"
                            if type(source_id) is int and 0 < source_id < 2**63:
                                row = db.execute("SELECT layout FROM competitions WHERE id=?", (source_id,)).fetchone()
                                if row:
                                    layout = row[0]
                            text = make_benefits(payload.get("grade"), payload.get("members"), layout=layout)
                            return self.reply(200, {"benefits": text})
                        with db:
                            save_contact(db, payload.get("email"))
                        return self.reply(200, {"email": contact_email(db)})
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
        except key_store.KeyStorageError:
            self.reply(503, {"error": "无法读写加密密钥，请在应用设置重新保存，并检查当前 Windows 账户权限。"})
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
    parser = argparse.ArgumentParser(description="大学生智能选赛与备赛助手")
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
