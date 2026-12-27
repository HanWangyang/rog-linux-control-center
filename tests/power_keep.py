"""WebKit regression for keeping an applied playlist, with a simulated tray."""
import importlib.util
import json
from pathlib import Path
import tempfile
import time
import traceback


def load(name):
    path = Path(__file__).resolve().parents[1] / 'src' / (name + '.py')
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


app = load('app')
G = app.GLib
sandbox = tempfile.TemporaryDirectory()
app.engine.STATE = Path(sandbox.name) / 'presets.json'
profiles = load('power').defaults()
profiles['ac']['action'] = 'auto'
playlist = dict(target='matrix', mode='playlist', brightness=3,
                order='random', interval=7, items=[
                    dict(target='matrix', mode='icon', brightness=3, icon='coffee',
                         rate=0, motion='still', invert=False),
                    dict(target='matrix', mode='custom', brightness=3, pixels='ff' * 810),
                    dict(target='matrix', mode='live', brightness=3)])
calls = []
passed = []


class Demo(app.Lighting):
    def receive(self, manager, raw):
        msg = json.loads(raw.to_string())
        op = msg['op']
        calls.append(op)
        reply = dict(ok=True)
        if op in ('status', 'stream_status'):
            # Jump to another slide on each poll, independent of wall time.
            index = calls.count('stream_status') % 2
            reply.update(unlocked=True, resident=True, preview=False, live=dict(active=False),
                         running=dict(matrix='playlist'), playlist=dict(
                             generation='demo', index=index, next=1-index, elapsed=.25,
                             mode=playlist['items'][index]['mode']))
            if op == 'status':
                reply.update(activeEffects=dict(matrix=playlist),
                             device=dict(aura=True, matrix=True, brightness=3, autoAccess=True))
        elif op == 'list':
            reply.update(presets=[])
        elif op == 'power':
            reply.update(source='ac', available=True, config=profiles, armed=True, autoLock=True)
        else:
            reply.update(ok=False, error='Unexpected operation ' + op)
        self.respond(msg['id'], reply)


window = Demo(preview=True)
window.set_application_id('local.rog.Lighting.PowerKeepTest')
window.set_flags(app.Gio.ApplicationFlags.NON_UNIQUE)


def wait(ms):
    loop = G.MainLoop()
    G.timeout_add(ms, loop.quit)
    loop.run()


def evaluate(expr):
    result = []

    def done(web, raw, *_):
        try:
            result.append(web.evaluate_javascript_finish(raw).to_boolean())
        except Exception as exc:
            result.append(exc)

    script = """(()=>{const q=s=>document.querySelector(s), click=s=>q(s).click();
         return (""" + expr + ");})()"
    window.web.evaluate_javascript(script, -1, None, None, None, done, None)
    while not result:
        G.MainContext.default().iteration(True)
    if isinstance(result[0], Exception):
        raise result[0]
    return result[0]


def until(predicate, expected):
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        if predicate():
            return
        wait(40)
    raise AssertionError((expected, calls))


def polling(count=1):
    target = calls.count('stream_status') + count
    until(lambda: calls.count('stream_status') >= target, 'poll applied playlist')


def stopped(selector):
    assert evaluate(f"(click('{selector}'),true)")
    wait(150)  # An in-flight reply may still reach WebKit.
    before = calls.count('stream_status')
    wait(1100)
    assert calls.count('stream_status') == before, (selector, calls)


def test():
    try:
        until(lambda: evaluate('window.rogReady'), 'page ready')
        assert evaluate("""(q('#pause').title==='继续预览' && click('#pause'),
                        click('nav [data-page=power]'),true)""")
        until(lambda: evaluate("!!q('[data-matrix=keep]')"), 'running profile')
        # An inactive live-input slot must not preempt the selected lid animation.
        assert evaluate("!!q('#p-countdown')&&!!q('#p-import-slide')&&!q('#power-panel').textContent.includes('实时接口占用中')")
        # Icon and custom drawings can now be copied. Live slots still cannot.
        assert evaluate("""(click('#p-import-slide'),document.querySelectorAll('[data-p-slide]').length===2
            && !q('[data-p-slide="2"]') && !!q('[data-p-slide="0"] svg.glyph')
            && q('[data-p-slide="1"]').textContent.includes('810 / 810')
            && q('[data-p-slide="1"] canvas').getContext('2d').getImageData(0,0,276,64).data.some(n=>n>0))""")
        assert evaluate("""(click('[data-p-slide="0"]'),q('.p-art').textContent.includes('咖啡')
            && q('[data-facing=self]').getAttribute('aria-pressed')==='true')""")
        assert evaluate("""(click('[data-cadence=pulse]'),click('[data-interval="30"]'),
            click('[data-facing=other]'),click('#p-import-slide'),click('[data-p-slide="1"]'),
            q('.p-art').textContent.includes('810 / 810') && !q('#p-duration')
            && q('[data-facing=other]').getAttribute('aria-pressed')==='true')""")
        assert evaluate("""(click('[data-matrix=icon]'),q('.p-art').textContent.includes('咖啡')
            && q('#p-duration').max==='29')""")
        assert evaluate("""(click('#p-import'),q('.p-art').textContent.includes('爱心') && q('#p-duration').max==='29')""")
        assert evaluate("""(click('[data-matrix=custom]'),click('#p-import'),
            !q('.p-art').textContent.includes('810 / 810'))""")
        assert evaluate("(click('[data-matrix=keep]'),true)")
        assert evaluate(r"""!!q('#p-keep-note') && /随机轮播/.test(q('#p-keep-note').textContent)
                        && /7\s*秒/.test(q('#p-keep-note').textContent)""")
        polling(2)
        stopped('[data-matrix=text]')
        assert evaluate("(click('[data-matrix=keep]'),true)")
        polling()
        stopped('[data-view=deck]')
        assert evaluate("(click('[data-view=lid]'),true)")
        polling()
        stopped('#p-pause')
        assert evaluate("(click('#p-pause'),true)")
        polling()
        # The default insertion duration can differ from every existing slide.
        # For equal durations use the true time. For mixed ones omit a common interval.
        for times,correct in [([5,5,5],"q('#p-keep-note').textContent.includes('5 秒')"),
                              ([5,10,15],"q('#p-keep-note').textContent.includes('每项时长')")]:
            playlist['durations']=times
            assert evaluate("(click('nav [data-page=aura]'),click('nav [data-page=power]'),true)")
            until(lambda: evaluate("!!q('#p-keep-note')&&"+correct),str(times))
        assert set(calls) == {'status', 'list', 'power', 'stream_status'}, calls
        passed.append(True)
        print('PASS applied 7-second playlist, active lid preview polling and idle states')
    except Exception:
        traceback.print_exc()
    window.quit()
    return False


window.connect_after('activate', lambda *_: G.timeout_add(250, test))
if window.run([]) or not passed:
    raise SystemExit(1)
