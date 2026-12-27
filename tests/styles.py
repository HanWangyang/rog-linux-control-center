"""Matrix styles at the API, preset and restart boundaries. No devices or sockets."""
import importlib.util
import io
import itertools
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1] / 'src'


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bridge = load('bridge')
live = load('live')
TEXT = dict(target='matrix', mode='text', text='开会中', layout='diagonal', lines=1, rate=0)
ICON = dict(target='matrix', mode='icon', icon='car', rate=60)
CLOCK = dict(target='matrix', mode='clock', layout='diagonal', seconds=False)
MOTIONS = ('still', 'scroll', 'type', 'rise', 'sand', 'bounce', 'pulse')


class StyleValidation(unittest.TestCase):
    def check_config(self, msg, expected, ttl=0):
        cfg, lifetime = live.validate(msg.copy())
        self.assertEqual((cfg, lifetime), (expected, ttl))
        # Only the authenticated app supplies brightness for a live frame.
        self.assertEqual(bridge.validate(dict(cfg, brightness=2)), dict(expected, brightness=2))

    def test_legacy_defaults(self):
        self.check_config(dict(mode='icon', icon='car'), ICON)
        self.check_config(dict(mode='clock'), CLOCK)
        self.check_config(dict(mode='text', text='开会中'), TEXT)
        self.check_config(dict(mode='text', text='正在开会'), dict(TEXT, text='正在开会', rate=50))
        for cfg in (TEXT, ICON):
            self.check_config(dict(cfg, invert=True), dict(cfg, invert=True))

    def test_clock(self):
        for face, size, layout, seconds in itertools.product(
                ('clean', 'digital', 'bold'), ('small', 'large'),
                ('diagonal', 'horizontal'), (False, True)):
            cfg = dict(CLOCK, face=face, size=size, layout=layout, seconds=seconds)
            with self.subTest(cfg=cfg):
                self.check_config(dict(cfg, ttl=86400), cfg, ttl=86400)
        for style in (dict(face='bold'), dict(size='small')):
            self.check_config(dict(mode='clock', **style), dict(CLOCK, **style))
        for zone in ('local', 'UTC', 'Asia/Shanghai', 'America/Argentina/Buenos_Aires', 'Etc/GMT+4'):
            self.check_config(dict(mode='clock', timezone=zone), dict(CLOCK, timezone=zone))

    def test_motion_defaults_and_explicit_rates(self):
        for base in (TEXT, ICON):
            for motion in MOTIONS + (('arrows',) if base == ICON else ()):
                with self.subTest(mode=base['mode'], motion=motion):
                    msg = dict(base, motion=motion)
                    del msg['rate']
                    self.check_config(msg, dict(msg, rate=0 if motion == 'still' else 100))
                    for rate, invert in itertools.product((0, 1, 200), (False, True)):
                        cfg = dict(msg, rate=rate, invert=invert)
                        self.check_config(dict(cfg, ttl=10), cfg, ttl=10)

    def test_motion_axis_independent_of_layout(self):
        forms = [ICON] + [dict(TEXT, layout=layout) for layout in live.LAYOUTS]
        for base, motion, axis in itertools.product(forms, ('rise', 'sand'), ('strip', 'physical')):
            cfg = dict(base, motion=motion, axis=axis, rate=110)
            with self.subTest(cfg=cfg):
                self.check_config(dict(cfg, ttl=15), cfg, ttl=15)

    def test_invalid_styles_and_wrong_modes(self):
        cases = [
            (CLOCK, 'face', ['mono', 'BOLD', '', 0, False, None, ['clean'], {}]),
            (CLOCK, 'size', ['medium', '', 1, True, None, ['small'], {}]),
            (CLOCK, 'layout', ['vertical']), (CLOCK, 'seconds', [0, 1, 'false']),
            (CLOCK, 'timezone', [None, {}, [], 1, False, '', 'UTC ', 'Asia/No_Such_Zone',
                                 '/etc/localtime', '../etc/passwd', 'Asia//Tokyo', 'UTC\x00',
                                 'Asia/../UTC', 'right/UTC', 'posix/UTC', 'A'*256]),
            (TEXT, 'timezone', ['UTC']), (ICON, 'timezone', ['local']),
            (TEXT, 'motion', ['arrows']),
        ]
        for base in (TEXT, ICON):
            cases.append((dict(base, motion='sand'), 'axis', ['vertical', 'PHYSICAL', '', 0, True, None, [], {}]))
            cases.append((dict(base,motion='sand'),'sandOrder',['',None,False,'bottom',3,[],{}]))
            cases.append((dict(base,motion='rise'),'sandOrder',['rows','sweep','height']))
            cases.append((base, 'axis', ['strip', 'physical']))
            for motion in ('still', 'type', 'scroll', 'bounce', 'pulse'):
                cases.append((dict(base, motion=motion), 'axis', ['physical']))
            cases.extend([(base, 'motion', ['blink', '', 0, True, None, ['still'], {}]),
                          (base, 'invert', [0, 1, 'false', None, [], {}]),
                          (base, 'rate', [-1, 201, True, 1.5, '100', None])])
        for base in (TEXT, ICON, dict(target='matrix', mode='levels', levels=[0]*16),
                     dict(target='matrix', mode='custom', pixels='00'*810)):
            if base==TEXT:
                cases.extend([(base,'size',['normal',0,[]]),(base,'face',['bold','clean',False])])
            else:
                cases.extend([(base, 'size', ['small']), (base, 'face', ['bold'])])
            if base['mode'] not in ('text', 'icon'):
                cases.extend([(base, 'invert', [True]), (base, 'motion', ['pulse'])])
        cases.extend([(CLOCK, 'invert', [False]), (CLOCK, 'motion', ['still']),
                      (CLOCK, 'axis', ['strip', 'physical']), (dict(ICON, motion='arrows'), 'axis', ['strip'])])
        for base, key, values in cases:
            for value in values:
                msg = dict(base, **{key: value})
                with self.subTest(mode=base['mode'], field=key, value=value):
                    with self.assertRaises(ValueError):
                        live.validate(msg)
                    with self.assertRaises(ValueError):
                        bridge.validate(dict(msg, brightness=2))

    def test_live_cli(self):
        cases = [
            (['text', '开会中', '--motion', 'sand', '--invert'], dict(TEXT, motion='sand', invert=True, rate=100)),
            (['text', '开会中', '--motion', 'sand', '--axis', 'physical'],
             dict(TEXT, motion='sand', axis='physical', rate=100)),
            (['icon', 'car', '--motion', 'rise', '--axis', 'strip'],
             dict(ICON, motion='rise', axis='strip', rate=100)),
            (['icon', 'car', '--motion', 'arrows', '--rate', '25'], dict(ICON, motion='arrows', rate=25)),
            (['clock', '--seconds', '--face', 'digital', '--size', 'small'],
             dict(CLOCK, seconds=True, face='digital', size='small')),
            (['clock', '--timezone', 'local'], dict(CLOCK, timezone='local')),
            (['clock', '--seconds', '--timezone', 'Europe/Paris'],
             dict(CLOCK, seconds=True, timezone='Europe/Paris')),
            (['clock'], CLOCK), (['icon', 'car'], ICON),
        ]
        for args, expected in cases:
            with self.subTest(args=args), patch.object(sys, 'argv', ['live.py', *args, '--ttl', '9']), \
                    patch.object(sys, 'stdout', io.StringIO()), patch.object(live, 'send', return_value={'ok': True}) as send:
                self.assertEqual(live.main(), 0)
                send.assert_called_once()
                self.check_config(send.call_args.args[0], expected, ttl=9)


