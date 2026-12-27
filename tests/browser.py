from pathlib import Path
import json, importlib.util, http.client, threading, time, socket, types
here=Path(__file__).resolve().parent
base=here.parent
def module(path):
 spec=importlib.util.spec_from_file_location('testlib'+path.stem,path)
 a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a);return a
b=module(here.parent/'browser.py')
bridge=module(base/'bridge.py')
bridge.status=lambda:dict(aura=True,matrix=True,brightness=3)
class Device:
 def __init__(self):
  self.calls=[]
  self.wait=threading.Event()
  self.closing=False
  self.auth=False
 def status(self):return dict(unlocked=self.auth)
 def request(self,op,cfg):
  self.calls.append([op,cfg])
  if op=='unlock':self.wait.wait(2); self.auth=True
  return dict(ok=True,unlocked=self.auth)
 def close(self):self.closing=True
startup=module(base/'startup.py')
app=types.SimpleNamespace(BASE=base,licenses=module(base/"engine.py").licenses,bridge=bridge,DeviceSession=Device,read_presets=lambda:[],change_presets=lambda op,msg:[op],
                          validate_config=lambda cfg:startup.validate_config(bridge,cfg))
def request(path,token=None,msg=None,headers=None,method=None):
 c=http.client.HTTPConnection(w.host,timeout=2)
 h={'Origin':w.origin,'Sec-Fetch-Site':'same-origin','Content-Type':'application/json'}
 if token is not None:h['X-ROG-Session']=token
 if headers:h.update(headers)
 method=method or ('POST' if token is not None else 'GET')
 # Browser GETs are bodyless. Trailing unread bytes can reset a socket
 # while the client is still receiving a large asset such as the font.
 body=None if method=='GET' else msg if type(msg)==bytes else json.dumps(msg or {})
 c.request(method,path,body=body,headers=h)
 r=c.getresponse();data=r.read()
 assert r.headers['Cache-Control']=='no-store' and 'Access-Control-Allow-Origin' not in r.headers
 assert "frame-ancestors 'none'" in r.headers['Content-Security-Policy']
 c.close()
 return r.status,data
def post(op,**kwargs):
 status,body=request('/api',key,dict(op=op,id=1,**kwargs))
 assert status==200,(status,body)
 return json.loads(body)
for preview in [False,True]:
 w=b.Window(app,preview)
 assert w.server_address[0]=='127.0.0.1'
 t=threading.Thread(target=w.serve,daemon=True)
 t.start()
 code=w.start_code
 for path in ['/','/startup.js','/art.js','/studio.css','/scenes.js','/dials.js','/gravity.js','/pixel-font.js','/bands.js','/firmware.js','/signage.js','/studio.js','/guide.js','/pixels.js','/rog.svg','/lid-logo.svg']:
  status,data=request(path)
  assert status==200 and code.encode() not in data,(path,status)
  if path not in ('/','/startup.js'):
   assert data==(base/path[1:]).read_bytes(),path
  if path=='/':
    assert b"connect-src 'self'" in data and b'/startup.js' in data
 for path in ['/ui.js','/app.py','/session.py','/live.py','/scenes.py','/signage.py','/../bridge.py','/api','/open','/static/ui.js']:
  assert request(path)[0] in [403,404],path
 assert request('/open',code,headers={'Host':'localhost'})[0]==403
 assert request('/open',code,headers={'Origin':'http://elsewhere.invalid'})[0]==403
 assert request('/open',code,headers={'Sec-Fetch-Site':'cross-site'})[0]==403
 assert request('/open',code,headers={'Content-Type':'text/plain'})[0]==403
 assert request('/open','bad')[0]==403
 status,data=request('/open',code)
 assert status==200
 key=json.loads(data)['key']
 assert code!=key
 assert request('/open',code)[0]==403
 assert request('/open',key)[0]==403
 assert request('/api',code)[0]==403
 assert request('/pulse',key,dict(hidden=True))[0]==200
 assert 85<w.expires-time.monotonic()<91
 assert request('/pulse',key,dict(hidden=False))[0]==200
 assert 25<w.expires-time.monotonic()<31
 assert request('/api',key,b'[]')[0]==400
 assert request('/api',key,b'{"op":1,"op":2}')[0]==400
 assert request('/pulse',key,b' ' * 9000)[0]==413
 assert request('/api',key,b'{}',headers={'Content-Length':str(64*1024+1)})[0]==413
 status,data=request('/ui.js')
 assert status==200 and b'window.rogClient;' in data and key.encode() not in data
 assert post('licenses')==app.licenses()
 assert post('status')['preview']==preview
 assert not post('bogus')['ok']
 if not preview:
  assert post('list')['presets']==[]
  for op in ('save','remove','pin'):assert post(op)['presets']==[op]
  for op in ('apply_combo','toggle_dark'):
   response=post(op)
   assert not response['ok'] and '桌面应用' in response['error']
  assert not post('apply',config=dict(foo=True))['ok']
  assert w.device.calls==[]
  pending=[]
  worker=threading.Thread(target=lambda:pending.append(post('unlock')))
  worker.start()
  for _ in range(30):
   if w.device.calls:break
   time.sleep(.02)
  assert w.device.calls==[['unlock',None]]
  assert not post('unlock')['ok']
  assert post('status')['ok']
  assert request('/pulse',key)[0]==200
  w.device.wait.set()
  worker.join(1)
  assert pending[0]['ok'] and pending[0]['unlocked']
  cfg=dict(target='matrix',mode='custom',brightness=3,pixels='ee'*810)
  assert post('apply',config=cfg)['ok']
  assert post('stream_status')['ok']
  assert w.device.calls==[['unlock',None],['apply',cfg],['stream_status',None]]
  playlist=dict(target='matrix',mode='playlist',order='loop',brightness=3,interval=15,
                items=[cfg,dict(target='matrix',mode='builtin',brightness=3)])
  assert post('apply',config=playlist)['ok']
  assert not post('apply',config=dict(playlist,items=[playlist]))['ok']
  assert w.device.calls[-1]==['apply',playlist]
  drawings=dict(playlist,items=[cfg]*24,durations=list(range(2,26)))
  assert post('apply',config=drawings)['ok']
  assert w.device.calls[-1]==['apply',drawings]
  assert request('/close','bad')[0]==403
  assert request('/close',key)[0]==200
 else:
  for op in ['save','remove','pin','unlock','apply','apply_combo','toggle_dark','stream_status']:assert not post(op)['ok']
  assert not w.device.calls
  w.expires=time.monotonic()-.1
 t.join(2)
 assert not t.is_alive() and w.device.closing
 try:socket.create_connection(w.server_address,timeout=.4)
 except OSError:pass
 else:raise AssertionError('listener still present')
 print('PASS',preview,'static, origin, token, schema, mock session, shutdown')
