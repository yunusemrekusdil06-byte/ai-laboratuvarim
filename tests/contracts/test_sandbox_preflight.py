import unittest
from unittest.mock import patch
from scripts import sandbox_preflight as p

class PreflightTests(unittest.TestCase):
    def test_missing_tools(self):
        with patch.object(p.shutil, 'which', return_value=None), patch.object(p.os, 'access', return_value=False):
            self.assertEqual(p.inspect_runtime(), dict(codex='UNAVAILABLE', node='UNAVAILABLE', bwrap='UNAVAILABLE', python='UNAVAILABLE', live_model_authorized=False))

    def test_present_tools_never_authorize(self):
        with patch.object(p.shutil, 'which', return_value='/usr/bin/true'), patch.object(p.Path, 'is_file', return_value=True), patch.object(p.os, 'access', return_value=True):
            self.assertEqual(p.inspect_runtime(), dict(codex='PRESENT', node='PRESENT', bwrap='PRESENT', python='PRESENT', live_model_authorized=False))

    def test_nonexecutable_tools(self):
        with patch.object(p.shutil, 'which', return_value='/tmp/fake'), patch.object(p.Path, 'is_file', return_value=True), patch.object(p.os, 'access', return_value=False):
            self.assertEqual(p.inspect_runtime()['codex'], 'UNAVAILABLE')

    def test_directory_is_not_binary(self):
        with patch.object(p.shutil, 'which', return_value='/tmp'), patch.object(p.Path, 'is_file', return_value=False):
            self.assertEqual(p.inspect_runtime()['node'], 'UNAVAILABLE')
