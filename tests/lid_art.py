"""Offline: snapshot validation, trapezoid geometry, temporary frames and resume."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


BASE = Path(__file__).resolve().parents[1] / 'src'
spec = importlib.util.spec_from_file_location('lighting_test_session', BASE / 'session.py')
session = importlib.util.module_from_spec(spec)
spec.loader.exec_module(session)
engine, power, sign = map(session.local_module, ('engine', 'power', 'signage'))
M = dict(target='matrix', brightness=2)
ICON = dict(icon='coffee', rate=79, invert=False, motion='sand', axis='physical', sandOrder='rows')
PIXELS = bytes((i * 41) % 256 for i in range(810))
ART = {'icon': ICON, 'custom': {'pixels': PIXELS.hex()}}
PULSE = dict(intermittent=True, interval=30, duration=4)


def profiles():
    config = power.defaults()
    for source, mode in zip(power.SOURCES, ART):
        p = config[source]
        p['action'] = 'auto'
        m = p['matrix']
        m.update(mode=mode, **deepcopy(ART))
        m['timing'].update(icon=PULSE.copy(), custom=PULSE.copy())
    return config


class Artwork(unittest.TestCase):
    def test_validate_and_preserve_unchanged_profiles(self):
        for cfg in (power.defaults(), profiles()):
            self.assertEqual(power.validate(json.loads(json.dumps(cfg)), engine.bridge), cfg)
        for key, value in [
                ('icon', dict(ICON, axis='diagonal')), ('icon', dict(ICON, brightness=2)),
                ('icon', dict(ICON, rotate180=True)), ('icon', dict(ICON, icon='unknown')),
                ('icon', dict(ICON, motion='static')), ('icon', dict(ICON, invert=1)),
                ('icon', dict(ICON, timing=PULSE)), ('custom', {}), ('custom', None),
                ('custom', dict(pixels='fa'*809)), ('custom', dict(pixels='zz'*810)),
                ('custom', dict(pixels='aa'*810, rate=0)), ('custom', dict(pixels='00'*810, mode='live'))]:
            p = profiles()
            p['battery']['matrix'][key] = value
            with self.assertRaises(ValueError):
                power.validate(p, engine.bridge)
        for key in ART:
            p = profiles()
            del p['ac']['matrix']['timing'][key]
            with self.assertRaises(ValueError):
                power.validate(p, engine.bridge)
            p = power.defaults()
            p['ac']['matrix']['mode'] = key
            with self.assertRaises(ValueError):
                power.validate(p, engine.bridge)

    def test_exact_center_and_edge_fit(self):
        for background in (0, 255):
            canvas = bytearray([background]) * 810
            expected = canvas.copy()
            for pt, value in [((30, 0), 19), ((23, 14), 93), ((33, 7), 130), ((14, 13), 42)]:
                canvas[sign._ADDRESS[pt]] = value
                u, d = pt
                expected[sign._ADDRESS[67 - u, 14 - d]] = value
            self.assertEqual(power.turn_drawing(canvas.hex()), expected.hex())
        canvas = bytearray(810)
        canvas[sign._ADDRESS[0, 0]] = 19
        canvas[sign._ADDRESS[67, 0]] = 201
        turned = bytes.fromhex(power.turn_drawing(canvas.hex()))
        self.assertEqual((turned[sign._ADDRESS[53, 14]], turned[sign._ADDRESS[14, 14]]), (19, 201))
        for point in ((0, 0), (67, 0), (14, 14), (53, 14)):
            canvas[sign._ADDRESS[point]] = 255
        self.assertEqual(bytes.fromhex(power.turn_drawing(canvas.hex())).count(255), 4)
        for value in ('00', '7c', 'ff'):
            self.assertEqual(power.turn_drawing(value * 810), value * 810)

    @unittest.skipUnless(shutil.which('node'), 'Node.js unavailable')
    def test_renderers_match_in_both_directions(self):
        cases = []
        for m in ('still', 'bounce', 'arrows', 'scroll', 'rise', 'sand', 'type', 'pulse'):
            for turn in (False, True):
                for invert in (False, True):
                    cfg = dict(M, mode='icon', motion=m, icon='coffee', rate=90,
                               invert=invert, rotate180=turn)
                    if m in ('rise', 'sand'):
                        cfg.update(axis='physical')
                    if m == 'sand':
                        cfg.update(sandOrder='height')
                    for t in (.27, .94, 2.15):
                        cases.append((cfg, t))
        drawings = [PIXELS.hex(), '00'*401 + '44' + '00'*408, 'ff'*810, 'ff'*809+'00']
        script = """global.window=global;
            for(const name of ['art','gravity','signage'])require('./'+name+'.js');
            const [cases,drawings]=JSON.parse(require('fs').readFileSync(0,'utf8'));
            for(const [cfg,t] of cases)process.stdout.write(Buffer.from(Signage.render(cfg,t)));
            for(const hex of drawings)process.stdout.write(Buffer.from(Signage.turnDrawing(Buffer.from(hex,'hex'))));
        """
        received = subprocess.check_output(['node', '-e', script], cwd=BASE,
                                           input=json.dumps((cases, drawings)).encode())
        expected = [sign.render(cfg, t) for cfg, t in cases]
        expected.extend(bytes.fromhex(power.turn_drawing(raw)) for raw in drawings)
        self.assertEqual(received, b''.join(expected))

    def test_transient_only(self):
        control = session.Controller(Mock(), {'193b': 11}, Mock())
        self.addCleanup(control.close)
        control.sign = sign
        original = dict(M, mode='custom', pixels=PIXELS.hex())
        control.apply(original)
        icon = dict(M, mode='icon', icon='music', rate=0, motion='still', rotate180=True)
        for bad in [dict(icon, rotate180=1), dict(icon, icon='bad'), dict(icon, timing=PULSE),
                    dict(icon, brightness=4), dict(original, rotate180=True)]:
            with self.assertRaises(ValueError):
                control.apply(bad, lid_matrix=True)
        with self.assertRaises(ValueError):
            control.apply(icon)
        self.assertTrue(control.apply(icon, lid_matrix=True)['ok'])
        control.lights.frame.assert_called_with(sign.render(icon, 0))
        self.assertNotEqual(sign.render(icon, 0), sign.render(dict(icon, rotate180=False), 0))
        self.assertIs(control.last_matrix, original)
        control.close()
        control.lights.frame.assert_called_with(PIXELS)

    def test_unequal_playlist_resumes_after_lid_art_and_power_change(self):
        matrix = dict(M, mode='playlist', interval=7, durations=[2, 19, 4],
                      order='loop', items=[dict(M, mode='icon', **ICON),
                          dict(M, mode='custom', pixels='44'*810), dict(M, mode='builtin')])
        player = engine._Playlist(matrix)
        player.commit()
        player.commit()
        player.started -= 11
        good = dict(matrix=matrix, aura=session.DEFAULT_WAVE)
        d = SimpleNamespace(ready=lambda: True, good=deepcopy(good), server=None, playlist=player,
                            last=dict(matrix=True, aura=True, brightness=True),
                            _advance=Mock(), _send=Mock(return_value={'ok': True}))
        config = profiles()
        play = power.Playback(d)
        self.assertTrue(play.start(config['ac']))
        self.assertTrue(player.stop.is_set())
        d._send.assert_called_with(dict(op='lid_matrix', config=dict(M, mode='icon', **ICON, rotate180=True)))
        play.pulse(False)
        d._send.assert_called_with(dict(op='push', config=dict(M, mode='custom', pixels='00'*810)))
        self.assertTrue(play.start(config['battery'], battery=True))
        d._send.assert_called_with(dict(op='push', config=dict(M, mode='custom',
                                                               pixels=power.turn_drawing(PIXELS.hex()))))
        config['battery']['matrix']['rotate180'] = False
        self.assertTrue(play.start(config['battery'], battery=True))
        d._send.assert_called_with(dict(op='push', config=dict(M, mode='custom', pixels=PIXELS.hex())))
        with patch.object(power.threading, 'Thread') as thread:
            self.assertTrue(play.restore())
            thread.assert_called_once_with(target=d._advance, args=(d.playlist,), daemon=True)
        self.assertEqual(d.good, good)
        self.assertEqual((d.playlist.index,d.playlist.interval,d.playlist.next), (1,19,2))
        self.assertAlmostEqual(d.playlist.status()['elapsed'], 11., delta=.5)
        d._send.assert_called_with(dict(op='push', config=matrix['items'][1]))


if __name__ == '__main__':
    unittest.main(verbosity=2)
