"""Desktop presets and tray bridge with a temporary profile and no hardware."""
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid


base = Path(__file__).resolve().parents[1] / 'src'
spec = importlib.util.spec_from_file_location('app', base/'app.py')
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
engine = app.engine


class Storage(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(engine, 'STATE', root/'presets.json'))
        self.combo = dict(target='combo', **app.startup.defaults())
        self.rgb = self.combo['aura']
        self.clock = self.combo['matrix']

    def test_previous_format_update_copy_pin_and_remove(self):
        key = uuid.uuid4().hex
        old = dict(id=key, name='Work', config=self.clock)
        engine.STATE.write_text(json.dumps([old]))
        self.assertEqual(engine.read_presets(), [dict(old, pinned=False)])
        rows = engine.change_presets('pin', dict(key=key, pinned=True))
        self.assertTrue(rows[0]['pinned'])
        rows = engine.change_presets('save', dict(key=key, name='Work', config=self.combo))
        self.assertEqual(rows, [dict(old, config=self.combo, pinned=True)])
        self.assertEqual(engine.read_presets(), rows)
        self.assertEqual(engine.STATE.stat().st_mode & 0o777, 0o600)
        for invalid in [dict(name='work'), dict(key='old', name='ABC'), dict(key=None, name='C')]:
            with self.assertRaises(ValueError):
                engine.change_presets('save', dict(invalid, config=self.clock))
        copy = engine.change_presets('save', dict(name='Work 2', config=self.rgb))
        self.assertNotEqual(copy[0]['id'], key)
        self.assertEqual(copy[1:], rows)
        with self.assertRaises(ValueError):
            engine.change_presets('save', dict(key=key, name='Work 2', config=self.clock))
        self.assertEqual(engine.change_presets('remove', dict(key=key)), copy[:1])
        for op in ('remove', 'pin'):
            with self.assertRaises(ValueError):
                engine.change_presets(op, dict(key=key, pinned=True))

    def test_icon_metadata_round_trip(self):
        keys = ('home','code','work','meeting','book','game','video','focus','moon','coffee')
        self.assertCountEqual(engine.PRESET_ICONS, keys)
        self.assertCountEqual(app.indicator.PRESET_SYMBOLS, keys)
        row = engine.change_presets('save', dict(name='工作', icon='work', config=self.combo))[0]
        original = row['id']
        for icon in keys:
            row = engine.change_presets('save', dict(key=original, name='工作', config=self.combo, icon=icon))[0]
            self.assertEqual(row['icon'], icon)
            self.assertEqual(engine.read_presets(), [row])
            self.assertEqual(row['config'], self.combo)
        for op, params in [('pin', dict(pinned=True)), ('save', dict(name='更新', config=self.rgb))]:
            row = engine.change_presets(op, dict(params, key=original))[0]
            self.assertEqual(row['icon'], keys[-1])
            self.assertTrue(row['pinned'])
        copy = engine.change_presets('save', dict(name='另一套', config=self.clock, icon='moon'))[0]
        self.assertNotEqual(copy['id'], original)
        self.assertEqual(copy['icon'], 'moon')
        self.assertEqual(engine.read_presets(), [copy, row])

    def test_unknown_icon_rejected_without_rewriting(self):
        row = engine.change_presets('save', dict(name='工作', icon='work', config=self.combo))[0]
        before = engine.STATE.read_bytes()
        for icon in ('/tmp/test', 'unknown', 'code ', '', 'home.svg', '<svg/>', True, 1, None, [], {}):
            with self.subTest(icon=icon), self.assertRaises(ValueError):
                engine.change_presets('save', dict(key=row['id'], name='工作', icon=icon, config=self.clock))
            self.assertEqual(engine.STATE.read_bytes(), before)
        bad = json.dumps([dict(row, icon='bad')])
        engine.STATE.write_text(bad)
        with self.assertRaises(ValueError):
            engine.change_presets('pin', dict(key=row['id'], pinned=True))
        self.assertEqual(engine.STATE.read_text(), bad)

    def test_pin_beyond_three_and_explicit_unpin(self):
        for name, cfg in [('RGB', self.rgb), ('点阵', self.clock), ('整机', self.combo)]:
            original = engine.change_presets('save', dict(name=name, config=cfg, pinned=True))
        extra = engine.change_presets('save', dict(name='Extra', config=self.combo))[0]
        self.assertFalse(extra['pinned'])
        for bad in (1, 0, None, 'true'):
            with self.assertRaises(ValueError):
                engine.change_presets('pin', dict(key=extra['id'], pinned=bad))
        engine.change_presets('pin', dict(key=extra['id'], pinned=True))
        self.assertEqual(engine.read_presets(), [dict(extra, pinned=True), *original])
        engine.change_presets('pin', dict(key=original[-1]['id'], pinned=False))
        records = engine.read_presets()
        self.assertEqual(records[-1], dict(original[-1], pinned=False))
        self.assertTrue(all(r['pinned'] for r in records[:-1]))

    def test_strict_desktop_wrapper(self):
        with self.assertRaises(ValueError):
            engine.validate_config(self.combo)
        self.assertEqual(engine.validate_preset(self.combo), self.combo)
        for invalid in [
            dict(target='combo', aura=self.rgb), dict(self.combo, power={}),
            dict(self.combo, startup='login'), dict(self.combo, auth=True),
            dict(self.combo, matrix=dict(self.clock, sleep_rgb={})),
            dict(self.combo, matrix=self.rgb), dict(self.combo, aura=self.clock),
            dict(self.combo, aura=self.combo), dict(self.combo, matrix={}),
            dict(self.combo, matrix=None),
        ]:
            with self.assertRaises(ValueError):
                engine.validate_preset(invalid)

    def test_partial_zone_schema(self):
        zone = self.rgb['keyboard']
        parts = dict(target='parts', zones=dict(keyboard=zone), matrix=self.clock)
        with self.assertRaises(ValueError):
            engine.validate_config(parts)  # never a raw helper payload
        rows = engine.change_presets('save', dict(name='Narrow', config=parts, pinned=True))
        self.assertEqual(engine.read_presets()[0]['config'], parts)
        self.assertEqual(engine.validate_preset(dict(target='parts',zones=dict(bar=zone, eye=zone)))['zones']['eye'], zone)
        live = dict(target='matrix', mode='live', brightness=2)
        for invalid in [
            dict(target='parts'), dict(parts, zones={}), dict(parts, zones=[]),
            dict(parts, zones=dict(screen=zone)), dict(parts, zones=dict(matrix=zone)),
            dict(parts, zones=dict(keyboard=zone,bar=zone,eye=zone)),
            dict(parts, zones=dict(keyboard=dict(zone,brightness=2))),
            dict(parts, zones=dict(eye=None)), dict(parts, zones=dict(bar=dict(zone,color='!'))),
            dict(parts, brightness=1), dict(parts, power={}), dict(parts, matrix=parts),
            dict(parts, matrix=None), dict(parts, matrix=self.rgb), dict(parts, matrix=live),
            dict(parts, matrix=dict(live,mode='levels',levels=[1]*16)),
            dict(parts, matrix=dict(live,mode='playlist',order='random',items=[self.clock,live],interval=7))
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                engine.change_presets('save', dict(name='Bad',config=invalid))
        self.assertEqual(engine.read_presets(), rows)

    def test_live_and_legacy_logo_require_explicit_control(self):
        live = dict(target='matrix', mode='live', brightness=2)
        playlist = dict(target='matrix', mode='playlist', brightness=2,
                        order='random', items=[self.clock, live], interval=10)
        levels = dict(target='matrix', mode='levels', brightness=2, levels=[1]*16)
        logo = dict(target='logo', keyboard='#123456', bar='#123456', color='#000000')
        for index, effect in enumerate((live, playlist, levels, logo)):
            rows = engine.change_presets('save', dict(name=str(index), config=effect))
            with self.assertRaises(ValueError):
                engine.validate_preset(dict(self.combo, matrix=effect))
            with self.assertRaises(ValueError):
                engine.change_presets('pin', dict(key=rows[0]['id'], pinned=True))
            self.assertEqual(engine.read_presets(), rows)
        row = engine.change_presets('save', dict(name='Pinned', config=self.combo, pinned=True))[0]
        with self.assertRaises(ValueError):
            engine.change_presets('save', dict(key=row['id'], name='Pinned', config=playlist))
        self.assertEqual(engine.read_presets()[0], row)

    def test_large_combos_and_update_at_capacity(self):
        custom = dict(target='matrix', mode='custom', brightness=2, pixels='fc'*810)
        text = dict(target='matrix', mode='text', brightness=2, text='🌙'*60, rate=15,
                    lines=1, layout='diagonal')
        playlist = dict(target='matrix', mode='playlist', brightness=2, order='random',
                        items=[custom, text, self.clock], interval=7)
        config = dict(self.combo, matrix=playlist)
        for i in range(48):
            rows = engine.change_presets('save', dict(name=f'{i}🌙', config=config, pinned=True))
        self.assertTrue(all(r['pinned'] for r in rows))
        self.assertEqual(rows, engine.read_presets())
        with self.assertRaises(ValueError):
            engine.change_presets('save', dict(name='extra', config=self.combo))
        updated = engine.change_presets('save', dict(key=rows[-1]['id'], name='new', config=self.combo))
        self.assertEqual(len(updated), 48)
        self.assertTrue(updated[-1]['pinned'])
        self.assertEqual(updated[-1]['config'], self.combo)
        self.assertEqual(updated[-1]['id'], rows[-1]['id'])

    def test_unreadable_and_failed_writes_preserve_original(self):
        rows = engine.change_presets('save', dict(name='first', config=self.combo))
        before = engine.STATE.read_bytes()
        with patch.object(app.startup.os, 'replace', side_effect=OSError('no space')):
            with self.assertRaises(OSError):
                engine.change_presets('pin', dict(key=rows[0]['id'], pinned=True))
        self.assertEqual(engine.STATE.read_bytes(), before)
        for broken in ('[', json.dumps(rows + rows), json.dumps([dict(rows[0], pinned=1)])):
            engine.STATE.write_text(broken)
            with self.assertRaises(ValueError):
                engine.change_presets('save', dict(name='another', config=self.combo))
            self.assertEqual(engine.STATE.read_text(), broken)

    def test_native_forwarding_and_tray_refresh(self):
        shell = SimpleNamespace(manager=object(),tray=app.indicator, owner=':1.9', preview=False, remote=Mock(),
            web=SimpleNamespace(get_uri=lambda: app.URI), respond=Mock(), refresh_labels=Mock(),
            javascript=Mock())
        def deliver(op, **data):
            raw = json.dumps(dict(op=op, id=1, **data))
            app.Lighting.receive(shell, shell.manager, SimpleNamespace(is_string=lambda: True, to_string=lambda: raw))
        deliver('save', name='first', config=self.combo, icon='code')
        self.assertEqual(shell.respond.call_args.args[1]['presets'][0]['icon'], 'code')
        key = shell.respond.call_args.args[1]['presets'][0]['id']
        deliver('pin', key=key, pinned=True)
        deliver('remove', key=key)
        self.assertEqual(shell.refresh_labels.call_count, 3)
        deliver('remove', key=key)
        self.assertFalse(shell.respond.call_args.args[1]['ok'])
        self.assertEqual(shell.refresh_labels.call_count, 3)
        shell.remote.assert_not_called()
        deliver('apply_combo', config=self.combo)
        shell.remote.assert_called_with(1, dict(op='apply_combo', config=self.combo))
        parts = dict(target='parts',zones=dict(eye=self.rgb['eye']))
        deliver('apply_parts', config=parts)
        shell.remote.assert_called_with(1, dict(op='apply_parts', config=parts))
        deliver('toggle_dark')
        shell.remote.assert_called_with(1, dict(op='toggle_dark'))
        app.Lighting.lights_changed(shell, None, ':1.10')
        shell.javascript.assert_not_called()
        app.Lighting.lights_changed(shell, None, shell.owner)
        shell.javascript.assert_called_once_with('window.rogLightsChanged?.()')
        shell.preview, shell.tray = True, None
        for op in ('save', 'pin', 'remove', 'apply_combo', 'apply_parts', 'toggle_dark'):
            deliver(op, config=self.combo, name='fail', pinned=True)
            self.assertFalse(shell.respond.call_args.args[1]['ok'])
        self.assertEqual(engine.read_presets(), [])


if __name__ == '__main__':
    unittest.main()
