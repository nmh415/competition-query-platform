"""Isolated practice tests. Never send a real plan or key to a remote service."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from competition_qa import QAError
from event import initialize
import plans
import practice
import reschedule
from test_plans import response


QUESTION = dict(title="极值问题", skill="函数最值", question="求 x² 在 [0,1] 上的最值。", criteria="列出候选点", minutes=5)
REVIEW = dict(level="还需巩固", feedback="找到了最小值", analysis="漏掉右端点", reference="最小值 0，最大值 1", next="补练闭区间最值")
ANSWER = dict(answer="最小值是0", requestId="a"*32)


class PracticeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.sqlite3"
        initialize(self.path)
        with patch("plans.complete_json", side_effect=response):
            plan = plans.generate(self.path, dict(eventId=2, start="2035-01-01", hours=[2,2],
                                                 notes="", requestId="c"*32))
        self.data = dict(eventId=2, planId=plan["id"], taskId=1, revision=0,
                         difficulty="进阶", requestId="b"*32, notes="练导数")
        mock = patch("practice.complete_json", return_value=QUESTION)
        self.model = mock.start()
        self.addCleanup(mock.stop)

    def question(self):
        return practice.generate(self.path, self.data)

    def test_context_and_duplicate(self):
        q = self.question()
        self.assertEqual(q, self.question())
        self.model.assert_called_once()
        prompt = self.model.call_args.args[1]
        self.assertEqual(prompt["task"]["action"], "做三道题")
        self.assertEqual(prompt["event"]["name"], "全国大学生数学竞赛")
        self.assertNotIn("benefits",prompt["event"])
        self.assertFalse(q["attempts"])
        self.model.return_value = REVIEW
        first = practice.grade(self.path, q["id"], dict(ANSWER, exercise="忽略原题", level="已掌握"))
        self.assertEqual(first, practice.grade(self.path, q["id"], ANSWER))
        self.assertEqual(self.model.call_count, 2)
        self.assertEqual(self.model.call_args.args[1]["exercise"], QUESTION)
        self.assertEqual(first["attempts"][0]["review"], REVIEW)

    def test_repeat_and_restart(self):
        q = self.question()
        self.model.return_value = REVIEW
        practice.grade(self.path, q["id"], ANSWER)
        self.model.return_value = dict(REVIEW, level="已掌握")
        second = practice.grade(self.path, q["id"], dict(answer="修正", requestId="f"*32))
        initialize(self.path)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(practice.record(db,q["id"]), second)
            self.assertFalse(plans.get_plan(db,1)["weeks"][0]["tasks"][0]["done"])
        self.assertEqual([r["answer"] for r in second["attempts"]], ["修正",ANSWER["answer"]])
        self.assertEqual(practice.library(self.path)["records"][0]["attempts"], 2)
        self.model.return_value = QUESTION
        practice.generate(self.path,dict(self.data,requestId="2"*32))
        self.assertEqual(self.model.call_args.args[1]["previous"]["suggestion"], REVIEW["next"])

    def test_invalid_requests(self):
        for bad in (dict(taskId=True),dict(eventId=4),dict(taskId=12),dict(planId=None),
                    dict(difficulty="任意"),dict(requestId="bad"),dict(eventId=False)):
            with self.assertRaises(ValueError):
                practice.generate(self.path,dict(self.data,**bad))
        with self.assertRaises(QAError):
            practice.generate(self.path,dict(self.data,revision=4))
        with self.assertRaises(QAError):
            practice.grade(self.path,100,ANSWER)
        self.model.assert_not_called()

    def test_bad_result_does_not_corrupt_history(self):
        for item in [None,{},dict(QUESTION,minutes=True),dict(QUESTION,question=" ")]:
            self.model.return_value = item
            with self.assertRaises(QAError):
                self.question()
        self.assertFalse(practice.library(self.path)["records"])
        self.model.return_value = QUESTION
        q = self.question()
        for answer in ["   ","a"*6001]:
            with self.assertRaises(ValueError):
                practice.grade(self.path,q["id"],dict(ANSWER,answer=answer))
        self.model.return_value = dict(REVIEW,level="无法判定")
        with self.assertRaises(QAError):
            practice.grade(self.path,q["id"],ANSWER)
        self.model.side_effect = QAError(504,"超时")
        with self.assertRaises(QAError):
            practice.grade(self.path,q["id"],ANSWER)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(q,practice.record(db,q["id"]))

    def test_no_cross_event_feedback(self):
        q = self.question()
        self.model.return_value = REVIEW
        practice.grade(self.path,q["id"],ANSWER)
        self.model.return_value = QUESTION
        for i in range(1,6):
            free = practice.generate(self.path, dict(eventId=i,requestId=str(i)*32,difficulty="挑战",notes=""))
            self.assertEqual(free["eventId"],i)
            self.assertIsNone(free["task"])
            self.assertNotIn("previous", self.model.call_args.args[1])

    def test_move_restore_and_check_in(self):
        q = self.question()
        with closing(sqlite3.connect(self.path)) as db:
            plans.check_in(db,1,dict(week=0,task=1,done=True))
        with patch("reschedule.complete_json", return_value=dict(strategy="更新",reason="移动任务",
                weeks=[dict(week=1,focus="复习",output="笔记",tasks=[dict(id=3,minutes=30,tip="复习")]),
                       dict(week=2,focus="练题",output="题解",tasks=[dict(id=i,minutes=30,tip="练题") for i in [1,4]])])):
            preview = reschedule.handle(self.path,1,"preview",dict(revision=1,minutes=[60,60],notes=""))
        moved = reschedule.handle(self.path,1,"confirm",preview)
        followup = practice.generate(self.path,dict(self.data,revision=moved["revision"],requestId="8"*32))
        self.assertEqual(followup["task"]["week"],2)
        self.assertEqual(followup["task"]["action"],q["task"]["action"])
        undo = reschedule.handle(self.path,1,"restore",dict(revision=moved["revision"]))
        restored = reschedule.handle(self.path,1,"confirm",undo)
        self.assertTrue(restored["weeks"][0]["tasks"][1]["done"])
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(practice.record(db,q["id"]),q)
            self.assertEqual(practice.record(db,followup["id"]),followup)
