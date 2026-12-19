"""SQLite storage, migration and validation for the local competition directory."""
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

from skills import EXAMPLES, EXPLORE, LEVELS
from benefits import example_benefits
import catalogue_seed

BEIJING = timezone(timedelta(hours=8))

ROOT = Path(__file__).resolve().parent
MODELING_INFO = dict(name="全国大学生数学建模竞赛", abbr="CUMCM", edition="2026 高教社杯",
                    status="往届资料", organizer="中国工业与应用数学学会", groups="本科组、高职高专组",
                    format="同校 1–3 人 / 队")
FIELDS = dict(name="赛事名称", abbr="简称", edition="年份或届次", status="赛事状态",
              intro="一句话介绍", task="比赛内容", audience="参赛对象和组别", registration="报名办法",
              organizer="主办单位", groups="竞赛组别", format="参赛形式", benefits="保研与综测细则",
              school_signup="本校报名时间", school_award="本校奖学金认定")
COLUMNS = ", ".join(FIELDS)
VALUES = ", ".join(":" + key for key in FIELDS)
ASSIGNMENTS = ", ".join(key + "=:" + key for key in FIELDS)
SCHEMA = [
    f"CREATE TABLE competitions (id INTEGER PRIMARY KEY, revision INTEGER NOT NULL, layout TEXT NOT NULL, {', '.join(key + ' TEXT NOT NULL' for key in FIELDS)})",
    """CREATE TABLE milestones (event_id INTEGER NOT NULL REFERENCES competitions(id), position INTEGER NOT NULL,
       label TEXT NOT NULL, at TEXT NOT NULL, note TEXT NOT NULL, PRIMARY KEY(event_id, position))""",
    """CREATE TABLE resources (event_id INTEGER NOT NULL REFERENCES competitions(id), kind TEXT NOT NULL,
       position INTEGER NOT NULL, name TEXT NOT NULL, url TEXT NOT NULL, role TEXT NOT NULL, PRIMARY KEY(event_id, kind, position))""",
    """CREATE TABLE IF NOT EXISTS administrator (id INTEGER PRIMARY KEY CHECK (id=1), salt BLOB NOT NULL, digest BLOB NOT NULL)""",
]


class Conflict(Exception):
    pass


def detail_template():
    html = (ROOT / "detail.html").read_text(encoding="utf-8")
    return ET.fromstring(html.split("\n", 1)[1])


def initial_event():
    page = detail_template()
    data = {el.get("data-field"): el.text or "" for el in page.findall(".//*[@data-field]")}
    data["dates"] = [
        {"label": row.findtext("h3"), "at": row.find("time").get("datetime")[:16], "note": row.findtext("p")}
        for row in page.findall(".//ol[@class='timeline']/li")
    ]
    data["official"] = [
        {"name": link.findtext("span").strip(), "url": link.get("href")}
        for link in page.findall(".//section[@id='sources']/a")
    ]
    data["school"] = []
    data["benefits"] = example_benefits("modeling")
    data["school_signup"] = data["school_award"] = "待补充"
    data.update(MODELING_INFO)
    return data



def store_requirements(db, event_id, requirements):
    db.execute("""INSERT INTO competition_requirements(event_id, config) VALUES (?,?)
                  ON CONFLICT(event_id) DO UPDATE SET config=excluded.config""",
               (event_id, json.dumps(requirements, ensure_ascii=False)))


def seed_catalogue(db):
    db.execute("CREATE TABLE IF NOT EXISTS catalogue_updates (name TEXT PRIMARY KEY)")
    key = "2026-cross-disciplinary"
    if db.execute("SELECT 1 FROM catalogue_updates WHERE name=?", (key,)).fetchone():
        update = db.execute("INSERT OR IGNORE INTO catalogue_updates VALUES ('personal-score-labels')")
        if update.rowcount:
            catalogue_seed.update_personal_scores(db)
        return
    for item in catalogue_seed.entries():
        exists = db.execute("SELECT 1 FROM competitions WHERE name=? AND edition=?",
                            (item["name"], item["edition"])).fetchone()
        if not exists:
            insert_event(db, validate(item, creating=True))
    db.execute("INSERT INTO catalogue_updates VALUES (?), ('personal-score-labels')", (key,))


