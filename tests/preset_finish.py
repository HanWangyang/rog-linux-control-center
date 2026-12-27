"""A scoped preset must not trap later single-page edits. No hardware or tray."""
import importlib.util
import json
from pathlib import Path
import tempfile
import time
import traceback
from types import SimpleNamespace


base = Path(__file__).resolve().parents[1] / 'src'
spec = importlib.util.spec_from_file_location('app', base/'app.py')
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
G = app.GLib
sandbox = tempfile.TemporaryDirectory()
app.engine.STATE = Path(sandbox.name)/'presets.json'
app.DeviceSession = lambda: SimpleNamespace(connect_settings=lambda: None, close=lambda: None)


def denied(*args, **kwargs):
    raise AssertionError('Unexpected device access')


app.subprocess.Popen = app.bridge.status = denied
effects = app.startup.defaults()
zones = dict(keyboard=dict(effects['aura']['eye'], color='#ABCDEF'))
keyboard = dict(target='parts', zones=zones)
pair = dict(keyboard, matrix=dict(target='matrix', mode='text', brightness=2,
            layout='diagonal', text='Focus', rate=0, lines=1))
for name, config in [('Keyboard', keyboard), ('Paired', pair)]:
    app.change_presets('save', dict(name=name, config=config, pinned=True))
before = app.engine.STATE.read_bytes()
requests = []
passed = []


class Demo(app.Lighting):
    def receive(self, manager, raw):
        msg = json.loads(raw.to_string())
        op = msg['op']
        if op in ('list', 'clock_offset'):
            return super().receive(manager, raw)
        if op in ('apply', 'apply_parts', 'apply_combo'):
            cfg = app.engine.validate_preset(msg['config'])
            requests.append(cfg)
            if cfg['target'] == 'matrix':
                effects['matrix'] = cfg
        else:
            assert op in ('status', 'stream_status'), op
        self.respond(msg['id'], dict(ok=True, resident=True, preview=False,
            device=dict(aura=True, matrix=True, brightness=3, autoAccess=True),
            activeEffects=effects, revision=len(requests), unlocked=True, running={}))


window = Demo()
window.set_application_id('local.rog.Lighting.PresetScopeTest')
window.set_flags(app.Gio.ApplicationFlags.NON_UNIQUE)


def check(expression, *, wait=False):
    source = """(()=>{
        const q=s=>document.querySelector(s),click=s=>q(s).click(),
          load=name=>{click('#library');[...document.querySelectorAll('.preset .load')]
            .find(b=>b.querySelector('strong').textContent===name).click()},
          matrix=()=>click('nav [data-page=matrix]'),
          mode=id=>click('#modes [data-mode='+id+']'),
          submit=review=>{
            click('#apply');
            if(q('#dialog').open!==review)throw Error('Unexpected review state');
            if(review)click('#dialog-actions .primary')
          };
        return (""" + expression + ")})()"
    results = []

    def done(web, result, *_):
        try:
            results.append(web.evaluate_javascript_finish(result).to_boolean())
        except Exception as error:
            results.append(error)

    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        window.web.evaluate_javascript(source, -1, None, None, None, done, None)
        while not results and time.monotonic() < deadline:
            G.MainContext.default().iteration(True)
        if results:
            value = results.pop()
            if isinstance(value, Exception):
                raise value
            if value:
                return
        if not wait:
            break
    raise AssertionError(expression)


def test():
    try:
        check('window.rogReady', wait=True)
        # Moving from a keyboard-only preset to a clock must never send RGB.
        check("(load('Keyboard'),matrix(),mode('clock'),submit(true),true)")
        check("!q('#dialog').open&&!q('#shell').inert", wait=True)
        assert len(requests) == 1 and requests[0]['target'] == 'matrix', requests
        assert requests[0]['mode'] == 'clock'
        # A cross-page preset stays scoped until the user exits it. Keep edits.
        check("""(load('Paired'),matrix(),q('#words').value==='Focus' &&
            q('#leave-scope').offsetWidth>0)""")
        check("""(q('#words').value='Coding',q('#words').dispatchEvent(new Event('input')),
            click('#leave-scope'),q('#words').value==='Coding' && !q('#apply').disabled)""")
        check('(submit(true),true)')
        check("!q('#dialog').open&&!q('#shell').inert", wait=True)
        assert len(requests) == 2 and requests[1]['target'] == 'matrix', requests
        assert requests[1]['text'] == 'Coding'
        # Live input requires explicit, independent application.
        check("(load('Paired'),matrix(),mode('live'),!q('#apply').disabled)")
        check('(submit(true),true)')
        check("!q('#dialog').open&&!q('#shell').inert", wait=True)
        assert len(requests) == 3 and requests[2]['target'] == 'matrix', requests
        assert requests[2]['mode'] == 'live'
        assert app.engine.STATE.read_bytes() == before
        passed.append(True)
        print('PASS scoped preset exit, independent clock, text and live input, pins preserved')
    except Exception:
        traceback.print_exc()
    window.quit()
    return False


window.connect_after('activate', lambda *_: G.timeout_add(300, test))
if window.run([]) or not passed:
    raise SystemExit(1)
