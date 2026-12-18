from contextlib import closing
from copy import deepcopy
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import catalogue_sync as sync
from event import initialize, read_event
from benefits import contact_email


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "guide.sqlite3"
        initialize(self.path)
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.data = {"schema":1, "version":1, "events":[self.record(i) for i in range(1,6)], "email":"abc@example.org"}

    def record(self, key):
        row = read_event(self.db, key)
        self.db.rollback()
        return row

    def test_public_merge_and_backup(self):
        original = self.record(1)
        new = dict(self.data["events"][-1], id=10001,name="新比赛")
        self.data["events"].append(new)
        self.data["events"][0]["intro"] = "更新"
        self.assertTrue(sync.apply(self.path, self.data))
        self.assertEqual(self.record(1)["intro"],"更新")
        self.assertEqual(self.record(10001)["name"],"新比赛")
        self.assertEqual(contact_email(self.db),"abc@example.org")
        self.assertFalse(sync.apply(self.path,self.data))
        with closing(sqlite3.connect(next(self.path.parent.glob("backups/*.sqlite3")))) as db:
            self.assertEqual(read_event(db,1),original)
        self.assertEqual(sync.Sync(self.path,"").status()["version"],1)

    def test_malformed_updates_do_not_touch_cache(self):
        sync.apply(self.path,self.data)
        before = self.record(1)
        self.data["events"][0]["intro"] = "请勿写入"
        self.data["version"] = 2
        for change in ["url","layout","duplicate","date","missing","email","skill"]:
            data = deepcopy(self.data)
            row = data["events"][1]
            if change == "url": row["official"][0]["url"]="javascript:void(0)"
            if change == "layout": row["layout"]="general"
            if change == "duplicate": data["events"].append(row)
            if change == "date": row["dates"][0]["at"]="2026-02-30"
            if change == "missing": data["events"].pop()
            if change == "email": data["email"]="bad"
            if change == "skill": row["requirements"]["hours"]=200
            with self.assertRaises(ValueError): sync.apply(self.path,data)
            self.assertEqual(self.record(1),before)

    def test_atomic_failure(self):
        self.db.execute("CREATE TRIGGER failure BEFORE UPDATE ON competitions WHEN new.id=2 BEGIN SELECT RAISE(ABORT, 'stop'); END")
        orig = self.record(1)
        for r in self.data["events"]: r["name"]="新名称"
        with self.assertRaises(sqlite3.Error): sync.apply(self.path,self.data)
        self.assertEqual(self.record(1),orig)
        self.assertFalse(contact_email(self.db))

    def test_stale_and_missing(self):
        self.data["events"].append(dict(self.data["events"][-1],id=10001))
        self.data["version"]=2
        sync.apply(self.path,self.data)
        with self.assertRaises(ValueError): sync.apply(self.path,dict(self.data,version=1))
        self.data["events"].pop()
        with self.assertRaises(ValueError): sync.apply(self.path,dict(self.data,version=3))

    def test_restricted_site_keeps_cache(self):
        sync.apply(self.path,self.data)
        for code, phase in [(401,"restricted"),(403,"restricted"),(503,"service")]:
            def fetch(url):
                raise HTTPError(url,code,"unavailable",{},None)
            control = sync.Sync(self.path,"https://test.netlify.app",fetch)
            control._update()
            self.assertEqual(control.status()["phase"],phase)
            self.assertEqual(control.status()["version"],1)
            self.assertEqual(self.record(1)["intro"],self.data["events"][0]["intro"])

    def test_network_failure_and_site(self):
        with patch.object(sync, "build_opener") as opener:
            for url in ["http://abc.netlify.app","https://abc.netlify.app.evil.test",
                        "https://a.netlify.app/test", "https://a@b.netlify.app"]:
                with self.assertRaises(ValueError): sync.download(url)
            opener.assert_not_called()
        for e,phase in [(TimeoutError(),"offline"),(ValueError(),"invalid")]:
            with patch.object(sync,"download",side_effect=e) as fn:
                control=sync.Sync(self.path,"https://test.netlify.app",fn)
                control._update()
                self.assertEqual(control.status()["phase"],phase)
        control=sync.Sync(self.path,"")
        control.start()
        self.assertEqual(control.status()["phase"],"local")
