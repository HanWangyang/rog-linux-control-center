from pathlib import Path
import sys,os,importlib.util,tempfile,time
base=Path(__file__).resolve().parents[1]/'src'
def load(name):
 spec=importlib.util.spec_from_file_location(name,base/(name+'.py'))
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 return m
app=load('engine')
live=load('live')
calls=[]
def deny(*args,**kwargs):raise AssertionError('real process called')
app.subprocess.Popen=deny
app.bridge.status=lambda:dict(aura=True,matrix=True,brightness=2)
class Fake(app.DeviceSession):
 def ready(self):return True
 def _send(self,data):
  calls.append(data)
  return {'ok':True}
with tempfile.TemporaryDirectory() as x:
 os.environ['XDG_RUNTIME_DIR']=x
 c=Fake()
 c.last={'aura':True,'matrix':True}
 cfg=dict(target='matrix',mode='live',brightness=2)
 assert c.request('apply',cfg)['live']['active']
 assert calls[0]['op']=='push' and calls[0]['config']['mode']=='clock'
 for msg in (dict(mode='text',text='开会中',ttl=3),dict(mode='levels',levels=[3]*16),dict(mode='custom',pixels='00'*810),dict(mode='icon',icon='game')):
  assert live.send(msg)['ok']
  assert c.status()['live']['frame']['mode']==msg['mode']
  assert calls[-1]['config']['brightness']==2
  time.sleep(.07)
 assert c.request('apply',dict(cfg,mode='off'))['ok']
 assert not c.status()['live']['active']
 assert not live._endpoint().exists()
 assert c.request('apply',cfg)['ok']
 c.close()
 assert not live._endpoint().exists()
 print('PASS DeviceSession + real local socket + fake transport')
