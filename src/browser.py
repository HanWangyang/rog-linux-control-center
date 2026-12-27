#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-only
"""Per-tab fallback for an ordinary desktop session. Launch with python3 -I -B.
No resident daemon, URL parameters, cookies or browser storage for API credentials.
"""
import fcntl
import importlib.util
import json
import os
import secrets
import signal
import socketserver
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent
CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data:; connect-src 'self'; worker-src 'none'; frame-ancestors 'none'; "
       "object-src 'none'; form-action 'none'; base-uri 'none'")
STATIC = ('index.html','rog.svg','lid-logo.svg','style.css','pixels.css','pixels.js','taiwan.js','locale.js','deck.js','art.js','scenes.js','dials.js','gravity.js','pixel-font.js','bands.js','firmware.js','signage.js','studio.css','studio.js','guide.js','power.js','power.css','queue.js','settings.js','ui.js')
TYPES = {'.html':'text/html','.svg':'image/svg+xml','.css':'text/css','.js':'text/javascript'}
BOOT = r"""(async()=>{
 'use strict';
 const code=location.hash.slice(1);
 history.replaceState(null,'','/');
 let key='', interval, ended=false;
 function end(){
   if(ended)return;
   ended=true;clearInterval(interval);
   const text=document.createElement('p');
   text.style.cssText='margin:10vh auto;max-width:34em;padding:28px;font-size:18px;line-height:2';
   text.textContent='控制中心的本次连接已结束。请关闭此标签页，在应用菜单中重新打开控制中心。';
   document.body.replaceChildren(text);
 }
 async function send(path,body='{}',token=key,leaving=false){
   const response=await fetch(path,{method:'POST',mode:'same-origin',redirect:'error',
      cache:'no-store',credentials:'omit',referrerPolicy:'same-origin',keepalive:leaving,
      headers:{'X-ROG-Session':token,'Content-Type':'application/json'},body});
   if(!response.ok)throw new Error();
   return response.json();
 }
 function close(){
   if(key)send('/close','{}',key,true).catch(()=>{});
   end();
 }
 try {
   if(!/^[A-Za-z0-9_-]{43}$/.test(code))throw new Error();
   key=(await send('/open','{}',code)).key;
   if(!key)throw new Error();
   addEventListener('pagehide',close,{once:true});
   const beat=()=>{if(!ended)send('/pulse',JSON.stringify({hidden:document.hidden})).catch(end);};
   document.addEventListener('visibilitychange',beat);
   interval=setInterval(beat,8000);beat();
   window.rogClient=Object.freeze({browser:true,async postMessage(body){
      const id=JSON.parse(body).id;
      try{
         if(ended)throw new Error();
         const reply=await send('/api',body);
         if(!ended)window.rogResult(id,reply);
      }catch{
         window.rogResult(id,{ok:false,error:'本地连接已结束。',unlocked:false});end();
      }
   }});
   const script=document.createElement('script');
   script.src='/ui.js';script.onerror=close;document.head.append(script);
 }catch{end();}
})();"""


def assets(base):
    result={'/startup.js':('text/javascript',BOOT.encode())}
    for name in STATIC:
        path=base/name
        if not path.is_file() or path.is_symlink():
            raise RuntimeError('应用文件缺失。')
        data=path.read_bytes()
        if name=='index.html':
            old=b'<script src="ui.js" defer></script>'
            if data.count(old)!=1:raise RuntimeError('主窗口版本不匹配。')
            data=data.replace(old,b'<script src="/startup.js" defer></script>')
            data=data.replace(b"connect-src 'none'",b"connect-src 'self'")
        elif name=='ui.js':
            old=b'const native=window.webkit?.messageHandlers?.rog;'
            if data.count(old)!=1:raise RuntimeError('界面通信版本不匹配。')
            data=data.replace(old,b'const native=window.rogClient;delete window.rogClient;')
        result['/' if name=='index.html' else '/'+name]=(TYPES[path.suffix],data)
    return result


