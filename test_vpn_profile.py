import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import backend
import control
import vpn_profile as p

BASE = dict(dns='default', system=True, general=[], selective=[], mode='general')
EDIT = dict(dns='9.9.9.9', system=False, general=['*.example.net'], selective=['example.org'], mode='selective')


class Routing(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_invalid_site(self):
        for value in ('--help', '*.org', 'bad .org', 'https://example.org', '.com', 'a..b',
                      '1.2.3.4', 'x.org\n', 'a.org/1', 'a.**.com', 'a.-b', '-b.co', None):
            with self.assertRaises(ValueError):
                p.domain(value)
        self.assertEqual(p.domain('*.Example.NET'), '*.example.net')

    def test_invalid_upstream(self):
        for value in ('--help', '127.0.0.1', '::', 'fe80::1%eth0', 'https://a:b@test.org/dns-query',
                      'https://example.org/dns-query?token=secret', 'tls://host', 'file:///a', 123):
            with self.assertRaises(ValueError):
                p.upstream(value)

    def test_schema(self):
        for changes in [dict(system=1), dict(mode='all'), dict(general=['x.org']*2),
                        dict(selective=['x.org']*201), dict(extra=True), dict(dns=[])]:
            with self.assertRaises(ValueError):
                p.validate(dict(BASE, **changes))

    def test_strict_parser(self):
        values = ['DNS upstream: Default (provided by AdGuard VPN)\nChange system DNS: off',
                  'Current exclusion mode is GENERAL', 'Exclusions for GENERAL mode:',
                  'Exclusions for SELECTIVE mode:']
        def parse(items):
            replies = iter(items)
            return p.read(lambda *args: next(replies)+'\n\n> AdGuard VPN v2.0 available')
        self.assertEqual(parse(values), BASE)
        for bad in ['unknown', values[-1]+'\nnot valid', values[2]]:
            with self.assertRaises(ValueError):
                parse(values[:-1]+[bad])

    def test_stale_or_empty(self):
        with patch.object(p,'read',return_value=BASE), patch.object(p,'write') as write:
            with self.assertRaises(RuntimeError):
                p.save(self.root,None,EDIT,BASE)
            with self.assertRaises(ValueError):
                p.save(self.root,None,BASE,dict(EDIT,selective=[]))
            write.assert_not_called()

    def test_rollback_after_silent_failure(self):
        calls = []
        partial = dict(EDIT,mode='general')
        with patch.object(p,'read',side_effect=[BASE,partial,partial,BASE]):
            with self.assertRaisesRegex(RuntimeError,'restored'):
                p.save(self.root,lambda *args: calls.append(args),BASE,EDIT)
        self.assertIn(('site-exclusions','remove','--for-mode','selective','example.org'),calls)
        self.assertEqual(p.expected(self.root),BASE)

    def test_interrupted(self):
        with patch.object(p,'read',return_value=BASE), patch.object(p,'write',side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                p.save(self.root,None,BASE,EDIT)
        with patch.object(backend,'ROOT',self.root), patch.object(p,'read',return_value=EDIT):
            with self.assertRaisesRegex(RuntimeError,'Review'):
                backend.configure_profile()

    def test_block_live(self):
        with patch.object(backend,'run',return_value='table inet avm_guard'), patch.object(p,'save') as save:
            with self.assertRaises(RuntimeError):
                backend.edit_profile('profile-save',{})
            save.assert_not_called()
        for action in ['profile-read','profile-save']:
            with self.assertRaises(ValueError):
                control.validated([action])

    def test_status_private(self):
        (self.root/'routing.json').write_text(json.dumps(EDIT))
        with patch.object(backend,'ROOT',self.root):
            self.assertEqual(backend.routing_status({}),dict(dns_policy='vpn',site_mode='selective'))

    def test_private_diagnostics(self):
        for command, step in p.READ_STEPS.items():
            for error in (RuntimeError('secret.example'), backend.sp.TimeoutExpired(command, 10)):
                with patch.object(backend,'run',side_effect=error):
                    with self.assertRaises(RuntimeError) as result:
                        backend.profile_cli(*command)
                message = p.failure(1, str(result.exception))
                self.assertIn(step, message)
                self.assertNotIn('secret', message)
                self.assertEqual('timed out' in message,isinstance(error,backend.sp.TimeoutExpired))
        self.assertNotIn('secret',p.failure(1,'AdGuard could not read secret.example.'))
        self.assertIn('cancelled',p.failure(126,''))
        self.assertIn('denied',p.failure(127,''))

    def test_slow_reads_overlap_and_reuse_verified_config(self):
        from threading import Barrier
        barrier = Barrier(4)
        replies = dict(zip(p.READ_STEPS, [
            'Mode: tun\nTunnel routing mode: auto\nChange system DNS: off\n'
            'DNS upstream: Default (provided by AdGuard VPN)\nCrash reporting: off\n'
            'Update channel: RELEASE\nSend anonymized usage data: off',
            'Current exclusion mode is GENERAL', 'Exclusions for GENERAL mode:',
            'Exclusions for SELECTIVE mode:']))
        def delayed(cli, *args, data, timeout):
            self.assertEqual(cli,backend.CLI)
            self.assertEqual(data,'')
            self.assertEqual(timeout,45)
            barrier.wait(3)
            return replies[args]
        (self.root/'routing.json').write_text(json.dumps(BASE))
        with patch.object(backend,'ROOT',self.root), patch.object(backend,'run',side_effect=delayed) as calls:
            backend.configure_profile()
            self.assertEqual(calls.call_count,4)

    def test_no_partial_results(self):
        def failed(*args):
            if args == ('site-exclusions','show','--for-mode','selective'):
                raise backend.sp.TimeoutExpired(args,45)
            return {('config','show'):'DNS upstream: default\nChange system DNS: off',
                    ('site-exclusions','mode'):'Current exclusion mode is GENERAL',
                    ('site-exclusions','show','--for-mode','general'):'Exclusions for GENERAL mode:'}[args]
        with patch.object(backend,'run',side_effect=lambda cli,*args,**kw: failed(*args)):
            with self.assertRaisesRegex(RuntimeError,'timed out reading Selective list'):
                backend.read_profile()

    def test_private_adguard_device(self):
        prefix = 'https://d.adguard-dns.com/dns-query/'
        for device in ('deadc0de', 'TestA123', 'type-server-device_1'):
            with self.subTest(device=device):
                url = prefix + device
                self.assertEqual(p.upstream(url), url)
                self.assertEqual(p.upstream(prefix.replace('d.adguard-dns.com', 'D.ADGUARD-DNS.COM') + device), url)
                responses = iter(['DNS upstream: '+url+'\nChange system DNS: on',
                                  'Current exclusion mode is GENERAL',
                                  'Exclusions for GENERAL mode:', 'Exclusions for SELECTIVE mode:'])
                self.assertEqual(p.read(lambda *args: next(responses)), dict(BASE, dns=url, system=False))

    def test_device_url_restrictions(self):
        for value in ('d.adguard-dns.com/dns-query/', 'd.adguard-dns.com/dns-query/../secret',
                      'other.example/dns-query/secret', 'd.adguard-dns.com.evil.test/dns-query/secret',
                      'user:secret@d.adguard-dns.com/dns-query/Id', 'd.adguard-dns.com/dns-query/secret?x',
                      'd.adguard-dns.com/dns-query/secret#frag','d.adguard-dns.com/dns-query/secret%2F',
                      'd.adguard-dns.com/dns-query/secret/path','d.adguard-dns.com/dns-query/secret\n',
                      'd.adguard-dns.com/dns-query/'+'x'*129):
            with self.assertRaises(ValueError) as caught:
                p.upstream('https://'+value)
            self.assertNotIn('secret',str(caught.exception))
            self.assertNotIn('does not appear',str(caught.exception))
