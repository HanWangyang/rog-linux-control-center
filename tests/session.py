"""Offline pipe + device-session tests. A normal-user stub replaces pkexec."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

BASE=Path(__file__).resolve().parents[1]/'src'

def load(name):
    spec=importlib.util.spec_from_file_location(name,BASE/(name+'.py'))
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

if sys.argv[1:2]==['child']:
    session=load('session')
    logfile=Path(sys.argv[2])
    class Transport:
        class Lights:
            def __init__(self,fds):self.fds=fds
            def event(self,name,value):
                with logfile.open('a') as f:f.write(name+' '+str(value)+'\n')
            def send(self,pid,payload,feature):
                if payload[:7]==bytes.fromhex('5d bc 00 01 01 01 00'):
                    self.event('turbo',len(payload))
                if payload[:9]==bytes.fromhex('5d bc 00 01 04 00 00 00 00'):
                    self.event('zones',payload[9:12].hex()+' '+payload[15:18].hex())
            def aura(self,data,feature):self.event('aura',data.hex())
            def init_panel(self):self.event('init',1)
            def matrix(self,data):self.event('matrix',data.hex())
            def panel(self,mode):self.event('panel',mode)
            def frame(self,pixels):
                assert len(pixels)==810
                self.event('frame',sum(pixels))
    class Stub(session.Controller):
        def _level(self,level):self.lights.event('level',level)
    ctrl=Stub(Transport,{'19b6':10,'193b':11,'led':12},load('effects'))
    try:session.serve(ctrl)
    finally:ctrl.close()
    sys.exit(0)
if __name__=='__main__':
    app=load('engine')
    session=load('session')
    fx=load('effects')

TURBO=dict(session.DEFAULT_WAVE,mode='turbo',rate=200)
SCROLL=dict(target='matrix',mode='scroll',brightness=2,rate=125)
CUSTOM=dict(target='matrix',mode='custom',brightness=3,pixels='00'*809+'ef')

class TestSession(unittest.TestCase):
    def offline_window(self,automatic=False):
        """Run the real pipe protocol with a private socket and a fake HID writer."""
        tmp=self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ,XDG_RUNTIME_DIR=tmp))
        log=Path(tmp)/'hid'
        popen=subprocess.Popen
        # Simulate one exact authorization path, independent of packages on
        # the host. Exercise the real available() and command() checks.
        self.enterContext(patch.object(app.access,'remembered',return_value=False))
        self.enterContext(patch.object(app.access,'legacy_available',return_value=automatic))
        def fake(cmd,**kw):
            expected=(['/usr/lib/rog-lighting-access/open-lights'] if automatic else
                      ['/usr/bin/python3','-I','-B','-S',str(BASE/'session.py')])
            self.assertEqual(cmd,['/usr/bin/pkexec','--disable-internal-agent',*expected])
            return popen(['/usr/bin/python3','-I','-B','-S',str(Path(__file__).resolve()),
                          'child',str(log)],**kw)
        self.enterContext(patch.object(app.subprocess,'Popen',side_effect=fake))
        self.enterContext(patch.object(app.bridge,'status',return_value=dict(aura=True,matrix=True,brightness=3)))
        c=app.DeviceSession()
        self.addCleanup(c.close)
        connected=c.request('unlock')
        self.assertTrue(connected['unlocked'])
        self.assertIs(connected['device']['autoAccess'],automatic)
        self.assertTrue(c.request('apply',CUSTOM)['ok'])
        return c, log

    def test_automatic_uses_fixed_program_and_existing_protocol(self):
        c,log=self.offline_window(automatic=True)
        self.assertTrue(c.request('status')['device']['autoAccess'])
        self.assertIn('frame 239',log.read_text())

    def test_stream_progress_does_not_probe_hid_each_tick(self):
        c,_=self.offline_window()
        with patch.object(app.bridge,'status',return_value=dict(aura=True,matrix=True,brightness=3)) as probe:
            c._next_probe=time.monotonic()+4
            for _ in range(5):
                self.assertTrue(c.request('stream_status')['unlocked'])
            probe.assert_not_called()
            c._next_probe=0
            self.assertTrue(c.request('stream_status')['device']['aura'])
            self.assertTrue(c.request('status')['device']['aura'])
            self.assertEqual(probe.call_count,2)

    def test_rgb_clock_survives_status_and_matrix_changes(self):
        c,_=self.offline_window()
        self.assertIsNone(c.status()['auraElapsed'])
        zone=dict(mode='stars',palette='neon',color='#FF3855',direction='right',drift=0,rate=55,x=50,y=50)
        scene=dict(target='aura',mode='scene',brightness=3,keyboard=zone,bar=zone,eye=zone)
        age=c.request('apply',scene)['auraElapsed']
        epoch=c.last['auraStarted']
        self.assertGreaterEqual(age,0)
        time.sleep(.06)
        self.assertGreater(c.status()['auraElapsed'],age+.04)
        self.assertGreater(c.request('apply',CUSTOM)['auraElapsed'],age+.04)
        self.assertEqual(c.last['auraStarted'],epoch)
        c.request('apply',scene)
        self.assertGreater(c.last['auraStarted'],epoch)
        c.close()
        self.assertIsNone(c.status()['auraElapsed'])

    def test_transient_clock_and_static_status_restore_prior_image(self):
        c,log=self.offline_window()
        live=load('live')
        state=c.request('apply',dict(target='matrix',mode='live',brightness=3))
        self.assertEqual(state['running'],{'matrix':'clock'})
        path=Path(state['live']['path'])
        self.assertTrue(path.is_socket())
        self.assertTrue(live.send(dict(mode='text',text='开会中',rate=0))['ok'])
        state=c.request('stream_status')
        self.assertEqual(state['running'],{})
        self.assertEqual(state['live']['frame']['text'],'开会中')
        self.assertEqual(log.read_text().count('init '),1)
        frames=[int(line.split()[1]) for line in log.read_text().splitlines() if line.startswith('frame ')]
        self.assertGreaterEqual(len(frames),3)
        self.assertEqual(frames[0],239)
        self.assertGreater(min(frames[1:]),239)
        # A static push has no running thread, yet still needs restoration.
        c.close()
        self.assertFalse(path.exists())
        self.assertTrue(log.read_text().endswith('frame 239\n'))

    def test_static_text_and_slow_icon_after_brightness_changes(self):
        c,log=self.offline_window()
        text=dict(target="matrix",mode="text",layout="diagonal",lines=1,
                  text="开会中",brightness=2,rate=0)
        icon=dict(target="matrix",mode="icon",icon="coffee",brightness=1,rate=10)
        for cfg in (text,icon,dict(icon,brightness=3,rate=0)):
            result=c.request("apply",cfg)
            self.assertTrue(result['ok'],result)
            self.assertEqual(result['running'],{'matrix':'icon'} if cfg['rate'] else {})
        c.close()
        self.assertEqual(log.read_text().count("init "),4)
        self.assertGreaterEqual(log.read_text().count("frame "),4)

    def test_scene_and_live_have_independent_lifetimes(self):
        c,log=self.offline_window()
        live=load('live')
        zone=dict(mode='static',palette='mono',color='#3399CC',direction='se',drift=0,rate=100,x=50,y=50)
        scene=dict(target='aura',mode='scene',brightness=3,keyboard=zone,
                   bar=dict(zone,color='#11CC33'),eye=dict(zone,color='#FF0000'))
        moving=dict(scene,keyboard=dict(zone,mode='curtain',drift=45))
        self.assertTrue(c.request('apply',scene)['ok'])
        self.assertTrue(c.request('apply',dict(target='matrix',mode='live',brightness=3))['ok'])
        state=c.request('apply',moving)
        self.assertTrue(state['live']['active'])
        self.assertEqual(state['running'],{'aura':'scene','matrix':'clock'})
        self.assertFalse(c._send(dict(op='push',config=scene))['ok'])
        self.assertTrue(live.send(dict(mode='clock',seconds=False,layout='horizontal'))['ok'])
        self.assertEqual(c.request('stream_status')['running'],state['running'])
        # Explicit matrix overrides disconnect live input, leaving the scene running.
        replacement=dict(CUSTOM,pixels='01'*810)
        state=c.request('apply',replacement)
        self.assertFalse(state['live']['active'])
        self.assertEqual(state['running'],{'aura':'scene'})
        c.close()
        events=log.read_text().splitlines()
        self.assertEqual([s for s in events if s.startswith('frame ')][-1],'frame 810')
        zones=[s for s in events if s.startswith('zones ')]
        self.assertGreaterEqual(len(zones),3)
        self.assertEqual(set(zones),{'zones ff0000 11cc33'})
        self.assertNotIn('aura 5db4',events)

    def test_schema(self):
        for cfg in (TURBO,SCROLL,dict(SCROLL,mode='alternate')):
            self.assertEqual(session.b.validate(cfg),cfg)
            for rate in (24,201,-1,1.0,False,'25',None):
                with self.assertRaises(ValueError):session.b.validate(dict(cfg,rate=rate))
        session.b.validate(CUSTOM)
        for data in ('00','00'*811,'00'*809+'xz',None,[],False):
            with self.assertRaises(ValueError):session.b.validate(dict(CUSTOM,pixels=data))
        with self.assertRaises(ValueError):session.b.validate(dict(CUSTOM,rate=100))
        with self.assertRaises(ValueError):session.b.validate(dict(TURBO,device='anything'))

    def test_privileges(self):
        seen=[]
        class FakeDriver:
            @staticmethod
            def open_device(pid):seen.append(pid);return 100+len(seen)
        def dropped(ident):seen.append('dropped')
        def load_fx(name):
            self.assertEqual(seen,['19b6','193b','dropped'])
            return fx
        def receive(ctrl):
            self.assertEqual(seen[-1],'dropped')
        FakeDriver.Lights=lambda fds:None
        with patch.object(sys,'argv',['session.py']),patch.object(session.b,'_identity',return_value=(1000,1000)), \
             patch.object(session.b,'_driver',return_value=FakeDriver),patch.object(session.b,'_drop',side_effect=dropped), \
             patch.object(session.b,'_open_brightness',return_value=103),patch.object(session.signal,'signal'), \
             patch.object(session,'local_module',side_effect=load_fx),patch.object(session,'serve',side_effect=receive), \
             patch.object(session.os,'close') as cleanup:
            self.assertEqual(session.main(),0)
            self.assertEqual([item.args[0] for item in cleanup.call_args_list],[101,102,103])
            with patch.object(session.b,'_drop',side_effect=RuntimeError),patch.object(session,'serve') as mock:
                with self.assertRaises(RuntimeError):session.main()
                self.assertEqual(cleanup.call_count,6)
                mock.assert_not_called()

    def test_window_lifecycle(self):
        # Exercise the one-time prompt here even on a host with the optional
        # account helper installed. The automatic path is tested separately.
        self.enterContext(patch.object(app.access,'remembered',return_value=False))
        self.enterContext(patch.object(app.access,'legacy_available',return_value=False))
        with tempfile.TemporaryDirectory() as tmp:
            log=Path(tmp)/'hid'
            initiated=[]
            real_popen=subprocess.Popen
            def fake(cmd,**kw):
                self.assertEqual(cmd,['/usr/bin/pkexec','--disable-internal-agent','/usr/bin/python3','-I','-B','-S',str(BASE/'session.py')])
                initiated.append(cmd)
                return real_popen(['/usr/bin/python3','-I','-B',str(Path(__file__).resolve()),'child',str(log)],**kw)
            fake_status={'aura':True,'matrix':True,'brightness':3}
            with patch.object(app.subprocess,'Popen',side_effect=fake),patch.object(app.bridge,'status',return_value=fake_status):
                c=app.DeviceSession()
                try:
                    self.assertFalse(c.request('apply',SCROLL)['ok'])
                    self.assertTrue(c.request('unlock')['unlocked'])
                    self.assertTrue(c.request('unlock')['unlocked'])
                    self.assertFalse(log.exists())
                    self.assertTrue(c.request('apply',CUSTOM)['ok'])
                    self.assertIn('frame 239',log.read_text())
                    self.assertTrue(c.request('apply',SCROLL)['ok'])
                    self.assertEqual(c.request('apply',TURBO)['running'],{'aura':'turbo','matrix':'scroll'})
                    time.sleep(.25)
                    self.assertGreater(log.read_text().count('frame '),3)
                    self.assertGreater(log.read_text().count('turbo '),3)
                    self.assertEqual(c.request('apply',dict(SCROLL,mode='alternate'))['running']['matrix'],'alternate')
                    self.assertEqual(c.request('stream_status')['running']['aura'],'turbo')
                    self.assertEqual(c.request('apply',session.DEFAULT_WAVE)['running'],{'matrix':'alternate'})
                    self.assertTrue(c.request('apply',TURBO)['ok'])
                    self.assertEqual(len(initiated),1)
                    proc=c.proc
                finally:
                    c.close()
                self.assertEqual(proc.returncode,0)
                self.assertFalse(c.ready())
                messages=log.read_text()
                self.assertTrue(messages.endswith('frame 239\n'))
                self.assertEqual(messages.count('aura 5db4\n'),1)
                self.assertEqual(messages.count('aura 5db5\n'),2)
                self.assertFalse(c.request('apply',TURBO)['ok'])

if __name__=='__main__':unittest.main(verbosity=2)
