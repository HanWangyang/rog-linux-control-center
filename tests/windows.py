"""Check a second application activation on an isolated bus. No real UI or HID."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

source=Path(__file__).resolve()
if __name__!='__main__': raise ImportError('Standalone test')
if not sys.argv[1:]:
    env={k:v for k,v in os.environ.items() if not k.startswith('DBUS_') and
         k not in ('DISPLAY','WAYLAND_DISPLAY','XDG_ACTIVATION_TOKEN','SESSION_MANAGER')}
    with tempfile.TemporaryDirectory() as private:
        env['XDG_RUNTIME_DIR']=private
        for mode in ('normal','preview'):
            subprocess.run(['/usr/bin/dbus-run-session','--','/usr/bin/python3','-I','-B',
                            str(source),mode],env=env,check=True,timeout=15)
    sys.exit(0)
from gi.repository import Gio,GLib
base=source.parents[1]/'src'
spec=importlib.util.spec_from_file_location('windows_test',base/'browser.py')
browser=importlib.util.module_from_spec(spec)
spec.loader.exec_module(browser)
secondary=sys.argv[-1]=='secondary'
preview=sys.argv[1]=='preview'
launched=[]
events=[]
stopped=threading.Event()
class Fake:
    def __init__(self):
        assert not secondary
        self.good={'matrix':{'mode':'clock'}}
        events.append('begin')
    def status(self):return dict(unlocked=not preview)
    def connect_settings(self):events.append('settings')
    def close(self):events.append('end')
def launch(url,context):
    assert not secondary and url.startswith('http://127.0.0.1:')
    launched.append(url)
    return True
app=SimpleNamespace(BASE=base,GLib=GLib,DeviceSession=Fake,
    bridge=SimpleNamespace(status=lambda:{}),
    Gio=SimpleNamespace(Application=Gio.Application,
                        AppInfo=SimpleNamespace(launch_default_for_uri=launch)))
desktop=browser.Desktop(app,preview)
if secondary:
    assert desktop.run()==0 and not launched and not events
    sys.exit(0)
def test():
    try:
        def wait(n):
            stop=time.monotonic()+4
            while len(desktop.windows)!=n:
                assert time.monotonic()<stop
                time.sleep(.02)
        wait(1)
        first=desktop.windows[0]
        k1=first.receive('/open',first.start_code,{})['key']
        subprocess.run(['/usr/bin/python3','-I','-B',str(source),sys.argv[1],'secondary'],
                       check=True,timeout=4)
        wait(2)
        second=desktop.windows[1]
        assert first.origin!=second.origin and first.device is second.device
        assert first.static is second.static and '/firmware.js' in second.static
        assert first.storage is second.storage and first.busy is second.busy
        k2=second.receive('/open',second.start_code,{})['key']
        assert k1!=k2 and second.receive('/close',k1,{}) is None
        assert len(set(launched))==2
        first.receive('/close',k1,{})
        wait(1)
        assert events==(['begin'] if preview else ['begin','settings'])
        info=second.receive('/api',k2,dict(id=1,op='status'))
        assert info['preview']==preview and info['unlocked']!=preview
        assert ('activeEffects' not in info if preview else info['activeEffects']==second.device.good)
        second.receive('/close',k2,{})
        stopped.set()
    finally:
        if not stopped.is_set():GLib.idle_add(desktop.application.quit)
worker=threading.Thread(target=test,daemon=True)
worker.start()
assert desktop.run()==0
worker.join(2)
assert stopped.is_set() and events.count('end')==1
print('PASS',sys.argv[1],'reopen / separate keys / shared device / release after last page')
