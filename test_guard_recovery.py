import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import backend as b


class GuardRecovery(unittest.TestCase):
    def setUp(self):
        tmp=self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(b,'RUNTIME',Path(tmp)))
        self.enterContext(patch.object(b,'runtime'))
        self.enterContext(patch.object(b,'host_network',return_value=True))
        self.run=self.enterContext(patch.object(b,'run',return_value=''))
        self.secondary=self.enterContext(patch.object(b,'apply_secondary'))
        self.remove=self.enterContext(patch.object(b.route_guard,'remove'))
        self.verify=self.enterContext(patch.object(b,'guarded',return_value=True))
        b.save_guard_options('off','off')

    def test_stale_options_do_not_arm_on_upgrade(self):
        self.verify.return_value=False
        b.adopt_guard()
        b.recover_guard()
        self.assertFalse(b.armed())
        self.run.assert_not_called()

    def test_upgrade_and_restore(self):
        b.adopt_guard()
        self.run.assert_called_once_with('systemctl','restart',b.GUARD_SERVICE)
        self.secondary.assert_called_once_with(dict(lan='off',tailscale='off'))
        b.recover_guard()
        self.run.assert_called_with('nft','-f','-',data='create table inet avm_guard\n'+b.rules('','off','off'))
        self.assertEqual(self.verify.call_count,2)

    def test_unverified_table_never_replaced(self):
        b.arm()
        self.run.reset_mock()
        self.run.return_value='table '+b.TABLE
        self.verify.return_value=False
        b.recover_guard()
        self.run.assert_called_once_with('nft','list','tables')

    def test_disarm_survives_next_poll(self):
        b.guard(True,'off','off')
        self.assertTrue(b.armed())
        b.guard(False)
        self.run.assert_called_with('systemctl','stop',b.GUARD_SERVICE)
        self.assertFalse(b.armed())
        self.remove.assert_called_once_with(b.run,b.RUNTIME/'route.armed')
        self.run.reset_mock()
        b.recover_guard()
        self.run.assert_not_called()

    def test_delete_failure_keeps_watch(self):
        b.arm()
        self.run.side_effect=['table '+b.TABLE,RuntimeError('failed')]
        with self.assertRaises(RuntimeError):
            b.guard(False)
        self.assertTrue(b.armed())

    def test_retry_after_recovery_error(self):
        b.arm()
        with patch.object(b,'install_guard',side_effect=RuntimeError('busy')),self.assertRaises(RuntimeError):
            b.recover_guard()
        self.assertTrue(b.armed())
        b.recover_guard()
        self.verify.assert_called_once()

    def test_autoconnect_cannot_remove_or_replace(self):
        self.run.return_value='table '+b.TABLE
        with patch.object(b,'wait_for_network'),patch.object(b.Path,'exists',return_value=False),patch.object(b,'guard') as change:
            for switch in ('off','on'):
                with self.assertRaisesRegex(RuntimeError,'Existing kill switch'):
                    b.perform('autoconnect','Toronto',switch)
            self.run.return_value=''
            b.arm()
            with self.assertRaisesRegex(RuntimeError,'Existing kill switch'):
                b.perform('autoconnect','Toronto','off')
            change.assert_not_called()

    def test_lost_guard_is_not_temporary(self):
        b.arm()
        with patch.object(b,'check_cli'),patch.object(b,'tunnel_key',return_value=('1','2')),patch.object(b,'session'),patch.object(b,'verify_profile'),patch.object(b,'guard') as change:
            self.verify.return_value=False
            with self.assertRaisesRegex(RuntimeError,'Cannot verify'):
                b.switch_location('Toronto',False,'on','auto')
            change.assert_not_called()

    def test_offline_unverified_skips_autoconnect_state(self):
        self.run.return_value='table '+b.TABLE
        self.verify.return_value=False
        with patch.object(b.Path,'exists',return_value=False),patch.object(b,'inspect') as inspect:
            state=b.snapshot({})
            self.assertEqual(state['mode'],'error')
            self.assertTrue(state['guard_unverified'])
            inspect.assert_not_called()