def initialize_features(db):
    db.execute("""CREATE TABLE IF NOT EXISTS prep_plans (
        id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES competitions(id),
        request_id TEXT NOT NULL UNIQUE, content TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS prep_previous (
        plan_id INTEGER PRIMARY KEY REFERENCES prep_plans(id) ON DELETE CASCADE,
        content TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS practice_questions (
        id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES competitions(id),
        plan_id INTEGER REFERENCES prep_plans(id), task_id INTEGER, request_id TEXT NOT NULL UNIQUE,
        title TEXT NOT NULL, created TEXT NOT NULL, content TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS practice_attempts (
        id INTEGER PRIMARY KEY, question_id INTEGER NOT NULL REFERENCES practice_questions(id),
        request_id TEXT NOT NULL, answer TEXT NOT NULL, review TEXT NOT NULL, created TEXT NOT NULL,
        UNIQUE(question_id, request_id))""")
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='competition_requirements'").fetchone():
        return
    db.execute("""CREATE TABLE competition_requirements (
        event_id INTEGER PRIMARY KEY REFERENCES competitions(id) ON DELETE CASCADE, config TEXT NOT NULL)""")
    for event_id, layout in db.execute("SELECT id, layout FROM competitions"):
        if layout in EXAMPLES:
            store_requirements(db, event_id, EXAMPLES[layout])


def read_children(db, event_id):
    dates = [dict(r) for r in db.execute(
        "SELECT label,at,note FROM milestones WHERE event_id=? ORDER BY position", (event_id,))]
    row = db.execute("SELECT config FROM competition_requirements WHERE event_id=?", (event_id,)).fetchone()
    requirements = json.loads(row[0]) if row else dict(directions=[], skills=[], majors="", hours=None)
    children = {"dates": dates, "requirements": requirements}
    for kind in ("official", "school"):
        children[kind] = [dict(r) for r in db.execute(
            "SELECT name,url,role FROM resources WHERE event_id=? AND kind=? ORDER BY position", (event_id, kind))]
    return children


def write_children(db, event_id, data):
    if "requirements" in data:
        store_requirements(db, event_id, data["requirements"])
    db.execute("DELETE FROM milestones WHERE event_id=?", (event_id,))
    db.executemany("INSERT INTO milestones VALUES (?,?,?,?,?)", [
        (event_id, i, row["label"], row["at"], row["note"]) for i, row in enumerate(data["dates"])
    ])
    db.execute("DELETE FROM resources WHERE event_id=?", (event_id,))
    db.executemany("INSERT INTO resources VALUES (?,?,?,?,?,?)", [
        (event_id, kind, i, row["name"], row["url"], row.get("role",""))
        for kind in ("official", "school") for i, row in enumerate(data[kind])
    ])


def insert_event(db, data, layout="general", revision=1):
    event_id = db.execute(f"INSERT INTO competitions (revision,layout,{COLUMNS}) VALUES (:revision,:layout,{VALUES})",
                          {**data, "layout": layout, "revision": revision}).lastrowid
    write_children(db, event_id, data)
    return event_id


def backup_database(path):
    folder = path.parent / "backups"
    folder.mkdir(exist_ok=True)
    target = folder / f"{path.stem}-before-multi-{datetime.now():%Y%m%d-%H%M%S-%f}.sqlite3"
    with closing(sqlite3.connect(path)) as source, closing(sqlite3.connect(target)) as copy:
        source.backup(copy)
        if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("备份未通过完整性检查。")
    return target


