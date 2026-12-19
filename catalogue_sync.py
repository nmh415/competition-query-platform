"""One-way public catalogue updates. Personal data never leaves SQLite."""
from contextlib import closing
from datetime import datetime
from http.client import HTTPException
import json
import re
import sqlite3
from threading import Event, Lock, Thread
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from benefits import save_contact
from event import ROOT, FIELDS, COLUMNS, VALUES, ASSIGNMENTS, validate, write_children, read_children

LIMIT = 4 * 1024 * 1024


def site():
    config = ROOT / "cloud_site.txt"
    return config.read_text(encoding="utf-8-sig").strip().rstrip("/") if config.exists() else ""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def download(origin):
    if not re.fullmatch(r"https://[a-z0-9][a-z0-9-]{0,61}[a-z0-9]?\.netlify\.app", origin):
        raise ValueError("请检查云端站点地址")
    req = Request(origin + "/api/catalogue", headers={"Accept":"application/json"})
    with build_opener(NoRedirect).open(req, timeout=8) as resp:
        if resp.status != 200 or resp.headers.get_content_type() != "application/json":
            raise ValueError("云端响应格式不正确")
        blob = resp.read(LIMIT + 1)
        if len(blob) > LIMIT:
            raise ValueError("赛事目录太大")
        return json.loads(blob.decode("utf-8"))


def positive(n):
    return type(n) is int and 0 < n < 2**53


def decode(data):
    if not isinstance(data, dict) or type(data.get("schema")) is not int or data.get("schema") != 1 or not positive(data.get("version")):
        raise ValueError("目录版本无效")
    items = data.get("events")
    withdrawn = data.get("withdrawn", [])
    if (not isinstance(withdrawn, list) or not all(positive(i) for i in withdrawn)
            or len(set(withdrawn)) != len(withdrawn)):
        raise ValueError("下架编号无效")
    if not isinstance(items, list) or not (items or withdrawn):
        raise ValueError("空目录")
    events = {}
    for row in items:
        if not isinstance(row, dict) or not positive(row.get("id")) or not positive(row.get("revision")):
            raise ValueError("赛事编号或版本无效")
        key = row["id"]
        layout = {1:"modeling", 2:"exam"}.get(key,"general")
        if key in events or row.get("layout") != layout or "requirements" not in row:
            raise ValueError("赛事信息不完整")
        events[key] = dict(validate(row), id=key, layout=layout)
    if set(events).intersection(withdrawn) or not set(range(1,6)).issubset(set(events).union(withdrawn)):
        raise ValueError("基础赛事缺失")
    return events


def snapshot(db, path):
    folder = path.parent / "backups"
    folder.mkdir(exist_ok=True)
    target = folder / f"guide-before-cloud-{datetime.now():%Y%m%d-%H%M%S-%f}.sqlite3"
    with closing(sqlite3.connect(target)) as dest:
        db.backup(dest)
        if dest.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise sqlite3.DatabaseError("本机备份未通过校验")


def apply(path, data):
    events = decode(data)
    version = data["version"]
    withdrawn = data.get("withdrawn", [])
    known_ids = set(events).union(withdrawn)
    with closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS cloud_catalogue (id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER, ids TEXT)")
        last = db.execute("SELECT version,ids FROM cloud_catalogue").fetchone()
        if last:
            if version < last[0] or not set(json.loads(last[1])).issubset(known_ids):
                raise ValueError("拒绝回退或不完整的目录")
            if version == last[0]:
                return False
        existing = {r["id"]:dict(r) for r in db.execute("SELECT * FROM competitions")}
        known = set(json.loads(last[1])) if last else set(range(1,6))
        if (known_ids & existing.keys()) - known:
            raise ValueError("本机赛事与新赛事编号冲突")
        if not last:
            # Read from a separate connection while this transaction holds the write reservation.
            with closing(sqlite3.connect(path)) as source:
                snapshot(source, path)
        # Explicit tombstones distinguish withdrawals from a truncated response.
        db.execute("CREATE TABLE IF NOT EXISTS withdrawn_events (event_id INTEGER PRIMARY KEY)")
        db.execute("DELETE FROM withdrawn_events")
        db.executemany("INSERT INTO withdrawn_events VALUES (?)", [(i,) for i in withdrawn])
        save_contact(db, data["email"])
        for key, row in events.items():
            before = existing.get(key)
            if not before:
                db.execute(f"INSERT INTO competitions (id,revision,layout,{COLUMNS}) VALUES (:id,:revision,:layout,{VALUES})", row)
            else:
                same = all(before[k] == row[k] for k in (*FIELDS,"layout"))
                if same and all(row[k] == v for k,v in read_children(db,key).items()):
                    continue
                # Keep local edit counters monotone for plans and in-flight AI tasks.
                db.execute(f"UPDATE competitions SET revision=revision+1,layout=:layout,{ASSIGNMENTS} WHERE id=:id",row)
            write_children(db,key,row)
        db.execute("INSERT OR REPLACE INTO cloud_catalogue VALUES(1,?,?)",(version,json.dumps(sorted(known_ids))))
    return True


class Sync:
    def __init__(self, path, origin, fetch=download):
        self.path, self.origin, self.fetch = path, origin, fetch
        self.lock = Lock()
        self.stop = Event()
        self.state = {"phase":"ready" if origin else "local", "version":0, "checked":""}
        with closing(sqlite3.connect(path)) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cloud_catalogue'").fetchone():
                row = db.execute("SELECT version FROM cloud_catalogue").fetchone()
                if row:
                    self.state["version"] = row[0]

    def status(self):
        with self.lock:
            return self.state.copy()

    def check(self):
        with self.lock:
            if not self.origin or self.state["phase"] == "busy":
                return
            self.state["phase"] = "busy"
        Thread(target=self._update, daemon=True).start()

    def _update(self):
        result = {"phase":"invalid"}
        try:
            data = self.fetch(self.origin)
            apply(self.path, data)
            result = {"phase":"ok","version":data["version"],"checked":datetime.now().strftime("%m-%d %H:%M")}
        except HTTPError as exc:
            if exc.fp is not None:
                exc.close()
            result = {"phase":"restricted" if exc.code in (401,403) else "service"}
        except (OSError,HTTPException):
            result = {"phase":"offline"}
        except sqlite3.Error:
            result = {"phase":"storage"}
        except (ValueError,KeyError,TypeError,OverflowError,RecursionError):
            pass
        finally:
            with self.lock:
                self.state.update(result)

    def start(self):
        if self.origin:
            self.check()
            Thread(target=self._periodic,daemon=True).start()

    def _periodic(self):
        while not self.stop.wait(3600):
            self.check()
