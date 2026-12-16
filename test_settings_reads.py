from concurrent.futures import ThreadPoolExecutor
from io import StringIO
import json
import os
from pathlib import Path
import subprocess as sp
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

import backend as b
import vpn_profile


class SettingsReads(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(b, 'ROOT', self.root))
        self.trust = self.enterContext(patch.object(b, 'check_cli'))
        self.execute = self.enterContext(patch.object(b.sp, 'run'))
        self.good = sp.CompletedProcess([], 0, 'Post-quantum cryptography: Default (on)', '')
        self.bad = sp.CompletedProcess([], 1, 'private.example', 'private.example')

    def test_transient_failure_retries_only_the_failed_read(self):
        with patch.object(b.time, 'sleep') as sleep:
            for command in vpn_profile.READ_STEPS:
                self.execute.reset_mock()
                self.execute.side_effect = [self.bad, self.good]
                self.assertEqual(b.profile_cli(*command), self.good.stdout)
                self.assertEqual(self.execute.call_count, 2)
                for call in self.execute.call_args_list:
                    self.assertEqual(call.args[0], [b.CLI, *command])
                sleep.assert_called_with(0.5)

    def test_timeout_shares_one_deadline_and_discards_partial_output(self):
        self.execute.side_effect = [sp.TimeoutExpired([], 35, output=b'Post-quantum: off'), self.good]
        with patch.object(b.time, 'monotonic', side_effect=[0, 0, 35, 35.5]), patch.object(b.time, 'sleep'):
            self.assertEqual(b.quantum_setting(), 'on')
        self.assertEqual([call.kwargs['timeout'] for call in self.execute.call_args_list], [35, 9.5])

    def test_no_third_attempt_or_private_diagnostics(self):
        self.execute.return_value = self.bad
        with patch.object(b.time,'sleep'), self.assertRaises(RuntimeError) as error:
            b.profile_cli('config','show')
        self.assertEqual(self.execute.call_count, 2)
        self.assertNotIn('private.example', str(error.exception))

    def test_no_write_retry(self):
        self.execute.return_value = self.bad
        with self.assertRaises(RuntimeError):
            b.profile_cli('config','set-post-quantum','on')
        self.execute.assert_called_once()

    def test_no_retry_on_trust_failure(self):
        self.trust.side_effect = RuntimeError('unsafe executable')
        with self.assertRaises(RuntimeError):
            b.profile_cli('config','show')
        self.trust.assert_called_once()
        self.execute.assert_not_called()

    def test_config_lock_across_independent_helpers(self):
        entered, release, contended = Event(), Event(), Event()
        original = b.try_lock
        def lock(handle):
            acquired = original(handle)
            if not acquired:
                contended.set()
            return acquired
        def read(*args, **kwargs):
            entered.set()
            self.assertTrue(release.wait(4))
            return self.good
        self.execute.side_effect = read
        with patch.object(b,'try_lock',side_effect=lock), ThreadPoolExecutor(2) as pool:
            first = pool.submit(b.quantum_setting)
            self.assertTrue(entered.wait(2))
            second = pool.submit(b.profile_cli,'config','show')
            try:
                self.assertTrue(contended.wait(2))
                self.execute.assert_called_once()
            finally:
                release.set()
            self.assertEqual(first.result(),'on')
            self.assertEqual(second.result(),self.good.stdout)
        self.assertEqual(self.execute.call_count,2)

    def test_slow_quantum_read_does_not_block_monitor_or_foreground(self):
        entered, release = Event(), Event()
        def delayed():
            entered.set()
            self.assertTrue(release.wait(4))
            return 'on'
        reader,writer = os.pipe()
        os.write(writer,b'QQ')
        os.close(writer)
        stream = self.enterContext(os.fdopen(reader))
        monitor = self.enterContext((self.root/'lock').open('a'))
        command = self.enterContext((self.root/'command.lock').open('a'))
        foreground = self.enterContext((self.root/'lock').open('a'))
        count = 0
        def snapshot(cache):
            nonlocal count
            count += 1
            if count == 3:
                self.assertTrue(entered.wait(1))
                # Simulate a foreground command arriving during the read.
                release.set()
            return dict(mode='offline',guard=False)
        def ready(*args):
            if count == 2:
                self.assertTrue(entered.wait(1))
                with b.foreground(foreground, command, timeout=0):
                    pass
            return [reader],[],[]
        with ThreadPoolExecutor(3) as pool, patch('sys.stdin',stream), \
                patch('sys.stdout',new_callable=StringIO) as out, patch.object(b,'snapshot',side_effect=snapshot), \
                patch.object(b,'quantum_setting',side_effect=delayed) as query, patch.object(b.select,'select',side_effect=ready):
            try:
                b.monitor(monitor,pool)
            finally:
                release.set()
        query.assert_called_once()
        self.assertEqual(len([line for line in out.getvalue().splitlines() if 'mode' in json.loads(line)]),3)