class StyleRecovery(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        cfg = root / 'cfg'
        self.enterContext(patch.dict(os.environ, HOME=str(root), XDG_CONFIG_HOME=str(cfg),
            XDG_RUNTIME_DIR=str(root), XDG_DATA_HOME=str(root/'data'), XDG_CACHE_HOME=str(root/'cache')))
        self.app = load('engine')
        self.app.STATE = cfg/'rog-lighting'/'presets.json'
        self.app.bridge.status = lambda: dict(aura=True, matrix=True, brightness=3)
        self.enterContext(patch.object(self.app.subprocess, 'Popen', side_effect=AssertionError('unexpected launch')))
        self.session = self.open_session()
        self.session.settings('set_startup', dict(mode='open'))

    def open_session(self):
        session = self.app.DeviceSession()
        session.connect_settings()
        session.last = dict(aura=True, matrix=True, brightness=True)
        session.ready = lambda: True
        session._send = Mock(return_value={'ok': True})
        return session

    def test_old_and_new_presets_restore_exactly(self):
        cases = [TEXT, ICON, CLOCK, dict(TEXT, motion='rise', rate=90, invert=True),
                 dict(TEXT, motion='sand', axis='physical', rate=95, invert=True, sandOrder='height'),
                 dict(ICON, motion='sand', axis='strip', rate=70, invert=False, sandOrder='rows'),
                 dict(target='matrix',mode='alternate',angle=45,width=3,gap=5,rate=85,direction='left',floor=0,peak=255),
                 dict(ICON, motion='rise', axis='strip', rate=70, invert=False),
                 dict(ICON, motion='bounce', invert=False),
                 dict(CLOCK, timezone='local'), dict(CLOCK, timezone='America/New_York'),
                 dict(CLOCK, layout='horizontal', seconds=True, face='bold', size='small')]
        for i, base in enumerate(cases):
            cfg = dict(base, brightness=2)
            with self.subTest(cfg=cfg):
                self.app.change_presets('save', dict(name=f'灯效 {i}', config=cfg))
                saved = self.app.read_presets()[0]['config']
                self.assertEqual(saved, cfg)
                self.assertTrue(self.session.request('apply', saved)['ok'])
                reopened = self.open_session()
                restored = reopened._recover()
                self.assertEqual(restored['restored']['matrix'], cfg)
                reopened._send.assert_called_with(dict(op='apply', config=cfg))
        self.assertEqual([p['config'] for p in self.app.read_presets()],
                         [dict(base, brightness=2) for base in reversed(cases)])

    def test_bad_style_preserves_files_and_prevents_restore(self):
        cfg = dict(CLOCK, brightness=2, face='digital', size='small')
        self.app.change_presets('save', dict(name='时钟', config=cfg))
        self.assertTrue(self.session.request('apply', cfg)['ok'])
        path = self.session.prefs.path
        before = self.app.STATE.read_bytes(), path.read_bytes()
        broken = dict(cfg, size='medium')
        with self.assertRaises(ValueError):
            self.app.change_presets('save', dict(name='无效', config=broken))
        with self.assertRaises(ValueError):
            self.session.prefs.remember(broken)
        self.assertEqual((self.app.STATE.read_bytes(), path.read_bytes()), before)
        data = json.loads(before[1])
        data['effects']['matrix'] = broken
        path.write_text(json.dumps(data))
        reopened = self.open_session()
        self.assertTrue(reopened._recover()['warning'])
        reopened._send.assert_not_called()


if __name__ == '__main__':
    unittest.main()