class Handler(BaseHTTPRequestHandler):
    timeout=4
    def log_message(self,*args):
        pass

    def send_error(self,code,*_):
        self.reply(code,b'','text/plain')

    def reply(self,code,data,kind='application/json'):
        self.close_connection=True
        self.send_response_only(code)
        for key,value in (
            ('Content-Type',kind+'; charset=utf-8'),('Content-Length',str(len(data))),
            ('Connection','close'),('Cache-Control','no-store'),('Referrer-Policy','same-origin'),
            ('Content-Security-Policy',CSP),('X-Content-Type-Options','nosniff'),
            ('X-Frame-Options','DENY'),('Cross-Origin-Opener-Policy','same-origin'),
            ('Cross-Origin-Resource-Policy','same-origin')):
            self.send_header(key,value)
        self.end_headers()
        if data:self.wfile.write(data)

    def valid_host(self):
        return (self.client_address[0]=='127.0.0.1'
                and self.headers.get_all('Host')==[self.server.host]
                and not self.server.done.is_set())

    def do_GET(self):
        if not self.valid_host() or self.headers.get('Sec-Fetch-Site','none') not in ('none','same-origin'):
            return self.send_error(403)
        if self.path=='/ui.js' and not self.server.key:
            return self.send_error(403)
        item=self.server.static.get(self.path)
        if not item:return self.send_error(404)
        self.reply(200,item[1],item[0])

    def do_POST(self):
        s=self.server
        if (not self.valid_host() or self.path not in ('/api','/pulse','/open','/close')
                or self.headers.get_all('Origin')!=[s.origin]
                or self.headers.get_all('Content-Type')!=['application/json']
                or self.headers.get('Sec-Fetch-Site','same-origin')!='same-origin'
                or 'Transfer-Encoding' in self.headers or 'Expect' in self.headers
                or len(self.headers.get_all('X-ROG-Session',[]))!=1):
            return self.send_error(403)
        lengths=self.headers.get_all('Content-Length',[])
        if len(lengths)!=1 or len(lengths[0])>5 or not lengths[0].isascii() or not lengths[0].isdigit():
            return self.send_error(400)
        length=int(lengths[0])
        limit=64*1024 if self.path=='/api' else 8192
        if not 2<=length<=limit:return self.send_error(413)
        body=self.rfile.read(length)
        try:
            msg=json.loads(body.decode('utf-8'),object_pairs_hook=s.app.bridge._unique)
            if len(body)!=length or type(msg)!=dict:raise ValueError
        except (ValueError,TypeError,RecursionError):
            return self.send_error(400)
        token=self.headers['X-ROG-Session']
        result=s.receive(self.path,token,msg)
        if result is None:return self.send_error(403)
        self.reply(200,json.dumps(result,separators=(',',':')).encode())


class Window(ThreadingHTTPServer):
    allow_reuse_address=False
    request_queue_size=12
    daemon_threads=True
    timeout=.35

    def __init__(self,app,preview=False,shared=None):
        # Reopened tabs must speak the same protocol as the active controller,
        # even after an on-disk update. Keys and request state remain per tab.
        self.static=shared.static if shared else assets(app.BASE)
        self.app,self.preview=app,preview
        self.shared=shared
        self.device=shared.device if shared else app.DeviceSession()
        if not shared and not preview and hasattr(self.device,'connect_settings'):
            self.device.connect_settings()
        self.done=threading.Event()
        self.start_code=secrets.token_urlsafe(32)
        self.key=None
        self.expires=time.monotonic()+50
        self.guard=threading.Lock()
        self.busy=shared.busy if shared else threading.Lock()
        self.storage=shared.storage if shared else threading.Lock()
        self.slots=threading.BoundedSemaphore(16)
        super().__init__(('127.0.0.1',0),Handler)
        self.host='127.0.0.1:'+str(self.server_address[1])
        self.origin='http://'+self.host

    # No reverse DNS lookup, access logs, reusable sockets or wildcard binds.
    server_bind=socketserver.TCPServer.server_bind

    def process_request(self,request,address):
        if not self.slots.acquire(False):
            self.shutdown_request(request)
            return
        try:super().process_request(request,address)
        except Exception:
            self.slots.release()
            self.shutdown_request(request)

    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:self.slots.release()

    def handle_error(self,*args):
        pass

    def receive(self,path,token,msg):
        with self.guard:
            now=time.monotonic()
            expected=self.start_code if path=='/open' else self.key
            if (self.done.is_set() or self.expires<=now or not expected or not token.isascii()
                    or not secrets.compare_digest(token,expected)):
                return None
            if path=='/open':
                self.start_code=None
                self.key=secrets.token_urlsafe(32)
                self.expires=now+35
                return {'key':self.key}
            if path=='/close':
                self.done.set()
                return {'ok':True}
            if path=='/pulse':
                # Background tabs can throttle timers to one per minute.
                self.expires=now+(90 if msg.get('hidden') is True else 30)
                return {'ok':True}
        try:
            num=msg.get('id')
            if type(num)!=int or not 0<num<10**9:raise ValueError('请求编号无效。')
            op=msg['op']
            if op=='licenses':
                return getattr(self.app,'engine',self.app).licenses()
            if op=='clock_offset':
                return getattr(self.app,'engine',self.app).clock_offset(msg.get('timezone'),msg.get('minute'))
            if op=='status':
                if getattr(self.app,'host_issue',''):
                    device=dict(aura=False,matrix=False,brightness=None,hostIssue=self.app.host_issue)
                else:
                    device=self.app.device_state(self.device) if hasattr(self.app,'device_state') else self.app.bridge.status()
                    device['canRemember']=device['remembered']=False
                state=dict(ok=True,device=device,preview=self.preview,**self.device.status())
                if self.shared and not self.preview and state.get('unlocked'):
                    state['activeEffects']=dict(self.device.good)
                return state
            if self.preview:raise ValueError('仅预览模式。')
            if op in ('startup','set_startup'):
                if not self.busy.acquire(False):
                    raise ValueError('请等认证或应用完成后再试。')
                try:
                    return self.device.settings(op,msg)
                finally:
                    self.busy.release()
            if op in ('save','remove','pin','list'):
                with self.storage:
                    rows=self.app.read_presets() if op=='list' else self.app.change_presets(op,msg)
                return dict(ok=True,presets=rows)
            if op in ('apply_combo','toggle_dark'):
                raise ValueError('请在桌面应用中使用整机预设和临时熄灯。')
            if op not in ('unlock','connect','apply','stream_status'):
                raise ValueError('不支持的操作。')
            cfg=self.app.validate_config(msg['config']) if op=='apply' else None
            if not self.busy.acquire(False):raise ValueError('有一项操作正在进行。')
            try:
                if self.done.is_set():return None
                return self.device.request(op,cfg)
            finally:self.busy.release()
        except (ValueError,RuntimeError) as exc:
            return dict(ok=False,error=str(exc))
        except Exception:
            return dict(ok=False,error='操作未完成，请检查设备与预设。')

    def serve(self):
        try:
            while not self.done.is_set() and time.monotonic()<self.expires:
                self.handle_request()
        finally:
            self.done.set()
            self.server_close()
            if not self.shared:
                release_device(self.device)


