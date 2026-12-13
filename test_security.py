import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import backend as b
import control


class Permissions(unittest.TestCase):
    def test_private_profile(self):
        old=os.umask(0o077)
        self.addCleanup(os.umask,old)
        with TemporaryDirectory() as tmp, patch.object(b,'ROOT',Path(tmp)):
            profile=Path(tmp)/'.local/share/adguardvpn-cli'
            profile.mkdir(parents=True)
            file=profile/'adguardvpn-cli.conf'
            file.write_text('fixture')
            file.chmod(0o664)
            profile.chmod(0o775)
            if os.getuid()!=0:
                with self.assertRaises(RuntimeError):
                    b.secure_profile()
                return
            b.secure_profile()
            self.assertEqual(file.stat().st_mode & 0o777,0o600)
            self.assertEqual(profile.stat().st_mode & 0o777,0o700)
            self.assertEqual(file.read_text(),'fixture')
            (profile/'app.log').symlink_to(file)
            with self.assertRaises(RuntimeError):
                b.secure_profile()

    def test_control_excludes_admin_tasks(self):
        for name in ('secure-profile','secure-cli','stop','launch','update','install','login','logout'):
            with self.assertRaises(ValueError):
                control.validated([name])

    def test_cli_trust(self):
        with patch.object(Path,'lstat',return_value=os.stat_result((0o40755,0,0,1,0,0,0,0,0,0))):
            b.trusted_path(Path('/usr/bin'))
        with self.assertRaises(RuntimeError):
            b.trusted_path(Path('/tmp'))

    @patch.object(b,'trusted_path')
    @patch.object(b.Path,'exists',return_value=False)
    @patch.object(b.Path,'is_symlink',return_value=False)
    @patch.object(b.sp,'run')
    @patch.object(b,'run')
    @patch.object(b,'check_cli')
    def test_installer_integrity(self,check,run,fetch,*_):
        fetch.return_value.stdout=b'changed'
        with self.assertRaisesRegex(RuntimeError,'checksum'):
            b.install_cli()
        run.assert_not_called()
        with patch.object(b,'INSTALL_SHA256',hashlib.sha256(b'fixture').hexdigest()):
            fetch.return_value.stdout=b'fixture'
            b.install_cli()
        self.assertEqual(run.call_args.kwargs['data'],'fixture')
        self.assertEqual(run.call_args.kwargs['umask'],0o022)
        check.assert_called_once()

    def test_shared_installer_permissions(self):
        with TemporaryDirectory() as tmp:
            old=os.umask(0o077)
            self.addCleanup(os.umask,old)
            shared=Path(tmp)/'shared'
            private=Path(tmp)/'private'
            b.run('mkdir',str(shared),umask=0o022)
            b.run('mkdir',str(private))
            self.assertEqual(shared.stat().st_mode & 0o777,0o755)
            self.assertEqual(private.stat().st_mode & 0o777,0o700)
