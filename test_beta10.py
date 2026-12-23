import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch,call

import backend as b
import control


class Switching(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.enterContext(patch.object(b,'ROOT',self.root))
        self.enterContext(patch.object(b,'RUNTIME',self.root))
        self.enterContext(patch.object(b,'check_cli'))
        self.key=self.enterContext(patch.object(b,'tunnel_key',side_effect=[('1','2'),('3','4')]))
        self.enterContext(patch.object(b,'session',side_effect=lambda key:key))
        self.guard=self.enterContext(patch.object(b,'guard'))
        self.guarded=self.enterContext(patch.object(b,'guarded',return_value=True))
        self.run=self.enterContext(patch.object(b,'run',return_value='table inet avm_guard'))
        self.verify=self.enterContext(patch.object(b,'verify_connection',return_value={'mode':'online','ip':'192.0.2.5'}))

    def test_failed_switch_restores_intent_and_city(self):
        b.save_city('Toronto')
        b.set_recovery(True)
        self.run.side_effect=['table '+b.TABLE,RuntimeError('restart failed')]
        with self.assertRaisesRegex(RuntimeError,'restart failed'):
            b.switch_location('Montreal',True,'off','off')
        self.assertEqual((self.root/'city').read_text().strip(),'Toronto')
        self.assertTrue((self.root/'reconnect').is_file())
        self.guard.assert_not_called()

    def test_authorization(self):
        args=['switch','Montreal','on','off','auto']
        self.assertEqual(control.validated(args),args)
        for bad in (args[:3],args+['unexpected'],args[:-1]+['on']):
            with self.assertRaises(ValueError):
                control.validated(bad)

    def test_restart(self):
        info=b.switch_location('Montreal',True,'off','auto')
        self.assertEqual(info['ip'],'192.0.2.5')
        self.assertEqual((self.root/'city').read_text(),'Montreal\n')
        self.assertEqual(self.run.call_args_list,[call('nft','list','tables'),call('systemctl','restart',b.UNIT,timeout=135)])
        self.guard.assert_not_called()
        self.verify.assert_called_once()

    def test_stale_switch_cannot_remove_guard(self):
        b.switch_location('Montreal',False,'on','off')
        self.guard.assert_not_called()

    def test_unprotected(self):
        self.run.return_value=''
        def verify():
            self.guard.assert_called_once_with(True,'off','auto')
            return dict(mode='online',ip='192.0.2.4')
        self.verify.side_effect=verify
        b.switch_location('Fastest available',False,'off','auto')
        self.assertEqual(self.guard.call_args_list,[call(True,'off','auto'),call(False)])

    def test_failure(self):
        self.run.return_value=''
        self.verify.side_effect=RuntimeError('probe failed')
        with self.assertRaises(RuntimeError):
            b.switch_location('Toronto',False,'off','off')
        self.assertFalse((self.root/'reconnect').exists())
        self.guard.assert_called_once_with(True,'off','off')

    def test_old_session(self):
        self.key.side_effect=[('1','2')]*2
        with self.assertRaises(RuntimeError):
            b.switch_location('Toronto',True,'on','off')
        self.guard.assert_not_called()

    def test_invalid_guard(self):
        self.guarded.return_value=False
        with self.assertRaises(RuntimeError):
            b.switch_location('Toronto',True,'on','off')
        self.run.assert_called_once_with('nft','list','tables')

    def test_no_managed_tunnel(self):
        self.key.side_effect=[None]
        with self.assertRaises(RuntimeError):
            b.switch_location('Toronto',True,'on','off')
        self.run.assert_not_called()

    def test_legacy_firewall(self):
        self.run.return_value='table inet adguard_killswitch'
        with self.assertRaises(RuntimeError):
            b.switch_location('Toronto',True,'on','off')
        self.guard.assert_not_called()
        self.verify.assert_not_called()

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            b.switch_location('--help',True,'on','off')
        self.run.assert_not_called()
