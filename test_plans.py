"""Isolated tests for the web planner. No API key or live service required."""
from contextlib import closing
from copy import deepcopy
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from competition_qa import QAError
from event import initialize
from plans import check_in, generate, get_plan, library, schedule_from, validated_content
from test_selection import PROFILE


def response(prompt, content, desktop, tokens, timeout):
    return dict(strategy="兼顾强项和基础", weeks=[
        dict(focus="训练", output="练习记录", tasks=[
            dict(action="做三道题", check="写出推导", minutes=90),
            dict(action="整理错题", check="列出易错点", minutes=30)])
        for slot in content["schedule"]])


class PlannerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.sqlite3"
        initialize(self.path)
        self.data = dict(eventId=1, start="2028-02-27", hours=[2, 0.5], notes="考试周", profile=PROFILE,
                         requestId="1" * 32)

    def tick(self, p, task, done=True):
        with closing(sqlite3.connect(self.path)) as db:
            return check_in(db, p["id"], dict(week=0, task=task, done=done))

    def test_schedule(self):
        slots = schedule_from(self.data)
        self.assertEqual(slots[0]["end"], "2028-03-04")
        self.assertEqual(slots[1]["start"], "2028-03-05")
        self.assertEqual(slots[1]["budgetMinutes"], 30)
        for bad in ([], [True], [0], [-1], [2.25], [169], [1]*13, "2"):
            with self.assertRaises(ValueError):
                schedule_from(dict(self.data, hours=bad))

    @patch("plans.complete_json", side_effect=response)
    def test_profile_and_latest_event(self, model):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE competitions SET task='刚更新的任务' WHERE id=1")
        p = generate(self.path, self.data)
        content = model.call_args.args[1]
        self.assertEqual(content["event"]["task"], "刚更新的任务")
        self.assertEqual(content["profile"]["能力自评"], PROFILE["abilities"])
        self.assertEqual(content["profile"]["专业"], PROFILE["major"])
        self.assertNotIn("每周可用小时", content["profile"])
        self.assertEqual(content["notes"], "考试周")
        for w in p["weeks"]:
            self.assertLessEqual(sum(t["minutes"] for t in w["tasks"]), w["budgetMinutes"])
        self.assertTrue(all(not t["done"] for w in p["weeks"] for t in w["tasks"]))

    @patch("plans.complete_json", side_effect=response)
    def test_restart_retry_and_undo(self, model):
        p = generate(self.path, self.data)
        self.tick(p, 0)
        self.tick(p, 0)
        initialize(self.path)
        self.assertTrue(generate(self.path, self.data)["weeks"][0]["tasks"][0]["done"])
        model.assert_called_once()
        self.assertEqual(library(self.path)["plans"][0]["done"], 1)
        self.tick(p, 0, False)
        self.assertEqual(library(self.path)["plans"][0]["done"], 0)

    @patch("plans.complete_json", side_effect=response)
    def test_independent_plans(self, model):
        p = generate(self.path, self.data)
        q = generate(self.path, dict(self.data, requestId="2"*32, eventId=2, profile=None))
        self.tick(p, 0)
        self.tick(p, 1)
        self.assertNotEqual(p["eventId"], q["eventId"])
        self.assertEqual([r["done"] for r in library(self.path)["plans"]], [0,2])
        for task, done in [(-1, True), (False, True), (2, True), (0, 1), (1, "true")]:
            with self.assertRaises(ValueError):
                self.tick(q, task, done)
        with closing(sqlite3.connect(self.path)) as db:
            with self.assertRaises(QAError):
                get_plan(db, 1000)

    @patch("plans.complete_json")
    def test_bad_requests(self, model):
        for edits in (dict(eventId=True), dict(eventId=300), dict(start="2026-02-29"),
                      dict(start="9999-12-31"), dict(profile={}), dict(requestId="x"), dict(notes="x"*401)):
            with self.assertRaises(ValueError):
                generate(self.path, dict(self.data, **edits))
        model.assert_not_called()

    @patch("plans.complete_json")
    def test_no_partial_plan(self, model):
        slots = schedule_from(self.data)
        good = response("", dict(schedule=slots), False, 0, 0)
        for tasks in ([], [None], [dict(action="做题", check="完成", minutes=False)],
                      [dict(action="https://example.org", check="完成", minutes=20)]):
            bad = deepcopy(good)
            bad["weeks"][0]["tasks"] = tasks
            with self.assertRaises(QAError):
                validated_content(bad, slots)
        for val in (None, {}, dict(strategy="训练", weeks=good["weeks"][:1])):
            model.return_value = val
            with self.assertRaises(QAError):
                generate(self.path, self.data)
        model.side_effect = QAError(503, "未配置密钥")
        with self.assertRaises(QAError):
            generate(self.path, self.data)
        self.assertEqual(library(self.path)["plans"], [])

    def test_upgrade(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DROP TABLE prep_plans")
            before = list(db.iterdump())
        initialize(self.path)
        initialize(self.path)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(before, [s for s in db.iterdump() if not s.startswith("CREATE TABLE prep_plans")])
            self.assertEqual(db.execute("SELECT count(*) FROM prep_plans").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
