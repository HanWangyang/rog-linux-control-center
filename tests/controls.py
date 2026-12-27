import sys
sys.dont_write_bytecode = True
import base64
import os
from pathlib import Path
import importlib.util
import json
import tempfile
import types
import subprocess
import unittest
from unittest.mock import patch
from contextlib import ExitStack
APP = Path(__file__).resolve().parents[1] / 'src'
spec = importlib.util.spec_from_file_location('bridge', APP/'bridge.py')
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)
real = bridge._driver()

def enc(value):
    return base64.urlsafe_b64encode(json.dumps(value).encode()).decode()

A = dict(target='aura',mode='wave',speed=2,direction='right',brightness=3,color='#ffff00')
L = dict(target='logo',color='#f00000',keyboard='#006c90',bar='#006c90')
M = dict(target='matrix',mode='scroll',brightness=2)

class Offline(unittest.TestCase):
    def test_repeated_status_checks_revalidate_driver(self):
        # Cached code may be reused only after reading and verifying the file.
        self.assertIs(bridge._driver(),real)
        with tempfile.TemporaryDirectory() as tmp:
            replacement=Path(tmp)/'rog-lights.py'
            replacement.write_bytes(b'changed')
            with patch.object(bridge,'DRIVER',replacement):
                with self.assertRaises(RuntimeError):
                    bridge._driver()

    def test_validate(self):
        for obj in A,L,M:
            self.assertEqual(bridge.decode(enc(obj)),obj)
            self.assertEqual(bridge.decode(enc(obj).strip('=')),obj)
            with self.assertRaises(ValueError): bridge.validate(dict(obj,danger='unwanted'))
            for key in obj:
                with self.assertRaises(ValueError): bridge.validate({k:v for k,v in obj.items() if k!=key})
                for bad in [None, [], {}, False, True, 0, -1, 1.0, 'ok\n',float('inf')]:
                    with self.assertRaises(ValueError): bridge.validate(dict(obj,**{key:bad}))
        for bad in ("", "zzzzz", "B"*10000, enc(""), "%%%%%%", enc(dict(A,mode="hax")), enc(dict(M,brightness=4)), enc(dict(L,color='#féf000')), enc(dict(A,speed='2')), enc(dict(A,direction='backwards')), enc(dict(L,bar='#ff00ff\n')), enc(None), base64.urlsafe_b64encode(b'{"target":"other","target":"matrix","mode":"off","brightness":1}').decode()):
            with self.assertRaises(ValueError): bridge.decode(bad)

    def test_cli(self):
        for action,token,ok in [('validate',enc(A),True),('validate',enc(L),True),('validate',enc(M),True),('validate',enc(dict(A,speed=0)),False),('bogus',enc(A),False)]:
            proc=subprocess.run(['/usr/bin/python3','-I','-S',str(APP/'bridge.py'),action,token],capture_output=True)
            self.assertEqual(len(proc.stdout.splitlines()),1)
            self.assertEqual(proc.stderr,b'')
            self.assertEqual(proc.returncode==0,ok)
            self.assertEqual(json.loads(proc.stdout)['ok'],ok)

    def test_status(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            path=Path(tmp).resolve()
            led=path/'LED'
            node=path/'fake-hidraw'
            (node/'device').mkdir(parents=True)
            led.mkdir()
            (led/'device').symlink_to(node/'device')
            (led/'max_brightness').write_text('3')
            (led/'brightness').write_text('1')
            stack.enter_context(patch.object(bridge,'LED',led))
            d=types.SimpleNamespace(identify=lambda _:node)
            stack.enter_context(patch.object(bridge,'_driver',return_value=d))
            self.assertEqual(bridge.status(),{'aura':True,'matrix':True,'brightness':1})
            self.assertIsNone(bridge._open_brightness(d,1))
            fd=bridge._open_brightness(d,2)
            os.close(fd)
            (led/'max_brightness').write_text('4')
            self.assertIsNone(bridge.status()['brightness'])
            with self.assertRaises(RuntimeError): bridge._open_brightness(d,3)
            (led/'device').unlink()
            (led/'device').symlink_to(path)
            (led/'max_brightness').write_text('3')
            with self.assertRaises(RuntimeError): bridge._open_brightness(d,3)
            d.identify = lambda _: (_ for _ in ()).throw(RuntimeError('missing'))
            self.assertEqual(bridge.status(),{'aura':False,'matrix':False,'brightness':None})

    def test_drop_mocked(self):
        events=[]
        with ExitStack() as stack:
            stack.enter_context(patch.object(os,'geteuid',return_value=0))
            stack.enter_context(patch.object(bridge.pwd,'getpwuid',return_value=types.SimpleNamespace(pw_gid=2000)))
            stack.enter_context(patch.object(os,'getresuid',return_value=(1000,)*3))
            stack.enter_context(patch.object(os,'getresgid',return_value=(2000,)*3))
            stack.enter_context(patch.object(os,'getgroups',return_value=[]))
            for name in ('setgroups','setresgid','setresuid'):
                stack.enter_context(patch.object(os,name,side_effect=lambda *a,n=name:events.append((n,*a))))
            with patch.dict(os.environ,{'SUDO_UID':'1000'},clear=True):
                self.assertEqual(bridge._identity(),(1000,2000))
            with patch.dict(os.environ,{'PKEXEC_UID':'1000','SUDO_UID':'0'},clear=True):
                bridge._drop(bridge._identity())
                self.assertEqual(events,[('setgroups',[]),('setresgid',2000,2000,2000),('setresuid',1000,1000,1000)])
            for val in ('', '0', 'root', '-1', '4294967295'):
                with patch.dict(os.environ,{'PKEXEC_UID':val},clear=True):
                    with self.assertRaises(RuntimeError): bridge._identity()

class FakeTransport(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack()
        self.addCleanup(self.stack.close)
        self.calls=[]
        self.log=[]
        self.via_failure=False
        self.interrupt=False
        self.driver=types.SimpleNamespace(Lights=real.Lights,open_device=self.open)
        self.clock=0
        self.stack.enter_context(patch.object(bridge,'_identity',return_value='identity'))
        self.stack.enter_context(patch.object(bridge,'_driver',return_value=self.driver))
        self.stack.enter_context(patch.object(bridge,'_drop',side_effect=lambda who:self.log.append('drop')))
        self.stack.enter_context(patch.object(bridge,'_open_brightness',return_value=42))
        self.stack.enter_context(patch.object(os,'close',side_effect=lambda f:self.log.append(('close',f))))
        self.stack.enter_context(patch.object(os,'write',side_effect=self.write))
        self.stack.enter_context(patch.object(bridge.time,'sleep',side_effect=self.sleep))
        self.stack.enter_context(patch.object(bridge.time,'monotonic',side_effect=lambda:self.clock))
        self.stack.enter_context(patch.object(real.fcntl,'ioctl',side_effect=self.feature))
    def sleep(self,duration):
        self.clock+=duration
    def open(self,pid):
        self.log.append(('opened',pid))
        return {'19b6':10,'193b':11}[pid]
    def write(self,fd,buf):
        self.assertIn('drop',self.log)
        if fd==10 and self.via_failure: raise OSError
        if fd==10:self.assertEqual(len(buf),64)
        else:self.assertEqual(fd,42)
        self.calls.append((fd,bytes(buf)))
        return len(buf)
    def feature(self,fd,request,buf,mutate):
        self.assertIn('drop',self.log)
        self.assertTrue(mutate)
        self.assertEqual(request,{10:0xc0404806,11:0xc2804806}[fd])
        self.assertEqual(len(buf),{10:64,11:640}[fd])
        self.calls.append((fd,bytes(buf)))
        if self.interrupt and buf[:3]==b'\x5e\xc0\x02':
            self.interrupt=False
            raise KeyboardInterrupt
        return len(buf)
    def raw(self):
        return [item[1] for item in self.calls]
    def test_no_device_if_invalid(self):
        with self.assertRaises(ValueError):
            bridge.apply(dict(A,mode='not a packet'))
        self.assertEqual(self.log,[])
        self.assertEqual(self.calls,[])
    def test_aura_reference(self):
        bridge.apply(A)
        self.assertEqual(self.log,[('opened','19b6'),'drop',('close',10),('close',42)])
        captured=self.raw()
        self.assertEqual(captured[0],b'3\n')
        self.calls.clear()
        real.Lights({'19b6':10}).wave(True)
        self.assertEqual(captured[1:],self.raw())
    def test_all_modes(self):
        for mode in bridge.MODES:
            self.calls.clear()
            bridge.apply(dict(A,mode=mode,speed=1,direction='up',brightness=2))
            self.assertEqual(self.raw()[0],b'2\n')
            expected = bytes.fromhex('a60000' if mode in ('wave','cycle') else 'ffff00')
            self.assertEqual(self.raw()[1][:9],bytes([0x5d,0xb3,0,bridge.MODES[mode]])+expected+bytes([0xe1,2 if mode=='wave' else 0]))
    def test_aura_fallback(self):
        self.via_failure=True
        bridge.apply(A)
        self.assertEqual([buf[1] for buf in self.raw()[1:]],[0xb3,0xb5,0xb4])
    def test_logo_reference(self):
        bridge.apply(L)
        self.assertEqual(self.log,[('opened','19b6'),'drop',('close',10)])
        captured=self.raw()
        self.calls.clear()
        real.Lights({'19b6':10}).direct((240,0,0))
        self.assertEqual(captured,self.raw())
    def test_logo_split(self):
        bridge.apply(dict(L,color='#000000',keyboard='#112233',bar='#445566'))
        payload=self.raw()
        self.assertEqual(len(payload),14)
        self.assertEqual(payload[1][9:57],bytes.fromhex('112233')*16)
        self.assertEqual(payload[-2][9:45],bytes.fromhex('445566')*12)
        self.assertEqual(payload[-1][9:15],bytes(6))
        self.assertEqual(payload[-1][15:33],bytes.fromhex('445566')*6)
    def test_aura_off(self):
        bridge.apply(dict(A,mode='off'))
        self.assertEqual(len(self.calls),14)
        self.assertTrue(all(fd==10 and msg[:2]==b'\x5d\xbc' and not any(msg[9:]) for fd,msg in self.calls))
    def test_matrix_reference(self):
        bridge.apply(M)
        self.assertEqual(self.log,[('opened','193b'),'drop',('close',11)])
        self.assertTrue(self.clock>12)
        delivered=self.raw()
        self.calls.clear()
        self.clock=0
        leds=real.Lights({'193b':11})
        leds.init_panel()
        leds.panel('custom')
        leds.scroll(12)
        leds.panel('on')
        self.assertEqual(delivered,self.raw())
    def test_matrix_off(self):
        bridge.apply(dict(M,mode='off'))
        self.assertEqual([row[:4] for row in self.raw()[-2:]],[bytes.fromhex('5ec40180'),bytes.fromhex('5ec30180')])
    def test_matrix_builtin(self):
        bridge.apply(dict(M,mode='builtin',brightness=1))
        self.assertEqual(self.raw()[-2][:4],bytes.fromhex('5ec00401'))
    def test_restore_after_interrupt(self):
        self.interrupt=True
        with self.assertRaises(KeyboardInterrupt):
            bridge.apply(dict(M,brightness=3))
        self.assertEqual(self.log[-1],('close',11))
        self.assertEqual([msg[:4] for msg in self.raw()[-4:]],[bytes.fromhex(s) for s in ('5ec40100','5ec30100','5ec00403','5ec40100')])
    def test_cleanup_on_drop_error(self):
        with patch.object(bridge,'_drop',side_effect=RuntimeError()):
            with self.assertRaises(RuntimeError):
                bridge.apply(A)
        self.assertEqual(self.log,[('opened','19b6'),('close',10),('close',42)])
        self.assertEqual(self.calls,[])

unittest.main(verbosity=2)
