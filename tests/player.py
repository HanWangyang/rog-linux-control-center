"""Playlist integration with the real helper protocol and a fake HID transport."""
import importlib.util
import os
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

BASE=Path(__file__).resolve().parents[1]/'src'


def load(name):
    spec=importlib.util.spec_from_file_location(name,BASE/(name+'.py'))
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def item(mode,**fields):
    return dict(target='matrix',brightness=2,mode=mode,**fields)


def playlist(*items,order='loop',interval=60):
    return item('playlist',order=order,interval=interval,items=list(items))


ART=item('custom',pixels='00'*809+'ff')
TEXT=item('text',text='测试',lines=1,layout='diagonal',rate=0)
FIRMWARE=item('builtin')
LIVE=item('live')
OFF=item('off')
RGB=dict(target='aura',mode='turbo',color='#112233',direction='left',speed=2,rate=110,brightness=2)


class Gate:
    """Advance one interval on demand, keeping the real scheduling thread."""
    def __init__(self):
        self.waiting=queue.Queue()
        self.ticks=queue.Queue()
        self.cancelled=threading.Event()

    def wait(self,seconds):
        self.waiting.put(seconds)
        return self.ticks.get()

    def set(self):
        self.cancelled.set()
        self.ticks.put(True)

    def step(self):
        self.ticks.put(False)


