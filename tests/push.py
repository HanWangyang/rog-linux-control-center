"""Offline CLI -> temporary AF_UNIX endpoint -> DeviceSession -> stub LEDs."""
import importlib.util
import itertools
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1] / 'src'


def load(name):
    spec = importlib.util.spec_from_file_location('push_' + name, BASE / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Transport:
    class Lights:
        def __init__(self, fds):
            self.frames = []
            self.levels = []

        def init_panel(self):
            pass

        def matrix(self, packet):
            if packet[:2] == bytes((0xc0, 4)):
                self.levels.append(packet[2])

        def frame(self, frame):
            if len(frame) != 810:
                raise AssertionError('Expected an entire panel frame')
            self.frames.append(bytes(frame))


class Push(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, clear=True, HOME=str(root),
            XDG_RUNTIME_DIR=str(root), XDG_CONFIG_HOME=str(root/'config'),
            XDG_DATA_HOME=str(root/'data'), XDG_CACHE_HOME=str(root/'cache'),
            DBUS_SESSION_BUS_ADDRESS='disabled:', LANG='C.UTF-8', PATH='/usr/bin:/bin'))
        self.endpoint = root/'rog-lighting'/'live.sock'
        self.live = load('live')
        self.assertEqual(self.live._endpoint(), self.endpoint)
        self.bridge = load('bridge')

    def start(self):
        app, session = load('app'), load('session')
        self.enterContext(patch.object(app.bridge, 'status', return_value=dict(
            matrix=True, aura=False, brightness=None)))
        # Replace only the transport and tick source. All submitted settings
        # still pass through both the UI callback and the worker's validator.
        class Controller(session.Controller):
            def _run(self, zone, cfg, draw, hz=22):
                for t in (0, .81, 2.4):
                    draw(self.lights, cfg, t)

        ctrl = Controller(Transport, {'193b':None}, load('effects'))
        self.leds = ctrl.lights

        class Device(app.DeviceSession):
            def ready(self):
                return True

            def _send(self, msg):
                if msg['op'] != 'push':
                    raise AssertionError('Only ephemeral updates permitted')
                self.last = ctrl.apply(msg['config'], transient=True)
                return self.last

        self.device = Device()
        self.addCleanup(ctrl.close)
        self.addCleanup(self.device.close)
        reply = self.device.request('apply', dict(target='matrix', mode='live', brightness=2))
        self.assertTrue(reply['ok'], reply)
        self.assertEqual(Path(reply['live']['path']), self.endpoint)
        self.assertTrue(self.endpoint.is_socket())
        self.assertEqual(self.endpoint.stat().st_mode & 0o777, 0o600)
        self.clock = dict(target='matrix',mode='clock',seconds=True,layout='diagonal',brightness=2)
        self.assertEqual(reply['live']['frame'], self.clock)

    def cli(self, *args, msg=None, valid=True):
        source = '' if msg is None else json.dumps(msg,ensure_ascii=False)+'\n'
        run = subprocess.run(['/usr/bin/python3','-I','-B','-S',str(BASE/'live.py'),*args],
            input=source, text=True, capture_output=True, timeout=5)
        self.assertEqual(run.returncode, 0 if valid else 1, run.stderr or run.stdout)
        result = json.loads(run.stdout)
        self.assertIs(result['ok'], valid)
        return result

    def raw(self, msg):
        # Bypass client validation but never address a desktop endpoint.
        with socket.socket(socket.AF_UNIX) as conn:
            conn.settimeout(2)
            conn.connect(str(self.endpoint))
            conn.sendall(self.live._pack(msg))
            return self.live._read(conn, 2)

    def push(self, *args, expect, msg=None):
        time.sleep(self.live.INTERVAL+.01)
        before = len(self.leds.frames)
        result = self.cli(*args, msg=msg)
        self.assertEqual(result['mode'], expect['mode'])
        frame = self.device.status()['live']['frame']
        self.assertEqual(frame, {'target':'matrix','brightness':2,**expect})
        self.assertEqual(self.leds.levels[-1], frame['brightness'])
        self.assertGreater(len(self.leds.frames),before)
        self.assertEqual(self.device.good, {'matrix':self.clock})
        return self.leds.frames[before:]

    def test_offline_contract_and_map(self):
        schema = self.cli('schema')
        self.assertEqual(schema,self.live.capabilities())
        self.assertEqual(schema['optional'],dict(brightness=[1,3],ttl=[0,86400]))
        self.assertEqual(schema['minIntervalMs'],round(self.live.INTERVAL*1000))
        self.assertEqual(schema['limit'],self.live.LIMIT)
        modes=schema['modes']
        self.assertEqual(set(modes),{'text','clock','icon','custom','levels','scroll','alternate'})
        self.assertEqual(modes['clock']['timeZone'],'UTC+08:00')
        self.assertEqual(modes['clock']['timezone']['default'],'Asia/Shanghai')
        def accepted(msg):
            cfg,ttl = self.live.validate(msg)
            with_level = {'brightness':2,**cfg}
            self.assertEqual(self.bridge.validate(with_level),with_level)
            return cfg

        for mode, field in [('text','text'),('icon','icon')]:
            form = modes[mode]
            for motion in form['motion']:
                axes=form['axis'] if motion in form['axisWhen'] else [None]
                for axis in axes:
                    msg={'mode':mode,field:'heart' if mode=='icon' else '开会中',
                         'motion':motion,'invert':True}
                    if axis:msg['axis']=axis
                    accepted(msg)
                    if motion in form['sandOrderWhen']:
                        for order in form['sandOrder']:
                            accepted(dict(msg,sandOrder=order))
        for mode in ('clock','text'):
            form=modes[mode]
            for face,size,layout in itertools.product(form['face'],form['size'],form['layout']):
                msg=dict(mode=mode,face=face,size=size,layout=layout)
                if mode=='text':msg.update(text='Coding')
                accepted(msg)
        for mode in ('scroll','alternate'):
            form=modes[mode]
            self.assertEqual(accepted(dict(mode=mode)),dict(target='matrix',mode=mode,**form['defaults']))
            for field in ('direction','angle','width','gap','rate','floor','peak'):
                for value in form[field]:
                    cfg=dict(mode=mode,floor=0,peak=255)
                    cfg[field]=value
                    accepted(cfg)
        point=dict(mode='custom',points=[[1,254],[810,99]],brightness=1,ttl=50)
        result=self.cli('check',msg=point)
        self.assertEqual(result['config'],accepted(point))
        self.assertEqual(result['ttl'],50)
        grid=self.cli('map')['leds']
        self.assertEqual([p['id'] for p in grid],list(range(1,811)))
        self.assertEqual([(p['u'],p['d'],p['x'],p['y']) for p in grid],list(load('signage')._GRID))
        self.assertFalse(self.endpoint.exists())

    def test_zoned_clock_cli(self):
        self.start()
        for zone in ('local', 'UTC', 'Asia/Kathmandu'):
            frames = self.push('clock', '--timezone', zone, '--seconds',
                               expect=dict(mode='clock', timezone=zone, seconds=True, layout='diagonal'))
            self.assertTrue(any(frames[0]))
        self.cli('clock', '--timezone', '../etc/localtime', valid=False)
        self.assertEqual(self.cli('status')['updates'], 3)

    def test_cli_text_and_bands(self):
        self.start()
        self.assertEqual(self.raw({'op':'schema'}),self.cli('schema'))
        text=dict(mode='text',text='开会中',face='pixel',size='medium',layout='vertical',
                  lines=1,motion='sand',axis='physical',sandOrder='height',invert=True,rate=100,brightness=3)
        frames=self.push('text','开会中','--face','pixel','--size','medium','--layout','vertical',
                         '--motion','sand','--axis','physical','--sand-order','height','--invert','--brightness','3',
                         expect=text)
        self.assertEqual(frames[0],bytes(810))
        self.assertGreater(sum(frames[-1]),0)
        self.assertLess(sum(frames[-1]),810*255)
        for mode,direction,angle in [('scroll','left',42),('alternate','right',148)]:
            optional=['--gap','4'] if mode=='alternate' else []
            bands=dict(mode=mode,direction=direction,angle=angle,width=7,gap=4 if optional else 0,rate=135,floor=8,peak=216)
            frames=self.push(mode,'--direction',direction,'--angle',str(angle),'--width','7',
                             '--rate','135','--floor','8','--peak','216',*optional,expect=bands)
            self.assertNotEqual(frames[0],frames[-1])
            self.assertTrue(all(min(f)>=8 and max(f)<=216 for f in frames))
        self.assertEqual(self.cli('status')['updates'],3)

    def test_points_and_full_frame(self):
        self.start()
        data=bytes(i%256 for i in range(810))
        want=dict(mode='custom',pixels=data.hex())
        self.assertEqual(self.push('send',msg=dict(mode='custom',pixels=list(data)),expect=want),[data])
        full=[[i+1,v] for i,v in enumerate(data)]
        self.assertEqual(self.push('send',msg=dict(mode='custom',points=full),expect=want),[data])
        self.assertEqual(self.push('pixels',data.hex(),expect=want),[data])
        points=[[810,253],[490,21],[491,134],[1,10]]
        sparse=bytearray(810)
        for index,level in points:sparse[index-1]=level
        frames=self.push('send',msg=dict(mode='custom',points=points),
                         expect=dict(mode='custom',pixels=sparse.hex()))
        self.assertEqual(frames,[bytes(sparse)])

    def test_invalid_pushes_leave_device_untouched(self):
        self.start()
        before=list(self.leds.frames)
        for bad in [
            dict(mode='text',text='A',motion='rise',sandOrder='height'),
            dict(mode='icon',icon='heart',motion='sand',sandOrder='reverse'),
            dict(mode='alternate',gap=49),dict(mode='scroll',gap=False),dict(mode='scroll',gap=-2),
            dict(mode='future'), dict(mode='off'), dict(mode='builtin'),
            dict(mode='clock',target='aura'),dict(mode='clock',brightness=True),
            dict(mode='clock',timezone='/etc/localtime'),dict(mode='clock',timezone='unknown'),
            dict(mode='text',text='x',face='digital'),dict(mode='text',text='x',size='giant'),
            dict(mode='text',text='x',motion='scroll',axis='physical'),
            dict(mode='clock',rate=100),dict(mode='clock',brightness=4),dict(mode='clock',ttl=-1),
            dict(mode='alternate',angle=181),dict(mode='scroll',floor=80,peak=80),
            dict(mode='custom',points=[[0,1]]),dict(mode='custom',points=[[811,1]]),
            dict(mode='custom',points=[[1,1],[1,2]]),dict(mode='custom',points=[[2,-1]]),
            dict(mode='custom',points=[],pixels=[0]*810),dict(mode='custom',pixels=[0]*811),
            dict(mode='custom',pixels=[0]*809+[256]),dict(mode='custom',pixels=[False]*810),
        ]:
            with self.subTest(keys=list(bad)):
                with self.assertRaises(ValueError):self.live.validate(bad)
                self.assertFalse(self.raw(bad)['ok'])
        self.cli('check',msg=dict(mode='unknown'),valid=False)
        self.assertEqual(self.leds.frames,before)
        self.assertEqual(self.cli('status')['updates'],0)

    def test_temporary_brightness_and_expiry(self):
        self.start()
        msg=dict(mode='custom',brightness=1,points=[[810,91]],ttl=1)
        self.push('send',msg=msg,expect=dict(mode='custom',brightness=1,pixels='00'*809+'5b'))
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            state=self.device.status()['live']
            if state['updates']==2:break
            time.sleep(.04)
        self.assertEqual(state['updates'],2)
        self.assertEqual(state['frame'],self.clock)
        self.assertIsNone(state['expiresIn'])
        self.assertEqual(self.leds.levels,[2,1,2])
        self.device.close()
        self.assertFalse(self.endpoint.exists())


if __name__=='__main__':
    unittest.main(verbosity=2)
