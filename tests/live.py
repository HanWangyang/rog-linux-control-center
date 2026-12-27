"""Local API tests. A fake callback and a temporary directory isolate all updates."""
import importlib.util
import json
import os
from pathlib import Path
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1] / 'src'


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


live = load('live')
bridge = load('bridge')


class TestAPI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.dict(os.environ, XDG_RUNTIME_DIR=tmp.name))
        self.received = []
        self.server = live.Server(self.record)
        self.addCleanup(self.server.close)
        self.path = Path(self.server.status()['path'])

    def record(self, cfg):
        self.received.append(bridge.validate(dict(cfg, brightness=3)))
        return {'ok': True}

    def request(self, data):
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(2)
            client.connect(str(self.path))
            client.sendall(data)
            return live._read(client,2)

    def test_lifecycle(self):
        self.assertFalse(self.path.exists())
        self.assertEqual(self.received, [])
        self.server.start()
        self.assertEqual(self.received, [])
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode),0o600)
        self.assertEqual(stat.S_IMODE(self.path.parent.stat().st_mode),0o700)
        with self.assertRaises(RuntimeError):
            live.Server(self.record).start()
        state = live.send({'op':'status'})
        self.assertTrue(state['active'])
        self.assertEqual(state['updates'],0)
        self.server.close()
        self.server.close()
        self.assertFalse(self.path.exists())
        self.assertFalse(self.server.status()['active'])
        self.assertEqual(self.received, [])
        with self.assertRaises(OSError):
            live.send({'mode':'clock'})
        self.server.start()
        self.assertTrue(live.send({'op':'status'})['ok'])

    def test_private_directory(self):
        self.path.parent.mkdir(mode=0o755)
        self.path.parent.chmod(0o755)
        with self.assertRaises(ValueError):
            self.server.start()
        self.path.parent.chmod(0o700)
        self.path.write_text('keep')
        with self.assertRaises(RuntimeError):
            self.server.start()
        self.assertEqual(self.path.read_text(),'keep')
        self.path.unlink()
        with socket.socket(socket.AF_UNIX) as dead:
            dead.bind(str(self.path))
        self.server.start()
        self.assertTrue(live.send({'mode':'clock'})['ok'])
        self.path.unlink()
        self.path.write_text('new')
        self.server.close()
        self.assertEqual(self.path.read_text(),'new')

    def test_messages(self):
        self.server.start()
        messages = [dict(mode='text',text='开会中'),dict(mode='text',text='Coding\n10:00',layout='horizontal'),
                    dict(mode='text',text='(•‿•)',layout='vertical'),dict(mode='icon',icon='car',rate=0),
                    dict(mode='clock',seconds=True),dict(mode='custom',pixels='fF'*810),
                    dict(mode='levels',levels=list(range(16)))]
        for i,msg in enumerate(messages):
            self.assertTrue(live.send(msg)['ok'])
            cfg=self.received[i]
            self.assertEqual(cfg['target'],'matrix')
            self.assertTrue(all(cfg[k]==v for k,v in msg.items()))
            self.assertEqual(len(self.received),i+1)
            state=live.send({'op':'status'})
            self.assertEqual(state['latest'],msg['mode'])
            self.assertNotIn('text',state)
            time.sleep(.06)
        self.assertEqual(self.received[0]['rate'],0)
        self.assertEqual(self.received[1]['lines'],2)

    def test_reject(self):
        self.server.start()
        bad = [None,{},[],dict(mode='text',text=''),dict(mode='text',text='a\nb\nc'),
               dict(mode='text',text='x'*61),dict(mode='text',text='a\r'),
               dict(mode='text',text='a\nb',lines=1),dict(mode='text',text='x',ttl=True),
               dict(mode='icon',icon='bad'),dict(mode='icon',icon='game',rate=201),
               dict(mode='levels',levels=[9]*15),dict(mode='levels',levels=[True]*16),
               dict(mode='custom',pixels='gg'*810),dict(mode='custom',pixels='ff'*809),
               dict(mode='clock',target='aura'),dict(mode='clock',brightness=4),
               dict(mode='clock',ttl=-1),dict(mode='clock',seconds=1),dict(mode='clock',layout='vertical'),
               dict(op='status',extra=True),dict(mode='live'),dict(mode='off'),dict(mode='wave')]
        for data in [live._pack(v) for v in bad]+[b'{"mode":"clock","mode":"clock"}\n',b'{"mode":"c\xff"}\n',b'{\n}\n',b'x'*2048+b'\n']:
            self.assertFalse(self.request(data)['ok'],data)
        self.assertFalse(self.received)

    def test_expiration(self):
        self.server.start()
        self.assertTrue(live.send(dict(mode='text',text='Coding',ttl=1))['ok'])
        self.assertEqual(self.server.status()['expiresIn'],1)
        end=time.monotonic()+3
        while self.server.status()['updates']<2 and time.monotonic()<end:
            time.sleep(.02)
        self.assertEqual([cfg['mode'] for cfg in self.received],['text','clock'])
        self.assertTrue(self.received[-1]['seconds'])
        self.assertIsNone(self.server.status()['expiresIn'])
        time.sleep(.06)
        self.assertTrue(live.send(dict(mode='icon',icon='coffee',ttl=1))['ok'])
        time.sleep(.06)
        self.assertTrue(live.send(dict(mode='text',text='Done'))['ok'])
        time.sleep(1.15)
        self.assertEqual(len(self.received),4)
        self.assertEqual(self.received[-1]['mode'],'text')

    def test_backpressure(self):
        pending=threading.Event()
        release=threading.Event()
        def callback(cfg):
            pending.set()
            release.wait(2)
            return self.record(cfg)
        self.server=live.Server(callback).start()
        self.addCleanup(self.server.close)
        completed=[]
        thread=threading.Thread(target=lambda:completed.append(live.send(dict(mode='clock'))))
        thread.start()
        self.assertTrue(pending.wait(1))
        self.assertTrue(live.send(dict(op='status'))['busy'])
        self.assertFalse(live.send(dict(mode='icon',icon='moon'))['ok'])
        self.server.close()
        release.set()
        thread.join(1)
        self.assertFalse(completed[0]['ok'])
        self.assertFalse(self.path.exists())
        self.assertEqual([cfg['mode'] for cfg in self.received],['clock'])

    def test_rate_limit(self):
        with patch.object(live,'INTERVAL',1):
            self.server.start()
            self.assertTrue(live.send(dict(mode='clock'))['ok'])
            self.assertFalse(live.send(dict(mode='clock'))['ok'])
            self.assertEqual(len(self.received),1)

    def test_cli(self):
        def cli(*args):
            proc=subprocess.run([sys.executable,'-I','-B','-S',str(ROOT/'live.py'),*args],
                                  check=False,text=True,capture_output=True,timeout=2)
            self.assertFalse(proc.stderr)
            return json.loads(proc.stdout)
        self.assertFalse(cli('status')['active'])
        self.server.start()
        self.assertTrue(cli('text','会议中','--ttl','1800')['ok'])
        self.assertEqual(self.received[-1]['text'],'会议中')
        self.assertTrue(cli('status')['active'])
        self.assertGreater(cli('status')['expiresIn'],1750)
        self.assertFalse(cli('text','bad','--rate','300')['ok'])


if __name__=='__main__':
    unittest.main(verbosity=2)
