"""Offline tests. No logind, HID, settings, lock or sleep calls."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[1]/'src'
def load(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/(name+'.py'))
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

power=load('power')
engine=load('engine')


class Desktop:
    def __init__(self):
        self.locked=self.closed=self.offline=self.started=False
        self.source='ac'
        self.path='seat'
        self.lock=Mock()  # A successful request is not a LockedHint confirmation.
        self.can_lock=Mock(return_value=True)
        self.can_suspend=Mock(return_value=True)
        self.suspend=Mock()  # PrepareForSleep arrives separately.
        self.acquired=[]
        self.guards=[]
        self.low=False
    def idle_policy(self,source):
        return None if self.low else source=='battery'
    def guard(self,needs_session):
        guard=SimpleNamespace(close=Mock(),needs_session=needs_session)
        self.guards.append(guard)
        return guard
    def start(self):self.started=True
    def stop(self):self.started=False
    def lid_defaults(self):return {'ac':'ignore','battery':'suspend'}
    def idle_suspend(self):return {'ac':0, 'battery':900}
    def state(self):
        if self.offline:raise RuntimeError('offline')
        return self.source,self.closed,self.locked,self.path
    def acquire(self,key):
        self.acquired.append(key)
        return os.open('/dev/null',os.O_RDONLY)


class TrayTest(unittest.TestCase):
    def setUp(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(engine,'STATE',root/'presets.json'))
        self.state=root/'power.json'
        self.desktop=Desktop()
        self.events=[]
        self.writes=[]
        self.ops=[]
        self.device=SimpleNamespace(last=dict(aura=True,matrix=True,brightness=True),
            lock=threading.RLock(), good=engine.startup.defaults(),
            ready=lambda:True, playlist=None, server=None, _send=self.send)
        self.orig=copy.deepcopy(self.device.good)
        self.controller=self.make()
        self.config=power.defaults()
        self.config['ac']['action']='awake'
    def make(self):
        c=power.Power(self.device,engine,self.events.append,lambda post:self.desktop)
        self.addCleanup(c.stop)
        return c
    def send(self,msg):
        cfg=msg['config'].copy()
        if cfg['target']=='aura':
            self.assertEqual(msg['op'],'apply' if cfg==self.orig['aura'] else 'lid_rgb')
        elif msg['op']=='lid_matrix':
            self.assertIn(cfg['mode'],('text','clock'))
            self.assertIs(type(cfg.pop('rotate180')),bool)
        else:
            self.assertIn(msg['op'],('push','apply'))
        engine.bridge.validate(cfg)
        self.writes.append(msg['config'])
        self.ops.append(msg['op'])
        return dict(ok=True)
    def save(self):
        return self.controller.handle(dict(op='set_power',config=copy.deepcopy(self.config)))
    def event(self,**kwargs):
        vars(self.desktop).update(kwargs)
        self.controller.event('refresh')
    def tick(self,key):
        token,timer=self.controller.timers[key]
        timer.cancel()
        self.controller.event((key,token))
        return token
    def test_default(self):
        self.event(locked=True,closed=True)
        self.assertIsNone(self.controller.desktop)
        self.assertFalse(self.state.exists())
        self.assertFalse(self.desktop.acquired)
        self.assertFalse(self.writes)
    def test_system_defaults_are_advisory_and_source_specific(self):
        desktop=power.Desktop.__new__(power.Desktop)
        desktop.prop=Mock(side_effect=['suspend',''])
        self.assertEqual(desktop.lid_defaults(),dict(ac='suspend',battery='suspend'))
        desktop.prop=Mock(side_effect=['suspend','ignore'])
        self.assertEqual(desktop.lid_defaults(),dict(ac='ignore',battery='suspend'))
        desktop.prop=Mock(side_effect=['suspend',RuntimeError('unsupported')])
        self.assertEqual(desktop.lid_defaults(),dict(battery='suspend'))
        desktop.prop=Mock(side_effect=RuntimeError('offline'))
        self.assertEqual(desktop.lid_defaults(),{})
        reply=self.controller.handle(dict(op='power'))
        self.assertEqual(reply['lidDefaults'],dict(ac='ignore',battery='suspend'))
        self.assertEqual(reply['config'],power.defaults())
        self.assertFalse(self.state.exists())
        self.assertFalse(self.desktop.acquired)
    def test_validation(self):
        for field,value in [('interval',10),('duration',3),('timing',None),('timing',{}),
                            ('mode','live'),('text','\u200d'),('text','a\nb\nc'),
                            ('text','a\tb'),('text','\n '),('text','x'*61),('bad',1),
                            ('style',{}),('clock',None),('rotate180',1)]:
            cfg=power.defaults()
            cfg['battery']['matrix'][field]=value
            with self.assertRaises(ValueError):power.validate(cfg,engine.bridge)
        self.config['ac']['rgb']['bar']['rate']=True
        self.assertEqual(self.save()['code'],'invalid')
        self.assertFalse(self.state.exists())
    def test_timing_validation(self):
        for mode in ('zzz','clock','text'):
            for field,value in [('intermittent',0),('intermittent','yes'),('bad',1),
                                ('interval',10.0),('interval',True),('interval',11),
                                ('duration',0),('duration',10),('duration',True),('duration',3.0)]:
                with self.subTest(mode=mode,field=field,value=value):
                    cfg=power.defaults()
                    cfg['battery']['matrix']['timing'][mode][field]=value
                    with self.assertRaises(ValueError):power.validate(cfg,engine.bridge)
            cfg=power.defaults()
            del cfg['ac']['matrix']['timing'][mode]['duration']
            with self.assertRaises(ValueError):power.validate(cfg,engine.bridge)
        cfg=power.defaults()
        cfg['ac']['matrix']['timing']['keep']=cfg['ac']['matrix']['timing']['text']
        with self.assertRaises(ValueError):power.validate(cfg,engine.bridge)
    def test_inactive_style_validation(self):
        invalid={'style':dict(face='clean',size='big',layout='bad',lines=True,motion='arrows',
                             axis='reverse',sandOrder='fall',invert=0,rate=0,extra=0),
                 'clock':dict(face='pixel',size='medium',seconds=0,layout='vertical',
                              timezone='../../etc/localtime',extra=0)}
        for section,fields in invalid.items():
            for name,value in fields.items():
                with self.subTest(section=section,field=name):
                    cfg=power.defaults()
                    cfg['ac']['matrix'][section][name]=value
                    with self.assertRaises(ValueError):power.validate(cfg,engine.bridge)
        for rate in (True,1.5,201):
            cfg=power.defaults()
            cfg['battery']['matrix']['style']['rate']=rate
            with self.assertRaises(ValueError):power.validate(cfg,engine.bridge)
        cfg=power.defaults()
        del cfg['ac']['matrix']['timing']
        with self.assertRaises(ValueError):power.validate(cfg,engine.bridge)
    def test_v130_legacy_profiles(self):
        old=power.defaults()
        old['ac'].update(action='awake',matrix=dict(mode='zzz',text='ZZZ',interval=30))
        old['battery'].update(action='awake',matrix=dict(mode='text',text='开会中',interval=10))
        raw=json.dumps(old).encode()
        self.state.write_bytes(raw)
        c=self.make()
        reply=c.handle(dict(op='power'))
        self.assertTrue(reply['armed'])
        self.assertFalse(reply['warning'])
        for source in ('ac','battery'):
            expected=dict(power.matrix_defaults(),**old[source]['matrix'])
            expected['timing']['zzz']['interval']=expected.pop('interval')
            self.assertEqual(c.config[source],dict(old[source],matrix=expected))
        self.assertFalse(self.writes)
        self.desktop.locked=True
        c.event('refresh')
        self.desktop.closed=True
        c.event('refresh')
        self.assertEqual(self.writes[-1]['text'],'Zzz…')
        self.desktop.source='battery'
        c.event('refresh')
        self.assertEqual(self.writes[-1]['text'],'开会中')
        self.assertFalse(c.timers)
        c.stop()
        self.assertEqual(self.state.read_bytes(),raw)
        self.assertEqual(self.device.good,self.orig)
    def test_v140_legacy_profiles(self):
        old=power.defaults()
        for source,mode,period,on in [('ac','zzz',30,4),('battery','text',60,17)]:
            old[source]['action']='awake'
            m=old[source]['matrix']
            del m['timing']
            m.update(mode=mode,interval=period,duration=on,text='测试',rotate180=False)
            m['style'].update(motion='bounce',size='small')
            m['clock'].update(timezone='UTC')
        raw=json.dumps(old).encode()
        self.state.write_bytes(raw)
        c=self.make()
        self.assertTrue(c.handle(dict(op='power'))['armed'])
        for source,p in c.config.items():
            expected=old[source]['matrix'].copy()
            timing=power.matrix_defaults()['timing']
            timing['zzz'].update(interval=expected.pop('interval'),duration=expected.pop('duration'))
            self.assertEqual(p['matrix'],dict(expected,timing=timing))
        self.assertEqual(self.state.read_bytes(),raw)
        for bad in (dict(duration=0),dict(interval=20),dict(duration=30)):
            cfg=copy.deepcopy(old)
            cfg['ac']['matrix'].update(bad)
            with self.assertRaises(ValueError):power.validate(cfg,engine.bridge)

    def test_shared_text_style(self):
        m=self.config['ac']['matrix']
        m.update(rotate180=False,text='中'*30+'\n'+'a'*29)
        m['timing']['zzz'].update(interval=30,duration=29)
        m['style'].update(face='light',size='medium',motion='sand',axis='physical',
                          sandOrder='height',invert=True,layout='vertical',lines=2,rate=183)
        self.assertTrue(self.save()['ok'])
        self.event(locked=True)
        self.event(closed=True)
        sign=dict(target='matrix',mode='text',text='Zzz…',rotate180=False,
                  brightness=self.orig['matrix']['brightness'],**m['style'])
        sign['lines']=1  # The short Zzz… marker remains intact even under a two-line phrase style.
        self.assertEqual(self.writes[-1],sign)
        self.assertEqual(self.controller.timers['pulse'][1].interval,29)
        self.tick('pulse')
        self.assertEqual(self.controller.timers['pulse'][1].interval,1)
        self.tick('pulse')
        self.assertEqual(self.writes[-1],sign)
        self.assertEqual(self.ops[-3:],['lid_matrix','push','lid_matrix'])
        self.event(closed=False,locked=False)
        m['mode']='text'
        self.assertTrue(self.save()['ok'])
        self.event(locked=True)
        self.event(closed=True)
        self.assertEqual(self.writes[-1],dict(sign,text=m['text'],lines=2))
        self.assertFalse(self.controller.timers)
        self.assertEqual(self.make().config,self.config)
    def test_text_motions(self):
        m=self.config['ac']['matrix']
        for motion in ('still','scroll','type','rise','sand','bounce','pulse'):
            m['style']['motion']=motion
            cfg=power.sign_config(m,'text',2)
            engine.bridge.validate(cfg)
            self.assertEqual('axis' in cfg,motion in ('rise','sand'))
            self.assertEqual('sandOrder' in cfg,motion=='sand')
            self.assertEqual(cfg['rate'],0 if motion=='still' else 100)
            self.assertEqual(m['style']['rate'],100)
    def test_clock_style(self):
        m=self.config['ac']['matrix']
        m['mode']='clock'
        m['clock'].update(face='bold',size='small',layout='horizontal',
                          timezone='America/Puerto_Rico',seconds=False)
        self.assertTrue(self.save()['ok'])
        self.event(locked=True)
        self.event(closed=True)
        self.assertEqual(self.ops[-1],'lid_matrix')
        self.assertEqual(self.writes[-1],dict(target='matrix',mode='clock',
                         brightness=self.orig['matrix']['brightness'],rotate180=True,**m['clock']))
        self.assertFalse(self.controller.timers)
        self.event(closed=False)
        self.assertEqual(self.writes[-1],self.orig['matrix'])
    def test_access(self):
        self.device.last['brightness']=False
        self.assertEqual(self.save()['warning'],power.LIGHT_LIMIT)
        self.device.last['brightness']=True
        self.device.good.pop('matrix')
        self.assertEqual(self.save()['warning'],power.LIGHT_LIMIT)
        self.assertTrue(self.state.exists())
        self.config=power.defaults()
        self.assertTrue(self.save()['ok'])
        self.assertEqual(json.loads(self.state.read_bytes()),self.config)
        self.assertEqual(self.state.stat().st_mode&0o777,0o600)
    def test_bad_file(self):
        target=self.state.with_name('other')
        target.write_text('untouched')
        self.state.symlink_to(target)
        c=self.make()
        self.assertFalse(power.enabled(c.config))
        self.assertEqual(self.save()['code'],'storage')
        self.assertEqual(target.read_text(),'untouched')
    def test_direct_close(self):
        self.assertTrue(self.save()['armed'])
        self.event(closed=True,locked=True)
        self.assertFalse(self.desktop.acquired)
        self.desktop.lock.assert_not_called()
        self.assertFalse(self.writes)
    def arm_sleep(self,source='ac',matrix='keep'):
        self.config=power.defaults()
        self.config[source].update(action='sleep',sleepMatrix=matrix)
        self.desktop.source=source
        self.assertTrue(self.save()['ok'])
        self.assertIn('handle-lid-switch',self.controller.fds)
        self.desktop.suspend.assert_not_called()
    def settle_lid(self,closed):
        self.desktop.closed=closed
        self.controller.event('lid')
        if 'settle' in self.controller.timers:
            self.tick('settle')
    def test_explicit_sleep_without_lighting_or_default_suspend(self):
        self.device.ready=lambda:False
        self.desktop.can_lock.return_value=False
        self.arm_sleep()  # Fake logind reports 'ignore' on AC.
        self.assertEqual(json.loads(self.state.read_bytes()),self.config)
        self.desktop.closed=True
        self.controller.event('lid')
        self.desktop.suspend.assert_not_called()
        self.tick('settle')
        self.desktop.suspend.assert_called_once()
        path,first=self.desktop.suspend.call_args.args
        self.assertEqual(path,'seat')
        self.assertIsNotNone(first)
        self.event()
        self.controller.handle({'op':'power'})
        self.settle_lid(True)  # Duplicate logind/UPower notification.
        self.desktop.suspend.assert_called_once()
        self.assertFalse(self.writes)
        self.desktop.lock.assert_not_called()
        self.controller.event('sleep')
        self.controller.event('resume')
        self.tick('wake')
        self.settle_lid(True)  # Waking with the lid still closed must not loop.
        self.desktop.suspend.assert_called_once()
        self.settle_lid(False)
        self.settle_lid(True)
        self.assertEqual(self.desktop.suspend.call_count,2)
        self.assertNotEqual(self.desktop.suspend.call_args.args[1],first)
    def test_explicit_sleep_prepares_matrix_only_on_system_sleep(self):
        self.arm_sleep('battery','off')
        self.assertIn('sleep',self.controller.fds)
        self.desktop.locked=True
        self.settle_lid(True)
        self.desktop.suspend.assert_called_once()
        self.assertFalse(self.writes)
        self.controller.event('sleep')
        self.assertFalse(self.controller.fds)
        self.assertEqual(self.writes,[dict(target='matrix',mode='off',
                                          brightness=self.orig['matrix']['brightness'])])
        self.desktop.closed=False
        self.controller.event('resume')
        self.tick('wake')
        self.assertEqual(self.writes[1:],[self.orig['matrix']])
        self.desktop.suspend.assert_called_once()
        self.desktop.lock.assert_not_called()
    def test_explicit_sleep_ignores_closed_startup_and_status_refresh(self):
        self.arm_sleep()
        self.controller.stop()
        self.desktop.closed=True
        self.controller=self.make()
        self.assertEqual(self.controller.handle({'op':'power'})['config'],self.config)
        self.settle_lid(True)
        self.desktop.suspend.assert_not_called()
        self.settle_lid(False)
        self.event(closed=True)
        self.controller.handle({'op':'power'})
        self.desktop.suspend.assert_not_called()
    def test_explicit_sleep_cancel_reopen_or_session_change(self):
        self.arm_sleep()
        self.desktop.closed=True
        self.controller.event('lid')
        token=self.controller.timers['settle'][0]
        self.settle_lid(False)
        self.controller.event(('settle',token))
        self.desktop.suspend.assert_not_called()
        self.desktop.closed=True
        self.controller.event('lid')
        self.desktop.path='other'
        self.tick('settle')
        self.desktop.suspend.assert_not_called()
    def test_explicit_sleep_power_change_is_not_a_lid_event(self):
        self.arm_sleep('battery')
        self.event(source='ac')
        self.settle_lid(True)
        self.event(source='battery')
        self.controller.handle({'op':'power'})
        self.desktop.suspend.assert_not_called()
        self.settle_lid(False)
        self.settle_lid(True)
        self.desktop.suspend.assert_called_once()
    def test_suspend_failure_releases_and_discards_late_callbacks(self):
        self.arm_sleep()
        self.settle_lid(True)
        self.assertEqual(self.save()['code'],'busy')
        stale=self.tick('suspend')
        self.assertNotIn('handle-lid-switch',self.controller.fds)
        self.assertEqual(self.controller.warning,power.SLEEP_FAILED)
        self.settle_lid(True)
        self.desktop.suspend.assert_called_once()
        self.settle_lid(False)
        self.settle_lid(True)
        pending=self.controller.timers['suspend'][0]
        self.controller.event(('suspend',stale))
        self.assertEqual(self.controller.timers['suspend'][0],pending)
        self.controller.event('sleep')
        self.controller.event(('suspend',pending))
        self.assertFalse(self.controller.warning)
        self.assertFalse(self.controller.fds)
        self.assertEqual(self.desktop.suspend.call_count,2)
    def test_explicit_sleep_unavailable_preserves_disk_and_runtime(self):
        self.assertTrue(self.save()['ok'])
        old=self.state.read_bytes()
        before=copy.deepcopy(self.controller.config)
        self.desktop.can_suspend.return_value=False
        self.config['ac']['action']='sleep'
        self.assertEqual(self.save()['code'],'no_sleep')
        self.assertEqual(self.state.read_bytes(),old)
        self.assertEqual(self.controller.config,before)
        self.desktop.suspend.assert_not_called()
    def begin_auto(self):
        self.config['ac']['action']='auto'
        self.assertTrue(self.save()['ok'])
        self.assertEqual(set(self.controller.fds),{'handle-lid-switch'})
        self.desktop.lock.assert_not_called()
        self.event(closed=True)
        self.desktop.lock.assert_called_once_with('seat')
        self.assertFalse(self.writes)
        return self.controller.timers['lock'][0]
    def test_auto_requires_explicit_action_but_not_lights(self):
        for invalid in ('autolock','',True,None):
            self.config['ac']['action']=invalid
            self.assertEqual(self.save()['code'],'invalid')
        self.config['ac']['action']='auto'
        self.device.last['brightness']=False
        self.assertEqual(self.save()['warning'],power.LIGHT_LIMIT)
        self.assertTrue(self.state.exists())
        self.assertIn('handle-lid-switch',self.controller.fds)
        self.desktop.lock.assert_not_called()
        self.event(closed=True)
        self.event(locked=True)
        self.assertEqual(self.ops,['lid_matrix'])
        self.assertTrue(self.controller.idle_guard)
    def test_auto_waits_for_lock_once_then_restores(self):
        token=self.begin_auto()
        self.event()
        self.controller.handle(dict(op='power'))
        self.assertEqual(self.controller.timers['lock'][0],token)
        self.assertFalse(self.writes)
        self.event(locked=True)
        self.assertNotIn('lock',self.controller.timers)
        self.controller.event(('lock',token))
        self.assertEqual(self.ops,['lid_rgb','lid_matrix'])
        self.assertEqual(self.controller.active,'ac')
        self.event(closed=False)
        self.assertEqual(self.writes[-2:],[self.orig['aura'],self.orig['matrix']])
        self.assertIn('handle-lid-switch',self.controller.fds)
        self.event(closed=True)  # Already locked this time.
        self.assertEqual(self.ops[-2:],['lid_rgb','lid_matrix'])
        self.event(locked=False)
        self.assertNotIn('handle-lid-switch',self.controller.fds)
        self.event(locked=True)
        self.assertIsNone(self.controller.active)
        self.desktop.lock.assert_called_once_with('seat')
    def test_auto_early_reopen_cancels_confirmation(self):
        token=self.begin_auto()
        self.event(closed=False)
        self.assertNotIn('lock',self.controller.timers)
        self.controller.event(('lock',token))
        self.event(locked=True)
        self.assertFalse(self.writes)
        self.assertIn('handle-lid-switch',self.controller.fds)
        self.desktop.lock.assert_called_once_with('seat')
    def test_auto_switch_supply_during_lock(self):
        self.config['battery']['action']='auto'
        token=self.begin_auto()
        self.event(source='battery')
        self.assertEqual(self.controller.timers['lock'][0],token)
        self.assertEqual(self.save()['code'],'busy')
        self.event(locked=True)
        self.desktop.lock.assert_called_once_with('seat')
        self.assertEqual(self.controller.active,'battery')
        self.assertEqual(self.writes[0]['mode'],'off')
    def test_auto_unlock_and_close_in_same_snapshot(self):
        self.desktop.locked=True
        self.config['ac']['action']='auto'
        self.assertTrue(self.save()['ok'])
        self.event(closed=True,locked=False)
        self.desktop.lock.assert_called_once_with('seat')
        self.assertFalse(self.writes)
    def test_auto_requires_lock_capability(self):
        self.desktop.can_lock.return_value=False
        self.config['ac']['action']='auto'
        self.assertEqual(self.save()['code'],'no_lock')
        self.assertFalse(self.state.exists())
        self.desktop.can_lock.return_value=True
        self.assertTrue(self.save()['ok'])
        self.desktop.can_lock.return_value=False
        self.event()
        self.assertNotIn('handle-lid-switch',self.controller.fds)
        self.event(closed=True)
        self.desktop.lock.assert_not_called()
        self.assertFalse(self.writes)
        self.assertFalse(self.controller.handle({'op':'power'})['autoLock'])
    def test_session_lock_is_local_and_single_target(self):
        desk=power.Desktop.__new__(power.Desktop)
        desk.local=power.ROOT+'/session/abc'
        desk.prop=Mock(return_value=('abc',desk.local))
        desk.bus=Mock()
        desk.lock(desk.local)
        args=desk.bus.call_sync.call_args.args
        self.assertEqual(args[:5],(power.LOGIN,desk.local,power.SESSION,'Lock',None))
        self.assertEqual(args[5].dup_string(),'()')
        self.assertEqual(args[6],power.Gio.DBusCallFlags.NO_AUTO_START)
        self.assertLessEqual(args[7],1500)
        with self.assertRaises(RuntimeError):desk.lock(power.ROOT+'/session/another')
        desk.prop.return_value=('xyz',power.ROOT+'/session/xyz')
        with self.assertRaises(RuntimeError):desk.lock(desk.local)
        self.assertEqual(desk.bus.call_sync.call_count,1)
    def test_idle_settings_are_only_advisory(self):
        desk=power.Desktop.__new__(power.Desktop)
        desk.idle=Mock()
        desk.idle.get_string.side_effect=['nothing','suspend','hibernate','suspend']
        desk.idle.get_int.side_effect=[3600,900,600,0]
        self.assertEqual(desk.idle_suspend(),dict(ac=0,battery=900))
        self.assertEqual(desk.idle_suspend(),dict(battery=0))
        desk.idle=None
        self.assertEqual(desk.idle_suspend(),{})
    def test_auto_failed_lock_yields_to_system(self):
        self.config['ac']['action']='auto'
        self.assertTrue(self.save()['ok'])
        self.desktop.lock.side_effect=RuntimeError('lock failed')
        self.event(closed=True)
        self.assertNotIn('handle-lid-switch',self.controller.fds)
        self.assertNotIn('lock',self.controller.timers)
        self.event()
        self.event(locked=True)
        self.assertFalse(self.writes)
        self.desktop.lock.assert_called_once_with('seat')
    def test_auto_cancel_ignores_late_lock(self):
        for cause in ('timeout','session','system','sleep'):
            with self.subTest(cause=cause):
                token=self.begin_auto()
                if cause=='timeout':
                    self.tick('lock')
                elif cause=='session':
                    self.event(path='other')
                elif cause=='system':
                    self.event(source='battery')
                else:
                    self.controller.event('sleep')
                self.assertNotIn('handle-lid-switch',self.controller.fds)
                self.assertNotIn('lock',self.controller.timers)
                self.controller.event(('lock',token))
                self.event(path='seat',source='ac',locked=True)
                if cause=='sleep':
                    self.controller.event('resume')
                    self.tick('wake')
                self.assertFalse(self.writes)
                self.assertNotIn('handle-lid-switch',self.controller.fds)
                self.desktop.lock.assert_called_once_with('seat')
                self.controller.stop()
                self.desktop=Desktop()
                self.controller=self.make()
    def test_auto_persists_without_taking_over_already_closed_lid(self):
        self.config['battery']['action']='auto'
        self.assertTrue(self.save()['ok'])
        self.controller.stop()
        self.desktop.source='battery'
        self.desktop.closed=True
        self.controller=self.make()
        self.assertEqual(self.controller.handle(dict(op='power'))['config'],self.config)
        self.assertFalse(self.writes)
        self.assertNotIn('handle-lid-switch',self.controller.fds)
        self.desktop.lock.assert_not_called()
        self.event(closed=False)
        self.event(closed=True)
        self.desktop.lock.assert_called_once_with('seat')
        self.event(locked=True)
        self.assertEqual(self.controller.active,'battery')
        self.assertEqual(self.writes[0]['mode'],'off')
        self.assertEqual(self.ops,['lid_rgb','lid_matrix'])
    def test_open_lid_sleep_uses_current_source_for_every_action(self):
        for source in ('ac','battery'):
            for action in ('system','awake','auto'):
                with self.subTest(source=source,action=action):
                    self.config=power.defaults()
                    self.config[source].update(action=action,sleepMatrix='off')
                    self.desktop.source=source
                    self.assertTrue(self.save()['ok'])
                    self.controller.event('sleep')
                    self.assertFalse(self.controller.fds)
                    self.assertEqual(self.writes,[dict(target='matrix',mode='off',
                                                      brightness=self.orig['matrix']['brightness'])])
                    self.controller.event('resume')
                    self.tick('wake')
                    self.assertEqual(self.writes[1:],[self.orig['matrix']])
                    self.desktop.lock.assert_not_called()
                    self.writes.clear()
    def test_pulse_and_restore(self):
        self.assertTrue(self.save()['armed'])
        self.event(locked=True)
        self.assertEqual(self.desktop.acquired,['handle-lid-switch'])
        self.event(closed=True)
        self.assertEqual(self.writes[0],self.config['ac']['rgb'])
        self.assertEqual(self.writes[-1]['text'],'Zzz…')
        self.assertTrue(self.writes[-1]['rotate180'])
        self.assertEqual(self.writes[-1]['rate'],0)
        self.assertEqual(self.save()['code'],'busy')
        self.assertEqual(self.controller.timers['pulse'][1].interval,3)
        token=self.tick('pulse')
        self.assertEqual(self.controller.timers['pulse'][1].interval,7)
        self.assertEqual(self.writes[-1]['pixels'],'00'*810)
        self.tick('pulse')
        self.assertEqual(self.writes[-1]['text'],'Zzz…')
        self.event(closed=False)
        self.controller.event(('pulse',token))
        self.assertEqual(self.writes[-2:],[self.orig['aura'],self.orig['matrix']])
        self.assertEqual(self.device.good,self.orig)
        self.assertFalse(self.controller.timers)
        self.event(locked=False)
        self.assertFalse(self.controller.fds)
    def test_pulse_content_and_source_switch(self):
        # Exercise real rendering, but supply mock lamp endpoints and tick the
        # timers directly. Only capture each request's synchronous first frame.
        helper=load('session')
        dev=helper.Controller(Mock(),{'193b':None},Mock())
        dev.sign=helper.local_module('signage')
        self.addCleanup(dev.close)
        wall_time=self.enterContext(patch.object(dev.sign.dials,'time',return_value='09:00:00'))
        frames=[]
        def capture(frame):
            if threading.current_thread() is threading.main_thread():
                frames.append(frame)
        dev.lights.frame.side_effect=capture
        def send(msg):
            result=self.send(msg)
            if msg['op'] in ('lid_matrix','push'):
                return dev.apply(msg['config'],transient=True,lid_matrix=msg['op']=='lid_matrix')
            return result
        self.device._send=send
        self.config['battery']['action']='awake'
        a,b=(self.config[s]['matrix'] for s in ('ac','battery'))
        a.update(mode='text',text='Hello')
        a['style']['motion']='bounce'
        a['timing']['text'].update(intermittent=True,interval=30,duration=8)
        b['mode']='clock'
        b['timing']['clock'].update(intermittent=True,interval=60,duration=1)
        self.assertTrue(self.save()['ok'])
        self.assertEqual(self.make().config,self.config)
        self.event(locked=True)
        self.event(closed=True)
        self.assertEqual(self.controller.timers['pulse'][1].interval,8)
        self.assertTrue(any(frames[0]))
        self.tick('pulse')
        self.assertEqual(self.controller.timers['pulse'][1].interval,22)
        self.assertEqual(frames[-1],bytes(810))
        self.assertFalse(dev.jobs)
        self.tick('pulse')
        self.assertEqual(frames[-1],frames[0])
        self.tick('pulse')
        stale=self.controller.timers['pulse'][0]
        self.event(source='battery')
        self.controller.event(('pulse',stale))
        self.assertEqual(self.controller.timers['pulse'][1].interval,1)
        self.assertEqual(self.writes[-1]['mode'],'clock')
        clock=frames[-1]
        self.tick('pulse')
        self.assertEqual(self.controller.timers['pulse'][1].interval,59)
        self.assertEqual(frames[-1],bytes(810))
        self.assertFalse(dev.jobs)
        wall_time.return_value='09:01:00'
        self.tick('pulse')
        self.assertNotEqual(frames[-1],clock)
        self.assertEqual(frames[-1],dev.sign.render(self.writes[-1],0))
        self.tick('pulse')
        stale=self.controller.timers['pulse'][0]
        self.event(closed=False)
        self.controller.event(('pulse',stale))
        self.assertFalse(self.controller.timers)
        self.assertEqual(self.writes[-2:],[self.orig['aura'],self.orig['matrix']])
    def test_continuous_zzz_and_off(self):
        self.config['ac']['matrix']['timing']['zzz']['intermittent']=False
        self.config['battery']['action']='awake'
        self.config['battery']['matrix']['mode']='off'
        self.assertTrue(self.save()['ok'])
        self.event(locked=True)
        self.event(closed=True)
        self.assertEqual(self.writes[-1]['text'],'Zzz…')
        self.assertFalse(self.controller.timers)
        self.event(source='battery')
        self.assertEqual(self.writes[-1]['mode'],'off')
        self.assertFalse(self.controller.timers)
    def test_switch_power(self):
        self.config['battery']['action']='awake'
        self.config['battery']['matrix']['mode']='clock'
        self.save()
        self.event(locked=True)
        self.event(closed=True)
        self.event(source='battery')
        self.assertEqual([(w['target'],w['mode']) for w in self.writes],
                         [('aura','scene'),('matrix','text'),('aura','off'),('matrix','clock')])
        self.assertEqual(self.writes[-1]['timezone'],'local')
        self.assertFalse(self.controller.timers)
        self.event(source='ac')
        self.assertEqual(self.writes[4:], self.writes[:2])
        self.assertIn('pulse',self.controller.timers)
        self.event(offline=True)
        self.assertFalse(self.controller.fds)
        self.assertFalse(self.controller.active)
        self.assertEqual(self.writes[-1],self.orig['matrix'])
    def test_battery_blackout(self):
        # Exercise the real helper's thread stop + packet path with no live FDs.
        helper=load('session')
        packets=[]
        driver=SimpleNamespace(Lights=lambda fds:SimpleNamespace(
            aura=lambda packet,feature:packets.append(packet)))
        dev=helper.Controller(driver,{'19b6':None},None)
        dev._run('aura',self.orig['aura'],lambda *args:None)
        self.addCleanup(dev.close)
        thread=dev.jobs['aura'][0]
        self.config['battery']['action']='awake'
        self.save()
        initial=self.state.read_bytes()
        self.event(source='battery',locked=True)
        self.assertFalse(self.writes)
        self.event(closed=True)
        self.assertEqual(self.writes[0]['mode'],'off')
        dev.apply(self.writes[0],lid=True)
        self.assertFalse(thread.is_alive())
        self.assertFalse(dev.jobs)
        self.assertEqual(dev.last_aura,helper.DEFAULT_WAVE)
        self.assertGreater(len(packets),1)
        self.assertTrue(all(p[:2]==b'\x5d\xbc' and not any(p[9:]) for p in packets))
        self.event(locked=True)
        self.tick('pulse')
        self.tick('pulse')
        self.assertEqual([w['mode'] for w in self.writes],['off','text','custom','text'])
        self.event(closed=False)
        self.assertEqual(self.writes[-2:],[self.orig['aura'],self.orig['matrix']])
        self.assertEqual(self.device.good,self.orig)
        self.assertEqual(self.state.read_bytes(),initial)
    def test_source_keep_and_exit(self):
        self.config['battery']['action']='awake'
        self.config['battery']['matrix']['mode']='keep'
        self.save()
        self.event(locked=True)
        self.event(closed=True)
        stale=self.controller.timers['pulse'][0]
        self.event(source='battery')
        self.controller.event(('pulse',stale))
        self.assertEqual(self.writes[-2]['mode'],'off')
        self.assertEqual(self.writes[-1],self.orig['matrix'])
        self.assertEqual(self.controller.play.keys,{'aura'})
        self.controller.stop()
        self.assertFalse(self.controller.fds)
        self.assertFalse(self.controller.timers)
        self.assertFalse(self.desktop.started)
        self.assertEqual(self.writes[-1],self.orig['aura'])
        self.assertEqual(len(self.writes),5)
    def test_unlock(self):
        self.config['battery']['action']='awake'
        self.save()
        self.event(locked=True,source='battery')
        self.event(locked=False)
        self.assertFalse(self.controller.fds)
        self.assertFalse(self.writes)
        self.event(locked=True)
        self.event(closed=True)
        self.event(locked=False)
        self.assertFalse(self.controller.fds)
        self.assertFalse(self.controller.timers)
        self.assertEqual(self.writes[-2:],[self.orig['aura'],self.orig['matrix']])
    def test_battery_sleep_resume(self):
        self.config['battery'].update(action='awake',sleepMatrix='off')
        self.save()
        self.event(locked=True,source='battery')
        self.event(closed=True)
        self.controller.event('sleep')
        self.assertFalse(self.controller.fds)
        self.assertFalse(self.controller.timers)
        self.assertEqual([w['mode'] for w in self.writes],['off','text','off'])
        self.controller.event('resume')
        self.event(closed=False,locked=False)
        self.assertEqual(len(self.writes),3)
        self.tick('wake')
        self.assertEqual(self.writes[-2:],[self.orig['aura'],self.orig['matrix']])
        self.assertEqual(set(self.controller.fds),{'sleep'})
        self.assertFalse(self.controller.timers)
    def test_fallback(self):
        self.config['ac']['matrix']['mode']='text'
        self.config['ac']['matrix']['text']='开会中'
        self.save()
        self.event(locked=True)
        self.event(closed=True)
        self.assertEqual(self.writes[-1]['text'],'开会中')
        self.event(source='battery')
        self.assertFalse(self.controller.fds)
        self.assertEqual(self.writes[-1],self.orig['matrix'])
    def test_late_lid_and_shutdown(self):
        self.config['ac']['matrix']['mode']='keep'
        self.save()
        self.event(locked=True)
        self.controller.event('lid')
        self.desktop.closed=True
        self.tick('settle')
        self.assertEqual(self.writes,[self.config['ac']['rgb']])
        self.controller.stop()
        self.assertEqual(self.writes[-1],self.orig['aura'])
        self.assertFalse(self.controller.fds)
        self.assertFalse(self.controller.timers)
    def test_manual_suspend_from_closed(self):
        self.config['ac']['sleepMatrix']='off'
        self.save()
        self.event(locked=True)
        self.event(closed=True)
        self.controller.event('sleep')
        self.assertFalse(self.controller.timers)
        self.assertFalse(self.controller.fds)
        self.assertEqual(self.writes[-1]['mode'],'off')
        self.controller.event('resume')
        self.tick('wake')
        self.assertFalse(self.controller.active)
        self.assertEqual(self.writes[-1],self.orig['matrix'])
        self.assertNotIn('handle-lid-switch',self.controller.fds)
    def test_user_disable(self):
        self.save()
        self.event(locked=True)
        self.config=power.defaults()
        self.assertTrue(self.save()['ok'])
        self.controller.event('sleep')
        self.assertFalse(self.controller.sleeping)
        self.controller.event('resume')
        self.assertFalse(self.desktop.started)
        self.assertFalse(self.controller.fds)
        self.assertFalse(self.controller.timers)
        self.assertFalse(self.writes)
    def test_sleep_playlist(self):
        m=dict(target='matrix',brightness=3)
        cfg=dict(m,mode='playlist',interval=10,order='loop',
                 items=[engine.startup.CLOCK,dict(m,mode='builtin')])
        self.device.good['matrix']=cfg
        player=self.device.playlist=engine._Playlist(cfg)
        player.commit()
        player.started-=4
        self.config['ac'].update(action='system',sleepMatrix='off')
        self.save()
        self.assertEqual(self.desktop.acquired,['sleep'])
        self.controller.event('sleep')
        self.assertIsNone(self.device.playlist)
        self.assertTrue(player.stop.is_set())
        self.assertFalse(self.controller.fds)
        self.assertEqual(self.writes[-1]['mode'],'off')
        self.controller.event('resume')
        self.device._advance=lambda x:None
        self.tick('wake')
        p=self.device.playlist
        self.assertEqual((p.index,p.next,p.generation),(player.index,player.next,player.generation))
        self.assertFalse(p.stop.is_set())
        self.assertAlmostEqual(p.status()['elapsed'],4,delta=.2)
        self.assertEqual(self.device.good['matrix'],cfg)
        self.assertEqual(self.writes[-1],engine.startup.CLOCK)
    def test_playlist_survives_source_changes(self):
        m=dict(target='matrix',brightness=3)
        cfg=dict(m,mode='playlist',interval=7,order='random',
                 items=[engine.startup.CLOCK,dict(m,mode='builtin')])
        self.device.good['matrix']=cfg
        player=self.device.playlist=engine._Playlist(cfg)
        self.device._advance=lambda p:None
        player.commit()
        player.started-=2
        self.config['battery']['action']='awake'
        self.save()
        self.event(locked=True)
        self.event(closed=True)
        paused=self.controller.play.player
        self.assertTrue(player.stop.is_set())
        self.event(source='battery')
        self.event(source='ac')
        self.assertIsNone(self.device.playlist)
        self.assertIs(self.controller.play.player,paused)
        self.event(closed=False)
        self.assertIs(self.device.playlist,paused)
        self.assertEqual((paused.index,paused.next),(player.index,player.next))
        self.assertAlmostEqual(paused.status()['elapsed'],2,delta=.2)
        self.assertEqual(self.writes[-1],player.items[player.index])
        self.assertEqual(self.device.good['matrix'],cfg)
    def test_live_and_mixed_playlist_overrides(self):
        for mode in ('live','clock','playlist-live'):
            with self.subTest(mode=mode):
                self.device=engine.DeviceSession()
                self.device.ready=lambda:True
                self.device._send=self.send
                self.device.last=dict(matrix=True,aura=True,brightness=True)
                self.device.good=copy.deepcopy(self.orig)
                self.device._advance=lambda p:None
                self.config['ac'].update(action='auto',sleepMatrix='off')
                self.controller.stop()
                self.desktop=Desktop()
                self.controller=self.make()
                if mode!='live':
                    cfg=dict(target='matrix',mode='playlist',brightness=3,interval=7,order='loop',
                        items=[engine.startup.CLOCK,dict(target='matrix',mode='live',brightness=3)])
                    self.device.good['matrix']=cfg
                    player=self.device.playlist=engine._Playlist(cfg)
                    player.commit()
                    if mode=='playlist-live':player.commit()
                if mode!='clock':
                    self.device.server=old=Mock()
                    self.device.live_frame=dict(mode='text',text='stale')
                self.device._begin_live=lambda level:setattr(self.device,'server',Mock())
                self.assertTrue(self.save()['ok'])
                self.event(closed=True,locked=True)
                self.assertIsNone(self.device.server)
                self.assertIsNone(self.device.playlist)
                self.assertEqual(self.writes[-1]['mode'],'text')
                if mode!='clock':
                    old.close.assert_called_once()
                    self.assertIsNone(self.device.live_frame)
                self.controller.event('sleep')
                self.assertEqual(self.writes[-1]['mode'],'off')
                self.assertFalse(self.controller.idle_guard)
                self.controller.event('resume')
                self.event(closed=False)
                self.tick('wake')
                self.assertEqual(self.writes[-1]['mode'],'clock')
                if mode!='clock':
                    self.assertIsNot(self.device.server,old)
                    self.assertIsNotNone(self.device.server)
                else:self.assertIsNone(self.device.server)
                if mode!='live':
                    self.assertEqual(self.device.playlist.index,player.index)
                    self.assertEqual(self.device.playlist.generation,player.generation)
    def test_keep_preserves_live(self):
        self.config['ac']['matrix']['mode']='keep'
        self.device.server=Mock()
        self.save()
        self.event(locked=True)
        self.event(closed=True)
        self.controller.stop()
        self.device.server.close.assert_not_called()
        self.assertEqual(self.writes,[self.config['ac']['rgb'],self.orig['aura']])
    def test_light_failure_is_not_power_failure(self):
        self.save()
        self.event(locked=True)
        self.device._send=lambda msg:dict(ok=False)
        self.event(closed=True)
        self.assertTrue(self.controller.idle_guard)
        self.assertIn('handle-lid-switch',self.controller.fds)
        self.assertTrue(self.controller.armed)
        self.assertEqual(self.controller.light_warning,power.LIGHT_LIMIT)
        self.assertEqual(self.device.good,self.orig)
        self.assertFalse(self.controller.timers)
        self.event(closed=False)
        self.assertIsNone(self.controller.idle_guard)
        self.assertEqual(self.controller.light_warning,power.RESTORE_FAILED)
    def test_no_light_session_still_protects_900s(self):
        self.device.ready=lambda:False
        self.device.good={}
        self.config['ac']['action']='sleep'
        self.config['battery'].update(action='auto',sleepMatrix='off')
        self.assertTrue(self.save()['ok'])
        self.desktop.guard=Mock(wraps=self.desktop.guard)
        self.event(source='battery')
        self.assertFalse(self.controller.idle_guard)
        self.event(closed=True)
        self.desktop.lock.assert_called_once()
        self.desktop.guard.assert_not_called()
        self.event(locked=True)
        self.desktop.guard.assert_called_once_with(True)
        guard=self.controller.idle_guard
        for t in (900,901,1800,5400):
            with patch.object(power.time,'monotonic',return_value=t):
                self.assertTrue(self.controller.handle({'op':'power'})['idleProtected'])
                self.assertIs(guard,self.controller.idle_guard)
        self.assertFalse(self.controller.timers)
        self.desktop.suspend.assert_not_called()
        self.assertFalse(self.writes)
        self.event(closed=False)
        guard.close.assert_called_once()
        self.assertFalse(self.controller.idle_guard)
        self.event(source='ac')
        self.settle_lid(True)
        self.desktop.suspend.assert_called_once()
    def test_low_battery_change_source_and_exit(self):
        self.config['battery']['action']='auto'
        self.begin_auto()
        self.event(locked=True)
        guard=self.controller.idle_guard
        self.assertFalse(guard.needs_session)
        self.event(source='battery')
        guard.close.assert_called_once()
        guard=self.controller.idle_guard
        self.assertTrue(guard.needs_session)
        self.event(low=True)
        guard.close.assert_called_once()
        self.assertIsNone(self.controller.idle_guard)
        self.assertEqual(self.controller.idle_warning,power.LOW_BATTERY)
        self.event(source='ac',low=False)
        guard=self.controller.idle_guard
        self.assertIsNotNone(guard)
        self.controller.stop()
        guard.close.assert_called_once()
        self.assertFalse(self.controller.idle_guard)
    def test_switch_from_run_to_sleep_after_close(self):
        self.config['battery']['action']='sleep'
        self.begin_auto()
        self.event(locked=True)
        guard=self.controller.idle_guard
        self.event(source='battery')
        guard.close.assert_called_once()
        self.assertIsNone(self.controller.idle_guard)
        self.desktop.suspend.assert_not_called()
    def test_idle_failure_report_and_retry(self):
        self.begin_auto()
        with patch.object(self.desktop,'guard',side_effect=RuntimeError('no desktop')):
            self.event(locked=True)
            self.assertIsNone(self.controller.idle_guard)
            self.assertEqual(self.controller.handle({'op':'power'})['warning'],power.IDLE_FAILED)
        self.event()
        self.assertTrue(self.controller.idle_guard)
        self.assertFalse(self.controller.idle_warning)
        guard=self.controller.idle_guard
        self.controller.event('session-manager')
        guard.close.assert_called_once()
        self.assertIsNotNone(self.controller.idle_guard)
        self.event(offline=True)
        self.assertIsNone(self.controller.idle_guard)
    def test_power_only_and_independent_errors(self):
        self.device.last['errors']={'matrix':'LED offline'}
        self.begin_auto()
        self.event(locked=True)
        self.assertEqual(self.ops,['lid_rgb'])
        self.assertTrue(self.controller.idle_guard)
        self.event(closed=False)
        self.assertEqual(self.ops,['lid_rgb','apply'])
        self.assertFalse(self.controller.idle_guard)
    def test_pulse_failure_does_not_release_guard(self):
        self.begin_auto()
        self.event(locked=True)
        with patch.object(self.device,'_send',return_value=dict(ok=False)):
            self.tick('pulse')
        self.assertNotIn('pulse',self.controller.timers)
        self.assertTrue(self.controller.idle_guard)
        self.assertTrue(self.controller.armed)
    def test_gnome_only_when_needed_and_not_low(self):
        desktop=power.Desktop.__new__(power.Desktop)
        desktop.idle=Mock()
        desktop.screen=Mock()
        desktop.idle.get_string.return_value='suspend'
        desktop.idle.get_int.return_value=900
        desktop.prop=Mock(return_value=1)
        self.assertTrue(desktop.idle_policy('battery'))
        desktop.prop.return_value=3
        self.assertIsNone(desktop.idle_policy('battery'))
        desktop.prop.return_value=4
        self.assertIsNone(desktop.idle_policy('battery'))
        desktop.idle.get_string.return_value='nothing'
        self.assertFalse(desktop.idle_policy('ac'))
        desktop.idle.set_int.assert_not_called()
        desktop.idle.set_string.assert_not_called()

if __name__=='__main__':
    unittest.main()
