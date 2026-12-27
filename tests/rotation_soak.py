"""Run long mixed rotations through the real tray, power handlers and scheduler.

Use isolated preferences, a simulated desktop and a recording HID transport.
Only the scheduler workers are real threads. Their next deadline is a barrier:
the test advances monotonic time instead of waiting for a wall-clock timeout.
"""
import importlib.util
import os
from pathlib import Path
import queue
import random
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location('resident', Path(__file__).resolve().parents[1] / 'src' / 'resident.py')
resident = importlib.util.module_from_spec(spec)
spec.loader.exec_module(resident)
engine, power = resident.engine, resident.power


class Deadline:
    def __init__(self):
        self.delays = queue.Queue()
        self.ticks = queue.Queue()

    def wait(self, delay):
        self.worker = threading.current_thread()
        self.delays.put(delay)
        return self.ticks.get()

    def set(self):
        self.ticks.put(True)

    def expire(self):
        self.ticks.put(False)


def rotation(order):
    base = dict(target='matrix', brightness=2)
    slides = [dict(base, mode='text', text=f'任务 {n}', layout='diagonal', lines=1, rate=0)
              for n in range(16)]
    slides += [
        dict(base, mode='icon', icon='coffee', motion='sand', axis='physical', rate=85),
        dict(base, mode='icon', icon='heart', motion='bounce', rate=70),
        dict(base, mode='custom', pixels='22' * 810),
        dict(base, mode='custom', pixels='bb' * 810),
        dict(engine.startup.CLOCK, timezone='Asia/Shanghai'),
        dict(base, mode='scroll', rate=65),
        dict(base, mode='alternate', rate=120),
        dict(base, mode='builtin'),
    ]
    return dict(base, mode='playlist', interval=7, items=slides, order=order,
                durations=[*range(2,25),3600])


