import hashlib
import os
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import cli_trust as trust
import onboarding


class Migration(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.vendor = root / 'adguardvpn_cli'
        self.vendor.mkdir()
        self.link = root / 'entry'
        self.binary = self.vendor / trust.NAME
        self.binary.write_bytes(b'fixture')
        self.binary.chmod(0o755)
        self.link.symlink_to(self.binary)
        self.sig = self.binary.with_suffix('.sig')
        self.sig.write_bytes(b'signature')
        for name, value in [('CLI',str(self.link)), ('VENDOR',self.vendor),
                            ('REVIEWED',hashlib.sha256(b'fixture').hexdigest())]:
            self.enterContext(patch.object(trust,name,value))
        self.enterContext(patch.object(trust,'trusted_path'))
        self.enterContext(patch.object(Path,'lstat',self.stat_as_root()))

    @staticmethod
    def stat_as_root():
        original=Path.lstat
        def stat(path):
            result=list(original(path))
            result[4]=0
            return os.stat_result(result)
        return stat

    def test_incomplete_installation(self):
        self.link.unlink()
        with self.assertRaisesRegex(RuntimeError,'Incomplete'):
            trust.preflight()

    def test_unexpected_target(self):
        self.link.unlink()
        self.link.symlink_to(self.sig)
        with self.assertRaisesRegex(RuntimeError,'Unexpected'):
            trust.candidate()

    def test_preserve_unexpected_contents(self):
        (self.vendor / 'extra').touch()
        with self.assertRaisesRegex(RuntimeError, 'Unexpected files'):
            trust.candidate()

    def test_reject_links(self):
        self.binary.unlink()
        self.binary.symlink_to(self.sig)
        with self.assertRaises(RuntimeError):
            trust.read_binary()
        self.binary.unlink()
        self.sig.chmod(0o755)
        os.link(self.sig,self.binary)
        with self.assertRaises(RuntimeError):
            trust.read_binary()

    @patch('onboarding.sp.run')
    def test_signature(self,run):
        good=b'[GNUPG:] VALIDSIG '+onboarding.FINGERPRINT.encode()+b' 2026-03-31\n'
        for code,output in [(0,b''),(0,good.replace(b'2864',b'FFFF')),(1,good),(0,good+good),(0,good)]:
            run.side_effect=[CompletedProcess([],0),CompletedProcess([],code,output)]
            if not code and output==good:
                onboarding.verify_signature()
            else:
                with self.assertRaises(RuntimeError):
                    onboarding.verify_signature()

    @patch('onboarding.sp.run',return_value=CompletedProcess([],1))
    def test_key_failure(self,run):
        with self.assertRaisesRegex(RuntimeError,'signing key'):
            onboarding.verify_signature()
        self.assertEqual(run.call_count,1)

    @patch('cli_trust.os.geteuid',return_value=0)
    @patch('cli_trust.preflight',return_value='review')
    def test_recheck_changed_binary(self,*_):
        self.binary.write_bytes(b'changed after verification')
        with self.assertRaisesRegex(RuntimeError,'not approved'):
            trust.secure_cli()
        self.assertEqual(self.binary.read_bytes(),b'changed after verification')

    @patch('cli_trust.os.geteuid',return_value=0)
    @patch('cli_trust.preflight',return_value='review')
    @patch('cli_trust.exchange',side_effect=OSError('failed'))
    def test_exchange_failure(self,*_):
        with self.assertRaises(OSError):
            trust.secure_cli()
        self.assertEqual(self.binary.read_bytes(),b'fixture')
        self.assertEqual(list(self.vendor.parent.glob('.avm-before-*')),[])

    @patch('cli_trust.os.geteuid',return_value=0)
    @patch('cli_trust.preflight',return_value='review')
    @patch('builtins.print')
    def test_atomic_copy(self,*_):
        previous=self.binary.stat().st_ino
        with self.binary.open('rb') as live:
            trust.secure_cli()
            self.assertEqual(live.read(),b'fixture')
        self.assertNotEqual(self.link.stat().st_ino,previous)
        self.assertEqual(self.link.read_bytes(),b'fixture')
        self.assertEqual(self.binary.stat().st_mode & 0o777,0o755)
        backup,=self.vendor.parent.glob('.avm-before-*')
        self.assertEqual(backup.stat().st_mode & 0o777,0o700)
        self.assertEqual((backup/self.vendor.name/self.sig.name).read_bytes(),b'signature')
        self.assertFalse(self.sig.exists())
