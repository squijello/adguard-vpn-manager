import struct
import unittest
from unittest.mock import Mock,patch

import guard_events as e
import route_guard as r


class Events(unittest.TestCase):
    def test_multiple_messages(self):
        unrelated=struct.pack('=IHHII',16,10<<8,0,0,0)
        deletion=struct.pack('=IHHII',16,e.DELTABLE,0,0,0)
        self.assertFalse(e.deleted(unrelated))
        self.assertTrue(e.deleted(unrelated+deletion))
        self.assertTrue(e.deleted(bytes(16)))

    def test_subscription_failure_keeps_polling(self):
        events=e.Events()
        with patch.object(e,'subscribe',side_effect=OSError),patch.object(e.time,'sleep') as sleep,patch('builtins.print'):
            self.assertFalse(events.wait())
            self.assertFalse(events.wait())
            sleep.assert_called_once()

    def test_idle_timer(self):
        with patch.object(e,'subscribe'),patch.object(e.select,'select',return_value=([],[],[])):
            self.assertFalse(e.Events().wait())


class Routes(unittest.TestCase):
    def test_exception_scope(self):
        for family in (0,1):
            plain='\n'.join(r.policy(family,'off','',0,(0,)))
            self.assertIn('-o tailscale0 -j DROP',plain)
            self.assertIn('--path avm.slice',plain)
            self.assertNotIn('-j ACCEPT',plain)
            self.assertTrue(plain.endswith('-j DROP'))
            full='\n'.join(r.policy(family,'on','system.slice/tailscaled.service',8,(0,)))
            self.assertIn('avm-ts-8',full)
            for addr in r.LOCAL[family]:
                self.assertIn(addr,full)
                self.assertNotIn(f'-A {r.CHAIN} -d {addr} -j RETURN',plain)
        with self.assertRaises(ValueError):
            r.policy(0,'on','bad\nCOMMIT',3,(0,))

    def test_foreign_chain(self):
        with self.assertRaises(RuntimeError):
            r.state('-N '+r.CHAIN)
        self.assertIsNone(r.state('-N OTHER\n-A OUTPUT -j OTHER'))

    def test_order_and_ownership(self):
        rules=f'-N {r.CHAIN}\n-A OUTPUT {r.JUMP}\n-A {r.CHAIN} -j DROP'
        self.assertEqual(r.state(rules)[0],0)
        self.assertEqual(r.state('-A OUTPUT -j ACCEPT\n'+rules)[0],1)
        self.assertNotIn('-F OUTPUT',r.transaction((),True))
        self.assertIn('-X '+r.CHAIN,r.transaction((),True))
        run=Mock()
        marker=Mock()
        marker.is_file.return_value=False
        r.remove(run,marker)
        run.assert_not_called()

    def test_validate_both_families_before_changing_host(self):
        run=Mock(return_value='')
        marker=Mock()
        with patch.object(r,'reference',side_effect=[(0,()),RuntimeError('unsupported')]),self.assertRaises(RuntimeError):
            r.check(run,'off','',0,(0,),marker,apply=True)
        marker.touch.assert_not_called()
        run.assert_called_once_with('iptables-legacy','-w','5','-S')
