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

    def test_clean_install(self):
        with closing(sqlite3.connect(self.db)) as db:
            self.assertFalse(db.execute("SELECT 1 FROM administrator").fetchone())
            self.assertEqual([record["id"] for record in summaries(db)], [1, 2, 3, 4, 5])


if __name__ == "__main__":
    unittest.main()
