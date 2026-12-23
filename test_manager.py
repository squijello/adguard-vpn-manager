import unittest
from unittest.mock import patch
import backend as b


OPTIONS=dict(lan='off',tailscale='off')
CHAIN=dict(name='output',type='filter',hook='output',policy='drop')
MARKER={'rule':dict(chain='output',comment='avm-lan-off')}
GUARD_JSON=b.json.dumps(dict(nftables=[{'chain':CHAIN},MARKER]))
GUARD_TEXT=b.rules('','off','off')


class TestManager(unittest.TestCase):
    @patch.object(b.vpn_profile,'expected',return_value=None)
    @patch.object(b,'inspect',return_value=dict(mode='checking'))
    @patch.object(b.Path,'exists',return_value=True)
    def test_checking_guard_evidence(self,exists,inspect,expected):
        for table,active,unverified in [('',False,False),('table '+b.TABLE,False,True),
                                         ('table '+b.TABLE,True,False)]:
            with self.subTest(table=table,active=active), patch.object(
                    b,'run',side_effect=[table,'active']), patch.object(b,'guarded',return_value=active):
                state=b.snapshot()
                self.assertEqual(state['mode'],'checking')
                self.assertIs(state['guard'],active)
                self.assertIs(state.get('guard_unverified',False),unverified)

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
        self.assertEqual(b.cli_status()['mode'],'login')
        run.return_value='You are disconnected'
        self.assertEqual(b.cli_status()['mode'],'offline')
        connected='Connected to TORONTO in TUN mode, running on tun0'
        run.side_effect=[connected,'1.1.1.1 dev tun0 table 880','active']
        self.assertEqual(b.cli_status()['city'],'TORONTO')
        run.side_effect=[connected,'1.1.1.1 dev eno1']
        with self.assertRaises(RuntimeError):
            b.cli_status()

    @patch.object(b.Path,'exists',return_value=False)
    @patch.object(b,'save_city')
    @patch.object(b,'guard')
    @patch.object(b,'run',side_effect=['',RuntimeError('no connection')])
    @patch.object(b,'configure_profile')
    def test_failure_keeps_guard(self,profile,run,guard,*_):
        with self.assertRaises(RuntimeError):
            b.connect('Toronto',True)
        guard.assert_called_once_with(True,'on','auto')

    @patch.object(b,'run',return_value='table inet avm_guard')
    def test_single_transaction(self,run):
        import tempfile
        with tempfile.TemporaryDirectory() as directory, patch.object(b,'RUNTIME',b.Path(directory)), \
                patch.object(b,'runtime'), patch.object(b,'host_network',return_value=False):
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
        run.side_effect=['','','default via router']
        b.wait_for_network()
        self.assertEqual(sleep.call_count,2)
        self.assertTrue(all(call.args[0]=='ip' for call in run.call_args_list))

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
    @patch.object(b,'run',side_effect=['table inet avm_guard',GUARD_JSON,GUARD_TEXT,'active'])
    @patch.object(b,'armed',return_value=True)
    @patch.object(b,'secondary',return_value=True)
    def test_owned_tunnel(self,secondary,armed,run,exists,inspect):
        with patch.object(b,'guard_options',return_value=OPTIONS),patch.object(b,'reference_table',return_value=GUARD_TEXT):
            self.assertEqual(b.snapshot(),dict(mode='online',guard=True,**OPTIONS))
        inspect.assert_called_once()

    @patch.object(b.Path,'is_file',return_value=True)
    @patch.object(b,'run',side_effect=b.sp.TimeoutExpired('status',25))
    def test_status_timeout(self,run,exists):
        with self.assertRaisesRegex(RuntimeError,'25 seconds'):
            b.cli_status()

    @patch.object(b.Path,'is_file',return_value=True)
    @patch.object(b,'run')
    def test_decorated_status(self,run,_):
        run.side_effect=['Connected to \033[1mTORONTO\033[0m in TUN mode, running on tun0\n'
                         'You can disconnect by running the CLI\n> AdGuard VPN v1.8.3 is now available',
                         '1.1.1.1 dev tun0 table 880 src 172.16.219.2 uid 1000','active']
        self.assertEqual(b.cli_status(),dict(mode='online',city='TORONTO',update='1.8.3'))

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


