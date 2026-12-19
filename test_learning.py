"""Round 10. Temporary SQLite files, synthetic answers and a mocked model."""
from contextlib import closing
from datetime import date
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from competition_qa import QAError
import catalogue_sync
import event
import plans
import practice
import reschedule
import selection
from test_practice import QUESTION, REVIEW, ANSWER
from test_reschedule import proposal


class LearningTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'study.db'
        event.initialize(self.path)
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.form = dict(eventId=2, requestId='b'*32, manual=True, start=str(date.today()),
                         notes='', hours=[2, 2], title='考前练习')
        self.plan = plans.generate(self.path, self.form)
        self.pid = self.plan['id']
        self.task = dict(action='做题', check='复盘', minutes=20)
        self.edit('add', week=0, **self.task)
        self.edit('add', week=0, **self.task)

    def edit(self, op, **args):
        self.plan = plans.edit(self.db, self.pid, dict(op=op, revision=self.plan['revision'], **args))
        return self.plan

    def exercise(self):
        with patch('practice.complete_json', return_value=QUESTION):
            question = practice.generate(self.path, dict(planId=self.pid, taskId=1, eventId=2,
                revision=self.plan['revision'], requestId='d'*32, notes='', difficulty='进阶'))
        with patch('practice.complete_json', return_value=REVIEW):
            return practice.grade(self.path, question['id'], ANSWER)

    def test_stale_edit_and_duration(self):
        with self.assertRaises(QAError):
            plans.edit(self.db, self.pid, dict(revision=1, op='delete'))
        for mins in [0, True, 1.2, 10080]:
            with self.assertRaises(ValueError):
                self.edit('edit', taskId=1, **dict(self.task, minutes=mins))
        self.assertEqual(self.plan, plans.get_plan(self.db, self.pid))

    def test_edit_restore_and_progress(self):
        self.plan = plans.check_in(self.db, self.pid, dict(revision=2, week=0, task=0, done=True))
        data = dict(revision=3, minutes=[0, 100], notes='')
        def flawed(*args, **kw):
            return dict(proposal(*args, **kw), reason='第一周未打卡。', strategy='没有打卡')
        with patch('reschedule.complete_json', side_effect=flawed):
            draft = reschedule.handle(self.path, self.pid, 'preview', data)
        self.assertIn('已打卡 1 项', draft['draft']['reason'])
        self.assertNotIn('未打卡', str(draft))
        self.assertNotIn('没有打卡', str(draft))
        self.plan = reschedule.handle(self.path, self.pid, 'confirm', draft)
        self.edit('rename', title='新标题')
        self.edit('edit', taskId=1, **dict(self.task, action='复习'))
        self.edit('remove', taskId=2)
        self.edit('add', week=1, **self.task)
        with self.assertRaises(QAError):
            reschedule.handle(self.path, self.pid, 'confirm', draft)
        back = reschedule.handle(self.path, self.pid, 'restore', dict(revision=self.plan['revision']))
        out = reschedule.handle(self.path, self.pid, 'confirm', back)
        self.assertEqual(out['title'], '新标题')
        tasks = [t for w in out['weeks'] for t in w['tasks']]
        self.assertEqual([t['taskId'] for t in tasks], [1,3])
        self.assertTrue(tasks[0]['done'])
        self.assertEqual(tasks[0]['action'], '复习')

    def test_detach_task_preserves_answer(self):
        question = self.exercise()
        self.edit('remove', taskId=1)
        copy = practice.record(self.db, question['id'])
        self.assertIsNone(copy['taskId'])
        self.assertIsNone(copy['planId'])
        self.assertEqual(copy['attempts'], question['attempts'])
        self.assertEqual(copy['task'], question['task'])
        self.assertFalse(self.db.execute('pragma foreign_key_check').fetchall())

    def test_delete_and_recreate(self):
        question = self.exercise()
        self.edit('delete')
        new = plans.generate(self.path, dict(self.form,requestId='e'*32))
        self.assertGreater(new['id'],self.pid)
        self.assertIsNone(practice.record(self.db,question['id'])['planId'])
        with self.assertRaises(QAError):
            plans.get_plan(self.db, self.pid)
        self.assertFalse(self.db.execute('pragma foreign_key_check').fetchall())

    def test_attempt_and_question(self):
        q = self.exercise()
        aid = q['attempts'][0]['id']
        with patch('practice.complete_json', return_value=REVIEW):
            newer = practice.grade(self.path, q['id'], dict(ANSWER,requestId='f'*32))
        with self.assertRaises(QAError):
            practice.remove(self.db,q['id'],dict(op='deleteQuestion',attempts=[aid]))
        ids = [a['id'] for a in newer['attempts']]
        saved = practice.remove(self.db,q['id'],dict(op='deleteAttempt',attemptId=aid,attempts=ids))
        self.assertEqual(saved['attempts'], newer['attempts'][:1])
        practice.remove(self.db,q['id'],dict(op='deleteQuestion',attempts=ids[:1]))
        self.assertEqual(self.db.execute('select count(*) from practice_attempts').fetchone()[0],0)
        self.assertEqual(self.plan, plans.get_plan(self.db,self.pid))

    def test_delete_during_generation(self):
        def interrupted(*args,**kwargs):
            self.edit('delete')
            return QUESTION
        with patch('practice.complete_json',side_effect=interrupted), self.assertRaises(QAError):
            practice.generate(self.path,dict(planId=self.pid,taskId=1,eventId=2,revision=2,
                                           requestId='d'*32,notes='',difficulty='进阶'))
        self.assertFalse(practice.library(self.path)['records'])

    def test_visibility(self):
        question = self.exercise()
        events = []
        for i in range(1,6):
            events.append(event.read_event(self.db,i))
            self.db.rollback()
        data = dict(schema=1,version=1,events=events,email='')
        catalogue_sync.apply(self.path,data)
        visible = [e for e in events if e['id']!=2]
        for bad in ([], [True], [2,2], [2,3]):
            with self.assertRaises(ValueError):
                catalogue_sync.apply(self.path,dict(data,version=2,events=visible,withdrawn=bad))
        catalogue_sync.apply(self.path,dict(data,version=2,events=visible,withdrawn=[2]))
        event.initialize(self.path)
        self.assertEqual(event.summaries(self.db,'CMC'),[])
        self.assertNotIn(2,selection.selection_options(self.path)['eventIds'])
        self.assertTrue(plans.get_plan(self.db,self.pid)['withdrawn'])
        self.assertEqual(practice.record(self.db,question['id']),question)
        with closing(sqlite3.connect(self.path)) as db, self.assertRaises(KeyError):
            event.read_event(db,2)
        catalogue_sync.apply(self.path,dict(data,version=3))
        self.assertEqual(len(event.summaries(self.db,'CMC')),1)
        self.assertEqual(self.plan,plans.get_plan(self.db,self.pid))
