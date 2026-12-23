import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import connection as c
import locations
import onboarding


class Destination(unittest.TestCase):
    def test_duplicate_city(self):
        rows=[['Paris','France','FR',''],['Paris','USA','US','']]
        self.assertTrue(locations.ambiguous('PARIS',rows))
        self.assertFalse(locations.ambiguous('Paris',rows[:1]))


class Session(unittest.TestCase):
    def setUp(self):
        self.folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(c,'TUN',self.folder))
        self.enterContext(patch.object(c.os,'sysconf',return_value=100))
        self.enterContext(patch.object(c.time,'clock_gettime',return_value=90162))
        self.info=dict(mode='online',guard=True,ip='192.0.2.1',tunnel=['4','10000'])
        (self.folder/'ifindex').write_text('4\n')
        self.stats=self.folder/'statistics'
        self.stats.mkdir()
        (self.stats/'rx_bytes').write_text('1048576')
        (self.stats/'tx_bytes').write_text('1024')

    def test_session_and_large_counts(self):
        self.assertEqual(c.stats(self.info),('25:01:02','1.0 MiB','1.0 KiB'))
        self.assertEqual(c.size(0),'0 B')
        self.assertEqual(c.size(2**40),'1.0 TiB')

    def test_replaced_tunnel_and_missing_data(self):
        missing=('—',)*3
        for state in ('offline','external','checking','error'):
            self.assertEqual(c.stats(dict(self.info,mode=state)),missing)
        self.assertEqual(c.stats(dict(self.info,tunnel=['7','10000'])),missing)
        with patch.object(Path,'read_text',side_effect=['4','1024','512','7']):
            self.assertEqual(c.stats(self.info),missing)
        (self.stats/'rx_bytes').unlink()
        self.assertEqual(c.stats(self.info),missing)

    def test_export_whitelist(self):
        state=dict(self.info,city='Toronto',email='secret@example.org',error='sensitive log',
                   dns='secret.example.org',favourites=['secret'],session='private',country='private')
        self.assertEqual(c.report(state,'1.7.0'),
            'AdGuard VPN Manager 1.7.0\nConnection: Connected\nKill switch: Active\n'
            'Tunnel IPv4 check: Verified\nTunnel counters: Available\n')
        state.update(mode='sensitive',guard=False,guard_unverified=True)
        text=c.report(state,'1.7.0\nsensitive')
        self.assertNotIn('sensitive',text)
        self.assertIn('Kill switch: Unverified',text)

    def test_private_save(self):
        original=self.folder/'original'
        original.write_text('keep')
        target=self.folder/'report'
        target.symlink_to(original)
        c.write_private(target,'report')
        self.assertEqual(original.read_text(),'keep')
        self.assertEqual(target.read_text(),'report')
        self.assertEqual(target.stat().st_mode&0o777,0o600)
        with patch.object(c.os,'replace',side_effect=OSError),self.assertRaises(OSError):
            c.write_private(target,'changed')
        self.assertEqual(target.read_text(),'report')
        self.assertEqual(len(list(self.folder.iterdir())),4)


class Favourites(unittest.TestCase):
    def test_validated_stable_ranking(self):
        rows=locations.ordered([['Paris','France','FR','43 ms'],['Paris','USA','US','17 ms'],
                               ['Montréal','Canada','CA','30 ms']])
        keys=['FR:paris','CA:montréal']
        stars=locations.favourites(keys+[None,{},123,'bad','CA:--flag','US:bad\nvalue'])
        self.assertEqual(stars,set(keys))
        self.assertEqual([r[2] for r in locations.ranked(rows,stars)],['CA','FR','US'])
        self.assertEqual([r[2] for r in rows],['US','CA','FR'])
        self.assertEqual(locations.favourites('CA:toronto'),set())

    def test_preferences_compatibility(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'prefs'
            for extra in ('',',"favourites":["CA:toronto"]'):
                c.write_private(path,'{"city":"Toronto","guard":true'+extra+'}')
                prefs=onboarding.preferences(path,Path(root)/'auto')
                self.assertTrue(prefs['guard'])
                self.assertEqual(bool(locations.favourites(prefs.get('favourites'))),bool(extra))
