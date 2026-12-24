import json
import unittest
from scripts.gemini_handoff import make_task, digest, check_response
from scripts.opencode_handoff import normalize

class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.task = make_task('a'*32, 100, 200)
        self.raw = json.dumps(dict(version=1, nonce='a'*32, status='SUCCESS', result=89)).encode()

    def test_shared_contract(self):
        body = normalize(self.task, self.raw, exit_code=0, now=101)
        self.assertTrue(check_response(self.task, body, digest(self.task), now=101))

    def test_expired(self):
        self.assertIsNone(normalize(self.task, self.raw, exit_code=0, now=200))

    def test_wrong_nonce(self):
        self.assertIsNone(normalize(self.task, self.raw.replace(b'a'*32, b'b'*32), exit_code=0, now=101))

    def test_exit_failure(self):
        self.assertIsNone(normalize(self.task, self.raw, exit_code=1, now=101))

    def test_modified_task(self):
        self.task['values'] = [89]
        self.assertIsNone(normalize(self.task, self.raw, exit_code=0, now=101))

    def test_wrong_result(self):
        self.assertIsNone(normalize(self.task, self.raw.replace(b'89', b'88'), exit_code=0, now=101))
