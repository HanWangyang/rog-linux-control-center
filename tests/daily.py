"""Exercise P1 transactions and nested overlays without opening a device or session bus."""
from pathlib import Path
from unittest.mock import Mock, patch
import copy
import importlib.util
import json
import tempfile
import threading
import time
import unittest

spec = importlib.util.spec_from_file_location('resident',Path(__file__).resolve().parents[1] / 'src' / 'resident.py')
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)
e, power = r.engine, r.power
RGB = dict(target='aura', mode='breathe', color='#445599', speed=2, direction='right', brightness=3)
M = dict(target='matrix',brightness=2)
LIST = dict(M, mode='playlist', order='random',interval=70,items=[
    dict(M, mode='custom',pixels='34'*810), dict(M,mode='builtin'),e.startup.CLOCK])
COMBO = dict(target='combo',aura=RGB,matrix=LIST)


class Daily(unittest.TestCase):
    def setUp(self):
        self.folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(e,'STATE',self.folder/'presets.json'))
        self.enterContext(patch.object(e.bridge,'status',return_value=dict(aura=True,matrix=True,brightness=3)))
        self.enterContext(patch.object(e.access,'available',return_value=True))
        self.enterContext(patch.object(e.access,'account_supported',return_value=False))
        self.enterContext(patch.object(e.access,'remembered',return_value=False))
        self.c = c = r.Controller.__new__(r.Controller)
        c.on_change = c.preferred = None
        c.menu_state = {}
        c.warning = ''
        c.revision = 0
        c.stopping = threading.Event()
        self.d = d = c.session = e.DeviceSession()
        d.connect_settings()
        self.addCleanup(d._stop_playlist)
        d.proc=Mock()
        d.proc.poll.return_value=None
        d.last=dict(ready=True,aura=True,matrix=True,brightness=True)
        d.good=e.startup.defaults()
        self.original = copy.deepcopy(d.good)
        d.prefs.save(dict(mode='open',effects=d.good))
        self.records = []
        self.failure = set()
        def send(msg):
            self.records.append(msg)
            if len(self.records) in self.failure:
                return dict(ok=False)
            if 'config' in msg:
                e.bridge.validate(msg['config'])
            return dict(ok=True)
        d._send = send
        c.power=power.Power(d,e,lambda *_:None)
        c.power.event=Mock()
        c.reset_pause()
        c.snapshot()

    def do(self,op='toggle_dark',**kw):
        return self.c.handle(json.dumps(dict(op=op,**kw)))

    def test_save_once_and_pause(self):
        with patch.object(self.d.prefs,'save',wraps=self.d.prefs.save) as save:
            result = self.do('apply_combo',config=COMBO)
            self.assertTrue(result['ok'])
            self.assertEqual(save.call_count,1)
            before = self.d.prefs.path.read_bytes()
            self.assertEqual(self.d.prefs.read()['effects'],dict(aura=RGB,matrix=LIST))
            self.records.clear()
            slide = self.d.playlist
            slide.started -= 23
            self.assertTrue(self.do()['dark'])
            self.assertTrue(slide.stop.is_set())
            self.assertIsNone(self.d.playlist)
            self.assertEqual([m['op'] for m in self.records],['lid_rgb','push'])
            self.assertEqual(self.records[-1]['config']['pixels'],'00'*810)
            self.assertTrue(self.do('status')['dark'])
            self.assertTrue(self.do('stream_status')['dark'])
            self.assertFalse(self.do()['dark'])
            self.assertEqual(save.call_count,1)
            self.assertEqual(before,self.d.prefs.path.read_bytes())
            now=self.d.playlist
            self.assertEqual((slide.index,slide.next,slide.generation),(now.index,now.next,now.generation))
            self.assertAlmostEqual(now.status()['elapsed'],23,delta=1)
            self.assertFalse(now.stop.is_set())
            self.assertEqual(self.d.good,dict(aura=RGB,matrix=LIST))

    def test_sleep_and_lid_do_not_end_pause(self):
        self.do('apply_combo',config=COMBO)
        self.assertTrue(self.do()['dark'])
        lid=self.c.power.play
        profile=power.defaults()['ac']
        profile['matrix']['mode']='off'
        self.assertTrue(lid.start(profile,battery=True))
        self.assertTrue(lid.start(profile,sleep=True))
        self.assertTrue(lid.restore())
        self.assertIsNone(self.d.playlist)
        self.assertEqual([msg['op'] for msg in self.records[-2:]],['lid_rgb','push'])
        self.assertEqual(self.records[-1]['config']['pixels'],'00'*810)
        self.assertTrue(self.do('status')['dark'])
        self.c.power.active='ac'
        self.assertFalse(self.do()['ok'])
        self.assertFalse(self.do('status')['canDark'])
        self.c.power.active=None
        self.assertFalse(self.do()['dark'])
        self.assertIsNotNone(self.d.playlist)

    def test_partial_tray_preset_with_duplicate_modes_restores_remaining_time(self):
        a=dict(M,mode='text',layout='diagonal',lines=1,text='工作中',rate=0)
        b=dict(a,text='稍后回复')
        playlist=dict(LIST,order='loop',items=[a,b],durations=[13,51],interval=7)
        key=dict(self.original['aura']['keyboard'],color='#55AA33')
        preset=dict(target='parts',zones={'keyboard':key},matrix=playlist)
        row=e.change_presets('save',dict(name='会议',config=preset,pinned=True))[0]
        self.assertTrue(self.c.perform_shortcut(row['id'])['ok'])
        self.assertEqual(self.d.good['aura'],dict(self.original['aura'],keyboard=key))
        self.assertEqual(self.d.good['matrix'],playlist)
        self.assertEqual(self.d.prefs.read()['effects'],self.d.good)
        self.d.playlist.started-=9
        self.assertTrue(self.do()['dark'])
        self.assertFalse(self.do()['dark'])
        self.assertEqual(self.d.playlist.status()['interval'],13)
        self.assertAlmostEqual(self.d.playlist.status()['elapsed'],9,delta=1)
        lid=self.c.power.play
        profile=power.defaults()['ac']
        self.assertTrue(lid.start(profile,sleep=True))
        self.assertTrue(lid.restore())
        self.assertEqual(self.d.playlist.status()['interval'],13)
        self.assertAlmostEqual(self.d.playlist.status()['elapsed'],9,delta=1)
        self.assertEqual(self.records[-1]['config'],a)

    def test_failed_partial_combination(self):
        self.do('apply_combo',config=COMBO)
        slide=self.d.playlist
        before=self.d.prefs.path.read_bytes()
        self.records.clear()
        self.failure.add(2)
        result=self.do('apply_combo',config=dict(target='combo',**self.original))
        self.assertEqual(result['code'],'matrix_rollback')
        self.assertFalse(result['ok'])
        self.assertEqual(self.records[-2]['config'],RGB)
        self.assertEqual(self.d.playlist.generation,slide.generation)
        self.assertEqual(self.d.prefs.path.read_bytes(),before)
        self.assertEqual(self.d.good,dict(aura=RGB,matrix=LIST))

    def test_missing_or_partial(self):
        before = self.d.prefs.path.read_bytes()
        self.d.last['matrix']=False
        self.assertFalse(self.do('apply_combo',config=COMBO)['ok'])
        self.assertFalse(self.records)
        self.d.last['matrix']=True
        self.d.good.clear()
        self.assertFalse(self.do()['ok'])
        self.failure.add(2)
        self.assertEqual(self.do('apply_combo',config=COMBO)['code'],'rgb_partial')
        self.assertEqual(self.d.good,dict(matrix=LIST))
        self.assertEqual(self.d.prefs.path.read_bytes(),before)
        self.assertFalse(self.do('status')['canDark'])

    def test_failed_blank_and_retry(self):
        self.failure.add(2)
        self.assertEqual(self.do()['code'],'dark_failed')
        self.assertFalse(self.do('status')['dark'])
        self.assertEqual([m['config'] for m in self.records[-2:]],list(self.original.values()))
        self.records.clear()
        self.failure={4}
        self.assertTrue(self.do()['dark'])
        result=self.do()
        self.assertEqual(result['code'],'restore_failed')
        self.assertTrue(result['dark'] and result['canDark'])
        self.assertFalse(self.do()['dark'])
        self.assertEqual(len(self.records),5)

    def test_shortcut_round_trip(self):
        row=e.change_presets('save',dict(name='Day',config=COMBO,pinned=True))[0]
        self.assertTrue(self.c.perform_shortcut(row['id'])['ok'])
        self.c.snapshot()
        self.assertEqual(self.c.tray_state()['active'],row['id'])
        self.assertTrue(self.c.perform_shortcut('toggle_dark')['dark'])
        self.assertTrue(self.c.perform_shortcut(row['id'])['ok'])
        self.assertTrue(self.c.perform_shortcut('toggle_dark')['dark'])
        self.assertFalse(self.c.perform_shortcut('toggle_dark')['dark'])
        e.change_presets('pin',dict(key=row['id'],pinned=False))
        self.assertFalse(self.c.perform_shortcut(row['id'])['ok'])
        self.assertFalse(self.c.tray_state()['pinned'])
        e.STATE.write_text('{')
        self.assertTrue(self.c.tray_state()['canDark'])

    def test_every_partial_scope_uses_only_current_unselected_zones(self):
        from itertools import combinations
        rgb = dict(self.original['aura'],brightness=1)
        initial = dict(aura=rgb,matrix=LIST)
        replacement = dict(rgb['eye'], mode='breathe',color='#654321')
        for n in (1,2):
            for keys in combinations(('keyboard','bar','eye'),n):
                for include_matrix in (False, True):
                    with self.subTest(keys=keys,matrix=include_matrix):
                        self.assertTrue(self.do('apply_combo', config=dict(target='combo',**initial))['ok'])
                        previous = self.d.playlist
                        self.records.clear()
                        zones = {k:replacement for k in keys}
                        partial = dict(target='parts',zones=zones)
                        expected = dict(initial,aura=dict(rgb,**zones))
                        if include_matrix:
                            expected['matrix'] = partial['matrix'] = e.startup.CLOCK
                        state = self.do('apply_parts',config=partial)
                        self.assertTrue(state['ok'])
                        self.assertEqual(state['activeEffects'],expected)
                        self.assertEqual(self.d.prefs.read()['effects'],expected)
                        payloads=[r['config'] for r in self.records]
                        self.assertEqual(payloads, [expected['aura']]+([e.startup.CLOCK] if include_matrix else []))
                        self.assertIs(self.d.playlist, None if include_matrix else previous)

    def test_parts_never_guess_or_write_unavailable_devices(self):
        partial = dict(target='parts',zones=dict(keyboard=self.original['aura']['eye']),matrix=LIST)
        before = self.d.prefs.path.read_bytes()
        for bad in [COMBO, RGB, LIST, dict(partial,zones={}),dict(partial,brightness=3)]:
            with self.assertRaises(ValueError):
                self.do('apply_parts',config=bad)
        self.c.power.active='ac'
        self.assertEqual(self.do('apply_parts',config=partial)['code'],'busy')
        self.c.power.active=None
        self.d.last['matrix']=False
        self.assertEqual(self.do('apply_parts',config=partial)['code'],'not_ready')
        self.d.last['matrix']=True
        self.d.last['errors']={'aura':'worker stopped'}
        self.assertEqual(self.do('apply_parts',config=partial)['code'],'no_baseline')
        del self.d.last['errors']
        self.d.good.pop('aura')
        result = self.do('apply_parts',config=partial)
        self.assertEqual(result['code'],'no_baseline')
        self.assertFalse(self.records)
        self.assertEqual(before,self.d.prefs.path.read_bytes())

    def test_parts_from_firmware_or_blackout(self):
        zone = self.original['aura']['keyboard']
        saved = dict(target='parts',zones=dict(keyboard=zone))
        row = e.change_presets('save',dict(name='Keyboard',config=saved,pinned=True))[0]
        for mode, rate in [('off',10),('turbo',98),('breathe',10),('cycle',10)]:
            baseline = dict(RGB,mode=mode,speed=1,brightness=2)
            if mode=='turbo':
                baseline['rate']=98
            self.assertTrue(self.do('apply_combo',config=dict(COMBO,aura=baseline))['ok'])
            slide=self.d.playlist
            self.assertTrue(self.do()['dark'])
            self.records.clear()
            state=self.c.perform_shortcut(row['id'])
            self.assertTrue(state['ok'] and not state['dark'])
            cfg = state['activeEffects']['aura']
            self.assertEqual(cfg['keyboard'],zone)
            self.assertEqual(cfg['brightness'],2)
            for key in ('bar','eye'):
                self.assertEqual(cfg[key],dict(mode='wave' if mode=='turbo' else mode,rate=rate,
                    x=50,y=50,drift=0,color=RGB['color'],direction='right',
                    palette='mono' if mode=='breathe' else 'rainbow'))
            self.assertEqual(self.d.playlist.generation,slide.generation)
            self.assertEqual([m['config'] for m in self.records],[cfg,slide.items[slide.index]])
            self.c.snapshot()
            self.assertEqual(self.c.tray_state()['active'],row['id'])
            # A different zone changes without displacing the active keyboard-only preset.
            self.do('apply_parts',config=dict(target='parts',zones=dict(bar=zone)))
            self.c.snapshot()
            self.assertEqual(self.c.tray_state()['active'],row['id'])
            self.do('apply_parts',config=dict(target='parts',zones=dict(keyboard=dict(zone,rate=73))))
            self.c.snapshot()
            self.assertIsNone(self.c.tray_state()['active'])

    def test_partial_keyboard_and_matrix_rollback(self):
        partial = dict(target='parts',zones=dict(keyboard=self.original['aura']['eye']),matrix=LIST)
        self.failure={2}
        result=self.do('apply_parts',config=partial)
        self.assertEqual(result['code'],'matrix_rollback')
        self.assertEqual(self.d.good,self.original)
        self.assertEqual(self.d.prefs.read()['effects'],self.original)
        self.assertTrue(self.do()['dark'])
        self.records.clear()
        result=self.do('apply_parts',config=partial)
        self.assertEqual(result['code'],'dark_switch_failed')
        self.assertTrue(result['dark'])
        self.assertEqual(self.d.good,self.original)
        self.assertEqual(self.d.prefs.read()['effects'],self.original)

    def test_direct_combo_without_replaying_old_scene(self):
        self.assertTrue(self.do()['dark'])
        self.records.clear()
        result=self.do('apply_combo',config=COMBO)
        self.assertTrue(result['ok'])
        self.assertFalse(result['dark'])
        self.assertEqual(len(self.records),2)
        self.assertIn(self.records[0]['config'],LIST['items'])
        self.assertEqual(self.records[1]['config'],RGB)
        self.assertIs(self.c.power.play.underlay,self.c.pause)
        self.assertEqual(self.d.prefs.read()['effects'],dict(aura=RGB,matrix=LIST))

    def test_from_dark_matrix_and_rgb_independently(self):
        self.assertTrue(self.do('apply_combo',config=COMBO)['ok'])
        player=self.d.playlist
        player.started-=11
        self.assertTrue(self.do()['dark'])
        self.records.clear()
        result=self.do('apply',config=self.original['aura'])
        self.assertTrue(result['ok'])
        self.assertFalse(result['dark'])
        self.assertEqual([msg['config'] for msg in self.records],
                         [self.original['aura'],player.items[player.index]])
        self.assertEqual(self.d.playlist.generation,player.generation)
        self.assertAlmostEqual(self.d.playlist.status()['elapsed'],11,delta=1)
        self.assertEqual(self.d.prefs.read()['effects'],dict(aura=self.original['aura'],matrix=LIST))
        self.assertTrue(self.do()['dark'])
        self.records.clear()
        result=self.do('apply',config=e.startup.CLOCK)
        self.assertTrue(result['ok'])
        self.assertFalse(result['dark'])
        self.assertIsNone(self.d.playlist)
        self.assertEqual([msg['config'] for msg in self.records],[e.startup.CLOCK,self.original['aura']])
        self.assertEqual(self.d.prefs.read()['effects'],self.original)

    def test_direct_switch_failure_keeps_dark_and_original_player(self):
        self.assertTrue(self.do('apply_combo',config=COMBO)['ok'])
        player=self.d.playlist
        player.started-=17
        before=self.d.prefs.path.read_bytes()
        self.assertTrue(self.do()['dark'])
        for op,config,failed in (
                ('apply_combo',dict(target='combo',**self.original),1),
                ('apply_combo',dict(target='combo',**self.original),2),
                ('apply_combo',dict(COMBO,aura=dict(RGB,mode='cycle')),2),
                ('apply',self.original['aura'],2),
                ('apply',self.original['matrix'],2)):
            with self.subTest(op=op,config=config,failed=failed):
                self.records.clear()
                self.failure={failed}
                result=self.do(op,config=config)
                self.assertFalse(result['ok'])
                self.assertTrue(result['dark'])
                self.assertEqual(result['code'],'dark_switch_failed')
                self.assertEqual(self.d.good,dict(aura=RGB,matrix=LIST))
                self.assertIsNone(self.d.playlist)
                self.assertEqual(self.d.prefs.path.read_bytes(),before)
                self.assertEqual([msg['op'] for msg in self.records[-2:]],['lid_rgb','push'])
                self.assertEqual(self.records[-1]['config']['pixels'],'00'*810)
        self.failure.clear()
        self.assertFalse(self.do()['dark'])
        self.assertEqual(self.d.playlist.generation,player.generation)
        self.assertAlmostEqual(self.d.playlist.status()['elapsed'],17,delta=1)

    def test_dark_switch_guard_busy_and_stale_pins(self):
        row=e.change_presets('save',dict(name='Switch',config=COMBO,pinned=True))[0]
        self.assertTrue(self.do()['dark'])
        self.records.clear()
        self.c.power.locking='seat'
        self.assertEqual(self.c.perform_shortcut(row['id'])['code'],'busy')
        self.assertEqual(self.do('apply',config=RGB)['code'],'busy')
        self.c.power.locking=None
        e.change_presets('remove',dict(key=row['id']))
        self.assertEqual(self.c.perform_shortcut(row['id'])['code'],'unavailable')
        self.assertEqual(self.records,[])
        self.assertTrue(self.do('status')['dark'])

    def test_failed_reblank_keeps_recovery(self):
        self.assertTrue(self.do()['dark'])
        self.records.clear()
        self.failure={1,2}
        result=self.do('apply',config=RGB)
        self.assertEqual(result['code'],'dark_switch_partial')
        self.assertTrue(result['dark'] and result['canDark'])
        self.assertEqual(self.records[-1]['config']['pixels'],'00'*810)
        self.assertFalse(self.do()['dark'])
        self.assertEqual(self.d.good,self.original)

    def test_late_worker_failure_during_single_page_switch(self):
        self.assertTrue(self.do('apply_combo',config=COMBO)['ok'])
        player=self.d.playlist
        self.assertTrue(self.do()['dark'])
        self.records.clear()
        send=self.d._send
        def reply(msg):
            result=send(msg)
            errors={'aura':'worker stopped'} if len(self.records)==2 else {}
            self.d.last['errors']=errors
            return dict(result,errors=errors)
        self.d._send=reply
        result=self.do('apply',config=self.original['aura'])
        self.assertEqual(result['code'],'dark_switch_failed')
        self.assertTrue(result['dark'])
        self.assertIsNone(self.d.playlist)
        self.assertEqual(self.records[-1]['config']['pixels'],'00'*810)
        self.assertFalse(self.do()['dark'])
        self.assertEqual(self.d.playlist.generation,player.generation)

    def test_replacing_live_while_paused_does_not_reopen_live(self):
        self.d.server=server=Mock()
        self.d.live_frame=dict(M,mode='custom',pixels='ab'*810)
        self.assertTrue(self.do()['dark'])
        server.close.assert_called_once()
        with patch.object(self.d,'_begin_live') as start:
            self.assertTrue(self.do('apply_combo',config=COMBO)['ok'])
            start.assert_not_called()
        self.assertIsNone(self.d.live_frame)

    def test_live_and_invalid_payloads(self):
        with self.assertRaises(ValueError): self.do('toggle_dark',confirmed=True)
        for matrix in (dict(M,mode='live'),dict(LIST,items=[dict(M,mode='live')])):
            with self.assertRaises(ValueError):
                self.do('apply_combo',config=dict(COMBO,matrix=matrix))
        with self.assertRaises(ValueError):
            self.do('apply_combo',config=dict(COMBO,power={}))
        self.assertFalse(self.records)
        self.d.server=server=Mock()
        self.d.live_frame=dict(M,mode='custom',pixels='22'*810)
        self.assertTrue(self.do()['dark'])
        server.close.assert_called_once()
        self.assertIsNone(self.d.live_frame)
        with patch.object(self.d,'_begin_live') as start:
            self.assertTrue(self.do()['ok'])
            start.assert_called_once_with(2)
            self.assertEqual(self.records[-1]['config']['mode'],'clock')

    def test_rollback_error(self):
        self.failure={2,4}
        result=self.do('apply_combo',config=COMBO)
        self.assertFalse(result['ok'])
        self.assertEqual(result['code'],'restore_failed')
        self.assertNotIn('matrix',self.d.good)
        self.assertEqual(self.d.prefs.read()['effects'],self.original)

    def test_matrix_first_rollback(self):
        self.do('apply_combo',config=COMBO)
        before=self.d.playlist
        self.records.clear()
        self.failure={2}
        result=self.do('apply_combo',config=dict(COMBO,aura=dict(RGB,mode='cycle')))
        self.assertEqual(result['code'],'rgb_rollback')
        self.assertEqual(self.d.playlist.generation,before.generation)
        self.assertEqual(self.d.good['matrix'],LIST)
        self.assertEqual(self.d.good['aura'],RGB)

    def test_reassert_after_wake(self):
        self.d.good['matrix']=dict(M,mode='off')
        self.c.power.config['ac']['action']='sleep'
        self.assertTrue(self.do()['dark'])
        self.assertEqual(self.records[-1]['config']['mode'],'off')
        self.records.clear()
        with patch.object(self.c.power,'reconcile'):
            power.Power.event(self.c.power,'wake')
        self.assertEqual([msg['config']['mode'] for msg in self.records],['off','off'])
        self.assertTrue(self.do('status')['dark'])
        self.d.proc.poll.return_value=1
        self.c.snapshot()
        self.assertFalse(self.c.tray_state()['dark'])
        self.assertFalse(self.d.good)

    def test_late_error_of_first_zone(self):
        send=self.d._send
        def flaky(msg):
            reply=send(msg)
            if len(self.records)==2:
                reply['errors']={'aura':'renderer stopped'}
            return reply
        self.d._send=flaky
        result=self.do('apply_combo',config=dict(COMBO,aura=self.original['aura']))
        self.assertFalse(result['ok'])
        self.assertEqual(result['code'],'write')
        self.assertEqual(self.d.prefs.read()['effects'],self.original)

    def test_bad_first_half(self):
        self.failure={1}
        self.assertEqual(self.do('apply_combo',config=COMBO)['code'],'matrix_failed')
        self.assertTrue(all(msg['config']['target']=='matrix' for msg in self.records))
        self.assertEqual(self.d.prefs.read()['effects'],self.original)


if __name__=='__main__':
    unittest.main()
