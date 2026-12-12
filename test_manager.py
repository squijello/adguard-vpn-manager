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
    @patch.object(b,'configure_profile')
    def test_failure_keeps_guard(self,profile,run,guard,*_):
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

    @patch.object(b,'run')
    def test_profile(self,run):
        config = ('Mode: tun\nTunnel routing mode: auto\nChange system DNS: off\n'
                  'Crash reporting: off\nUpdate channel: RELEASE\nSend anonymized usage data: off')
        run.side_effect=[config.replace('DNS: off','DNS: on'),'',config]
        b.configure_profile()
        run.assert_any_call(b.CLI,'config','set-change-system-dns','off')
        self.assertEqual(run.call_count,3)
        run.side_effect=[config]
        b.configure_profile()
        self.assertEqual(run.call_count,4)

    @patch.object(b,'run')
    def test_privacy_setters(self,run):
        config = ('Mode: tun\nTunnel routing mode: auto\nChange system DNS: off\n'
                  'Crash reporting: off\nUpdate channel: RELEASE\nSend anonymized usage data: off')
        enabled=config.replace('reporting: off','reporting: on').replace('data: off','data: on')
        run.side_effect=[enabled,'','',config]
        b.configure_profile()
        run.assert_any_call(b.CLI,'config','set-crash-reporting','off')
        run.assert_any_call(b.CLI,'config','set-telemetry','off')
        self.assertEqual(run.call_count,4)
        run.side_effect=[enabled,'','',config.replace('data: off','data: on')]
        with self.assertRaisesRegex(RuntimeError,'Send anonymized usage data'):
            b.configure_profile()

    @patch.object(b,'run',return_value='Mode: tun')
    def test_missing_fields_abort_before_writes(self,run):
        with self.assertRaisesRegex(RuntimeError,'Missing CLI settings'):
            b.configure_profile()
        run.assert_called_once_with(b.CLI,'config','show')

    @patch.object(b.time,'sleep')
    @patch.object(b,'run')
    def test_login_wait(self,run,sleep):
        run.side_effect=['loaded','','default via router','activating','default via router','active']
        b.wait_for_network()
        self.assertEqual(sleep.call_count,2)
        run.side_effect=['not-found','default via router']
        b.wait_for_network()

    @patch.object(b.time,'sleep')
    @patch.object(b,'run',return_value='')
    def test_login_timeout(self,run,sleep):
        with self.assertRaisesRegex(RuntimeError,'skipped'):
            b.wait_for_network()
        self.assertEqual(sleep.call_count,30)

    @patch.object(b,'inspect')
    @patch.object(b.Path,'exists',return_value=True)
    @patch.object(b,'run',side_effect=['table inet adguard_killswitch','inactive'])
    def test_legacy_connection_skips_cli(self,run,exists,inspect):
        self.assertEqual(b.snapshot()['mode'],'external')
        inspect.assert_not_called()

    @patch.object(b,'inspect')
    @patch.object(b.Path,'exists',return_value=True)
    @patch.object(b,'run',side_effect=['','inactive'])
    def test_unmanaged_tunnel(self,run,exists,inspect):
        self.assertEqual(b.snapshot()['mode'],'external')
        inspect.assert_not_called()

    @patch.object(b,'inspect',return_value={'mode':'online'})
    @patch.object(b.Path,'exists',return_value=True)
    @patch.object(b,'run',side_effect=['table inet avm_guard','active'])
    def test_owned_tunnel(self,run,exists,inspect):
        self.assertEqual(b.snapshot(),dict(mode='online',guard=True))
        inspect.assert_called_once()

    @patch.object(b.Path,'is_file',return_value=True)
    @patch.object(b,'run',side_effect=b.sp.TimeoutExpired('status',25))
    def test_status_timeout(self,run,exists):
        with self.assertRaisesRegex(RuntimeError,'25 seconds'):
            b.inspect()

    @patch.object(b.Path,'is_file',return_value=True)
    @patch.object(b,'run')
    def test_decorated_status(self,run,_):
        run.side_effect=['Connected to \033[1mTORONTO\033[0m in TUN mode, running on tun0\n'
                         'You can disconnect by running the CLI\n> AdGuard VPN v1.8.3 is now available',
                         '1.1.1.1 dev tun0 table 880 src 172.16.219.2 uid 1000','active']
        self.assertEqual(b.inspect(),dict(mode='online',city='TORONTO',update='1.8.3'))

    @patch.object(b.time,'sleep')
    @patch.object(b,'public_ip',return_value='192.0.2.1')
    @patch.object(b,'inspect',side_effect=[b.TunnelPending('no route'),{'mode':'online'}])
    def test_delayed_route(self,inspect,public,sleep):
        self.assertEqual(b.verify_connection()['ip'],'192.0.2.1')
        self.assertEqual(inspect.call_count,2)
        public.assert_called_once()

    @patch.object(b.time,'monotonic',side_effect=[0,11])
    @patch.object(b,'public_ip')
    @patch.object(b,'inspect',side_effect=b.TunnelPending('no route'))
    def test_route_never_ready(self,inspect,public,clock):
        with self.assertRaisesRegex(RuntimeError,'no route'):
            b.verify_connection()
        public.assert_not_called()

    def test_stderr_capture(self):
        self.assertEqual(b.run('/bin/sh','-c','echo test >&2',merge=True),'test')
