"""Windowed Windows entry point. A fresh per-window loopback service exits with the UI."""
from contextlib import closing
from datetime import datetime
import ctypes
import sqlite3
import threading
import traceback

from key_store import APP_DIR

TITLE = "大学生智能选赛与备赛助手"


def prepare_database(db):
    """Back up an existing desktop profile once, before its first v2 upgrade."""
    if db.is_file():
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as source:
            if not source.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='practice_questions'").fetchone():
                folder = db.parent / "backups"
                folder.mkdir(exist_ok=True)
                target = folder / f"guide-before-v2-{datetime.now():%Y%m%d-%H%M%S-%f}.sqlite3"
                with closing(sqlite3.connect(target)) as backup:
                    source.backup(backup)
                    if backup.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise RuntimeError("桌面数据备份未通过完整性检查。")
    from event import initialize
    initialize(db)


def main():
    import webview
    from server import LocalServer

    db = APP_DIR / "data" / "guide.sqlite3"
    prepare_database(db)
    with LocalServer(0, db, desktop=True) as service:
        worker = threading.Thread(target=service.serve_forever, args=(0.1,), daemon=True)
        worker.start()
        service.sync.start()
        try:
            url = f"http://127.0.0.1:{service.server_port}/start/{service.launch_code}"
            webview.create_window(TITLE, url, width=1160, height=800, min_size=(760, 540),
                                  background_color="#FFFCF3", text_select=True)
            webview.start(gui="edgechromium", private_mode=True)
        finally:
            service.sync.stop.set()
            service.shutdown()
            worker.join()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Never write request bodies, URLs, keys or database content to logs.
        try:
            APP_DIR.mkdir(parents=True, exist_ok=True)
            (APP_DIR / "startup.log").write_text(
                "".join(traceback.format_tb(error.__traceback__)) + type(error).__name__, encoding="utf-8")
        except OSError:
            pass
        ctypes.windll.user32.MessageBoxW(None, "启动失败，请确认已安装 Microsoft Edge WebView2，"
            "并检查本机数据目录是否可写。\n" + str(APP_DIR) + "\n" + type(error).__name__, TITLE, 16)