class TestConcurrency(unittest.TestCase):
    def setUp(self):
        import tempfile
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        def handle(name):
            file = open(b.Path(folder.name)/name,'a')
            self.addCleanup(file.close)
            return file
        self.monitor = handle('lock')
        self.lock = handle('lock')
        self.command = handle('command.lock')
        self.other = handle('command.lock')

    def test_click_during_refresh(self):
        import threading
        for action in ('guard','off'):
            with self.subTest(action=action), patch.object(b,'run') as run, patch.object(b,'guard') as guard, patch.object(b,'inspect',return_value={'mode':'online'}), patch.object(b,'guarded',return_value=False), patch('builtins.print'):
                self.assertTrue(b.try_lock(self.monitor))
                timer=threading.Timer(.12,b.fcntl.flock,args=(self.monitor,b.fcntl.LOCK_UN))
                timer.start()
                try:
                    with b.foreground(self.lock,self.command,timeout=2):
                        b.perform(action,'Toronto','off')
                    guard.assert_called_once_with(*((False,) if action=='off' else (False,'on','auto')))
                    if action=='off':
                        run.assert_called_once_with('systemctl','stop',b.UNIT,timeout=70)
                finally:
                    timer.join()

    def test_command_excludes_monitor_and_duplicate(self):
        with b.foreground(self.lock,self.command):
            self.assertIsNone(b.poll_snapshot(self.monitor))
            with self.assertRaisesRegex(RuntimeError,'Another VPN command'):
                with b.foreground(self.monitor,self.other):
                    self.fail('overlapping command')

    def test_timeout_releases_reservation(self):
        self.assertTrue(b.try_lock(self.monitor))
        with self.assertRaisesRegex(RuntimeError,'No change was made'):
            with b.foreground(self.lock,self.command,timeout=0):
                self.fail('monitor lock bypassed')
        self.assertTrue(b.try_lock(self.other))

    def test_failed_monitor_releases_both_locks(self):
        with patch.object(b,'snapshot',side_effect=RuntimeError('CLI failure')):
            with self.assertRaisesRegex(RuntimeError,'CLI failure'):
                b.poll_snapshot(self.monitor)
        with b.foreground(self.lock,self.command,timeout=0):
            pass


class TestUpdaterEnvironment(unittest.TestCase):
    @patch.object(b,'has_guard_table',return_value=False)
    @patch.object(b,'guard_status',return_value=False)
    @patch.object(b,'inspect',return_value={'mode':'offline'})
    @patch.object(b.Path,'exists',return_value=False)
    def test_update_shell_identity(self,*_):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            cli = b.Path(folder)/'test-cli'
            cli.write_text("""#!/bin/sh
set -eu
test "$1" = update
test "$USER" = root
test "$LOGNAME" = root
test "$HOME" = /var/lib/avm
test "$XDG_DATA_HOME" = /var/lib/avm/.local/share
""")
            cli.chmod(0o700)
            with patch.object(b,'check_cli'), patch.object(b,'CLI',str(cli)), patch.dict(b.os.environ,USER='desktop-user'), patch('builtins.print'):
                b.perform('update','Toronto','on')


