import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import upgrade as u
import updates


class Upgrade(unittest.TestCase):
    def test_reject_old_or_invalid(self):
        for bad in ['1.0.3','1.0.2','../1.0.4','1.0.4-rc1','',None]:
            with self.assertRaises(ValueError):
                u.validate_target(bad,'1.0.3')
        u.validate_target('1.0.10','1.0.3')

    def test_rc_upgrade_only_to_stable(self):
        u.validate_target('1.0.6','1.0.6~rc1')
        for target,installed in [('1.0.5','1.0.6~rc1'),('1.0.6~rc2','1.0.6~rc1'),
                                 ('1.0.6','1.0.6~'),('1.0.6','1.0.6~rc1/..'),
                                 ('1.0.6','1.0.6')]:
            with self.assertRaises(ValueError):
                u.validate_target(target,installed)

    def test_transport(self):
        data=[b'deb',b'proof',b'verifier']
        self.assertEqual(u.receive(io.BytesIO(u.encode(data))),data)
        for invalid in [b'',u.encode(data)[:-1],b'\xff'*4]:
            with self.assertRaises(ValueError):
                u.receive(io.BytesIO(invalid))

    def test_untrusted_tool(self):
        with tempfile.TemporaryDirectory() as d, patch.object(u,'architecture',return_value='amd64'), patch.object(u,'command') as run:
            with self.assertRaises(ValueError):
                u.verify(Path(d),'1.0.4',[b'deb',b'proof',b'bad'])
            run.assert_not_called()

    def test_notes_must_match(self):
        with patch.object(updates,'release',return_value={'tag_name':'v1.0.4','body':'Changes\n## Installation\nInstructions'}):
            self.assertEqual(updates.release_notes('1.0.4'),'Changes')
            with self.assertRaises(ValueError):
                updates.release_notes('1.0.5')

    def test_failed_signature_never_installs(self):
        with patch.object(u,'installed_version',return_value='1.0.3'), patch.object(u,'verify',side_effect=ValueError), patch.object(u,'command') as run, patch.object(u.tempfile,'TemporaryDirectory',return_value=tempfile.TemporaryDirectory()):
            with self.assertRaises(ValueError):
                u.install('1.0.4',io.BytesIO(u.encode([b'a',b'b',b'c'])))
            run.assert_not_called()
