"""Desktop-only secret storage. No plaintext files, database columns or key readback API."""
import os
from pathlib import Path
import tempfile

APP_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ContestAssistant"
KEY_PATH = APP_DIR / "deepseek.dpapi"


class KeyStorageError(Exception):
    pass


def local_key():
    try:
        data = KEY_PATH.read_bytes()
    except FileNotFoundError:
        return ""
    except OSError:
        raise KeyStorageError from None
    try:
        import win32crypt
        return win32crypt.CryptUnprotectData(data, None, None, None, 1)[1].decode("ascii")
    except Exception:
        raise KeyStorageError from None


def environment_key():
    return os.environ.get("DEEPSEEK_API_KEY", "").strip()


def status():
    try:
        local = "saved" if local_key() else "empty"
    except KeyStorageError:
        local = "unreadable"
    return {"local": local, "environment": bool(environment_key())}


def update(payload):
    if payload == {"clear": True}:
        try:
            KEY_PATH.unlink(missing_ok=True)
        except OSError:
            raise KeyStorageError from None
        return status()
    key = payload.get("key")
    if not isinstance(key, str) or not 12 <= len(key.strip()) <= 512 or not all(
            33 <= ord(c) <= 126 for c in key.strip()):
        raise ValueError("请粘贴完整的 API 密钥，检查是否含有空格或换行。")
    temp = None
    try:
        import win32crypt
        # CRYPTPROTECT_UI_FORBIDDEN, without CRYPTPROTECT_LOCAL_MACHINE.
        encrypted = win32crypt.CryptProtectData(key.strip().encode("ascii"), "ContestAssistant",
                                                None, None, None, 1)
        APP_DIR.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=APP_DIR, delete=False) as file:
            temp = Path(file.name)
            file.write(encrypted)
        temp.replace(KEY_PATH)
    except Exception:
        if temp:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass
        raise KeyStorageError from None
    return status()
