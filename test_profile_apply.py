from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch, call
import xml.etree.ElementTree as ET

import access
import account_view
import backend as b
import profile_view
import control
from test_vpn_profile import BASE, EDIT


class Permissions(unittest.TestCase):
    def test_viewer(self):
        self.assertEqual(profile_view.view([]), ['/usr/lib/avm/backend','profile-read'])
        for arg in ('profile-save','profile-apply','profile-read','on','off','logout','--help',''):
            with self.assertRaises(ValueError):
                profile_view.view([arg])
            if arg.startswith('profile-'):
                with self.assertRaises(ValueError):
                    control.validated([arg])

    def test_account_viewer(self):
        self.assertEqual(account_view.view([]),['/usr/lib/avm/backend','account'])
        for action in ('logout','quantum','profile-save','account','--help',''):
            with self.assertRaises(ValueError):
                account_view.view([action])
        node=ET.parse('io.github.squijello.avm.policy').find("action[@id='io.github.squijello.avm.account']")
        self.assertEqual(node.find('annotate').text,'/usr/lib/avm/account-view')
        self.assertEqual([v.text for v in node.find('defaults')],['auth_admin']*3)

    def test_view_policy(self):
        action = ET.parse('io.github.squijello.avm.policy').find("action[@id='io.github.squijello.avm.view']")
        self.assertEqual(action.find('annotate').text,'/usr/lib/avm/profile-view')
        harness = 'let check;let polkit={addRule:f=>check=f,Result:{YES:1}};'
        tests = """
        let subject={local:true,active:true,user:'desktop'};
        let viewer={id:'io.github.squijello.avm.view',lookup:k=>k==='program'?'/usr/lib/avm/profile-view':null};
        if(check(viewer,subject)!==1)process.exit(1);
        for(let patch of [{user:'other'},{local:false},{active:false}])
            if(check(viewer,{...subject,...patch}))process.exit(2);
        for(let path of ['backend','control','access','upgrade.py'])
            if(check({...viewer,lookup:()=>'/usr/lib/avm/'+path},subject))process.exit(3);
        if(check({...viewer,id:'io.github.squijello.avm.control'},subject))process.exit(4);
        """
        for script in (tests,tests.replace('avm.view','avm.account').replace('profile-view','account-view')):
            subprocess.run(['node','-e',harness+access.policy('desktop')+script],check=True)


