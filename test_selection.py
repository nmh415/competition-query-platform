"""Offline regression tests. No credentials, real student profiles or live API calls."""
from contextlib import closing
from copy import deepcopy
from datetime import datetime
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from event import initialize, initial_event, insert_event, read_event, save_event, validate
from selection import availability, profile_from, recommend, safe_url, QAError, selection_options


PROFILE = dict(year="大二", major="自动化", directions=["数学与建模"],
               abilities={"数学基础":"了解基础","编程能力":"了解基础"},
               strengths=["数据分析"], experience="第一次参赛", goals=["锻炼编程"],
               team="暂无队友", hours=3)


def sample(prompt, content, desktop, tokens=800, **kwargs):
    rows = []
    for n, e in enumerate(reversed(content["events"])):
        rows.append(dict(id=e["id"], fit="可以考虑" if n else "优先推荐", hours=2,
                         reason="练习", strength="强项", challenge="困难", teamFit="参赛形式",
                         skills="技能", goal="目标", gap="待提升", source_ids=[1] if e["official"] else []))
    return {"summary":"测试", "ranking":rows}


class SelectionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "test.sqlite3"
        initialize(self.db)

    @patch("selection.complete_json", side_effect=sample)
    def test_solo_preference_overrides_team_only_top_pick(self, model):
        result = recommend(self.db, dict(PROFILE, team="只想个人参赛"))
        self.assertNotEqual(result["ranking"][0]["id"], 5)
        self.assertIn("不能单人参赛", result["ranking"][-1]["teamFit"])
        self.assertEqual(result["ranking"][-1]["fit"], "暂不优先")
        self.assertNotEqual(result["summary"], "测试")
        self.assertEqual(recommend(self.db, PROFILE)["ranking"][0]["id"], 5)

    def test_profile(self):
        for changes in ({"hours":0},{"hours":-1},{"hours":True},{"hours":3.25},{"hours":169},
                        {"goals":[]},{"year":"invalid"},{"major":"  "},{"strengths":["无效"]}):
            with self.assertRaises(ValueError):
                profile_from({**PROFILE,**changes})

    def test_direction_scope(self):
        opts = selection_options(self.db)
        self.assertEqual(opts["domains"]["数学与建模"].count("数学基础"), 1)
        self.assertNotIn("编程能力", opts["domains"]["英语与语言表达"])
        for changes in ({"directions":[]}, {"directions":["未知"]}, {"directions":[opts["explore"],"数学与建模"]},
                        {"directions":["英语与语言表达"]}, {"abilities":{"数学基础":"厉害"}}):
            with self.assertRaises(ValueError):
                profile_from({**PROFILE, **changes})
        p = profile_from(dict(PROFILE, directions=[opts["explore"]], abilities={}, strengths=[]))
        self.assertEqual(p["能力自评"], {})

    @patch("selection.complete_json",side_effect=sample)
    def test_custom_skills(self, model):
        req = dict(directions=["新闻传播"], skills=[dict(name="采访",level="比较熟练")], majors="新闻学", hours=2)
        with closing(sqlite3.connect(self.db)) as db, db:
            new = dict(initial_event(), name="新闻赛", requirements=req)
            insert_event(db, validate(new, True))
        initialize(self.db)
        self.assertEqual(selection_options(self.db)["domains"]["新闻传播"], ["采访"])
        p = dict(PROFILE, directions=["新闻传播"], abilities={"采访":"有实践经验"})
        recommend(self.db, p)
        content = model.call_args.args[1]
        self.assertEqual(content["profile"]["能力自评"], p["abilities"])
        self.assertEqual(content["events"][-1]["requirements"], req)
        self.assertEqual(len(content["events"]), 6)
        with closing(sqlite3.connect(self.db)) as db, db:
            row = read_event(db, 6)
            row["requirements"]["hours"] = 6
            save_event(db, 6, validate(row))
        recommend(self.db, p)
        self.assertEqual(model.call_args.args[1]["events"][-1]["requirements"]["hours"], 6)
        for changes in ({"hours":True}, {"hours":0}, {"skills":req["skills"]*2}, {"directions":[]},
                        {"skills":[dict(name="采访",level="未知")]}):
            with self.assertRaises(ValueError):
                validate(dict(new, requirements={**req,**changes}), True)

    def test_upgrade_and_legacy_edit(self):
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("DROP TABLE competition_requirements")
        initialize(self.db)
        with closing(sqlite3.connect(self.db)) as db, db:
            first = read_event(db, 1)
            first["requirements"]["hours"] = 5
            save_event(db, 1, validate(first))
        initialize(self.db)
        with closing(sqlite3.connect(self.db)) as db, db:
            old_form = read_event(db, 1)
            del old_form["requirements"]
            save_event(db, 1, validate(old_form))
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(read_event(db, 1)["requirements"]["hours"], 5)

    def test_cutoff(self):
        row = {"label":"全国通知规定的报名期限","at":"2026-10-19"}
        e = {"status":"报名中","dates":[row]}
        now = datetime(2026,10,19,20)
        self.assertFalse(availability(e,now)["closed"])
        self.assertTrue(availability(e,datetime(2026,10,20))["closed"])
        row["at"] += "T20:00"
        self.assertTrue(availability(e,now)["closed"])
        self.assertTrue(availability(dict(status="往届资料",dates=[]),now)["closed"])

    def test_link_validation(self):
        for bad in ("file:///secret","javascript:alert(1)","https://a@x.com","https://a:bad","http://example.org/ path"):
            self.assertFalse(safe_url(bad))
        self.assertTrue(safe_url("https://example.org/info.pdf#page=3"))

    @patch("selection.complete_json",side_effect=sample)
    def test_catalogue_updates_and_source_binding(self, model):
        result = recommend(self.db, PROFILE)
        self.assertEqual(result["ranking"][-2]["id"], 2)
        self.assertEqual(result["ranking"][-1]["teamFit"],"可单人参赛，也可组队")
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE resources SET url='https://example.org/test' WHERE event_id=2 AND position=0")
            db.execute("UPDATE competitions SET name='刚修改的比赛' WHERE id=2")
            insert_event(db,dict(initial_event(), name="新比赛",official=[],benefits=""))
        result = recommend(self.db, PROFILE)
        extra, *_, second, first = result["ranking"]
        self.assertEqual((extra["id"], extra["sources"]), (6, []))
        self.assertEqual(second["name"],"刚修改的比赛")
        self.assertEqual(second["sources"][0]["url"],"https://example.org/test")
        self.assertIn("mcm.edu.cn",first["sources"][0]["url"])
        self.assertNotIn("https://example.org/test", str(model.call_args.args[1]))

    @patch("selection.complete_json")
    def test_invalid_model_values(self, model):
        base = sample("",{"events":[{"id":i,"official":[1]} for i in range(1,6)]},False)
        for change in ({"id":99},{"id":1},{"id":True},{"fit":"100%"},
                       {"source_ids":[50]},{"source_ids":[]},{"source_ids":[True]},
                       {"hours":5},{"hours":0},{"reason":"立即报名"},{"gap":"https://example.org"}):
            result = deepcopy(base)
            result["ranking"][0].update(change)
            model.return_value = result
            with self.assertRaises(QAError):
                recommend(self.db,PROFILE)
        for response in ({},None,{"summary":"测试","ranking":base["ranking"][:1]}):
            model.return_value = response
            with self.assertRaises(QAError):
                recommend(self.db,PROFILE)

    @patch("selection.complete_json",side_effect=sample)
    def test_batches_and_empty_catalogue(self, model):
        with closing(sqlite3.connect(self.db)) as db, db:
            for i in range(12):
                insert_event(db, dict(initial_event(), name=f"测试第{i}场"))
        result = recommend(self.db,PROFILE)
        seen = {e["id"] for c in model.call_args_list for e in c.args[1]["events"]}
        self.assertEqual(seen,set(range(1,18)))
        self.assertEqual(result["count"],17)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("DELETE FROM competitions")
        with self.assertRaisesRegex(QAError,"没有可比较"):
            recommend(self.db,PROFILE)

    @patch("competition_qa.key_store.environment_key",return_value="test-only")
    @patch("competition_qa.build_opener")
    def test_errors(self, opener, key):
        for failure, message in [(HTTPError("",401,"",None,None),"密钥"),
                                 (HTTPError("",402,"",None,None),"余额"),
                                 (HTTPError("",429,"",None,None),"频繁"),
                                 (TimeoutError(),"超时"),(URLError("offline"),"网络")]:
            opener.return_value.open.side_effect=failure
            with self.assertRaisesRegex(QAError,message):
                recommend(self.db,PROFILE)


if __name__ == "__main__":
    unittest.main()