class RotationSoak(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'lighting'
        self.enterContext(patch.object(engine, 'STATE', folder / 'presets.json'))
        self.enterContext(patch.object(engine, 'random', random.Random(801)))
        self.enterContext(patch.object(engine.bridge, 'status', return_value=dict(
            aura=True, matrix=True, brightness=3)))
        self.enterContext(patch.object(engine, 'access', SimpleNamespace(
            available=lambda: True, account_supported=lambda: False, remembered=lambda: False)))
        # Patch module references, never threading.Event or time.monotonic globally.
        self.now = 0
        clock = SimpleNamespace(monotonic=lambda: self.now)
        for module in (engine, power):
            self.enterContext(patch.object(module, 'time', clock))
            self.enterContext(patch.object(module, 'threading', SimpleNamespace(
                Event=Deadline, Thread=threading.Thread, Timer=Mock(), RLock=threading.RLock)))
        self.enterContext(patch.object(resident, 'threading', SimpleNamespace(
            Event=threading.Event, Thread=Mock())))
        self.controller = c = resident.Controller()
        self.session = d = c.session
        self.writes = []
        d.proc = Mock()
        d.proc.poll.return_value = None
        d.last = dict(ready=True, aura=True, matrix=True, brightness=True)
        d._send = self.send
        d.good = engine.startup.defaults()
        d.prefs.save(dict(mode='open', effects=d.good))
        self.addCleanup(d.close)
        self.power = p = c.power
        self.desktop = desktop = p.desktop = Mock(spec=power.Desktop)
        desktop.closed = False
        desktop.state.side_effect = lambda: ('battery', desktop.closed, desktop.closed, 'session')
        desktop.acquire.side_effect = lambda kind: os.open(os.devnull, os.O_RDONLY)
        desktop.can_lock.return_value = True
        desktop.idle_policy.return_value = True
        desktop.guard.return_value.needs_session = True
        p.config['battery'].update(action='auto', sleepMatrix='off')
        self.addCleanup(p.stop)
        p.event('refresh')
        c.snapshot()

    def send(self, msg):
        cfg = msg['config'].copy()
        if msg['op'] == 'lid_matrix':
            self.assertIs(cfg.pop('rotate180'), True)
        engine.bridge.validate(cfg)
        self.writes.append(msg)
        return dict(ok=True)

    def pin(self, name, cfg):
        return engine.change_presets('save', dict(name=name, config=cfg, pinned=True))[0]['id']

    def activate(self, key):
        result = self.controller.perform_shortcut(key)
        self.assertTrue(result['ok'], result.get('error'))
        self.controller.snapshot()
        return result

    def armed(self):
        # Synchronize with _advance after each commit/restore, including the
        # replacement worker started when returning from a lid or dark overlay.
        player = self.session.playlist
        self.assertIsNotNone(player)
        wait = player.stop.delays.get(timeout=4)
        state = self.session.status()['playlist']
        self.assertEqual(wait, state['interval'] - state['elapsed'])
        return state

    def advance(self, state):
        self.now += state['interval'] - state['elapsed']
        self.session.playlist.stop.expire()
        updated = self.armed()
        self.assertEqual(updated['generation'], state['generation'])
        self.assertEqual(updated['index'], state['next'])
        self.assertEqual(updated['elapsed'], 0)
        return updated

    def pause_cycle(self, dark, sleep):
        self.now += 1.25
        before = self.session.status()['playlist']
        old_worker = self.session.playlist.stop.worker
        if dark:
            self.assertTrue(self.activate('toggle_dark')['dark'])
        p = self.power
        self.desktop.closed = True
        p.event('lid')
        self.assertEqual(p.active, 'battery')
        old_worker.join(timeout=3)
        self.assertFalse(old_worker.is_alive())
        self.assertIsNone(self.session.playlist)
        self.assertEqual(self.writes[-1]['op'], 'lid_matrix')
        self.now += 3
        token = p.timers['pulse'][0]
        p.event(('pulse', token))
        self.assertEqual(self.writes[-1]['config']['pixels'], '00'*810)
        stale = p.timers['pulse'][0]
        if sleep:
            p.event('sleep')
            self.assertEqual(self.writes[-1]['config']['mode'], 'off')
            self.assertIsNone(self.session.playlist)
        self.now += 3601
        self.desktop.closed = False
        if sleep:
            p.event('resume')
            self.assertIsNone(self.session.playlist)
            self.now += 1.1
            p.event(('wake', p.timers['wake'][0]))
        else:
            p.event('lid')
        count = len(self.writes)
        p.event(('pulse', stale))
        self.assertEqual(len(self.writes), count)
        if dark:
            self.assertIsNone(self.session.playlist)
            self.assertEqual(self.writes[-1]['config']['pixels'], '00'*810)
            self.assertFalse(self.activate('toggle_dark')['dark'])
        after = self.armed()
        self.assertEqual(after, before)
        return after

    def test_full_lists_across_overlays(self):
        for order in ('loop', 'random'):
            cfg = rotation(order)
            key = self.pin(order, cfg)
            self.activate(key)
            state = self.armed()
            expected = list(range(len(cfg['items'])))
            play_time = 0
            with patch.object(self.session.prefs, 'save', wraps=self.session.prefs.save) as writes:
                for lap in range(24):
                    seen = []
                    for slot in expected:
                        if slot == lap:
                            state = self.pause_cycle(dark=bool(lap & 1), sleep=bool(lap & 2))
                        i = state['index']
                        seen.append(i)
                        self.assertNotEqual(i, state['next'])
                        self.assertEqual(state['interval'], cfg['durations'][i])
                        item = cfg['items'][i]
                        op = 'apply' if item['mode']=='builtin' else 'push'
                        self.assertEqual(self.writes[-1], dict(op=op, config=item))
                        play_time += state['interval']
                        state = self.advance(state)
                    self.assertEqual(seen if order == 'loop' else sorted(seen), expected)
                writes.assert_not_called()
            self.assertGreater(play_time, 86400)
            self.assertEqual(self.session.prefs.read()['effects']['matrix'], cfg)
            self.assertEqual(self.controller.tray_state()['active'], key)

    def test_tray_switch_from_blackout_and_stale_tick(self):
        old = rotation('loop')
        new = rotation('random')
        new['items'].reverse()
        new['durations'].reverse()
        first = self.pin('first', old)
        second = self.pin('second', new)
        zone = dict(self.session.good['aura']['eye'], color='#234567')
        keyboard = self.pin('keyboard', dict(target='parts', zones=dict(keyboard=zone)))
        self.activate(first)
        state = self.advance(self.armed())
        self.now += 1
        self.assertTrue(self.activate('toggle_dark')['dark'])
        self.now += 600
        self.assertFalse(self.activate(keyboard)['dark'])
        self.assertEqual(self.armed(), dict(state, elapsed=1))
        self.assertEqual(self.session.good['aura']['keyboard'], zone)

        # A deadline already queued on the old worker cannot replace the
        # preset selected while that worker is waiting for the session lock.
        with self.session.lock:
            previous = self.session.playlist
            previous.stop.expire()
            self.assertTrue(self.activate('toggle_dark')['dark'])
            self.assertFalse(self.activate(second)['dark'])
        previous.stop.worker.join(timeout=3)
        self.assertFalse(previous.stop.worker.is_alive())
        current = self.armed()
        self.assertNotEqual(current['generation'], state['generation'])
        # Only matrix was replaced. Its first slide is sent before the
        # unchanged RGB scene is restored from blackout.
        self.assertEqual(self.writes[-2]['config'], new['items'][current['index']])
        self.assertEqual(self.writes[-1]['config'], self.session.good['aura'])
        for _ in range(48):
            current = self.advance(current)
            self.assertEqual(self.writes[-1]['config'], new['items'][current['index']])
        self.assertEqual(self.session.prefs.read()['effects']['matrix'], new)
        self.assertEqual(self.controller.tray_state()['active'], second)


if __name__ == '__main__':
    unittest.main(verbosity=2, buffer=True)
