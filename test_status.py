from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import backend as b


class Terminal(unittest.TestCase):
    def invoke(self,*args,state=None,code=0):
        result=subprocess.CompletedProcess([],code,json.dumps(state))
        out=StringIO()
        with patch.object(sys,'argv',['avm','status',*args]),patch.object(sys,'path',sys.path.copy()), \
                patch.object(subprocess,'run',return_value=result) as request,redirect_stdout(out), \
                self.assertRaises(SystemExit) as exit:
            runpy.run_path('manager.py',run_name='__main__')
        if args and args!=('--json',):
            request.assert_not_called()
        else:
            request.assert_called_once_with(['/usr/bin/pkexec','/usr/lib/avm/control','status'],
                                            stdout=subprocess.PIPE,text=True)
        return exit.exception.code,out.getvalue()

    def test_toronto(self):
        code,text=self.invoke(state=dict(mode='online',city='TORONTO',guard=True,ip='192.0.2.4'))
        self.assertEqual(code,0)
        self.assertIn('Connected city: Toronto',text)
        self.assertIn('Kill switch: on',text)
        self.assertIn('192.0.2.4',text)

    def test_unverified_firewall(self):
        state=dict(mode='error',guard=False,guard_unverified=True)
        self.assertIn('Kill switch: unverified',self.invoke(state=state)[1])
        self.assertEqual(json.loads(self.invoke('--json',state=state)[1]),state)

    def test_request_is_not_confirmation(self):
        _,text=self.invoke(state=dict(mode='online',requested_location='Toronto',ip='192.0.2.4'))
        self.assertIn('Connected city: unconfirmed',text)
        self.assertIn('Requested location: Toronto',text)

    def test_json_and_denial(self):
        state=dict(mode='offline',guard=False)
        self.assertEqual(json.loads(self.invoke('--json',state=state)[1]),state)
        self.assertEqual(self.invoke(code=126),(126,''))
        self.assertNotEqual(self.invoke('off')[0],0)


class City(unittest.TestCase):
    def setUp(self):
        self.folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(b,'RUNTIME',self.folder))
        self.enterContext(patch.object(b,'runtime'))
        self.tunnel=self.enterContext(patch.object(b,'tunnel_key',return_value=('3','42')))
        self.enterContext(patch.object(b,'session',side_effect=lambda key:list(key)))
        self.cli=self.enterContext(patch.object(b,'cli_status',return_value=dict(mode='online',city='TORONTO')))
        self.enterContext(patch.object(b,'public_ip',return_value='192.0.2.4'))

    def test_fresh_and_cached(self):
        b.prime_status_city()
        self.assertEqual(b.inspect()['city'],'TORONTO')
        b.prime_status_city()
        self.cli.assert_called_once_with(timeout=45)

    def test_timeout(self):
        self.cli.side_effect=b.StatusTimeout()
        b.prime_status_city()
        self.assertEqual(b.inspect()['metadata'],'unconfirmed')

    def test_no_tunnel(self):
        self.tunnel.return_value=None
        b.prime_status_city()
        self.cli.assert_not_called()

    def test_monitor_owns_lookup(self):
        with (self.folder/'location.lock').open('a') as lock:
            self.assertTrue(b.try_lock(lock))
            with patch.object(b.time,'sleep',side_effect=lambda _:lock.close()):
                b.prime_status_city()
        self.cli.assert_not_called()

    def test_session_change(self):
        self.tunnel.side_effect=[('3','42'),('3','42'),('4','45')]
        b.prime_status_city()
        self.assertFalse((self.folder/'location.json').exists())
