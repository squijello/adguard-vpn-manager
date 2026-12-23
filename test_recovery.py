from pathlib import Path
import tempfile
import unittest
from unittest.mock import call,patch

import backend as b
from recovery import Alerts, Retry


class Timing(unittest.TestCase):
    def test_sleep_and_return(self):
        plan=Retry()
        self.assertTrue(plan.sample(0,['a']))
        self.assertFalse(plan.check_path)
        self.assertFalse(plan.sample(28800,[]))
        self.assertTrue(plan.sample(28805,['a']))
        self.assertTrue(plan.check_path)
        self.assertFalse(plan.due(28805,False))
        self.assertFalse(plan.due(28810,True))
        self.assertFalse(plan.check_path)

    def test_change_and_cap(self):
        plan=Retry()
        plan.sample(0,['a'])
        plan.sample(5,['b'])
        self.assertTrue(plan.check_path)
        self.assertFalse(plan.due(5,False))
        self.assertTrue(plan.due(15,False))
        for seconds in (30,60,120,240,300,300):
            plan.requested(15)
            self.assertEqual(plan.next_try,15+seconds)
            self.assertFalse(plan.check_path)

    def test_steady_network_stall(self):
        plan=Retry()
        for now in range(0,120,5):
            self.assertTrue(plan.sample(now,['wired']))
            self.assertFalse(plan.check_path)
            self.assertFalse(plan.due(now,True))
        for now in (120,125,130):
            self.assertTrue(plan.sample(now,['wired']))
            self.assertTrue(plan.check_path)
            self.assertEqual(plan.due(now,False),now==130)
        plan.requested(130)
        self.assertFalse(plan.sample(150,['wired']))

    def test_notifications(self):
        alerts=Alerts()
        online=dict(mode='online',guard=True)
        self.assertIsNone(alerts.update(online))
        self.assertIsNone(alerts.update(dict(mode='checking',guard=True)))
        error=dict(mode='error',guard=True)
        self.assertIsNotNone(alerts.update(error))
        self.assertIsNone(alerts.update(error))
        self.assertIsNotNone(alerts.update(dict(mode='online',guard=False,guard_unverified=True)))
        self.assertIsNotNone(alerts.update(online))
        self.assertIsNone(alerts.update(online))
        self.assertIsNone(alerts.update(dict(mode='offline',guard=False)))
        self.assertIsNone(alerts.update(online))