class Live(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        (self.root/'city').write_text('Toronto\n')
        self.enterContext(patch.object(b,'ROOT',self.root))
        self.enterContext(patch.object(b,'session',side_effect=lambda x:x))
        self.key=self.enterContext(patch.object(b,'tunnel_key',side_effect=['old','old','new']))
        self.guard=self.enterContext(patch.object(b,'guard'))
        self.guarded=self.enterContext(patch.object(b,'guarded',return_value=True))
        self.has=self.enterContext(patch.object(b,'has_guard_table',return_value=True))
        self.verify=self.enterContext(patch.object(b,'verify_connection',return_value={'mode':'online'}))
        self.current=BASE
        self.read=self.enterContext(patch.object(b,'read_profile',side_effect=lambda:self.current))
        def save(root, cli, old, new, snapshot):
            self.assertEqual(old,self.current)
            self.current=new
        self.save=self.enterContext(patch.object(b.vpn_profile,'save',side_effect=save))
        self.run=self.enterContext(patch.object(b,'run',return_value='inactive'))
        self.request=dict(before=BASE,after=EDIT,guard=True,lan='on',tailscale='auto')

    def test_success(self):
        self.assertEqual(b.apply_connected(self.request),EDIT)
        self.guard.assert_not_called()
        self.assertEqual((self.root/'city').read_text(),'Toronto\n')
        self.assertEqual(self.current,EDIT)
        self.verify.assert_called_once()
        self.assertGreaterEqual(self.guarded.call_count,5)

    def test_temporary_guard(self):
        self.has.return_value=False
        b.apply_connected(dict(self.request,guard=False))
        self.assertEqual(self.guard.call_args_list,[call(True,'on','auto'),call(False)])

    def test_bad_firewall(self):
        self.guarded.return_value=False
        with self.assertRaisesRegex(RuntimeError,'kill switch'):
            b.apply_connected(self.request)
        self.save.assert_not_called()
        self.run.assert_called_once_with('nft','list','tables')

    def test_drift(self):
        self.current=EDIT
        with self.assertRaisesRegex(RuntimeError,'Profile changed'):
            b.apply_connected(self.request)
        self.save.assert_not_called()
        self.guard.assert_not_called()

    def test_failed_probe_rolls_back(self):
        self.verify.side_effect=[RuntimeError('probe failed'),{'mode':'online'}]
        with self.assertRaisesRegex(RuntimeError,'tunnel restored'):
            b.apply_connected(self.request)
        self.assertEqual(self.current,BASE)
        self.assertEqual(self.save.call_count,2)
        self.guard.assert_not_called()

    def test_failed_recovery_keeps_guard(self):
        self.has.return_value=False
        self.verify.side_effect=RuntimeError('probe failed')
        with self.assertRaisesRegex(RuntimeError,'Recovery unconfirmed'):
            b.apply_connected(dict(self.request,guard=False))
        self.guard.assert_called_once_with(True,'on','auto')
        self.run.assert_called_with('systemctl','stop',b.UNIT,timeout=75,check=False)
        self.assertEqual(self.current,BASE)

    def test_bad_selector(self):
        with self.assertRaises(ValueError):
            b.apply_connected(dict(self.request,after=dict(EDIT,selective=[])))
        self.run.assert_not_called()

    def test_quantum_reconnect(self):
        request=dict(self.request,before='off',after='on',mode='online',guard=False)
        self.has.return_value=False
        with patch.object(b,'profile_cli',side_effect=['Post-quantum: off','','Post-quantum: on']) as cli:
            self.assertEqual(b.change_quantum(request),'on')
            cli.assert_any_call('config','set-post-quantum','on')
        self.verify.assert_called_once()
        self.assertEqual(self.guard.call_args_list,[call(True,'on','auto'),call(False)])
        self.save.assert_not_called()

    def test_quantum_recovery(self):
        request=dict(self.request,before='on',after='off',mode='online')
        self.verify.side_effect=[RuntimeError(),{'mode':'online'}]
        with patch.object(b,'quantum_setting',side_effect=['on','off','off','on']), patch.object(b,'profile_cli') as cli:
            with self.assertRaisesRegex(RuntimeError,'tunnel restored'):
                b.change_quantum(request)
            self.assertEqual(cli.call_args_list,[call('config','set-post-quantum',v) for v in ('off','on')])
        self.guard.assert_not_called()

    def test_quantum_stale(self):
        with patch.object(b,'quantum_setting',return_value='off'):
            with self.assertRaisesRegex(RuntimeError,'changed'):
                b.change_quantum(dict(self.request,before='on',after='off',mode='online'))
        self.key.assert_not_called()

    def test_quantum_offline(self):
        request=dict(self.request,before='off',after='on',mode='offline',guard=False)
        with patch.object(b,'require_disconnected') as check, patch.object(b,'profile_cli',side_effect=[
                'Post-quantum cryptography: OFF','','Post-quantum cryptography: ON']):
            self.assertEqual(b.change_quantum(request),'on')
            check.assert_called_once()
        self.run.assert_not_called()

    def test_quantum_unsupported(self):
        with patch.object(b,'profile_cli',return_value='Mode: tun'):
            with self.assertRaises(RuntimeError):
                b.quantum_setting()

    def license_reply(self, text, code=0):
        reply=subprocess.CompletedProcess([],code,stdout=text)
        with patch.object(b,'check_cli') as check, patch.object(b.sp,'run',return_value=reply) as cli:
            result=b.read_license()
            check.assert_called_once_with()
            cli.assert_called_once_with([b.CLI,'license'],input='',text=True,env=b.ENV,timeout=45,
                                        stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            return result

    def test_sentence_license(self):
        text=('Logged in as name@example.org\nYou are using the PREMIUM version\n'
              'Up to 10 devices simultaneously\nYour subscription is valid until 2030-06-30\n')
        self.assertEqual(self.license_reply(text),dict(email='name@example.org',
                         subscription='Premium',devices='10',expires='2030-06-30'))
        self.assertNotIn('expires',self.license_reply(text.replace('06-30','02-30')))
        self.assertEqual(self.license_reply(text+'Failed to get license information'),
                         {'email':'name@example.org'})

    def test_partial_license(self):
        for code in (0,1):
            text='Logged in as name@example.org\nFailed to get license information\n'
            self.assertEqual(self.license_reply(text,code),{'email':'name@example.org'})
        self.assertEqual(self.license_reply('Logged in as name@example.org\nStatus: Active',1),
                         {'email':'name@example.org'})
        self.assertEqual(self.license_reply('Failed to get license information',1),{})

    def test_account(self):
        for login in ('Email: name@example.org','Logged in as \x1b[32mname@example.org\x1b[0m'):
            raw=login+'\nLicense type: Unlimited\nLicense key: private\nStatus: Active\nExpiration date: 2027-12-30'
            self.assertEqual(self.license_reply(raw),dict(email='name@example.org',subscription='Unlimited',status='Active',expires='2027-12-30'))
        self.assertEqual(self.license_reply('License: private\nEmail: invalid\nStatus: unknown'),{})
        for action in ('account','quantum'):
            with self.assertRaises(ValueError):
                control.validated([action])

    def test_quantum_write_failed_verification(self):
        request=dict(self.request,before='off',after='on',mode='offline',guard=False)
        with patch.object(b,'require_disconnected'), patch.object(b,'quantum_setting',
                side_effect=['off',RuntimeError('bad read'),'on','off']), patch.object(b,'profile_cli') as cli:
            with self.assertRaisesRegex(RuntimeError,'bad read'):
                b.change_quantum(request)
            self.assertEqual(cli.call_args_list,[call('config','set-post-quantum',v) for v in ('on','off')])

    def test_quantum_monitor_private(self):
        import io, os, json
        reader,writer=os.pipe()
        os.write(writer,b'Q')
        os.close(writer)
        with os.fdopen(reader) as stream, tempfile.TemporaryFile() as lock, patch('sys.stdin',stream), \
                patch('sys.stdout',new_callable=io.StringIO) as out, patch.object(b,'poll_snapshot',return_value={'mode':'offline'}), \
                patch.object(b,'profile_cli',return_value='DNS upstream: private\nPost-quantum: on') as cli:
            b.monitor(lock,None)
            cli.assert_called_once_with('config','show')
            events=[json.loads(line) for line in out.getvalue().splitlines()]
            for event in events:
                event.pop('started',None)
            self.assertEqual(events,[{'mode':'offline'},{'quantum':'on'},{'mode':'offline'}])

    def test_quantum_inherited_defaults(self):
        for state in ('on','off'):
            raw=f'\tPost-quantum cryptography: Default ({state})\n\tProtocol: Default (auto)'
            with patch.object(b,'profile_cli',return_value=raw) as cli:
                self.assertEqual(b.quantum_setting(),state)
                cli.assert_called_once_with('config','show')

    def test_cached_subscription(self):
        live=dict(email='user@example.org',subscription='Premium',devices='10',expires='2030-06-30')
        partial=dict(email=live['email'])
        with patch.object(b,'read_license',side_effect=[live,partial,{},dict(email='other@example.org'),partial]):
            self.assertEqual(b.account_details(),live)
            path=self.root/'subscription.json'
            self.assertEqual(path.stat().st_mode & 0o777,0o600)
            self.assertNotIn(live['email'],path.read_text())
            cached=b.account_details()
            self.assertGreater(cached.pop('cached_at'),0)
            self.assertEqual(cached,live)
            self.assertEqual(b.account_details(),{})
            self.assertEqual(b.account_details(),dict(email='other@example.org'))
            self.assertFalse(path.exists())
            self.assertEqual(b.account_details(),partial)

    def test_subscription_refresh(self):
        premium=dict(email='user@example.org',subscription='Premium',devices='10')
        free=dict(email=premium['email'],subscription='Free')
        partial=dict(email=premium['email'])
        with patch.object(b,'read_license',side_effect=[premium,free,partial,partial,partial]):
            b.account_details()
            self.assertEqual(b.account_details(),free)
            cached=b.account_details()
            cached.pop('cached_at')
            self.assertEqual(cached,free)
            path=self.root/'subscription.json'
            path.chmod(0o644)
            self.assertEqual(b.account_details(),partial)
            path.chmod(0o600)
            path.write_text('{')
            self.assertEqual(b.account_details(),partial)

    def test_sign_in_and_out_invalidate_subscription(self):
        import contextlib
        with contextlib.chdir(self.root), patch.object(b.os,'geteuid',return_value=0), patch.object(b,'secure_profile'), patch.object(b,'perform') as perform:
            for action in ('login','logout'):
                path=self.root/'subscription.json'
                path.write_text('{}')
                b.main(action)
                self.assertFalse(path.exists())
                self.assertEqual(perform.call_args.args[0],action)
