from concurrent.futures import Future
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,Mock

import backend as b
import locations
import onboarding
import control


SAMPLE="""ISO   COUNTRY              CITY                           PING ESTIMATE
CA    Canada               Toronto                        18
CA    Canada               Montreal                       27
US    United States        Chicago                        27
US    United States        Atlanta                        43
US    United States        New York                       46

You can connect to a location by running `/usr/local/bin/adguardvpn-cli connect -l 'city, country or ISO code'`
"""


class Picker(unittest.TestCase):
    def test_cli_table(self):
        rows=locations.parse(SAMPLE)
        self.assertEqual(len(rows),5)
        self.assertIn(['Toronto','Canada','CA','18 ms'],rows)
        self.assertIn(['New York','United States','US','46 ms'],rows)

    def test_missing_ping_and_search(self):
        self.assertEqual(locations.parse('BR    Brazil   São Paulo   --')[0][-1],'')
        self.assertIn('sao',locations.search_key('São Paulo'))
        self.assertEqual(b.destination_args('São Paulo'),['-l','São Paulo'])

    def test_fastest(self):
        self.assertEqual(b.destination_args(locations.FASTEST),['--fastest'])
        self.assertTrue(onboarding.valid_city(locations.FASTEST))
        self.assertEqual(b.destination_args('Toronto'),['-l','Toronto'])

    def test_invalid(self):
        for item in ('','--help','-l london','London\nChicago','a;id','A'*64):
            self.assertFalse(onboarding.valid_city(item))
            with self.assertRaises(ValueError):
                b.destination_args(item)
        for text in ('', 'Not logged in','GB   UK    --fastest   20'):
            with self.assertRaises(ValueError):
                locations.parse(text)

    def test_authorization_arguments(self):
        self.assertEqual(control.validated(['locations']),['locations'])
        with self.assertRaises(ValueError):
            control.validated(['locations','--help'])

    @patch.object(b.Path,'exists',return_value=False)
    @patch.object(b,'run')
    def test_no_refresh_under_guard(self,run,_):
        for table in ('adguard_killswitch','avm_guard'):
            run.reset_mock()
            run.return_value='table inet '+table
            with self.assertRaises(RuntimeError):
                b.location_list()
            run.assert_called_once_with('nft','list','tables')

    @patch.object(b.Path,'exists',return_value=True)
    @patch.object(b,'run',return_value='')
    def test_no_refresh_on_tunnel(self,run,_):
        with self.assertRaises(RuntimeError):
            b.location_list()
        run.assert_called_once_with('nft','list','tables')


