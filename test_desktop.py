"""Run with python -m unittest test_desktop in the desktop environment."""
from contextlib import closing
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from http.client import HTTPConnection

import competition_qa as qa
import key_store

from server import LocalServer, initialize, summaries


class DesktopTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        directory = Path(temp.name)
        self.db = directory / "guide.sqlite3"
        initialize(self.db)
        for name, value in [("APP_DIR", directory), ("KEY_PATH", directory / "test.dpapi")]:
            change = patch.object(key_store, name, value)
            change.start()
            self.addCleanup(change.stop)
        env = patch.dict("os.environ", DEEPSEEK_API_KEY="sample-environment-value")
        env.start()
        self.addCleanup(env.stop)

    def request(self, path, cookie="", data=None, origin=None):
        host = f"127.0.0.1:{self.server.server_port}"
        with closing(HTTPConnection(host, timeout=5)) as conn:
            headers = {"Cookie": cookie, "Content-Type": "application/json",
                       "Origin": origin or "http://" + host}
            conn.request("GET" if data is None else "POST", path,
                         None if data is None else (b"" if origin else json.dumps(data)), headers)
            result = conn.getresponse()
            return result.status, result.getheader("Set-Cookie"), result.read()

    def start(self, desktop=True):
        self.server = LocalServer(0, self.db, desktop=desktop)
        self.addCleanup(self.server.server_close)
        Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(self.server.shutdown)

    def test_window_authentication_and_settings(self):
        self.start()
        first = "/start/" + self.server.launch_code
        status, cookie, _ = self.request(first)
        self.assertEqual(status, 303)
        cookie = cookie.split(";")[0]
        self.assertEqual(self.request(first)[0], 403)
        self.assertEqual(self.request("/api/settings")[0], 403)
        self.assertEqual(self.request("/api/settings", cookie, {"clear": True}, "https://example.org")[0], 403)
        self.assertEqual(self.request("/api/settings", cookie, {"key": "bad"})[0], 400)
        sample = "private-test-credential"
        status, _, body = self.request("/api/settings", cookie, {"key": sample})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"local": "saved", "environment": True})
        self.assertNotIn(sample.encode(), key_store.KEY_PATH.read_bytes())
        self.assertEqual(key_store.local_key(), sample)
        key_store.KEY_PATH.write_bytes(b"broken")
        self.assertEqual(key_store.status()["local"], "unreadable")
        self.assertEqual(self.request("/api/settings", cookie, {"clear": True})[0], 200)
        self.assertFalse(key_store.KEY_PATH.exists())

    def test_website_has_no_settings_access(self):
        self.start(False)
        self.assertEqual(self.request("/api/settings")[0], 404)
        self.assertEqual(self.request("/api/settings", data={"clear": True})[0], 404)
        self.assertNotIn(b"/settings", self.request("/")[2])
        self.assertNotIn(b"desktop_ui.js", self.request("/practice")[2])

    def test_ai_failures_and_precedence(self):
        with patch.object(qa, "build_opener") as opener:
            key_store.update({"key": "sample-local-value"})
            for failure, expected in [
                (HTTPError("", 401, "", None, None), "未接受当前密钥"),
                (HTTPError("", 402, "", None, None), "余额不足"),
                (HTTPError("", 429, "", None, None), "过于频繁"),
                (TimeoutError(), "超时"), (URLError("offline"), "检查网络")
            ]:
                opener.return_value.open.side_effect = failure
                with self.assertRaisesRegex(qa.QAError, expected):
                    qa.complete({}, [], "test", True)
                request = opener.return_value.open.call_args.args[0]
                self.assertEqual(request.get_header("Authorization"), "Bearer sample-local-value")
            key_store.update({"clear": True})
            with self.assertRaises(qa.QAError):
                qa.complete({}, [], "test", True)
            self.assertEqual(opener.return_value.open.call_args.args[0].get_header("Authorization"),
                             "Bearer sample-environment-value")

    def test_desktop_pages_and_assets(self):
        self.start()
        _, cookie, _ = self.request("/start/" + self.server.launch_code)
        cookie = cookie.split(";")[0]
        for path in ("/", "/events/1", "/select", "/plans", "/practice", "/settings"):
            with self.subTest(path=path):
                status, _, body = self.request(path, cookie)
                self.assertEqual(status, 200)
                self.assertIn(b"/desktop_ui.js", body)
                self.assertIn(b"/desktop_ui.css", body)
                self.assertIn(b"/home.css" if path == "/" else b"/campus.css", body)
                self.assertNotIn(b"/campus.js", body)
                if path == "/":
                    self.assertIn(b'name="catalogue-version"', body)
                    self.assertIn(b'data-view="list"', body)
                    self.assertIn(b'href="/settings"', body)
                self.assertNotIn(b'href="/admin"',body)
        for route in ("/admin","/admin.js","/api/session","/api/events", "/api/events/1"):
            self.assertEqual(self.request(route,cookie)[0],403)
        for route in ("/api/login", "/api/setup", "/api/contact", "/api/events"):
            self.assertEqual(self.request(route,cookie,{"test":1})[0],403)
        self.assertEqual(self.request("/api/sync",cookie)[0],200)
        for path in ("/home.css", "/home.js", "/campus.css", "/plane.svg", "/stickers.svg", "/campus.svg",
                     "/practice.js", "/practice.css", "/desktop_ui.js", "/desktop_ui.css"):
            self.assertEqual(self.request(path, cookie)[0], 200)
        self.assertIn("答题评价", self.request("/settings",cookie)[2].decode())

    def test_candidate_interactions_are_served_in_desktop(self):
        self.start()
        _, cookie, _ = self.request("/start/" + self.server.launch_code)
        cookie = cookie.split(";")[0]
        for path, controls in {
            "/events/1": [b'/ask.js', b'id="registration"', b'id="benefits"'],
            "/ask.js": [b"setupEventSections();", b"event-tabs"],
            "/select": [b'id="steps"', b'id="next-step"', b'id="previous-step"'],
            "/plans": [b'id="week-list"', b'id="week-select"', b'id="single-week"'],
            "/practice": [b'prompt-pane', b'answer-pane', b'review-choices', b'id="history-dialog"'],
        }.items():
            with self.subTest(path=path):
                status, _, body = self.request(path, cookie)
                self.assertEqual(status, 200)
                for control in controls:
                    self.assertIn(control, body)

    def test_desktop_upgrade_preserves_edits(self):
        from desktop import prepare_database
        with closing(sqlite3.connect(self.db)) as db, db:
            # Simulate the older two-competition profile.
            for table in ("practice_attempts", "practice_questions", "prep_previous", "prep_plans",
                          "competition_requirements", "catalogue_updates"):
                db.execute(f"DROP TABLE {table}")
            for table in ("milestones", "resources"):
                db.execute(f"DELETE FROM {table} WHERE event_id>2")
            db.execute("DELETE FROM competitions WHERE id>2")
            db.execute("UPDATE competitions SET intro='我的赛事介绍' WHERE id=1")
            db.execute("INSERT INTO administrator VALUES (1,?,?)", (b"sample", b"sample-digest"))
            before = list(db.iterdump())
        prepare_database(self.db)
        prepare_database(self.db)
        backup, = (self.db.parent / "backups").glob("guide-before-v2-*.sqlite3")
        with closing(sqlite3.connect(backup)) as db:
            self.assertEqual(list(db.iterdump()), before)
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(len(summaries(db)), 5)
            self.assertEqual(summaries(db)[0]["intro"], "我的赛事介绍")
            self.assertEqual(db.execute("SELECT digest FROM administrator").fetchone()[0], b"sample-digest")
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())

    def test_build_covers_pages_and_resources(self):
        from server import ASSETS
        script = Path(__file__).with_name("build.ps1").read_text(encoding="utf-8")
        assets = script.split("$assets = ", 1)[1].split("$extra =", 1)[0]
        for resource in [s[1:] for s in ASSETS if "." in s and not s.startswith("/admin")] + [
                "settings.html", "cloud_site.txt", "detail.html", "home.html", "practice.html",
                "selection.html", "plans.html", "cmc.json"]:
            self.assertIn(f'"{resource}"', assets)
            self.assertTrue(Path(__file__).with_name(resource).is_file())

    def test_student_distribution(self):
        from catalogue_sync import site
        self.assertEqual(site(), "https://contest-admin.netlify.app")
        root = Path(__file__).parent
        build = (root/"build.ps1").read_text(encoding="utf-8")
        assets = build.split("$assets = ", 1)[1].split("$extra =", 1)[0]
        for ext in ("js","css","html"):
            self.assertNotIn("admin."+ext, assets)
        setup = (root/"setup.iss").read_text(encoding="utf-8")
        self.assertIn("AppId={{4110A7FC-282B-4824-834F-0DD96F3C802D}",setup)
        self.assertIn("AppVersion=3.0.0.2",setup)
        self.assertIn("ContestAssistant-3.0-rc2-Setup-x64",setup)
        self.assertIn("3.0 RC2",(root/"settings.html").read_text(encoding="utf-8"))

    def test_candidate_metadata(self):
        root = Path(__file__).parent
        build = (root / "build.ps1").read_text(encoding="utf-8")
        version = (root / "version_info.txt").read_text(encoding="utf-8")
        self.assertIn("ContestAssistant-3.0-rc2-Setup-x64.exe", build)
        self.assertIn("--version-file version_info.txt", build)
        self.assertIn("3.0 RC2", version)
        self.assertIn("filevers=(3,0,0,2)", version)
        self.assertIn("3.0 RC2", (root / "setup.iss").read_text(encoding="utf-8"))

    def test_clean_install(self):
        with closing(sqlite3.connect(self.db)) as db:
            self.assertFalse(db.execute("SELECT 1 FROM administrator").fetchone())
            self.assertEqual([record["id"] for record in summaries(db)], [1, 2, 3, 4, 5])


if __name__ == "__main__":
    unittest.main()