class TestLiveStatus(unittest.TestCase):
    @patch.object(b,'tunnel_key',return_value=('7','3501'))
    @patch.object(b,'cli_status',side_effect=b.StatusTimeout('slow CLI'))
    @patch.object(b,'public_ip',return_value='192.0.2.1')
    def test_slow_cli_requires_real_probe(self,probe,cli,key):
        self.assertEqual(b.inspect(),dict(mode='online',city='',update='',metadata='unconfirmed',ip='192.0.2.1'))
        cache={}
        self.assertEqual(b.inspect(cache)['mode'],'checking')
        self.assertEqual(cache['key'],key.return_value)
        cli.assert_not_called()
        probe.assert_called_once()
        self.assertEqual(key.call_count,3)
        key.return_value=('8','3510')
        probe.side_effect=RuntimeError('probe failed')
        with self.assertRaisesRegex(RuntimeError,'probe failed'):
            b.inspect()

    @patch.object(b,'tunnel_key',side_effect=[('7','3501'), None])
    @patch.object(b,'cli_status',side_effect=b.StatusTimeout('slow CLI'))
    @patch.object(b,'public_ip',return_value='192.0.2.1')
    def test_drop_during_probe(self,*_):
        with self.assertRaises(b.TunnelPending):
            b.inspect()

    @patch.object(b,'tunnel_key',return_value=None)
    @patch.object(b,'cli_status',side_effect=b.StatusTimeout('offline timeout'))
    @patch.object(b,'public_ip')
    def test_missing_tunnel_never_claims_online(self,probe,*_):
        cache={'key':('7','3501')}
        with self.assertRaises(b.StatusTimeout):
            b.inspect(cache)
        probe.assert_not_called()
        self.assertEqual(cache,{})

    @patch.object(b.Path,'exists',return_value=True)
    @patch.object(b,'run',return_value='active')
    @patch.object(b,'routed',return_value=True)
    @patch.object(b.Path,'read_text',side_effect=['7','3501 8821','7','8821'])
    @patch.object(b.Path,'samefile',side_effect=[True,False])
    def test_live_unit_process(self,*_):
        self.assertEqual(b.tunnel_key(),('7','3501'))
        with self.assertRaisesRegex(b.TunnelPending,'No live AdGuard'):
            b.tunnel_key()

    @patch.object(b.Path,'exists',return_value=True)
    @patch.object(b,'run',return_value='active')
    @patch.object(b,'routed',return_value=False)
    def test_missing_route_blocks_cached_result(self,*_):
        with self.assertRaisesRegex(b.TunnelPending,'route'):
            b.inspect({'key':('7','3501')})

class TestCityRefresh(unittest.TestCase):
    def setUp(self):
        from concurrent.futures import Future
        from unittest.mock import Mock
        self.future=Future()
        self.pool=Mock()
        self.pool.submit.return_value=self.future
        self.info=dict(mode='online',city='',guard=True,ip='192.0.2.1')
        self.cache=dict(key=('7','3501'))
        self.enterContext(patch.object(b,'cached_city',return_value=''))
        b.refresh_city(self.info,self.cache,self.pool)
        self.assertEqual(self.info['metadata'],'pending')

    def finish(self):
        info=dict(mode='online',city='',guard=True,ip='192.0.2.1')
        b.refresh_city(info,self.cache,self.pool)
        self.pool.submit.assert_called_once_with(b.lookup_city,('7','3501'))
        return info

    @patch.object(b,'tunnel_key',return_value=('7','3501'))
    def test_delayed_city(self,_):
        self.assertEqual(self.finish()['metadata'],'pending')
        self.future.set_result('TORONTO')
        info=self.finish()
        self.assertEqual(info['city'],'TORONTO')
        self.assertNotIn('metadata',info)
        self.assertEqual(info['ip'],'192.0.2.1')

    @patch.object(b,'tunnel_key',return_value=('8','3600'))
    def test_stale_city(self,_):
        self.future.set_result('TORONTO')
        with self.assertRaises(b.TunnelPending):
            self.finish()

    def test_timeout_retries(self):
        self.future.set_exception(b.StatusTimeout())
        self.assertEqual(self.finish()['metadata'],'unconfirmed')
        self.assertLessEqual(self.cache['retry'],b.time.monotonic()+60)
        self.assertEqual(self.finish()['metadata'],'unconfirmed')

