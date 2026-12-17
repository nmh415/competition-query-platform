"""Windowed Windows entry point. A fresh per-window loopback service exits with the UI."""
import ctypes
import threading
import traceback

from key_store import APP_DIR

TITLE = "大学生智能选赛与备赛助手"


def main():
    import webview
    from server import LocalServer, initialize

    db = APP_DIR / "data" / "guide.sqlite3"
    initialize(db)
    with LocalServer(0, db, desktop=True) as service:
        worker = threading.Thread(target=service.serve_forever, args=(0.1,), daemon=True)
        worker.start()
        try:
            url = f"http://127.0.0.1:{service.server_port}/start/{service.launch_code}"
            webview.create_window(TITLE, url, width=1160, height=830, min_size=(760, 540),
                                  background_color="#F8F7F1", text_select=True)
            webview.start(gui="edgechromium", private_mode=True)
        finally:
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
