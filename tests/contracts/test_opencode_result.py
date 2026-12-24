import json
import unittest
from scripts.opencode_result import validate_receipt

N = 'a' * 32

class ReceiptTests(unittest.TestCase):
    def check(self, raw, code=0, nonce=N):
        return validate_receipt(raw, nonce=nonce, exit_code=code)

    def receipt(self, **changes):
        return json.dumps(dict(version=1, nonce=N, status='SUCCESS', result=89) | changes).encode()

    def test_valid(self):
        self.assertTrue(self.check(self.receipt()))

    def test_exit(self):
        for code in (1, 124, False, None):
            self.assertFalse(self.check(self.receipt(), code))

    def test_nonce(self):
        self.assertFalse(self.check(self.receipt(nonce='b'*32)))
        self.assertFalse(self.check(self.receipt(), nonce='bad'))

    def test_status(self):
        self.assertFalse(self.check(self.receipt(status='ERROR')))

    def test_result(self):
        for value in (88, '89', 89.0, True):
            self.assertFalse(self.check(self.receipt(result=value)))

    def test_schema(self):
        self.assertFalse(self.check(self.receipt(extra=1)))
        self.assertFalse(self.check(self.receipt(version=True)))
        self.assertFalse(self.check(b'{}'))

    def test_duplicate(self):
        self.assertFalse(self.check(self.receipt()[:-1]+b', "result":89}'))

    def test_bad_input(self):
        for raw in (b'\xff', b'['*4096, b' '*4097, '89', b'89'):
            self.assertFalse(self.check(raw))
