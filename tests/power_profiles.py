"""Exercise separate AC and battery drafts in WebKit with an in-memory tray."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import traceback
from types import SimpleNamespace


def load(name):
    source = Path(__file__).resolve().parents[1] / 'src' / (name + '.py')
    spec = importlib.util.spec_from_file_location(name, source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


app, power = load('app'), load('power')
sandbox = tempfile.TemporaryDirectory()
app.engine.STATE = Path(sandbox.name) / 'presets.json'
app.DeviceSession = lambda: SimpleNamespace(close=lambda: None)
saved = power.defaults()
for source, interval in [('ac', 10), ('battery', 30)]:
    saved[source]['action'] = 'auto'
    matrix = saved[source]['matrix']
    matrix.update(mode='text', text=source)
    matrix['timing']['text'].update(intermittent=True, interval=interval)
expected = copy.deepcopy(saved)
expected['battery'].update(action='sleep', sleepMatrix='off')
calls, passed = [], []


class Demo(app.Lighting):
    def receive(self, manager, value):
        global saved
        msg = json.loads(value.to_string())
        op = msg['op']
        calls.append(op)
        reply = dict(ok=True)
        if op == 'status':
            # The active lid policy can be saved even if both lights are
            # unavailable and the user has never unlocked either controller.
            reply.update(preview=False, resident=True, unlocked=False, running={},
                         device=dict(aura=False, matrix=False, brightness=None, autoAccess=False))
        elif op == 'list':
            reply.update(presets=[])
        elif op in ('power', 'set_power'):
            if op == 'set_power':
                saved = power.validate(msg['config'], app.bridge)
            reply.update(config=saved, source='ac', available=True, armed=True,
                         autoLock=True, idleSuspend=dict(ac=0, battery=900),
                         lidDefaults=dict(ac='ignore', battery='suspend'))
        else:
            reply.update(ok=False, error='Unexpected operation ' + op)
        self.respond(msg['id'], reply)


window = Demo(preview=True)
window.set_application_id('local.rog.Lighting.PowerProfilesTest')
window.set_flags(app.Gio.ApplicationFlags.NON_UNIQUE)
G = app.GLib


def check(expr, *, poll=False):
    script = """(()=>{
      const q=s=>document.querySelector(s), click=s=>q(s).click(),
            find=k=>q('#power-panel [data-'+k+']'),
            pick=k=>find(k).click(),
            on=k=>find(k)?.getAttribute('aria-pressed')==='true',
            twoChoices=()=>document.querySelectorAll('#power-panel [data-action]').length===2 &&
                            !find('stage') && !q('#power-panel .p-tabs') &&
                            find('action=sleep')?.textContent.includes('合盖睡眠') &&
                            find('action=auto')?.textContent.includes('合盖继续运行'),
            running=()=>twoChoices() && on('action=auto') && !find('sleep') &&
                         !find('sleep-zone') && !!find('matrix'),
            sleepPage=()=>twoChoices() && on('action=sleep') && !!find('sleep=keep') &&
                           !!find('sleep=off') && !find('matrix') && !find('mode-key'),
            changes=()=>[...document.querySelectorAll('.p-summary .p-change')]
                          .map(x=>x.textContent).join(',');
      return (""" + expr + ");})()"
    results = []

    def done(web, result, *_):
        try:
            results.append(web.evaluate_javascript_finish(result).to_boolean())
        except Exception as exc:
            results.append(exc)

    for _ in range(80 if poll else 1):
        window.web.evaluate_javascript(script, -1, None, None, None, done, None)
        while not results:
            G.MainContext.default().iteration(True)
        result = results.pop()
        if isinstance(result, Exception):
            raise result
        if result:
            return
        loop = G.MainLoop()
        G.timeout_add(40, loop.quit)
        loop.run()
    raise AssertionError((expr, calls))


def test():
    try:
        check('window.rogReady', poll=True)
        check("""(click('nav [data-page=power]'),q('#p-options').inert &&
              (pick('action=auto'),!on('action=auto')))""")
        check("on('source=ac') && q('#power-text')?.value==='ac'", poll=True)
        check("""running() && q('#p-save').disabled && find('source=ac').textContent.includes('当前电源')""")
        check("""(pick('view=self'),pick('source=battery'),running() &&
              q('#power-text').value==='battery' && on('interval="30"')
              && !find('source=battery').textContent.includes('当前电源')
              && find('source=ac').textContent.includes('当前电源'))""")
        check("""(pick('action=sleep'),pick('view=deck'),pick('source=ac'),
              running() && on('view=self') && on('interval="10"') && q('#power-text').value==='ac')""")
        for _ in range(2):  # Switching back, then reselecting the same source.
            check("""(pick('source=battery'),sleepPage() && !find('sleep-zone')
                  && on('view=deck') && !q('#p-save').disabled)""")
        check("""(pick('sleep=off'),pick('action=auto'),running() && on('interval="30"')
              && q('#power-text').value==='battery')""")
        check("(pick('action=sleep'),on('sleep=off') && sleepPage())")
        check("(pick('source=ac'),running() && on('view=self'))")
        check("(pick('action=sleep'),sleepPage() && on('sleep=keep') && !find('sleep-zone') && !!q('#p-edit-zones'))")
        check("(pick('action=auto'),pick('source=battery'),sleepPage() && on('sleep=off'))")
        assert 'set_power' not in calls and saved['battery']['action']=='auto'
        check("(click('#p-save'),changes()==='未更改,将更新')")
        check("(click('#dialog-actions .primary'),true)")
        check("!q('#dialog').open && q('#p-save').disabled", poll=True)
        assert calls.count('set_power') == 1 and saved == expected
        check("""(pick('action=auto'),running() && q('#power-text').value==='battery'
              && !q('#p-discard').disabled)""")
        check("(click('#p-discard'),sleepPage() && on('sleep=off'))")
        check("(pick('source=ac'),running() && q('#p-save').disabled)")
        # Save each supply independently in turn, including the reverse combination.
        for n, (key, other, action, diff) in enumerate([
                ('ac', 'battery', 'sleep', '将更新,未更改'),
                ('battery', 'ac', 'auto', '未更改,将更新')], 1):
            check(f"(pick('source={key}'),pick('action={action}'),on('action={action}'))")
            check(f"(pick('source={other}'),sleepPage() && on('sleep={expected[other]['sleepMatrix']}'))")
            check(f"(pick('source={key}'),on('action={action}'))")
            check(f"(click('#p-save'),changes()==='{diff}')")
            assert saved == expected and calls.count('set_power') == n
            check("(click('#dialog-actions .primary'),true)")
            check("!q('#dialog').open && q('#p-save').disabled", poll=True)
            expected[key]['action'] = action
            assert saved == expected and calls.count('set_power') == n + 1
        check("(running() && q('#power-text').value==='battery' && on('interval=\"30\"'))")
        check("(pick('source=ac'),sleepPage() && on('sleep=keep'))")
        assert calls.count('set_power') == 3 and saved == expected
        # Hand back only the chosen source. No automatic lock request,
        # sleep lighting or firmware change is part of this opt-out.
        check("""(pick('source=battery'),click('#p-system'),twoChoices() &&
              !on('action=auto') && !on('action=sleep') &&
              !find('matrix') && !find('sleep') && !q('#p-system') &&
              find('source=battery').textContent.includes('待交还系统'))""")
        check("(click('#p-save'),changes()==='未更改,将更新')")
        check("(click('#dialog-actions .primary'),true)")
        check("!q('#dialog').open && q('#p-save').disabled", poll=True)
        check("find('source=battery').textContent.includes('系统管理中')")
        expected['battery'].update(action='system',sleepMatrix='keep')
        assert saved == expected
        check("(pick('action=auto'),q('#power-text').value==='battery' && on('interval=\"30\"'))")
        check("(click('#p-discard'),!find('matrix') && !find('sleep'))")
        check("(pick('source=ac'),sleepPage() && on('sleep=keep'))")
        assert set(calls) <= {'status', 'list', 'power', 'set_power'}, calls
        passed.append(True)
        print('PASS two independent lid actions, matching controls, drafts, save and discard')
    except Exception:
        traceback.print_exc()
    window.quit()
    return False


window.connect_after('activate', lambda *_: G.timeout_add(250, test))
if window.run([]) or not passed:
    raise SystemExit(1)
