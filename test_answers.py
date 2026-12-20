"""Check source attribution and unsupported claims without calling a provider."""
from unittest import TestCase
from unittest.mock import patch

import competition_qa as qa
import event


class AnswerTests(TestCase):
    def setUp(self):
        self.event = dict(event.initial_event(), layout="modeling", benefits="", school_award="待补充",
                          school=[dict(name="学校通知", url="https://school.example/notice")])
        self.school = len(self.event["official"]) + 1

    def ask(self, topic, text, ids, question="全国报名截止时间？"):
        reply = {"parts": [dict(topic=topic, text=text, sources=ids)]}
        with patch.object(qa, "complete", return_value=reply):
            return qa.answer(self.event, question)["parts"][0]

    def test_national_rules_require_official_material(self):
        out = self.ask("date", "全国截止到明天", [self.school, 999])
        self.assertFalse(out["sources"])
        self.assertNotIn("明天", out["text"])
        valid = self.ask("rule", "需要论文", [1, 1, self.school])
        self.assertEqual([s["url"] for s in valid["sources"]], [self.event["official"][0]["url"]])

    def test_campus_notice_and_missing_award_policy(self):
        out = self.ask("date", "校内待公布", [self.school], "本校什么时候报名？")
        self.assertEqual(out["sources"], self.event["school"])
        self.assertEqual(self.ask("scholarship", "可加分", [1], "奖学金？"),
                         dict(text=qa.NO_POLICY, sources=[]))

    def test_reject_invented_url(self):
        with self.assertRaisesRegex(qa.QAError, "网址"):
            self.ask("general", "请访问 https://invalid.example", [])
