"""Upgrade and cross-disciplinary recommendation regression tests."""
from contextlib import closing
from datetime import datetime
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import event
from selection import catalogue, team_note, selection_options
from student import render_student


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.sqlite3"

    def test_upgrade_preserves_custom_data_and_later_edits(self):
        with patch("event.seed_catalogue"):
            event.initialize(self.path)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE competitions SET intro='旧资料' WHERE id=1")
            custom = next(event.catalogue_seed.entries())
            custom.update(intro="手动录入的蓝桥杯")
            event.insert_event(db, event.validate(custom, True))
        event.initialize(self.path)
        with closing(sqlite3.connect(self.path)) as db, db:
            data = event.read_event(db, 4)
            data.update(name="改名后", edition="下一届")
            data["requirements"]["hours"] = 2
            event.save_event(db, 4, event.validate(data))
        event.initialize(self.path)
        rows = catalogue(self.path)
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0]["intro"], "旧资料")
        self.assertEqual(rows[2]["intro"], custom["intro"])
        self.assertEqual(rows[3]["name"], "改名后")
        self.assertEqual(rows[3]["requirements"]["hours"], 2)

    def test_personal_score_labels_and_upgrade(self):
        event.initialize(self.path)
        with closing(sqlite3.connect(self.path)) as db, db:
            for eid, score in ((3, "省级三等奖加 1.5 分"), (4, "二等奖加 2 分")):
                page = render_student(event.read_event(db, eid))
                self.assertNotIn("推免公示", page)
                self.assertIn(score, page)
                self.assertIn("往届计分明细", page)
                db.commit()
            db.execute("DELETE FROM catalogue_updates WHERE name='personal-score-labels'")
            db.execute("UPDATE competitions SET benefits=? WHERE id=3",
                       ("武理工往届参考 · A3 类个人赛。计算机与人工智能学院 2027 届推免公示中，"
                        "软件赛省级三等奖计 1.5 分。\n保研加分\n自定义条款",))
            db.execute("UPDATE competitions SET benefits='自定义说明' WHERE id=4")
        event.initialize(self.path)
        event.initialize(self.path)
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("SELECT benefits,revision FROM competitions WHERE id IN (3,4) ORDER BY id").fetchall()
            self.assertEqual(rows, [("A3 类个人赛 · 往届参考\n保研加分\n自定义条款", 2), ("自定义说明", 1)])

    def test_search_details_and_skills(self):
        event.initialize(self.path)
        opts = selection_options(self.path)
        with closing(sqlite3.connect(self.path)) as db:
            for query, ids in [("数学",[1,2]), ("蓝桥杯",[3]), ("lqb",[3]), ("大英赛",[4]),
                               ("NECCS",[4]), ("国创赛",[5]), ("互联网+",[5])]:
                self.assertEqual([r["id"] for r in event.summaries(db, query)], ids)
        for row, skill in zip(catalogue(self.path)[2:], ["代码调试", "听力理解", "用户调研"]):
            req = row["requirements"]
            self.assertIn(skill, opts["domains"][req["directions"][0]])
            self.assertIn(skill, [s["name"] for s in req["skills"]])
            with closing(sqlite3.connect(self.path)) as db:
                data = event.read_event(db, row["id"])
                page = render_student(data)
                self.assertIn(data["registration"], page)
                self.assertIn(data["dates"][1]["at"], page)
                for source in row["official"]:
                    self.assertIn(source["url"], page)

    def test_cutoffs_and_team_minimum(self):
        bridge, english, project = event.catalogue_seed.entries()
        self.assertEqual(bridge["dates"][-1]["at"], "2027-06-12")
        self.assertEqual(event.public_event(bridge, datetime(2026,12,18,13,59))["status"], "软件赛报名中")
        self.assertEqual(event.public_event(bridge, datetime(2026,12,18,14))["status"], "软件赛报名已截止")
        self.assertEqual(event.public_event(english, datetime(2027,3,16))["status"], "全国平台报名已截止")
        self.assertEqual(event.availability(project, datetime(2026,10,1))["cutoff"], "2026-09-25 12:00")
        for team, phrase in [("只想个人参赛","不能单人"), ("暂无队友","还需 2 名"),
                             ("已有 1 名队友","还需 1 名"), ("已有 2 名及以上队友","可跨校")]:
            self.assertIn(phrase, team_note(project, {"组队情况":team}))
