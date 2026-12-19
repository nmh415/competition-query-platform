"""No outside requests or real credentials."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError
from io import BytesIO
import json
import competition_qa as qa
import key_store
import trial


class TrialTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for name, value in (("APP_DIR", Path(folder.name)), ("KEY_PATH", Path(folder.name)/"test")):
            change = patch.object(key_store, name, value)
            change.start()
            self.addCleanup(change.stop)

    @patch("key_store.environment_key", return_value="")
    @patch("trial.build_opener")
    def test_no_key(self, opener, env):
        opener.return_value.open.return_value = BytesIO(b'{"answer":{"ok":true}}')
        opener.return_value.open.return_value.status = 200
        self.assertTrue(qa.complete({"name":"模拟"}, [], "测试", True)["ok"])
        req = opener.return_value.open.call_args.args[0]
        self.assertFalse(req.has_header("Authorization"))
        self.assertEqual(req.full_url, "https://contest-admin.netlify.app/api/trial")
        body = json.loads(req.data)
        self.assertEqual(set(body), {"device", "task", "content"})
        self.assertEqual(body["task"],"ask")
        self.assertEqual(body["device"], trial.device())
        with self.assertRaises(qa.QAError):
            qa.complete({}, [], "网页版", False)
        self.assertEqual(opener.return_value.open.call_count, 1)

    @patch("key_store.environment_key", return_value="personal-test")
    @patch("trial.build_opener")
    @patch("competition_qa.build_opener")
    def test_no_switch_on_exhaustion_or_error(self, direct, relay, env):
        trial.set_mode({"trial":True})
        relay.return_value.open.side_effect = HTTPError("",429,"",{},BytesIO(b'{"code":"device"}'))
        with self.assertRaisesRegex(qa.QAError,"零点"):
            qa.complete({}, [], "test", True)
        direct.assert_not_called()
        trial.set_mode({"trial":False})
        direct.return_value.open.side_effect = TimeoutError()
        with self.assertRaisesRegex(qa.QAError,"超时"):
            qa.complete({}, [], "test", True)
        self.assertEqual(relay.call_count,1)

    @patch("trial.build_opener")
    def test_offline_and_wrong_site(self, relay):
        relay.return_value.open.side_effect = OSError()
        with self.assertRaisesRegex(qa.QAError,"检查网络"):
            trial.send()
        with patch("catalogue_sync.site",return_value="https://unrelated.netlify.app"):
            with self.assertRaisesRegex(qa.QAError,"未开放"):
                trial.send()
        self.assertEqual(relay.call_count,1)
