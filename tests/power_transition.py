"""Power-source and resume races with a fake desktop, manual timers and no HID."""
from pathlib import Path
import runpy
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

# Reuse the fake logind and UPower desktop. No bus or real timers are needed.
harness = runpy.run_path(str(Path(__file__).with_name('power.py')))
power = harness['power']
engine = harness['engine']


class Transitions(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(engine, 'STATE', root / 'presets.json'))
        self.enterContext(patch.object(power.threading, 'Timer'))
        self.desktop = harness['Desktop']()
        self.device = SimpleNamespace(
            lock=threading.RLock(), last=dict(aura=True, matrix=True, brightness=True),
            ready=Mock(return_value=True), good=engine.startup.defaults(), playlist=None,
            server=None, _send=Mock(return_value={'ok': True}))
        self.ctrl = power.Power(self.device, engine, self.fail, lambda post: self.desktop)
        self.addCleanup(self.ctrl.stop)
        self.config = power.defaults()
        for profile in self.config.values():
            profile.update(action='auto', sleepMatrix='off')

    def start(self):
        self.assertTrue(self.ctrl.handle(dict(op='set_power', config=self.config))['ok'])

    def tick(self, key):
        token, _ = self.ctrl.timers[key]
        self.ctrl.event((key, token))
        return token

    def update(self, **state):
        vars(self.desktop).update(state)
        self.ctrl.event('refresh')

    def close(self):
        self.desktop.closed = True
        self.ctrl.event('lid')
        self.desktop.lock.assert_called_once()
        self.update(locked=True)
        self.tick('settle')

    def writes(self):
        return [c.args[0]['config'] for c in self.device._send.call_args_list]

    def test_closed_round_trip_preserves_guard_and_invalidates_old_pulses(self):
        self.start()
        self.close()
        original = self.ctrl.path.read_bytes()
        for source in ['battery', 'ac', 'battery', 'ac']:
            guard = self.ctrl.idle_guard
            token = self.ctrl.timers['pulse'][0]
            self.update(source=source)
            self.assertEqual(self.ctrl.active, source)
            self.assertEqual(self.ctrl.idle_guard.needs_session, source == 'battery')
            guard.close.assert_called_once()
            recent = self.writes()
            self.assertEqual(recent[-2]['mode'], 'off' if source == 'battery' else 'scene')
            self.ctrl.event(('pulse', token))
            self.assertEqual(recent, self.writes())
        self.update(closed=False)
        self.assertIsNone(self.ctrl.idle_guard)
        self.assertEqual(self.writes()[-2:], list(self.device.good.values()))
        self.assertEqual(self.ctrl.path.read_bytes(), original)
        self.desktop.suspend.assert_not_called()

    def test_change_to_sleep_and_back_does_not_fabricate_a_close(self):
        self.config['battery']['action'] = 'sleep'
        self.start()
        self.close()
        self.update(source='battery')
        self.assertIsNone(self.ctrl.idle_guard)
        self.assertNotIn('handle-lid-switch', self.ctrl.fds)
        self.update(source='ac')
        self.assertIsNone(self.ctrl.active)
        self.update(source='battery', closed=False)
        self.desktop.suspend.assert_not_called()
        self.desktop.closed = True
        self.ctrl.event('lid')
        self.tick('settle')
        self.desktop.suspend.assert_called_once()

    def test_duplicate_sleep_and_immediate_resleep_do_not_light_panel(self):
        self.start()
        self.ctrl.event('sleep')
        self.ctrl.event('sleep')
        self.assertEqual([s['mode'] for s in self.writes()], ['off'])
        self.ctrl.event('resume')
        wake = self.ctrl.timers['wake'][0]
        self.ctrl.event('sleep')
        self.ctrl.event(('wake', wake))
        self.assertTrue(self.ctrl.sleeping)
        self.assertFalse(self.ctrl.restore_pending)
        self.assertEqual([s['mode'] for s in self.writes()], ['off'])
        self.ctrl.event('resume')
        self.tick('wake')
        self.assertEqual(self.writes()[-1], self.device.good['matrix'])

    def test_transient_error_retries_only_matrix_and_resumes_same_playlist(self):
        # A single slide needs no scheduler thread.
        cfg = dict(target='matrix', mode='playlist', brightness=2, interval=7,
                   order='loop', items=[engine.startup.CLOCK])
        self.device.good['matrix'] = cfg
        player = self.device.playlist = engine._Playlist(cfg)
        player.commit()
        player.started -= 2
        self.start()
        self.close()
        self.ctrl.event('sleep')
        self.update(closed=False)
        self.ctrl.event('resume')
        self.device._send.side_effect = [{'ok': True}, {'ok': False}, {'ok': True}]
        self.tick('wake')
        self.assertTrue(self.ctrl.restore_pending)
        self.assertIsNone(self.device.playlist)
        self.assertEqual(self.ctrl.check_update(self.config)['code'], 'busy')
        self.tick('wake-retry')
        self.assertEqual([s['target'] for s in self.writes()[-3:]], ['aura', 'matrix', 'matrix'])
        self.assertEqual(self.device.playlist.generation, player.generation)
        self.assertAlmostEqual(self.device.playlist.status()['elapsed'], 2, delta=.25)
        self.assertFalse(self.ctrl.restore_pending)
        self.assertFalse(self.ctrl.light_warning)

    def test_paused_lighting_stays_dark_during_retry(self):
        self.start()
        pause = self.ctrl.play.underlay = power.Playback(self.device)
        pause.capture_matrix()
        pause.keys.add('aura')
        self.ctrl.event('sleep')
        self.ctrl.event('resume')
        self.device._send.side_effect = [{'ok': False}, {'ok': True}, {'ok': True}]
        self.tick('wake')
        self.tick('wake-retry')
        self.assertEqual([s['mode'] for s in self.writes()], ['off', 'off', 'custom', 'off'])
        self.assertEqual(self.writes()[-2]['pixels'], '00'*810)
        self.assertEqual(pause.keys, {'aura', 'matrix'})
        self.assertFalse(self.ctrl.restore_pending)

    def test_sleep_during_retry_cancels_stale_attempt(self):
        self.start()
        self.ctrl.event('sleep')
        self.ctrl.event('resume')
        self.device._send.return_value = {'ok': False}
        self.tick('wake')
        stale = self.ctrl.timers['wake-retry'][0]
        self.ctrl.event('sleep')
        self.ctrl.event(('wake-retry', stale))
        self.assertEqual(len(self.writes()), 2)
        self.assertFalse(self.ctrl.timers)
        self.device._send.return_value = {'ok': True}
        self.ctrl.event('resume')
        self.tick('wake')
        self.assertEqual(self.writes()[-1], self.device.good['matrix'])

    def test_persistent_failure_releases_busy_without_loop(self):
        self.start()
        self.ctrl.event('sleep')
        self.ctrl.event('resume')
        self.device._send.return_value = {'ok': False}
        self.tick('wake')
        self.ctrl.event('resume')  # A duplicate notice cannot renew the budget.
        self.tick('wake-retry')
        self.assertEqual(len(self.writes()), 3)
        self.assertFalse(self.ctrl.timers)
        self.assertFalse(self.ctrl.play.keys)
        self.assertFalse(self.ctrl.restore_pending)
        self.assertEqual(self.ctrl.light_warning, power.RESTORE_FAILED)

    def test_broken_channel_never_retried(self):
        self.start()
        self.ctrl.event('sleep')
        self.ctrl.event('resume')
        self.device._send.side_effect = TimeoutError
        self.device._close = Mock(side_effect=lambda: setattr(self.device.ready, 'return_value', False))
        self.tick('wake')
        self.device._close.assert_called_once()
        self.assertFalse(self.ctrl.restore_pending)
        self.assertFalse(self.ctrl.timers)
        self.assertEqual(self.ctrl.light_warning, power.RESTORE_FAILED)

    def test_config_preflight_does_not_save_or_arm_lid(self):
        self.assertIsNone(self.ctrl.check_update(self.config))
        self.desktop.can_lock.return_value = False
        self.assertEqual(self.ctrl.check_update(self.config)['code'], 'no_lock')
        self.desktop.closed = True
        self.assertEqual(self.ctrl.check_update(self.config)['code'], 'busy')
        self.assertFalse(self.ctrl.path.exists())
        self.assertFalse(self.ctrl.fds)
        self.assertFalse(self.writes())
        self.desktop.suspend.assert_not_called()
        self.desktop.lock.assert_not_called()


if __name__ == '__main__':
    unittest.main()
