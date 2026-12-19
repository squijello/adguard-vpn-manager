import json
from pathlib import Path
import subprocess as sp
import tempfile
import unittest
from unittest.mock import patch

import backend as b
import cli_settings
import vpn_profile as profile
from test_vpn_profile import BASE, EDIT


class Viewer(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(b, 'ROOT', root))
        self.path = root / 'routing.json'
        self.path.write_text(json.dumps(EDIT))
        self.key = self.enterContext(patch.object(b, 'tunnel_key', return_value=('4', '13')))
        self.identity = self.enterContext(patch.object(b, 'session', return_value=['4','13','42']))
        self.read = self.enterContext(patch.object(b, 'read_profile', return_value=BASE))

    def test_connected_reopen_needs_no_vendor_call(self):
        self.read.side_effect = RuntimeError('AdGuard timed out reading DNS configuration.')
        for _ in range(2):
            response = b.edit_profile('profile-read', None)
            self.assertEqual(profile.decode_view(response), (EDIT, True))
        self.read.assert_not_called()
        self.assertEqual(json.loads(self.path.read_text()), EDIT)

    def test_disconnected_reads_live(self):
        self.key.return_value = None
        self.assertEqual(profile.decode_view(b.view_profile()), (BASE, False))
        self.read.assert_called_once_with(viewer=True)

    def test_first_use_never_invents_defaults(self):
        self.path.unlink()
        self.read.side_effect = RuntimeError('AdGuard timed out reading DNS configuration.')
        with self.assertRaisesRegex(RuntimeError, 'timed out'):
            b.view_profile()
        self.assertFalse(self.path.exists())

    def test_stale_session_rejected(self):
        self.identity.side_effect = [['4','13','42'], ['4','13','43']]
        with self.assertRaisesRegex(RuntimeError, 'Connection changed'):
            b.view_profile()

    def test_connect_during_read(self):
        self.key.side_effect = [None, ('4', '13')]
        with self.assertRaisesRegex(RuntimeError, 'Connection changed'):
            b.view_profile()

    def test_invalid_snapshot_rejected(self):
        self.path.write_text('{}')
        with self.assertRaises(ValueError):
            b.view_profile()
        with self.assertRaises(ValueError):
            profile.decode_view({'saved': EDIT, 'unknown': True})
        with self.assertRaises(ValueError):
            profile.validate({'saved': EDIT})

    def test_connected_save_checks_live_before_stopping(self):
        with patch.object(b, 'reconnect_edit') as restart:
            for error in (None, RuntimeError('timeout')):
                self.read.side_effect = error
                with self.assertRaises(RuntimeError):
                    b.apply_connected(dict(before=EDIT, after=BASE))
            restart.assert_not_called()

    def test_verification_never_accepts_saved_values_alone(self):
        with self.assertRaisesRegex(RuntimeError, 'changed'):
            b.verify_profile()


class Adapter(unittest.TestCase):
    def test_options_ignore_ansi_but_reject_ambiguous_output(self):
        self.assertEqual(cli_settings.options('\033[1mMode:\033[0m TUN\nOther: 1', {'Mode'}), {'Mode':'tun'})
        with self.assertRaises(RuntimeError):
            cli_settings.options('Mode: proxy\nMode: tun', {'Mode'})

    def test_viewer_gets_full_budget_after_slow_monitor(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(b,'ROOT',Path(folder)), \
                patch.object(b,'try_lock',side_effect=[False,True]), patch.object(b,'check_cli'), \
                patch.object(b.time,'sleep'), patch.object(b.time,'monotonic',side_effect=[0,1,1,30,30]), \
                patch.object(b.sp,'run',return_value=sp.CompletedProcess([],0,'answer','')) as run:
            self.assertEqual(b.profile_cli('config','show',viewer=True),'answer')
            self.assertEqual(run.call_args.kwargs['timeout'],35)

    def test_viewer_lock_wait_is_bounded(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(b,'ROOT',Path(folder)), \
                patch.object(b,'try_lock',return_value=False), patch.object(b,'check_cli') as check, \
                patch.object(b.time,'monotonic',side_effect=[0,45]), patch.object(b.sp,'run') as run:
            with self.assertRaisesRegex(RuntimeError, 'timed out reading DNS configuration'):
                b.profile_cli('config','show',viewer=True)
            run.assert_not_called()
            check.assert_not_called()

    def test_unknown_status_never_implies_offline(self):
        with self.assertRaises(RuntimeError):
            cli_settings.status_fields('Unknown vendor status')
        self.assertEqual(cli_settings.status_fields('Connecting...')['mode'],'checking')