def initialize(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 2:
            initialize_features(db)
            seed_catalogue(db)
            return
        if version != 0:
            raise RuntimeError("数据库版本不兼容。")
        legacy = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='event'").fetchone()
        if legacy:
            # The reserved write lock keeps the backup and migration on the same snapshot.
            backup = backup_database(path)
            data = dict(db.execute("SELECT * FROM event WHERE id=1").fetchone())
            data.update(MODELING_INFO)
            data.setdefault("registration", initial_event()["registration"])
            data["dates"] = [dict(r) for r in db.execute("SELECT label,at,note FROM milestone ORDER BY position")]
            for kind in ("official", "school"):
                data[kind] = [dict(r) for r in db.execute("SELECT name,url FROM resource WHERE kind=? ORDER BY position", (kind,))]
        else:
            data = initial_event()
        for stmt in SCHEMA:
            db.execute(stmt)
        for link, role in zip(data["official"], ("notice", "schedule", "paper", "problems")):
            link["role"] = role
        insert_event(db, data, "modeling", data.get("revision", 1))
        exam = json.loads((ROOT / "cmc.json").read_text(encoding="utf-8"))
        if not exam.get("benefits"):
            exam["benefits"] = example_benefits("exam")
        insert_event(db, exam, "exam")
        if legacy:
            for table in ("milestone", "resource", "event"):
                db.execute(f"DROP TABLE {table}")
        initialize_features(db)
        seed_catalogue(db)
        db.execute("PRAGMA user_version=2")
        return backup if legacy else None


def availability(event, now):
    """Stored dates are Beijing local time. A date without a clock includes the whole day."""
    closed = bool(re.search(r"往届|已结束|已截止|已过期|已完赛|已关闭|已停办", event["status"]))
    cutoff = ""
    for row in event["dates"]:
        if not row["at"] or not re.search("报名|报送|注册", row["label"]):
            continue
        if not re.search("截止|期限|结束|最晚", row["label"]):
            continue
        raw = row["at"]
        if not cutoff or raw < cutoff:
            cutoff = raw
        end = datetime.fromisoformat(raw)
        if len(raw) == 10:
            end += timedelta(days=1)
        closed |= now >= end
    return {"closed": closed, "cutoff": cutoff.replace("T", " "),
            "status": "报名已截止 · 备战下一届" if closed else (event["status"] or "报名安排待公布")}


def public_event(event, now=None):
    """Keep the administrator's label intact while expiring open registrations."""
    if event["status"].endswith("报名中"):
        now = now or datetime.now(BEIJING).replace(tzinfo=None)
        if availability(event, now)["closed"]:
            return {**event, "status": event["status"][:-3] + "报名已截止"}
    return event


def withdrawn_ids(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='withdrawn_events'").fetchone():
        return set()
    return {r[0] for r in db.execute("SELECT event_id FROM withdrawn_events")}


def summaries(db, query=""):
    db.row_factory = sqlite3.Row
    query = query.strip().lower()
    aliases = {"NECCS": "大英赛", "国创赛": "互联网+", "LQB": "蓝桥杯全国软件和信息技术专业人才大赛"}
    rows = []
    hidden = withdrawn_ids(db)
    for r in db.execute("SELECT id,name,abbr,edition,status,intro,layout FROM competitions ORDER BY id"):
        if r["id"] in hidden:
            continue
        if not any(query in s.lower() for s in (r["name"], r["abbr"], aliases.get(r["abbr"], ""))):
            continue
        item = dict(r)
        if item["status"].endswith("报名中"):
            item["dates"] = db.execute("SELECT label,at FROM milestones WHERE event_id=?", (item["id"],))
            item = public_event(item)
            del item["dates"]
        rows.append(item)
    return rows


def read_event(db, event_id):
    db.row_factory = sqlite3.Row
    db.execute("BEGIN")
    if event_id in withdrawn_ids(db):
        raise KeyError(event_id)
    row = db.execute("SELECT * FROM competitions WHERE id=?", (event_id,)).fetchone()
    if row is None:
        raise KeyError(event_id)
    return {**dict(row), **read_children(db, event_id)}


def save_event(db, event_id, data):
    updated = db.execute(f"""UPDATE competitions SET revision=revision+1, {ASSIGNMENTS}
        WHERE id=:id AND revision=:revision""", {**data, "id": event_id})
    if not updated.rowcount:
        if not db.execute("SELECT 1 FROM competitions WHERE id=?", (event_id,)).fetchone():
            raise KeyError(event_id)
        raise Conflict("此赛事已在另一页保存。请复制修改，再刷新此页。")
    write_children(db, event_id, data)
    return data["revision"] + 1


def text_field(row, key, title, max_length, required=True):
    value = row.get(key) if isinstance(row, dict) else None
    if not isinstance(value, str):
        raise ValueError(f"请检查“{title}”的内容。")
    value = value.strip()
    if required and not value:
        raise ValueError(f"请填写“{title}”。")
    if len(value) > max_length or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", value):
        raise ValueError(f"“{title}”含有无效字符或超过 {max_length} 字。")
    return value


def validate_requirements(raw):
    if not isinstance(raw, dict):
        raise ValueError("请检查智能选赛建议。")
    areas, skills = raw.get("directions"), raw.get("skills")
    if not isinstance(areas, list) or len(areas) > 12 or not isinstance(skills, list) or len(skills) > 30:
        raise ValueError("每场赛事最多填写 12 个方向、30 项能力。")
    areas = [text_field({"area": area}, "area", "赛事方向", 40) for area in areas]
    if EXPLORE in areas or len(set(areas)) != len(areas):
        raise ValueError("请检查赛事方向，避免重复或使用探索选项。")
    levels = {}
    for item in skills:
        name = text_field(item, "name", "核心能力", 40)
        if name in levels or item.get("level") not in LEVELS:
            raise ValueError("请检查核心能力是否重复，并选择建议水平。")
        levels[name] = item["level"]
    if levels and not areas:
        raise ValueError("请为核心能力添加所属方向，便于学生自评。")
    hours = raw.get("hours")
    if hours is not None and (type(hours) not in (int, float) or not 0 < hours <= 168 or hours * 2 % 1):
        raise ValueError("建议每周备赛时间请填写 0.5 至 168 小时，以半小时为单位。")
    return {"directions": areas, "skills": [{"name": k, "level": v} for k, v in levels.items()],
            "majors": text_field(raw, "majors", "适合的专业", 200, False), "hours": hours}


def validate(data, creating=False):
    if not isinstance(data, dict) or (not creating and type(data.get("revision")) is not int):
        raise ValueError("表单或版本号无效，请重新打开管理页。")
    required = {"name", "edition", "status", "intro"}
    short = {"name", "abbr", "edition", "status", "organizer", "groups", "format"}
    clean = {key: text_field(data, key, label, 200 if key in short else 8000, key in required)
             for key, label in FIELDS.items()}
    clean["revision"] = data.get("revision", 1)
    if not isinstance(data.get("dates"), list) or len(data["dates"]) > 100:
        raise ValueError("赛程节点最多 100 个。")
    clean["dates"] = []
    for row in data["dates"]:
        label = text_field(row, "label", "节点名称", 80)
        at = text_field(row, "at", label, 16, False)
        if at:
            try:
                parsed = date.fromisoformat(at).isoformat() if len(at) == 10 else datetime.fromisoformat(at).isoformat(timespec="minutes")
                if parsed != at:
                    raise ValueError
            except ValueError:
                raise ValueError(f"请核对“{label}”的日期或时间。") from None
        clean["dates"].append({"label": label, "at": at, "note": text_field(row, "note", "节点说明", 1000, False)})
    for kind, title in (("official", "官方资料"), ("school", "学校通知")):
        rows = data.get(kind)
        if not isinstance(rows, list) or len(rows) > 50:
            raise ValueError(f"请检查{title}的条目数量。")
        clean[kind] = []
        for row in rows:
            name = text_field(row, "name", f"{title}名称", 200)
            url = text_field(row, "url", f"{name}的网址", 4000)
            try:
                parts = urlsplit(url)
                valid = parts.scheme in ("https", "http") and parts.hostname and not parts.username and not parts.password
                _ = parts.port
            except ValueError:
                valid = False
            if not valid or any(ch.isspace() for ch in url) or "\\" in url:
                raise ValueError(f"“{name}”需要完整的 http 或 https 网址。")
            role = row.get("role", "") if kind == "official" else ""
            if role not in ("", "notice", "schedule", "paper", "problems") or (role and any(item["role"] == role for item in clean[kind])):
                raise ValueError("官方资料的用途重复或无效。")
            clean[kind].append({"name": name, "url": url, "role": role})
    if "requirements" in data:
        clean["requirements"] = validate_requirements(data["requirements"])
    return clean