def release_device(device):
    # Never retain an HTTP endpoint or wait indefinitely on a pending prompt.
    worker=threading.Thread(target=device.close,daemon=True)
    worker.start()
    worker.join(6)


class Desktop:
    """Single desktop activation target with isolated per-tab credentials."""
    def __init__(self,app,preview):
        self.app,self.preview=app,preview
        self.busy=threading.Lock()
        self.storage=threading.Lock()
        self.windows=[]
        self.device=None
        self.fd=None
        self.static=None
        self.error=None
        name='local.rog.Lighting.BrowserPreview' if preview else 'local.rog.Lighting.Browser'
        self.application=app.Gio.Application(application_id=name)
        self.application.connect('activate',self.activate)

    def begin(self):
        # Retain the filesystem lock for older releases and no-bus sessions.
        runtime=Path(self.app.GLib.get_user_runtime_dir())
        lock=runtime/('rog-lighting-preview.lock' if self.preview else 'rog-lighting.lock')
        self.fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
        fcntl.flock(self.fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        self.static=assets(self.app.BASE)
        self.device=self.app.DeviceSession()
        if not self.preview:
            self.device.connect_settings()
        self.application.hold()
        self.app.GLib.timeout_add(300,self.cleanup)

    def activate(self,*_):
        if self.device is None:
            try:
                self.begin()
            except BlockingIOError:
                self.error='旧版控制中心仍在运行，请先保存并关闭原标签页。'
                return
            except Exception:
                self.error='无法启动本地灯光会话。'
                return
        # The user activation carries no URL, browser key or light command.
        # All tabs go through their own single-use bootstrap and origin checks.
        window=None
        try:
            window=Window(self.app,self.preview,self)
            if not self.app.Gio.AppInfo.launch_default_for_uri(window.origin+'/#'+window.start_code,None):
                raise RuntimeError
            threading.Thread(target=window.serve,daemon=True).start()
            self.windows.append(window)
        except Exception:
            if window:window.server_close()
            self.error='无法启动默认浏览器，请检查桌面配置。'

    def cleanup(self):
        self.windows[:]=[w for w in self.windows if not w.done.is_set()]
        if not self.windows:
            self.application.release()
            return False
        return True

    def run(self):
        try:
            for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):
                self.app.GLib.unix_signal_add(self.app.GLib.PRIORITY_DEFAULT,sig,self.application.quit)
            code=self.application.run([sys.argv[0]])
            return self.error or code
        finally:
            for w in self.windows:w.done.set()
            if self.device is not None:release_device(self.device)
            if self.fd is not None:os.close(self.fd)


def main(preview):
    spec=importlib.util.spec_from_file_location('lighting_app',BASE/'engine.py')
    app=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app)
    app.host_issue=app.startup.host_issue()
    preview=preview or bool(app.host_issue)
    if not preview:app.start_indicator()
    sys.exit(Desktop(app,preview).run())


if __name__=='__main__':
    if sys.argv[1:] not in ([],['--preview']):sys.exit(2)
    main('--preview' in sys.argv)