class Player(unittest.TestCase):
    def setUp(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ,XDG_RUNTIME_DIR=str(root)))
        self.app=load('engine')
        self.app.access.available=lambda:False
        self.app.STATE=root/'cfg'/'rog-lighting'/'presets.json'
        self.app.bridge.status=lambda:dict(aura=True,matrix=True,brightness=2)
        self.fake=root/'hid'
        popen=subprocess.Popen

        def launch(cmd,**options):
            self.assertEqual(cmd[0],'/usr/bin/pkexec')
            return popen(['/usr/bin/python3','-I','-B','-S',str(Path(__file__).resolve().with_name('session.py')),
                          'child',str(self.fake)],**options)
        self.enterContext(patch.object(subprocess,'Popen',side_effect=launch))
        self.session=self.app.DeviceSession()
        self.session.connect_settings()
        self.addCleanup(self.session.close)
        self.assertTrue(self.session.request('unlock')['ok'])
        self.apply=lambda cfg:self.session.request('apply',cfg)

    def step_control(self):
        class Stepped(self.app._Playlist):
            def __init__(self,cfg):
                super().__init__(cfg)
                self.stop=Gate()
        self.app._Playlist=Stepped

    def test_real_timer_without_status_or_browser_polling(self):
        state=self.apply(playlist(ART,TEXT,interval=2))
        self.assertEqual(state['playlist']['index'],0)
        self.assertEqual(state['playlist']['next'],1)
        self.assertEqual(state['running'],{'matrix':'playlist'})
        self.assertIn('frame 255',self.fake.read_text())
        time.sleep(1.3)
        self.assertEqual(self.fake.read_text().count('frame '),1)
        end=time.monotonic()+2
        while time.monotonic()<end and self.fake.read_text().count('frame ')==1:
            time.sleep(.03)
        self.assertEqual(self.fake.read_text().count('frame '),2)
        now=self.session.request('stream_status')['playlist']
        self.assertEqual((now['index'],now['next'],now['mode']),(1,0,'text'))
        self.assertEqual(now['generation'],state['playlist']['generation'])
        self.assertLess(now['elapsed'],1)
        self.assertNotEqual(now['generation'],self.apply(playlist(TEXT))['playlist']['generation'])

    def test_durations_follow_slide_index_through_shuffle_and_loop(self):
        self.step_control()
        for order in ('loop','random'):
            items=[TEXT,dict(TEXT,text='请稍候'),ART,dict(TEXT,text='开会中')]
            times=[2,9,23,6]
            cfg=dict(playlist(*items,order=order),durations=times)
            with patch.object(self.session,'_show_matrix',wraps=self.session._show_matrix) as send:
                self.assertTrue(self.apply(cfg)['ok'])
                gate=self.session.playlist.stop
                indices=[]
                for k in range(len(items)*2):
                    if k:
                        gate.step()
                    delay=gate.waiting.get(timeout=3)
                    now=self.session.request('stream_status')['playlist']
                    i=now['index']
                    indices.append(i)
                    self.assertAlmostEqual(delay,times[i],delta=1)
                    self.assertEqual(now['interval'],times[i])
                    self.assertEqual(send.call_args.args[0],items[i])
                    self.assertNotEqual(i,now['next'])
                for group in (indices[:4],indices[4:]):
                    self.assertEqual(sorted(group),list(range(4)))
                    if order=='loop':
                        self.assertEqual(group,list(range(4)))
                self.assertNotEqual(indices[3],indices[4])
                self.assertTrue(self.apply(OFF)['ok'])

    def test_all_modes_rgb_independence_and_live_lifetime(self):
        self.step_control()
        self.assertTrue(self.apply(RGB)['ok'])
        epoch=self.session.last['auraStarted']
        live=load('live')
        contents=[ART,TEXT,item('icon',icon='heart',rate=75),self.app.startup.CLOCK,
                  item('scroll',rate=85),item('alternate',rate=85),LIVE,FIRMWARE]
        cfg=playlist(*contents)
        self.session.settings('set_startup',dict(mode='open'))
        self.assertTrue(self.apply(cfg)['ok'])
        gate=self.session.playlist.stop
        path=self.session.prefs.path
        before=path.stat().st_mtime_ns
        for i,entry in enumerate(contents+[ART]):
            self.assertAlmostEqual(gate.waiting.get(timeout=3),60,delta=1)
            state=self.session.request('stream_status')
            now=state['playlist']
            self.assertEqual((now['index'],now['mode']),(i%8,entry['mode']))
            self.assertEqual(state['running'],dict(aura='turbo',matrix='playlist'))
            self.assertEqual(epoch,self.session.last['auraStarted'])
            self.assertEqual(self.session.good['matrix'],cfg)
            self.assertEqual(state['live']['active'],entry==LIVE)
            self.assertEqual(live._endpoint().exists(),entry==LIVE)
            if entry==LIVE:
                self.assertEqual(state['live']['frame'],self.app.startup.CLOCK)
                self.assertTrue(live.send(dict(mode='custom',pixels='45'*810))['ok'])
                self.assertEqual(self.session.status()['playlist']['mode'],'live')
            self.assertEqual(path.stat().st_mtime_ns,before)
            if i<8:
                gate.step()
        state=self.apply(dict(RGB,direction='up'))
        self.assertEqual(state['playlist']['generation'],now['generation'])
        self.assertEqual(state['running']['matrix'],'playlist')
        self.session.close()
        self.assertIsNone(self.session.status()['playlist'])
        restored=self.session.request('unlock')
        self.assertEqual(restored['restored']['matrix'],playlist(*[c for c in contents if c!=LIVE]))
        self.assertEqual(restored['running']['matrix'],'playlist')
        self.assertFalse(restored['live']['active'])

    def test_single_live_slide_stays_open_until_explicit_switch(self):
        state=self.apply(playlist(LIVE))
        socket=Path(state['live']['path'])
        self.assertTrue(socket.is_socket())
        self.assertEqual(state['playlist']['next'],0)
        self.assertIsNone(self.apply(OFF)['playlist'])
        self.assertFalse(socket.exists())
        self.assertEqual(self.session.good['matrix'],OFF)

    def test_queued_tick_never_reopens_live_after_stop_or_replacement(self):
        self.step_control()
        for cfg in (OFF,playlist(TEXT),None):
            self.assertTrue(self.apply(playlist(ART,LIVE))['ok'])
            old=self.session.playlist
            old.stop.waiting.get(timeout=2)
            with self.session.lock:
                old.stop.step()
                if cfg:
                    self.assertTrue(self.apply(cfg)['ok'])
                else:
                    self.session.close()
            time.sleep(.05)
            self.assertFalse(load('live')._endpoint().exists())
            self.assertIsNot(self.session.playlist,old)
            self.assertFalse(self.session.status()['live']['active'])

    def test_failed_slide_cancels_only_playlist(self):
        self.step_control()
        self.assertTrue(self.apply(RGB)['ok'])
        self.assertTrue(self.apply(playlist(LIVE,ART))['ok'])
        gate=self.session.playlist.stop
        gate.waiting.get(timeout=2)
        with patch.object(self.session,'_send',return_value={'ok':False,'error':'USB'}):
            gate.step()
            self.assertTrue(gate.cancelled.wait(timeout=2))
        state=self.session.request('stream_status')
        self.assertIn('USB',state['errors']['matrix'])
        self.assertIsNone(state['playlist'])
        self.assertFalse(state['live']['active'])
        self.assertEqual(state['running']['aura'],'turbo')
        self.assertEqual(self.session.good,{'aura':RGB})
        self.assertFalse(self.apply(ART)['errors'])

    def test_shuffle_without_repeats(self):
        for size in range(1,25):
            stream=self.app._item_order(size,True)
            prev=None
            for _ in range(100):
                group=[next(stream) for _ in range(size)]
                self.assertEqual(sorted(group),list(range(size)))
                if size>1:
                    self.assertNotEqual(prev,group[0])
                prev=group[-1]


if __name__=='__main__':
    unittest.main(verbosity=2)