class BetaChecks(unittest.TestCase):
    def test_primary_alone_is_not_full_protection(self):
        with patch.object(b,'armed',return_value=False),patch.object(b,'guard_options',return_value=OPTIONS), \
                patch.object(b,'reference_table',return_value=GUARD_TEXT),patch.object(b,'run',side_effect=[GUARD_JSON,GUARD_TEXT]):
            info={}
            self.assertFalse(b.guard_status(info,['table '+b.TABLE]))
            self.assertTrue(info['guard_unverified'])


    @patch.object(b,'guard_options',return_value=OPTIONS)
    @patch.object(b,'reference_table',return_value=GUARD_TEXT)
    @patch.object(b,'run')
    def test_guard_chain(self,run,reference,options):
        tables=['table inet avm_guard']
        for change in ({},{'policy':'accept'},{'hook':'input'},{'name':'other'}):
            data=dict(nftables=[{'chain':dict(CHAIN,**change)},MARKER])
            run.side_effect=[b.json.dumps(data),GUARD_TEXT]
            self.assertEqual(b.guarded(tables,primary_only=True),not change)
        for data in ([{'table':{}}],[{'chain':CHAIN}]):
            run.side_effect=[b.json.dumps(dict(nftables=data))]
            self.assertFalse(b.guarded(tables))

    @patch.object(b,'guard_options',return_value=OPTIONS)
    @patch.object(b,'reference_table',return_value=GUARD_TEXT)
    @patch.object(b,'run')
    def test_tampered_table(self,run,reference,options):
        for text in (GUARD_TEXT+' accept',GUARD_TEXT.replace(' drop',' accept'),
                     GUARD_TEXT.replace('socket cgroupv2 level 1 "avm.slice" accept',''),
                     GUARD_TEXT.replace('-50','1'),b.rules('','on','off')):
            run.side_effect=[GUARD_JSON,text]
            info={}
            self.assertFalse(b.guarded(['table inet avm_guard'],info))
            self.assertEqual(info,{})
        reference.assert_called_with(GUARD_TEXT)

    @patch.object(b.Path,'exists',return_value=False)
    @patch.object(b,'guarded',return_value=True)
    @patch.object(b,'run',return_value='table inet avm_guard')
    @patch.object(b,'cli_status')
    def test_guard_after_loss_skips_cli(self,cli,*_):
        state=b.snapshot()
        self.assertTrue(state['guard'])
        self.assertEqual(state['mode'],'error')
        cli.assert_not_called()

    @patch.object(b,'tunnel_key',return_value=None)
    @patch.object(b,'cli_status',return_value=dict(mode='online'))
    def test_cli_without_owner(self,*_):
        with self.assertRaises(b.TunnelPending):
            b.inspect()

    @patch.object(b.Path,'is_file',return_value=True)
    @patch.object(b,'run')
    def test_timeout_never_confirms_partial_message(self,run,_):
        for ending in (b'',b'\n'):
            run.side_effect=b.sp.TimeoutExpired('status',45,output=b'Connected to TORONTO in TUN mode, running on tun0'+ending)
            with self.assertRaises(b.StatusTimeout):
                b.cli_status(timeout=45)

    @patch.object(b,'run')
    @patch.object(b,'inspect',return_value={'mode':'offline'})
    def test_update_scope(self,inspect,run):
        with patch.object(b,"guarded",return_value=False), patch.object(b.Path,"exists",return_value=False), patch.object(b,"has_guard_table",return_value=True), self.assertRaises(RuntimeError):
            b.perform("update","Toronto","on")
        with patch.object(b,'guarded',return_value=True), self.assertRaises(RuntimeError):
            b.perform('update','Toronto','on')
        with patch.object(b,'guarded',return_value=False), patch.object(b.Path,'exists',return_value=True), self.assertRaises(RuntimeError):
            b.perform('update','Toronto','on')
        run.assert_not_called()