class LiveMetadata(unittest.TestCase):
    def setUp(self):
        folder=self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(b,'RUNTIME',Path(folder)))
        self.enterContext(patch.object(b,'runtime'))
        self.key=('3','95')
        self.keyfn=self.enterContext(patch.object(b,'tunnel_key',return_value=self.key))
        self.session=self.enterContext(patch.object(b,'session',side_effect=lambda k:[*k,'start']))
        self.cli=self.enterContext(patch.object(b,'cli_status',return_value=dict(mode='online',city='MONTREAL',update='9.9')))
        self.probe=self.enterContext(patch.object(b,'public_ip',return_value='192.0.2.8'))

    def test_share_with_standalone_status(self):
        self.assertEqual(b.inspect()['metadata'],'unconfirmed')
        self.assertEqual(b.lookup_city(self.key),'MONTREAL')
        self.assertEqual(b.inspect(),dict(mode='online',city='MONTREAL',ip='192.0.2.8',update='',tunnel=['3','start']))
        self.assertEqual(b.lookup_city(self.key),'MONTREAL')
        self.cli.assert_called_once_with(timeout=45)
        self.assertEqual(self.probe.call_count,2)

    def test_live_request_and_authoritative_correction(self):
        with patch.object(Path,'samefile',return_value=True), patch.object(Path,'read_bytes',
                return_value=b'adguardvpn-cli\0connect\0--no-fork\0-l\0Toronto\0-4\0--log-to-file\0--wait-for-parent\0'):
            state=b.inspect()
            self.assertEqual(state['requested_location'],'Toronto')
            self.assertEqual(state['city'],'')
            self.assertEqual(state['metadata'],'unconfirmed')
            info=b.inspect({})
            self.assertNotIn('requested_location',info)
            cache=dict(key=self.key,ip='192.0.2.1',verified=b.time.clock_gettime(b.time.CLOCK_BOOTTIME))
            pool=Mock()
            pool.submit.return_value=Future()
            b.refresh_path(info,cache,pool)
            self.assertEqual(info['requested_location'],'Toronto')
            self.assertEqual(info['metadata'],'pending')
            pool.submit.return_value.set_exception(b.StatusTimeout())
            info=b.inspect(cache)
            b.refresh_path(info,cache,pool)
            self.assertEqual(info['requested_location'],'Toronto')
            self.assertEqual(info['metadata'],'unconfirmed')
            b.lookup_city(self.key)
            state=b.inspect()
            self.assertEqual(state['city'],'MONTREAL')
            self.assertNotIn('requested_location',state)

    def test_replaced_session_during_argument_read(self):
        self.session.side_effect=[['3','95','start'],['3','95','new']]
        info={}
        with patch.object(Path,'samefile',return_value=True), patch.object(Path,'read_bytes',
                return_value=b'cli\0connect\0-l\0Toronto\0'):
            b.add_request(info,self.key)
        self.assertEqual(info,{})

    def test_fastest_and_ambiguous_requests(self):
        self.assertEqual(b.requested_location(b'cli\0connect\0-4\0-l\0New York\0-y\0'),'New York')
        for args in [b'--fastest',b'-l',b'-l\0--fastest',b'-l\0Toronto\0-l\0Montreal',
                     b'-l\0Toronto\0--fastest',b'-l\0Fastest available',b'-l\0bad\nname',b'-l\0\xff']:
            self.assertEqual(b.requested_location(b'cli\0connect\0'+args+b'\0'),'')

    def test_no_duplicate_worker(self):
        with (b.RUNTIME/'location.lock').open('a') as other:
            self.assertTrue(b.try_lock(other))
            self.assertIsNone(b.lookup_city(self.key))
            self.cli.assert_not_called()

    def test_reuse_of_pid_and_interface(self):
        b.lookup_city(self.key)
        self.session.side_effect=lambda k:[*k,'new']
        self.assertEqual(b.inspect()['city'],'')

    def test_display_survives_expiration_and_refresh_timeout(self):
        b.lookup_city(self.key)
        with patch.object(b.time,'clock_gettime',return_value=10**10):
            self.assertEqual(b.inspect()['city'],'MONTREAL')
            self.assertFalse(b.cached_city(self.key,240))
            cache=dict(key=self.key)
            pool=Mock()
            pending=Future()
            pool.submit.return_value=pending
            b.refresh_city({},cache,pool)
            pool.submit.assert_called_once_with(b.lookup_city,self.key)
            pending.set_exception(b.StatusTimeout())
            info={}
            b.refresh_city(info,cache,pool)
            self.assertEqual(info['city'],'MONTREAL')
            self.keyfn.return_value=('5','101')
            self.assertEqual(b.inspect()['city'],'')

    def test_stale_worker(self):
        self.keyfn.side_effect=[self.key,('4','102')]
        with self.assertRaises(b.TunnelPending):
            b.lookup_city(self.key)
        self.assertFalse((b.RUNTIME/'location.json').exists())

    def test_background_ip(self):
        cache={}
        pool=Mock()
        work=Future()
        pool.submit.return_value=work
        info=b.inspect(cache)
        b.refresh_path(info,cache,pool)
        self.assertEqual(info['mode'],'checking')
        pool.submit.assert_called_once_with(b.public_ip)
        self.cli.assert_not_called()
        work.set_result('192.0.2.9')
        b.refresh_path(info,cache,pool)
        self.assertEqual(info['mode'],'online')
        self.assertEqual(info['metadata'],'pending')
        self.assertEqual(info['ip'],'192.0.2.9')
        pool.submit.assert_called_with(b.lookup_city,self.key)

    def test_failed_probe_does_not_confirm(self):
        work=Future()
        work.set_exception(RuntimeError('offline'))
        cache=dict(key=self.key,probe=work,ip='192.0.2.9')
        with self.assertRaises(RuntimeError):
            b.refresh_path({},cache,Mock())
        self.assertNotIn('ip',cache)

    def test_async_replacement(self):
        work=Future()
        work.set_result('192.0.2.9')
        self.keyfn.return_value=('4','100')
        with self.assertRaises(b.TunnelPending):
            b.refresh_path({},dict(key=self.key,probe=work),Mock())
