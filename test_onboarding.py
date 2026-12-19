import json
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import onboarding as setup


class FirstRun(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base=Path(folder.name)
        self.prefs=self.base/'avm.json'
        self.auto=self.base/'avm.desktop'
        self.unit=self.base/'systemd/user'/setup.LEGACY
        self.unit.parent.mkdir(parents=True)

    def test_clean_start(self):
        self.assertEqual(setup.preferences(self.prefs,self.auto),{})
        self.assertFalse(setup.startup_enabled(self.base))
        self.assertFalse(setup.valid_city(''))
        self.assertFalse(setup.valid_city('--fastest'))

    def test_old_manager_upgrade(self):
        self.auto.touch()
        self.assertEqual(setup.preferences(self.prefs,self.auto),dict(city='Toronto',guard=True))
        data=dict(city='New York',guard=False)
        self.prefs.write_text(json.dumps(data))
        self.assertEqual(setup.preferences(self.prefs,self.auto),data)
        self.assertTrue(self.auto.exists())

    def test_bad_settings(self):
        for text in ['{','[]','{"city":"Tokyo","guard":"false"}','{"city":"-f","guard":true}']:
            self.prefs.write_text(text)
            self.assertEqual(setup.preferences(self.prefs,self.auto),{})
            self.assertEqual(self.prefs.read_text(),text)

    def test_unreadable_or_deep_preferences(self):
        self.prefs.mkdir()
        self.assertEqual(setup.preferences(self.prefs,self.auto),{})
        self.prefs.rmdir()
        self.prefs.write_text('['*2000+']'*2000)
        self.assertEqual(setup.preferences(self.prefs,self.auto),{})

    def test_script_is_data_only(self):
        script=self.base/'vpn-on'
        for arg,expected in [('Toronto','Toronto'),('New York','New York'),('$HOME',''),('-f',''),('$(id)','')]:
            script.write_text('/usr/local/bin/adguardvpn-cli connect -4 -l '+arg+' -y 2>&1')
            self.assertEqual(setup.legacy_city(script),expected)

    @patch('onboarding.sp.run')
    def test_explicit_handoff(self,run):
        self.unit.touch()
        run.side_effect=[CompletedProcess([],0,'enabled'),CompletedProcess([],0),CompletedProcess([],1,'disabled')]
        setup.disable_startup(self.base)
        self.assertEqual(run.call_args_list[1].args[0],['/usr/bin/systemctl','--user','disable',setup.LEGACY])
        self.assertTrue(self.unit.exists())

    @patch('onboarding.sp.run')
    def test_unknown_state(self,run):
        self.unit.touch()
        run.return_value=CompletedProcess([],1,'')
        with self.assertRaises(RuntimeError):
            setup.disable_startup(self.base)
        self.assertEqual(run.call_count,1)
