"""Native GTK/WebKit lifecycle with simulated WM events, no user settings or HID."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import time
import traceback
import weakref

base = Path(__file__).resolve().parents[1] / 'src'
spec = importlib.util.spec_from_file_location('app', base/'app.py')
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
G = app.GLib
folder = tempfile.TemporaryDirectory()
app.engine.STATE = Path(folder.name)/'presets.json'
calls = []
effects = app.startup.defaults()
effects['matrix'] = dict(target='matrix', mode='playlist', order='random', interval=7,
                         brightness=2, items=[app.startup.CLOCK.copy(),
                         dict(target='matrix', mode='scroll', brightness=2, rate=65)])

class Demo(app.Lighting):
    def receive(self, manager, raw):
        data = json.loads(raw.to_string())
        op = data['op']
        calls.append(op)
        if op == 'clock_offset':
            return super().receive(manager, raw)
        reply = dict(ok=True, resident=True, preview=False, presets=[], unlocked=True,
                     device=dict(aura=True, matrix=True, brightness=3, autoAccess=True))
        if op in ('status', 'stream_status'):
            reply.update(activeEffects=effects, running={'aura':'scene','matrix':'playlist'},
                         playlist=dict(generation='first',index=0,next=1,interval=7,
                                       elapsed=0.6,mode='clock'))
        self.respond(data['id'], reply)

win = Demo(preview=True)
win.set_application_id('local.rog.Lighting.TestParking')
win.set_flags(app.Gio.ApplicationFlags.NON_UNIQUE)
app.PARK_DELAY_MS=120
passed=[]

def wait(ms):
    loop = G.MainLoop()
    G.timeout_add(ms, loop.quit)
    loop.run()

def until(fn):
    deadline=time.monotonic()+5
    while time.monotonic()<deadline:
        if fn():
            return
        wait(15)
    raise AssertionError((fn,win.minimized,win.park_timer,win.parked,calls[-5:]))

def js(text):
    values=[]
    def done(web, raw, *_):
        try:
            values.append(json.loads(web.evaluate_javascript_finish(raw).to_string()))
        except Exception as exc:
            values.append(exc)
    win.web.evaluate_javascript('JSON.stringify(('+text+')??null)',-1,None,None,None,done,None)
    until(lambda:values)
    if isinstance(values[0],Exception):
        raise values[0]
    return values[0]

def ready():
    until(lambda:js("window.rogParkReady===true"))
    until(lambda:js("window.rogParkState?.()") is not None)

def children():
    def visit(pid):
        try:
            yield (Path('/proc')/str(pid)/'comm').read_text().strip()
            for kid in (Path('/proc')/str(pid)/'task'/str(pid)/'children').read_text().split():
                yield from visit(kid)
        except FileNotFoundError:
            return
    return list(visit(os.getpid()))

def test():
    try:
        # Request preview=True at construction so no real tray is ever started.
        win.tray=object()
        win.owner=':fake'
        ready()
        first=weakref.ref(win.web)
        assert 'WebKitWebProces' in children(), children()
        win._minimize(True)
        wait(35)
        win._minimize(False)
        wait(200)
        assert win.web is first() and not win.park_timer
        win.pending=1
        win._minimize(True)
        wait(240)
        assert win.web is first()
        win.pending=0
        win._minimize(False)
        for page in ('aura','matrix','aura','matrix'):
            js(f"""(document.querySelector('nav [data-page={page}]').click(),true)""")
            ready()
            current=weakref.ref(win.web)
            before=js('window.rogParkState()')
            assert before['page']==page, before
            win._minimize(True)
            until(lambda:win.web is None)
            until(lambda:'WebKitWebProces' not in children())
            assert win.parked==before
            assert win.window.get_child() is None
            win.lights_changed(None,win.owner)
            assert win.web is None
            print('PARKED',page,children(),'released:',current() is None,flush=True)
            start=time.monotonic()
            win._minimize(False)
            ready()
            print('RESTORED',page,round(1000*(time.monotonic()-start)),flush=True)
            assert current() is None
            assert js('window.rogParkState()')==before
            assert js(f"""document.querySelector('nav [data-page={page}]').getAttribute('aria-selected')""")=='true'
        assert set(calls)<={'status','list','stream_status','clock_offset'},calls
        win._minimize(True)
        until(lambda:win.parked)
        assert not win.close_request()
        assert not win.park_timer and not win.web
        passed.append(True)
    except Exception:
        traceback.print_exc()
        if win.web is not None:
            print("CURRENT",js("window.rogParkState?.()"),flush=True)
    finally:
        win.tray=None
        win.quit()
    return False

win.connect_after('activate',lambda *_:G.timeout_add(500,test))
if win.run([]) or not passed:
    raise SystemExit(1)
