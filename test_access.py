from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import access
import control


class Authorization(unittest.TestCase):
    def test_control_boundary(self):
        for args in (['watch'], ['status'], ['off'], ['on','Toronto','on'],
                     ['autoconnect','Toronto','on'], ['guard','Toronto','off']):
            self.assertEqual(control.validated(args),args)
        for action in ('update','install','logout','login','launch','allow','revoke','/bin/sh','--help'):
            for args in ([action],[action,'Toronto','on']):
                with self.assertRaises(ValueError):
                    control.validated(args)
        for args in ([],['status','update'],['on','Toronto','unknown'],['off',';sh']):
            with self.assertRaises(ValueError):
                control.validated(args)

    def test_policy(self):
        tree=ET.parse('io.github.squijello.avm.policy')
        action=tree.find('action')
        self.assertEqual(action.find('annotate').text,'/usr/lib/avm/control')
        self.assertEqual([v.text for v in action.find('defaults')],['auth_admin']*3)
        harness="""
let check;
let polkit={addRule: f=>check=f,Result:{YES:'yes'}};
"""
        tests="""
let subject={user:'desktop',local:true,active:true};
let action={id:'io.github.squijello.avm.control',lookup:k=>k==='program'?'/usr/lib/avm/control':null};
if(check(action,subject)!=='yes')process.exit(1);
for(let change of [{local:false},{active:false},{user:'other'}])
    if(check(action,{...subject,...change}))process.exit(2);
for(let change of [{id:'org.freedesktop.policykit.exec'},{lookup:()=>'/usr/lib/avm/backend'}])
    if(check({...action,...change},subject))process.exit(3);
"""
        subprocess.run(['node','-e',harness+access.policy('desktop')+tests],check=True)

    def test_enrollment(self):
        with tempfile.TemporaryDirectory() as path, patch.object(access,'RULES',Path(path)), patch.object(access.pwd,'getpwuid') as account:
            account.return_value.pw_name='desktop'
            access.change('allow',1001)
            target=Path(path)/'49-avm-control-1001.rules'
            self.assertEqual(target.read_text(),access.policy('desktop'))
            self.assertEqual(target.stat().st_mode & 0o777,0o644)
            access.change('revoke',1001)
            self.assertFalse(target.exists())
            with self.assertRaises(ValueError):
                access.change('allow',0)
