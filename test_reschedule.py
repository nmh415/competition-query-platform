"""Offline tests for adjustment proposals, optimistic concurrency and recovery."""
from contextlib import closing
from copy import deepcopy
from datetime import date, timedelta
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from competition_qa import QAError
from event import initialize
from plans import check_in, get_plan
from reschedule import handle


def proposal(prompt, info, desktop, tokens, timeout):
    weeks = [dict(week=slot["week"], focus="专项练习", output="复盘记录", tasks=[])
             for slot in info["slots"]]
    for n, t in enumerate(reversed(info["pending"])):
        weeks[n % len(weeks)]["tasks"].append(dict(id=t["id"], minutes=80, tip="先检查错误"))
    return dict(reason="本周减量", strategy="补上前期任务", weeks=weeks)


class RescheduleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.db"
        initialize(self.path)
        # Legacy records have no version or task identifiers. Text can repeat.
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DROP TABLE prep_previous")
            for n in [1,2]:
                data = dict(name="测试赛", edition="往届", closed=True, strategy="先自测", weeks=[])
                for i in range(2):
                    start = date.today() + timedelta(days=i*7)
                    data["weeks"].append(dict(start=str(start), end=str(start+timedelta(days=6)),
                        budgetMinutes=120, focus="自测", output="完成练习",
                        tasks=[dict(action="练习", check="写复盘", minutes=60, done=(i==0 and j==0))
                               for j in range(2)]))
                db.execute("INSERT INTO prep_plans(event_id,request_id,content) VALUES(?,?,?)",
                           (n,str(n),json.dumps(data)))
        self.before = self.rows()
        initialize(self.path)
        self.original = self.load()
        self.input = dict(revision=0, minutes=[0,100], notes="第一周暂停")
        mock = patch("reschedule.complete_json", side_effect=proposal)
        self.ai = mock.start()
        self.addCleanup(mock.stop)

    def rows(self):
        with closing(sqlite3.connect(self.path)) as db:
            return list(db.execute("SELECT * FROM prep_plans ORDER BY id"))

    def load(self, n=1):
        with closing(sqlite3.connect(self.path)) as db:
            return get_plan(db, n)

    def preview(self):
        return handle(self.path,1,"preview",self.input)

    def tick(self, w, t, done, rev):
        with closing(sqlite3.connect(self.path)) as db:
            return check_in(db,1,dict(week=w,task=t,done=done,revision=rev))

    def confirm(self, draft):
        return handle(self.path,1,"confirm",draft)

    def test_preview_read_only_and_constrained(self):
        p = self.preview()["draft"]["plan"]
        self.assertEqual(self.before, self.rows())
        self.assertEqual(self.original["weeks"][0]["tasks"][:1],p["weeks"][0]["tasks"])
        self.assertEqual(sum(t["minutes"] for t in p["weeks"][1]["tasks"]),100)
        self.assertEqual([4,3,2],[t["taskId"] for t in p["weeks"][1]["tasks"]])
        self.assertEqual([2,3,4],[t["id"] for t in self.ai.call_args.args[1]["pending"]])
        with self.assertRaises(ValueError):
            handle(self.path,1,"restore",dict(revision=0))

    def test_restore_after_restart_keeps_new_and_undone(self):
        saved = self.confirm(self.preview())
        self.assertTrue(saved["canRestore"])
        self.tick(1,2,True,1)
        latest = self.tick(0,0,False,2)
        initialize(self.path)
        old = handle(self.path,1,"restore",dict(revision=3))
        self.assertEqual(latest,self.load())
        result = self.confirm(old)
        expected = deepcopy(self.original["weeks"])
        expected[0]["tasks"][0]["done"] = False
        expected[0]["tasks"][1]["done"] = True
        self.assertEqual(result["weeks"],expected)
        self.assertFalse(result["canRestore"])
        self.assertEqual(self.rows()[1],self.before[1])
        self.ai.assert_called_once()
        with self.assertRaises(ValueError):
            handle(self.path,1,"restore",dict(revision=4))

    def test_stale_and_wrong_plan(self):
        old = self.preview()
        with self.assertRaises(QAError):
            handle(self.path,2,"confirm",old)
        self.tick(1,0,True,0)
        with self.assertRaisesRegex(QAError,"进度已变化"):
            self.confirm(old)
        self.assertTrue(self.load()["weeks"][1]["tasks"][0]["done"])
        self.assertFalse(self.load()["canRestore"])

    def test_preview_integrity(self):
        preview = self.preview()
        with patch("reschedule.time.time", return_value=preview["draft"]["expires"]+1):
            with self.assertRaises(QAError):
                self.confirm(preview)
        preview["draft"]["plan"]["weeks"][0]["tasks"][0]["done"] = False
        with self.assertRaises(QAError):
            self.confirm(preview)
        self.assertEqual(self.rows(), self.before)

    def test_latest_only_and_stale_check_in(self):
        first = self.confirm(self.preview())
        with self.assertRaises(QAError):
            self.tick(1,0,True,0)
        self.input.update(minutes=[60,120],revision=1)
        self.confirm(self.preview())
        prior = self.confirm(handle(self.path,1,"restore",dict(revision=2)))
        self.assertEqual(first["weeks"],prior["weeks"])

    def test_atomic_rollback(self):
        preview = self.preview()
        with patch("reschedule.update_plan",side_effect=sqlite3.OperationalError()):
            with self.assertRaises(sqlite3.OperationalError):
                self.confirm(preview)
        self.assertEqual(self.before,self.rows())
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM prep_previous").fetchone()[0],0)

    def test_reject_bad_model_or_outage(self):
        for ids in ([1,2,3], [2,3], [2,2,3,4], [2,3,9], [True,2,3,4]):
            tasks = [dict(id=i,minutes=10,tip="复习") for i in ids]
            self.ai.side_effect = None
            self.ai.return_value = dict(strategy="自测",reason="练习",weeks=[
                dict(week=2,focus="基础",output="一份",tasks=tasks)])
            with self.assertRaises(QAError):
                self.preview()
        self.ai.side_effect = QAError(502,"网络异常")
        with self.assertRaises(QAError):
            self.preview()
        self.assertEqual(self.before,self.rows())

    def test_fully_done_or_invalid_budget(self):
        for mins in ([0,0], [True,30], [-5,50], [55], [10080,10]):
            with self.assertRaises(ValueError):
                handle(self.path,1,"preview",dict(self.input,minutes=mins))
        self.tick(0,1,True,0)
        self.tick(1,0,True,1)
        self.tick(1,1,True,2)
        with self.assertRaisesRegex(ValueError,"已完成"):
            handle(self.path,1,"preview",dict(self.input,revision=3))
        self.ai.assert_not_called()

    def test_overdue_catchup(self):
        old_day = date.today() - timedelta(days=40)
        with closing(sqlite3.connect(self.path)) as db, db:
            data = json.loads(self.before[0][-1])
            for w in data["weeks"]:
                w.update(start=str(old_day),end=str(old_day+timedelta(days=6)))
                old_day += timedelta(days=7)
            db.execute("UPDATE prep_plans SET content=? WHERE id=1",(json.dumps(data),))
        self.input["minutes"] = [0,0,180]
        p = self.confirm(self.preview())
        self.assertEqual(len(p["weeks"]),3)
        self.assertEqual(p["weeks"][2]["start"],str(date.today()))
        self.assertEqual(len(p["weeks"][2]["tasks"]),3)
        self.assertEqual(self.original["weeks"][0]["tasks"][0],p["weeks"][0]["tasks"][0])


if __name__ == "__main__":
    unittest.main()
