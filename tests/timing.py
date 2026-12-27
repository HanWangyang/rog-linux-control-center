"""Offline checks for the native matrix scheduler. No USB, login or desktop access."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

BASE = Path(__file__).resolve().parents[1] / 'src'


def load(name):
    spec = importlib.util.spec_from_file_location(name, BASE/(name+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


session, engine, live, power = map(load, ('session', 'engine', 'live', 'power'))
PULSE = dict(intermittent=True, interval=10, duration=1)
TEXT = dict(target='matrix', mode='text', text='Busy', lines=1, layout='diagonal',
            brightness=2, rate=0, motion='still', face='pixel')
CLOCK = dict(engine.startup.CLOCK, timezone='local')
BLANK = bytes(810)


class TestTiming(unittest.TestCase):
    def setUp(self):
        self.ctrl=session.Controller(Mock(),{'193b':None},Mock())
        self.ctrl.sign=load('signage')
        self.addCleanup(self.ctrl.close)
        self.frames=[]
        self.ctrl.lights.frame.side_effect=self.frames.append

    def test_schema_and_live(self):
        for cfg in (TEXT, CLOCK):
            form=live.capabilities()['modes'][cfg['mode']]['timing']
            self.assertEqual(form['interval'],[10,30,60])
            for interval in (10,30,60):
                for flag in (True, False):
                    complete=dict(cfg,timing=dict(PULSE,interval=interval,duration=interval-1,intermittent=flag))
                    self.assertEqual(engine.validate_config(complete),complete)
                    self.assertEqual(live.validate(complete),(complete,0))
            self.assertEqual(engine.validate_config(cfg),cfg)
            for timing in (None, {}, [], dict(PULSE,other=True), dict(PULSE,intermittent=1),
                           dict(PULSE,interval=10.), dict(PULSE,interval=15), dict(PULSE,duration=True),
                           dict(PULSE,duration=0), dict(PULSE,duration=10), dict(PULSE,duration=2.5)):
                bad=dict(cfg,timing=timing)
                with self.assertRaises(ValueError): self.ctrl.apply(bad)
                with self.assertRaises(ValueError): live.validate(bad)
            with self.assertRaises(ValueError):
                self.ctrl.apply(dict(cfg,timing=PULSE,rotate180=True),lid_matrix=True)
        for other in [dict(mode='icon',icon='coffee',rate=0),dict(mode='custom',pixels=BLANK.hex())]:
            bad=dict(other,target='matrix',brightness=3,timing=PULSE)
            with self.assertRaises(ValueError): self.ctrl.apply(bad)
            with self.assertRaises(ValueError): live.validate(bad)
        self.assertFalse(self.frames)

    def test_storage(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(engine,'STATE',Path(tmp)/'presets.json'):
            prefs=engine.startup.Preferences(Path(tmp),engine.bridge)
            text=dict(TEXT,timing=PULSE)
            clock=dict(CLOCK,timing=dict(PULSE,interval=60,duration=7))
            playlist=dict(target='matrix',mode='playlist',brightness=2,items=[text,clock],order='loop',interval=9)
            prefs.save(dict(mode='open',effects={'matrix':clock}))
            for i,cfg in enumerate((text,clock,playlist,TEXT,CLOCK)):
                engine.change_presets('save',dict(name=str(i),config=cfg))
                self.assertEqual(engine.read_presets()[0]['config'],cfg)
                prefs.remember(cfg)
                self.assertEqual(prefs.read()['effects']['matrix'],cfg)

    def simulate(self,cfg,count,wall=0.):
        # Run the actual worker body synchronously, advancing the monotonic
        # clock by precisely the timeout passed to its cancellation event.
        now=1000.
        delays=[]
        worker=Mock()
        stopped=False
        def wait(delay):
            nonlocal now
            if len(delays)==count:
                return True
            delays.append(delay)
            now+=delay
            return False
        def stop():
            nonlocal stopped
            stopped=True
        worker.is_alive.side_effect=lambda: not stopped
        driver=SimpleNamespace(Event=lambda:SimpleNamespace(wait=wait,set=stop),
                               Thread=Mock(return_value=worker))
        with patch.object(session,'threading',driver), patch.object(session,'time',SimpleNamespace(monotonic=lambda:now,time=lambda:wall+(now-1000))):
            status=self.ctrl.apply(cfg)
            self.assertEqual(status['matrixStarted'],1000.)
            driver.Thread.call_args.kwargs['target']()
            self.assertFalse(self.ctrl.errors)
            self.ctrl._stop('matrix')
        return delays

    def test_static_sleep_and_no_worker_when_continuous(self):
        pulse=dict(PULSE,interval=60,duration=3)
        rendered=self.ctrl.sign.render(TEXT,0)
        delays=self.simulate(dict(TEXT,timing=pulse),4)
        self.assertEqual(delays,[3,57,3,57])
        self.assertEqual(self.frames,[rendered,BLANK,rendered,BLANK,rendered])
        for cfg in (TEXT,dict(TEXT,timing=dict(pulse,intermittent=False))):
            self.assertFalse(self.ctrl.apply(cfg)['running'])
            self.assertEqual(self.frames[-1],rendered)

    def test_clock_resumes_wall_time(self):
        with patch.object(self.ctrl.sign.dials,'time',side_effect=['10:00:00','10:00:10']):
            delays=self.simulate(dict(CLOCK,timing=PULSE),2)
        self.assertEqual(delays,[1,9])
        self.assertEqual(len(self.frames),3)
        self.assertEqual(self.frames[1],BLANK)
        self.assertNotEqual(self.frames[0],self.frames[-1])

    def test_clock_boundaries(self):
        with patch.object(self.ctrl.sign.dials,'time',return_value='10:00:00'):
            self.assertEqual(self.simulate(dict(CLOCK,seconds=True),3,wall=12.25),[.75,1,1])
            self.assertEqual(self.simulate(dict(CLOCK,seconds=False),3,wall=58.5),[1.5,10,10])
            self.assertEqual(self.simulate(dict(CLOCK,seconds=True,timing=PULSE),3,wall=.75),[.25,.75,9])

    def test_text_motion_starts_over(self):
        cfg=dict(TEXT,motion='bounce',rate=120,timing=PULSE)
        # The first lit window ends on the 18th tick (allow a rounding tick).
        delays=self.simulate(cfg,20)
        self.assertAlmostEqual(max(delays),9,delta=.0011)  # Minimum frame spacing is 1 ms.
        blank=self.frames.index(BLANK)
        self.assertGreater(blank,1)
        self.assertEqual(self.frames[0],self.frames[blank+1])

    def test_real_worker_switch_and_lid_restore(self):
        # Simulate the pipe in memory, preserving controller state and all
        # timing metadata just as a foreground or tray status query would.
        controller=self.ctrl
        class Device(engine.DeviceSession):
            def ready(self): return True
            def _send(self,msg):
                op=msg['op']
                self.last=controller.apply(msg['config'],transient=op=='push',lid_matrix=op=='lid_matrix')
                return self.last
        with patch.object(engine.access,'available',return_value=False),patch.object(engine.access,'remembered',return_value=False):
            d=Device()
        cfg=dict(TEXT,timing=PULSE)
        d.good['matrix']=cfg
        d._apply(cfg)
        self.assertGreaterEqual(d.status()['matrixElapsed'],0)
        self.assertEqual(d.status()['running'],{'matrix':'text'})
        end=time.monotonic()+2
        while time.monotonic()<end and self.frames[-1]!=BLANK:
            time.sleep(.01)
        self.assertEqual(self.frames[-1],BLANK)
        self.assertGreaterEqual(d.status()['matrixElapsed'],1)
        old=controller.jobs['matrix'][0]
        play=power.Playback(d)
        play.start(power.defaults()['ac'],sleep=True)
        self.assertFalse(old.is_alive())
        play.restore()
        self.assertEqual(self.frames[-1],self.frames[0])
        self.assertLess(d.status()['matrixElapsed'],1)
        player=dict(target='matrix',mode='playlist',order='loop',interval=7,
                    brightness=3,items=[dict(cfg,brightness=3)])
        d._apply(player)
        state=d.status()
        self.assertEqual(state['running']['matrix'],'playlist')
        self.assertLess(state['matrixElapsed'],1)
        self.assertEqual(controller.panel_level,3)
        self.assertEqual(self.frames[-1],self.frames[0])
        d._apply(TEXT)
        self.assertFalse(controller.jobs)
        self.assertIsNone(d.status()['matrixElapsed'])


if __name__=='__main__':
    unittest.main(verbosity=2)
