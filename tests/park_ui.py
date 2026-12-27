"""Clean editor navigation can be rebuilt; never evict active drafts.

All IPC is simulated. No tray, grant, device handles, saved settings or real
window manager are needed.
"""
import importlib.util
import json
from pathlib import Path
import time
import traceback


def load(name):
    path = Path(__file__).resolve().parents[1] / 'src' / (name + '.py')
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


app = load('app')
G = app.GLib
profiles = load('power').defaults()
profiles['ac']['action'] = 'auto'
profiles['battery']['action'] = 'sleep'
effects = app.startup.defaults()
effects['matrix'] = dict(target='matrix', mode='playlist', brightness=3, interval=7, order='random', items=[
    dict(target='matrix', mode='text', text='Coding', rate=100, motion='sand', layout='diagonal',
         face='pixel', size='large', lines=1, brightness=3, axis='strip', invert=False, sandOrder='sweep'),
    dict(target='matrix', mode='icon', icon='game', rate=75, motion='sand', axis='physical',
         brightness=3, invert=False, sandOrder='rows')])
requests = []
passed = []


class Demo(app.Lighting):
    locked = False

    def receive(self, manager, raw):
        msg = json.loads(raw.to_string())
        op = msg['op']
        requests.append(op)
        result = dict(ok=True)
        if op in ('status', 'stream_status'):
            result.update(resident=True, preview=False, unlocked=not self.locked, revision=1,
                          device=dict(aura=True, matrix=True, brightness=3, autoAccess=True),
                          activeEffects=effects if not self.locked else {})
        elif op == 'list':
            result.update(presets=[])
        elif op == 'power':
            result.update(source='ac', available=True, config=profiles, autoLock=True)
        else:
            result.update(ok=False, error='Unexpected ' + op)
        self.respond(msg['id'], result)


window = Demo(preview=True)
window.set_application_id('local.rog.Lighting.ParkUiTest')
window.set_flags(app.Gio.ApplicationFlags.NON_UNIQUE)


def wait(ms):
    loop = G.MainLoop()
    G.timeout_add(ms, loop.quit)
    loop.run()


def js(code):
    result = []

    def done(web, raw, *_):
        try:
            result.append(json.loads(web.evaluate_javascript_finish(raw).to_string()))
        except Exception as exc:
            result.append(exc)

    text = """JSON.stringify((()=>{
      const q=s=>document.querySelector(s),click=s=>q(s).click(),on=s=>q(s)?.getAttribute('aria-pressed')==='true';
      return (""" + code + """)??null;
    })())"""
    window.web.evaluate_javascript(text, -1, None, None, None, done, None)
    until(lambda: result, code)
    if isinstance(result[0], Exception):
        raise result[0]
    return result[0]


def until(condition, label):
    limit = time.monotonic() + 5
    while not condition():
        if time.monotonic() >= limit:
            raise AssertionError((label, requests))
        wait(20)


def navigation(page):
    until(lambda: js("window.rogParkReady&&window.rogParkState()?.page") == page, page)
    state = js("rogParkState()")
    assert len(json.dumps(state)) < 1024 and 'Coding' not in json.dumps(state)
    return state


def roundtrip(page, change=None):
    before = navigation(page)
    window._minimize(True)
    until(lambda: window.web is None, ('not parked', before))
    assert window.parked == before
    if change:
        change()
    window._minimize(False)
    until(lambda: js("window.rogParkReady"), 'not ready')
    if not change:
        assert navigation(page) == before


def test():
    try:
        until(lambda: js("window.rogParkReady"), 'first paint')
        window.tray = window.owner = True  # only the visibility guard, no bus calls
        if js("q('#pause').title==='继续预览'"):
            js("(click('#pause'),true)")
        js("(click('[data-zone=eye]'),true)")
        roundtrip('aura')
        assert js("on('[data-zone=eye]')")
        js("(click('nav [data-page=matrix]'),true)")
        roundtrip('matrix')
        assert js("on('#queue-preview')&&q('#words').value==='Coding'")
        js("""(click('[data-edit="1"]'),true)""")
        roundtrip('matrix')
        assert js("""on('[data-edit="1"]')&&!on('#queue-preview')""")
        js("(click('nav [data-page=power]'),true)")
        navigation('power')
        js("(click('[data-source=battery]'),click('[data-view=deck]'),true)")
        roundtrip('power')
        assert js("on('[data-source=battery]')&&on('[data-view=deck]')")
        assert js("(click('[data-action=auto]'),!rogParkState())")
        js("(click('nav [data-page=aura]'),true)")
        wait(180)
        assert js("!rogParkState()")  # hidden battery draft
        js("(click('nav [data-page=power]'),click('#p-discard'),true)")
        navigation('power')
        js("(click('nav [data-page=matrix]'),true)")
        navigation('matrix')
        assert js("(click('#save'),q('dialog[open]')&&!rogParkState())")
        js("(click('#close'),true)")
        navigation('matrix')

        def tray_change():
            effects['matrix']['items'][0]['text'] = 'New tray item'

        js("""(click('[data-edit="0"]'),true)""")
        roundtrip('matrix', tray_change)
        navigation('matrix')
        assert js("q('#words').value==='New tray item'")
        assert js("(q('#words').focus(),!rogParkState())")
        js("(q('#words').blur(),true)")
        navigation('matrix')
        assert js("""(q('#words').value='Draft',q('#words').dispatchEvent(new Event('input')),
                      click('nav [data-page=aura]'),true)""")
        wait(200)
        assert js("!rogParkState()")
        window._minimize(True)
        wait(320)
        assert window.web is not None
        window._minimize(False)
        assert js("(click('nav [data-page=matrix]'),q('#words').value==='Draft')")
        # Explicit discard inside a fresh test window, then simulate a tray
        # losing authorization while minimized. Rebuilding must not unlock.
        new_requests = requests.count('list')
        window.web.reload()
        until(lambda: requests.count('list') > new_requests, 'new view')
        roundtrip('matrix', lambda: setattr(window, 'locked', True))
        assert js("!q('#unlock').classList.contains('ready')")
        assert set(requests) <= {'status', 'list', 'power', 'stream_status'}, requests
        passed.append(True)
        print('PASS clean RGB, queue, power, drafts, locked and changed tray')
    except Exception:
        traceback.print_exc()
    finally:
        window.owner = window.tray = None
        window.quit()
    return False


app.PARK_DELAY_MS = 100
window.connect_after('activate', lambda *_: G.timeout_add(250, test))
if window.run([]) or not passed:
    raise SystemExit(1)
