import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import backend as b
import control
import onboarding

GROUP='system.slice/tailscaled.service'


class NetworkSettings(unittest.TestCase):
    def test_combinations(self):
        for lan in ('on','off'):
            for ts in ('auto','off'):
                args=['network','Toronto','on',lan,ts]
                self.assertEqual(control.validated(args),args)
                text=b.rules(GROUP,lan,ts,17)
                self.assertEqual('192.168.0.0/16' in text,lan=='on')
                self.assertEqual('fc00::/7' in text,lan=='on')
                self.assertEqual('tailscaled.service' in text,ts=='auto')
                self.assertEqual('"tailscale0" accept' in text,ts=='auto')
                self.assertIn('policy drop',text)
                self.assertIn('udp sport 68 udp dport 67',text)

    def test_reject_bad_arguments(self):
        for args in (['network','Toronto','on'],['network','Toronto','on','on','yes'],
                     ['on','Toronto','on','whatever','auto'],['logout','Toronto','on','off','auto']):
            with self.assertRaises(ValueError):
                control.validated(args)
        for group in ['system.slice','system.slice/ssh.service','../tailscaled.service']:
            with self.assertRaises(ValueError):
                b.rules(group)

    @patch.object(b,'run')
    def test_unavailable_service(self,run):
        for value in ('','ActiveState=inactive','ActiveState=failed','ActiveState=active\nControlGroup=/system.slice'):
            run.return_value=value
            self.assertEqual(b.tailscale_service(),('',0))
        self.assertNotIn('"tailscale0" accept',b.rules(''))

    @patch.object(b.Path,'stat')
    @patch.object(b,'run',return_value='ControlGroup=/'+GROUP+'\nActiveState=active')
    def test_active_service(self,run,stat):
        stat.return_value.st_ino=42
        self.assertEqual(b.tailscale_service(),(GROUP,42))
        stat.side_effect=FileNotFoundError()
        self.assertEqual(b.tailscale_service(),('',0))

    @patch.object(b,'tailscale_service')
    @patch.object(b,'run')
    def test_start_restart_stop(self,run,detect):
        for old,new in [(0,42),(42,54),(54,54),(54,0)]:
            run.reset_mock()
            detect.return_value=(GROUP,new) if new else ('',0)
            state={'nftables':[{'rule':{'chain':'output','comment':'avm-lan-off'}},
                               {'rule':{'chain':'ts_auto','comment':f'avm-ts-{old}'}}]}
            self.assertEqual(b.network_state(state,True),dict(lan='off',tailscale='auto'))
            if old==new:
                run.assert_not_called()
                continue
            self.assertEqual(run.call_count,1)
            script=run.call_args.kwargs['data']
            self.assertIn('flush chain inet avm_guard ts_auto',script)
            self.assertNotIn('delete table',script)
            self.assertEqual('tailscaled.service' in script,bool(new))

    @patch.object(b,'tailscale_service')
    def test_off_and_legacy_not_rewritten(self,detect):
        self.assertEqual(b.network_state({'nftables':[]},True),{})
        data={'nftables':[{'rule':{'chain':'output','comment':'avm-lan-on'}}]}
        self.assertEqual(b.network_state(data,True),dict(lan='on',tailscale='off'))
        detect.assert_not_called()

    @patch.object(b,'guarded',return_value=False)
    @patch.object(b,'guard')
    def test_no_guard_cannot_be_armed_by_network(self,guard,_):
        with self.assertRaises(RuntimeError):
            b.perform('network','Toronto','on','off','auto')
        guard.assert_not_called()

    def test_settings_upgrade(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'avm.json'
            old=dict(city='Toronto',guard=True)
            for item in (old,dict(old,lan='off',tailscale='auto'),dict(old,lan='on',tailscale='off')):
                path.write_text(json.dumps(item))
                self.assertEqual(onboarding.preferences(path,Path(d)/'auto'),item)
