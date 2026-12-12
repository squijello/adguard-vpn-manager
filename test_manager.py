import unittest
from unittest.mock import patch
import backend as b


class TestManager(unittest.TestCase):
    def test_city(self):
        self.assertEqual(b.location('New York'), 'New York')
        for value in ['-f','', 'a\nb','Toronto; reboot']:
            with self.assertRaises(ValueError):
                b.location(value)

    def test_rules(self):
        rules=b.rules('system.slice/tailscaled.service')
        self.assertIn('policy drop',rules)
        self.assertIn('level 2 "system.slice/tailscaled.service"',rules)
        self.assertIn('level 1 "avm.slice"',rules)
        self.assertNotIn('tailscaled.service', b.rules(''))
        self.assertNotIn('flush ruleset',rules)

    @patch.object(b.Path,'is_file',return_value=True)
    @patch.object(b,'run')
    def test_modes(self,run,_):
        run.return_value='You are not logged in'
        self.assertEqual(b.inspect()['mode'],'login')
        run.return_value='You are disconnected'
        self.assertEqual(b.inspect()['mode'],'offline')
        connected='Connected to TORONTO in TUN mode, running on tun0'
        run.side_effect=[connected,'1.1.1.1 dev tun0 table 880','active']
        self.assertEqual(b.inspect()['city'],'TORONTO')
        run.side_effect=[connected,'1.1.1.1 dev eno1']
        with self.assertRaises(RuntimeError):
            b.inspect()

    @patch.object(b.Path,'exists',return_value=False)
    @patch.object(b.Path,'write_text')
    @patch.object(b,'guard')
    @patch.object(b,'run',side_effect=['',RuntimeError('no connection')])
    def test_failure_keeps_guard(self,run,guard,*_):
        with self.assertRaises(RuntimeError):
            b.connect('Toronto',True)
        guard.assert_called_once_with(True)

    @patch.object(b,'run',return_value='table inet avm_guard')
    def test_single_transaction(self,run):
        b.guard(False)
        run.assert_called_with('nft','-f','-',data='delete table inet avm_guard\n')

    @patch.object(b,'run')
    def test_public_ip(self,run):
        run.return_value='192.0.2.1'
        self.assertEqual(b.public_ip(),'192.0.2.1')
        self.assertIn('tun0',run.call_args.args)
        run.return_value='<html>unavailable</html>'
        with self.assertRaises(ValueError):
            b.public_ip()