class Restart(unittest.TestCase):
    def setUp(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(b,'RUNTIME',root))
        self.enterContext(patch.object(b,'ROOT',root))
        for name in ('lock','command.lock','guard.armed'):
            (root/name).touch()
        (root/'city').write_text('Toronto')
        b.set_recovery(True)
        self.stamp=(root/'reconnect').stat().st_mtime_ns
        self.run=self.enterContext(patch.object(b,'run',return_value='table '+b.TABLE))
        self.guard=self.enterContext(patch.object(b,'guarded',return_value=True))
        self.health=self.enterContext(patch.object(b,'recovery_health',return_value=False))
        self.net=self.enterContext(patch.object(b,'uplinks',return_value=['wired']))
        self.enterContext(patch.object(b,'check_cli'))
        self.plan=Retry()
        self.queue=call('systemctl','--no-block','restart',b.UNIT,timeout=5)

    def tick(self,now):
        with patch.object(b.time,'clock_gettime',return_value=now):
            b.retry_tunnel(self.plan,self.stamp)

    def test_recovery_launch_stops_on_profile_mismatch(self):
        with patch.object(b,'secure_profile'),patch.object(b.os,'execve') as execute, \
                patch.object(b,'verify_profile',side_effect=RuntimeError('mismatch')):
            with self.assertRaisesRegex(RuntimeError,'mismatch'):
                b.launch()
            execute.assert_not_called()
            self.assertTrue(b.armed())

    def test_recovery_launch_rechecks_guard(self):
        with patch.object(b,'secure_profile'),patch.object(b.os,'execve') as execute,patch.object(b,'verify_profile') as verify:
            self.guard.side_effect=[True,False]
            with self.assertRaises(RuntimeError):
                b.launch()
            verify.assert_called_once()
            execute.assert_not_called()

    def test_delayed_protected_restart(self):
        self.tick(0)
        self.tick(5)
        self.run.assert_not_called()
        self.tick(10)
        self.tick(15)
        self.assertEqual(self.run.call_args_list,[call('nft','list','tables'),self.queue])
        self.guard.assert_called_once()
        self.assertTrue(b.armed())

    def test_foreground_takes_priority(self):
        self.tick(0)
        for name in ('lock','command.lock'):
            with (b.ROOT/name).open('rb') as f:
                self.assertTrue(b.try_lock(f))
                self.tick(10)
        self.run.assert_not_called()

    def test_stale_intent(self):
        self.tick(0)
        self.stamp-=1
        self.tick(10)
        self.run.assert_not_called()

    def test_disconnect_even_when_stop_fails(self):
        self.run.side_effect=RuntimeError('stop failed')
        with self.assertRaises(RuntimeError):
            b.perform('off','Toronto','on')
        self.assertFalse((b.RUNTIME/'reconnect').exists())
        self.assertTrue(b.armed())

    def test_disabled_or_unverified(self):
        self.tick(0)
        self.guard.return_value=False
        self.tick(10)
        self.guard.return_value=True
        self.run.return_value='table inet adguard_killswitch'
        self.tick(15)
        (b.RUNTIME/'guard.armed').unlink()
        self.tick(20)
        self.assertNotIn(self.queue,self.run.call_args_list)

    def test_foreign_tunnel_or_no_uplink(self):
        self.health.return_value=None
        self.tick(0)
        self.tick(10)
        self.net.return_value=[]
        self.health.return_value=False
        self.tick(20)
        self.tick(30)
        self.run.assert_not_called()

    def test_upgrade_only_for_verified_connection(self):
        with patch.object(b,'runtime'),patch.object(b,'arm'),patch.object(b,'apply_secondary'),patch.object(b,'guard_options'),patch.object(b,'host_network',return_value=True),patch.object(b,'tunnel_key') as key,patch.object(b,'inspect',return_value={'mode':'online'}):
            b.set_recovery(False)
            key.return_value=None
            b.adopt_guard(True)
            self.assertFalse((b.RUNTIME/'reconnect').exists())
            key.return_value=('1','2')
            b.adopt_guard(True)
            self.assertTrue((b.RUNTIME/'reconnect').exists())


class Health(unittest.TestCase):
    def test_only_probe_after_change(self):
        with patch.object(b,'run',side_effect=RuntimeError),patch.object(b.Path,'exists',return_value=True),patch.object(b,'tunnel_key',return_value=('1','2')),patch.object(b,'routed',return_value=True),patch.object(b,'public_ip',side_effect=RuntimeError) as probe:
            self.assertTrue(b.recovery_health(False))
            probe.assert_not_called()
            self.assertFalse(b.recovery_health(True))

    def test_provider_outage_alone_does_not_restart(self):
        with patch.object(b.Path,'exists',return_value=True),patch.object(b,'tunnel_key',return_value=('1','2')), \
                patch.object(b,'routed',return_value=True),patch.object(b,'public_ip',side_effect=RuntimeError),patch.object(b,'run') as backup:
            self.assertTrue(b.recovery_health(True))
            self.assertEqual(backup.call_args.args[2:4],('--interface','tun0'))
            backup.assert_called_once()

    def test_service_ownership(self):
        with patch.object(b.Path,'exists',return_value=False),patch.object(b,'run') as run:
            for state in ('inactive','deactivating','activating','unknown'):
                run.return_value=state
                self.assertIsNone(b.recovery_health(False))
            for state in ('active','failed'):
                run.return_value=state
                self.assertIs(b.recovery_health(False),False)

    def test_ignore_tunnel_routes(self):
        with patch.object(b,'run',return_value='[{"dev":"tun0"},{"dev":"tailscale0"},{"dev":"wired","flags":["linkdown"]},{"dev":"wifi"}]'):
            self.assertEqual(b.uplinks(),[('wifi','','')])
