import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import updates as u


class ReleaseCheck(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory()))/'avm'/'release.json'
        self.run = self.enterContext(patch.object(u.subprocess, 'run'))
        self.clock = self.enterContext(patch.object(u.time, 'time', return_value=100000))
        self.response()

    def response(self, **changes):
        data = dict(tag_name='v1.0.10', draft=False, prerelease=False, html_url='https://example.org')
        data.update(changes)
        self.run.return_value.stdout = json.dumps(data).encode()

    def check(self, installed='1.0.2'):
        return u.check(self.path, installed)

    def test_numeric_comparison_and_fixed_origin(self):
        self.assertEqual(self.check(), '1.0.10')
        self.assertEqual(self.run.call_args.args[0][-1], u.API)
        self.assertEqual(self.check('1.0.10'), '')
        self.assertEqual(self.check('1.1.0'), '')
        self.run.assert_called_once()

    def test_daily_across_restarts(self):
        self.check()
        self.clock.return_value += 86399
        self.assertEqual(self.check(), '1.0.10')
        self.run.assert_called_once()
        self.clock.return_value += 1
        self.response(tag_name='v2.0.0')
        self.assertEqual(self.check(), '2.0.0')
        self.assertEqual(self.run.call_count, 2)

    def test_no_beta_draft_or_url(self):
        for change in [dict(draft=True),dict(prerelease=True),dict(tag_name='v2.0.0-rc1'),
                       dict(tag_name='v1.2.3/../../other'),dict(tag_name=None)]:
            self.response(**change)
            with self.assertRaises(ValueError):
                u.latest()

    def test_timeout_keeps_offer(self):
        self.check()
        self.clock.return_value += u.DAY
        self.run.side_effect = subprocess.TimeoutExpired('curl',12)
        self.assertEqual(self.check(), '1.0.10')
        self.assertEqual(self.check(), '1.0.10')
        self.assertEqual(self.run.call_count,2)

    def test_bad_cache_and_bad_response(self):
        self.path.parent.mkdir()
        self.path.write_text('[]')
        self.run.return_value.stdout = b'<html>'
        self.assertEqual(self.check(), '')
        self.assertEqual(self.check(), '')
        self.run.assert_called_once()
