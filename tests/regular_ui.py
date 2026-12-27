"""Daily lighting in GTK/WebKit. Validate real presets and mock tray transitions."""
import importlib.util
from pathlib import Path
import tempfile
import time
import traceback
from types import SimpleNamespace

base = Path(__file__).resolve().parents[1] / 'src'
spec = importlib.util.spec_from_file_location('app', base / 'app.py')
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
spec = importlib.util.spec_from_file_location('power', base / 'power.py')
power = importlib.util.module_from_spec(spec)
spec.loader.exec_module(power)
G = app.GLib
sandbox = tempfile.TemporaryDirectory()
app.engine.STATE = Path(sandbox.name) / 'presets.json'
sent = []
actions = []
passed = []


def forbidden(*args, **kwargs):
    raise AssertionError('Unexpected device request')


# Exercise the normal GTK message decoder and local preset save/load paths.
# Avoid connecting a real tray, opening a hardware session or starting a process.
app.DeviceSession = lambda: SimpleNamespace(connect_settings=lambda: None, close=lambda: None)
app.subprocess.Popen = app.bridge.status = forbidden


class Demo(app.Lighting):
    revisions = 0
    dark = False
    fail_next = False
    current = {}

    def receive(self, manager, value):
        self.tray = SimpleNamespace()
        try:
            super().receive(manager, value)
        finally:
            self.tray = None

    def remote(self, num, msg):
        if msg['op'] == 'power':
            self.respond(num, dict(ok=True, source='ac', available=True, config=power.defaults(),
                                   armed=False, autoLock=True, lastSleepRgb=None))
            return
        if msg['op'] in ('apply', 'apply_combo', 'apply_parts'):
            actions.append(msg['op'])
            config = app.engine.validate_preset(msg['config'])
            if self.fail_next:
                self.fail_next = False
                assert self.dark
                self.respond(num, dict(ok=False, unlocked=True, activeEffects=self.current,
                                       canDark=True, dark=True, code='dark_switch_failed',
                                       error='切换失败，已保持熄灯。'))
                return
            self.dark = False
            if msg['op'] == 'apply_combo':
                assert config['target'] == 'combo'
                self.current.update(aura=config['aura'], matrix=config['matrix'])
            elif msg['op'] == 'apply_parts':
                assert config['target'] == 'parts'
                # Return a complete snapshot, just as the resident service does.
                # Never provide a baseline for a partial write from the UI draft.
                assert self.current['aura']['mode'] == 'scene'
                self.current['aura'] = dict(self.current['aura'], **config['zones'])
                if 'matrix' in config:
                    self.current['matrix'] = config['matrix']
            else:
                assert config['target'] in ('matrix','aura')
                self.current[config['target']] = config
            sent.append(config)
            self.revisions += 1
        elif msg['op'] == 'toggle_dark':
            actions.append(msg['op'])
            self.dark = not self.dark
            self.revisions += 1
        elif msg['op'] not in ('status', 'stream_status'):
            raise AssertionError(msg)
        self.respond(num, dict(ok=True, resident=True, preview=False, unlocked=True,
                               activeEffects=self.current, revision=self.revisions,
                               canDark=bool(self.current), dark=self.dark,
                               running={}, device=dict(aura=True, matrix=True, brightness=3,
                                                       autoAccess=True)))


window = Demo()
window.set_application_id('local.rog.Lighting.RegularTimingTest')
window.set_flags(app.Gio.ApplicationFlags.NON_UNIQUE)


def wait(ms):
    loop = G.MainLoop()
    G.timeout_add(ms, loop.quit)
    loop.run()


def js(expr):
    values = []

    def done(web, raw, *_):
        try:
            values.append(web.evaluate_javascript_finish(raw).to_boolean())
        except Exception as exc:
            values.append(exc)

    script = """(()=>{
        const q=s=>document.querySelector(s), click=s=>q(s).click(),
              input=(s,v)=>{let e=q(s);e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}))},
              on=s=>q(s)?.getAttribute('aria-pressed')==='true',
              parts=['keyboard','bar','eye','matrix'],
              tile=k=>'.scope-zones button[data-part='+k+']',
              toggle=k=>click(tile(k)),
              targetKeys=t=>({combo:parts.join(','),aura:'keyboard,bar,eye'})[t]??t,
              scope=target=>{
                  const zones=[...document.querySelectorAll('.scope-zones button[data-part]')];
                  return !q('#preset-more')&&!q('#dialog [data-scope]')&&
                    zones.map(z=>z.dataset.part).join(',')===targetKeys('combo')&&
                    zones.every(z=>z.offsetWidth>0&&z.offsetHeight>0&&z.hasAttribute('aria-pressed'))&&
                    parts.filter(k=>on(tile(k))).join(',')===targetKeys(target);
              },
              select=target=>{
                  const wanted=targetKeys(target).split(',');
                  for(const key of parts)if(on(tile(key))!==wanted.includes(key))toggle(key);
                  return scope(target);
              },
              pulse='#controls [data-cadence=pulse]',always='#controls [data-cadence=always]',
              cycle=v=>'#controls [data-interval="'+v+'"]',duration='#matrix-duration',
              lit=()=>parseInt(q('#point-count').textContent)>0,
              ok=()=>click('#dialog-actions .primary');
        return (""" + expr + """);})()"""
    window.web.evaluate_javascript(script, -1, None, None, None, done, None)
    while not values:
        G.MainContext.default().iteration(True)
    if isinstance(values[0], Exception):
        raise values[0]
    return values[0]


def until(expr):
    end = time.monotonic() + 4
    while time.monotonic() < end:
        if js(expr):
            return
        wait(40)
    raise AssertionError(expr)


def apply(*, quick=False):
    before = len(sent)
    if quick:
        assert js("(click('#apply'),!q('#dialog').open)")
        until("!q('#apply').disabled && !q('#shell').inert")
    else:
        assert js("(click('#apply'),q('#dialog').open)")
        assert len(sent) == before
        assert js("(ok(),true)")
        until("!q('#dialog').open")
    assert len(sent) == before + 1
    return sent[-1]


def test_subsets(rgb, image, other):
    # Save all 15 subsets from one draft. Verify the serialized records rather
    # than trusting the state of the pills. The final record is keyboard+matrix.
    count = len(actions)
    assert js("""(click('#modes [data-mode=icon]'),click('#controls [data-symbol=coffee]'),
                    click('nav [data-page=aura]'),true)""")
    for mask in [m for m in range(1,16) if m != 9]+[9]:
        selected = [k for i,k in enumerate(('keyboard','bar','eye','matrix')) if mask & (1<<i)]
        name = f'Preset {mask}'
        assert js(f"""(click('#save'),select('{','.join(selected)}')&&
                    (input('#preset-name','{name}'),!q('#dialog-actions .primary').disabled))"""), selected
        assert js("(ok(),true)")
        until("!q('#dialog').open")
        row = app.read_presets()[0]
        assert row['name']==name
        if mask == 15:
            expected = dict(target='combo',aura=rgb,matrix=image)
        elif mask == 7:
            expected = rgb
        elif mask == 8:
            expected = image
        else:
            expected = dict(target='parts',zones={k:rgb[k] for k in selected if k != 'matrix'})
            if 'matrix' in selected:
                expected['matrix'] = image
        assert row['config'] == expected, (selected, row['config'], expected)
    assert len(actions) == count
    assert js("""(click('#library'),q('.preset .load strong').textContent==='Preset 9'&&
                   q('.preset .load').textContent.includes('键盘')&&q('.preset .load').textContent.includes('点阵')&&
                   !q('.preset .load').textContent.includes('底部灯带')&&!q('.preset .load').textContent.includes('背盖徽标'))""")
    assert js("""(click('.load'),click('#save'),scope('keyboard,matrix')&&
                    q('#preset-name').value==='Preset 9'&&q('#dialog-actions .primary').textContent==='更新预设')""")
    assert js("""(click('#close'),click('#apply'),scope('keyboard,matrix')&&
                    q(tile('bar')).disabled&&q(tile('eye')).disabled)""")
    assert len(actions) == count
    # A tray change after preview must not be overwritten by stale editor data.
    latest = dict(other,brightness=1)
    assert latest['bar'] != rgb['bar'] and latest['eye'] != rgb['eye']
    window.current['aura'] = latest
    assert js("(ok(),true)")
    until("!q('#dialog').open")
    assert actions[count:]==['apply_parts'] and sent[-1]==expected
    assert window.current['aura']==dict(latest, keyboard=rgb['keyboard'])
    assert window.current['matrix']==image
    until("q('#playing-now').textContent.includes('Preset 9')")
    # The unedited regions and shared brightness track the result of the merge.
    assert js("""(click('nav [data-page=aura]'),q('#brightness output').textContent==='1/3'&&
                ['bar','eye'].every(k=>q('#zones [data-zone='+k+'] small').textContent==='星空')&&
                q('#zones [data-zone=keyboard] small').textContent==='双翼开合')""")
    # An unrelated unsent draft stays in the editor, not in the outgoing write.
    assert js("""(click('[data-zone=bar]'),click('#modes [data-mode=off]'),
               !!q('[data-zone=bar][data-pending]'))""")
    assert js("""(click('#library'),[...document.querySelectorAll('.preset .load')]
        .find(el=>el.querySelector('strong').textContent==='Preset 1').click(),
        click('#apply'),scope('keyboard') && (ok(),true))""")
    until("!q('#dialog').open")
    assert sent[-1]==dict(target='parts', zones={'keyboard':rgb['keyboard']})
    assert window.current['matrix']==image and window.current['aura']['bar']==latest['bar']
    assert js("""q('[data-zone=bar][data-pending] small').textContent==='关闭'""")


def test():
    try:
        until('window.rogReady')
        assert js("""(click('nav [data-page=matrix]'),click('#modes [data-mode=text]'),
                     on(always)&&!q(duration)&&!q(cycle(10)))""")
        assert 'timing' not in apply()
        assert js("""(input('#words','Focus'),click(pulse),
                     on(pulse)&&on(cycle(10))&&q(duration).value==='3'&&q(duration).max==='9')""")
        assert js("""(q('#pause').title==='继续预览'&&click('#pause'),input(duration,1),
                     lit()&&!!q('#matrix-countdown')&&!!q('#matrix-replay'))""")
        until("q('#matrix-countdown').textContent.length>0&&!lit()")
        assert js("(click('#matrix-replay'),lit())")
        assert js("""(click(cycle(60)),input(duration,59),click(cycle(10)),
                     q(duration).value==='9'&&q(duration).max==='9')""")
        assert js("""(click(cycle(30)),input(duration,4),click(always),!q(duration))""")
        assert js("(click(pulse),on(cycle(30))&&q(duration).value==='4')")
        text = apply(quick=True)
        assert text['timing'] == dict(intermittent=True, interval=30, duration=4)
        assert js("!q('#undo-apply').hidden && (click('#undo-apply'),true)")
        until("!q('#shell').inert && on(always) && q('#undo-apply').hidden")
        assert sent[-1] == sent[0], sent
        assert js("(input('#words','Focus'),click(pulse),click(cycle(30)),input(duration,4),true)")
        assert apply(quick=True) == text
        # Text entry alone should not pin even if the name matches a shortcut.
        assert js("(click('#save'),scope('combo')&&!q('#pin-save').checked)")
        assert js("""(select('matrix'),input('#preset-name','Work'),
                     scope('matrix')&&!q('#pin-save').checked)""")
        assert js("(ok(),true)")
        until("!q('#dialog').open")
        assert app.read_presets()[0]['config'] == text
        assert not app.read_presets()[0]['pinned']
        assert js("""(click(always),click('#library'),click('.load'),
                     on(pulse)&&on(cycle(30))&&q(duration).value==='4')""")
        # Opening an old single-page preset must not implicitly add the other page.
        assert js("""(click('#save'),scope('matrix')&&!q('#pin-save').checked&&q('#preset-name').value==='Work')""")
        assert js("""(click('#close'),click('#modes [data-mode=clock]'),on(always)&&!q(duration))""")
        assert 'timing' not in apply(quick=True)
        assert js("""(click('#zone-choose'),click('[data-tz=UTC]'),click(pulse),
                     click(cycle(60)),input(duration,1),on(cycle(60))&&lit())""")
        until("!!q('#matrix-countdown')&&!lit()")
        assert js("(click('#matrix-replay'),lit())")
        clock = apply(quick=True)
        assert clock['timing'] == dict(intermittent=True, interval=60, duration=1)
        assert clock['timezone'] == 'UTC'
        assert js("""(click('#modes [data-mode=text]'),
                     on(cycle(30))&&q(duration).value==='4'&&q('#words').value==='Focus')""")
        assert js("""(click('#modes [data-mode=icon]'),!q(pulse)&&!q(duration))""")
        assert js("""(click('#playlist-mode'),click('#queue-add'),click('[data-add=text]'),
                     click('#queue-add'),click('[data-add=clock]'),click('#queue-uniform'),
                     input('#interval',7),ok(),!!q('.queue-row[data-track=text]')&&
                     !!q('.queue-row[data-track=clock]')&&!q(pulse))""")
        playlist = apply(quick=True)
        items = {p['mode']: p for p in playlist['items']}
        assert playlist['interval'] == 7 and playlist['durations'] == [7,7,7]
        for original in [clock,text]:
            assert items[original['mode']] == {k:v for k,v in original.items() if k!='timing'}
        assert 'timing' not in items['icon']
        assert js("""(click('#single-mode'),click('#modes [data-mode=clock]'),click('#reset'),on(always)&&!q(duration))""")
        assert js("""(click('#modes [data-mode=text]'),on(cycle(30))&&q(duration).value==='4')""")
        assert js("(click('#playlist-mode'),true)")
        playlist = apply(quick=True)
        # Quick names pick a matching icon, without changing any light settings.
        count = len(actions)
        assert js("""(click('nav [data-page=aura]'),click('#modes [data-mode=curtain]'),
                     click('#save'),scope('combo')&&
                     q('#dialog-body [data-tag=code]').offsetWidth>0&&
                     document.querySelectorAll('#dialog-body [data-tag]').length===10)""")
        # The matrix icon follows the slanted lid strip in both places. Its
        # upper edge slopes down, with fewer dots in the final column.
        assert js("""[q('nav [data-page=matrix]'),q(tile('matrix'))].every(item=>{
            const dots=[...item.querySelectorAll('svg circle')];
            if(!dots.length)return false;
            const x=dots.map(dot=>dot.cx.baseVal.value);
            const ys=column=>dots.filter((dot,i)=>x[i]===column).map(dot=>dot.cy.baseVal.value);
            const left=ys(Math.min(...x)),right=ys(Math.max(...x));
            return left.length>right.length && Math.min(...left)<Math.min(...right);
        })""")
        # Exhaust all 15 nonempty subsets and the disabled empty state. Pressing
        # Enter must not bypass an empty selection even with a valid name.
        assert js("""(input('#preset-name','Subset'),parts.every(k=>!q(tile(k)).disabled))""")
        for mask in range(15,-1,-1):
            keys = ','.join(key for i,key in enumerate(('keyboard','bar','eye','matrix')) if mask & (1<<i))
            assert js(f"select('{keys}') && q('#dialog-actions .primary').disabled==={str(not mask).lower()}"),keys
        assert js("""(q('#preset-name').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'})),true)""")
        wait(100)
        assert js("q('#dialog').open&&scope('')&&select('combo')")
        assert len(app.read_presets()) == 1
        assert js("""(click('#dialog-body [data-tag=code]'),q('#preset-name').value==='编程'&&
                     !q('#pin-save').parentNode.hidden&&q('#pin-save').checked)""")
        assert js("(ok(),true)")
        until("!q('#dialog').open")
        saved = app.read_presets()[0]
        assert saved['name']=='编程' and saved['icon']=='code'
        assert saved['config']['matrix'] == playlist and saved['pinned']
        assert saved['config']['aura']['keyboard']['mode'] == 'curtain'
        assert js("""(click('#library'),on('.preset .pin')&&
                     q('.preset .load .preset-colors').children.length===3&&
                     [...q('.preset .load .preset-colors').children].every(segment=>segment.style.background&&segment.offsetWidth>0&&segment.offsetHeight>0)&&
                     q('.preset .load strong').textContent==='编程')""")
        assert js("(click('.preset .pin'),true)")
        until("!on('.preset .pin')")
        assert not app.read_presets()[0]['pinned']
        assert js("(click('.load'),q('#apply span').textContent==='应用 RGB + 点阵'&&!q('#apply').disabled)")
        assert len(actions)==count
        assert apply() == saved['config']
        until("!q('#playing-now').hidden&&q('#playing-now').textContent.includes('编程')&&!q('#playing-now.dirty')")
        assert js("""(click('#modes [data-mode=stars]'),q('#playing-now').textContent.includes('编程')&&
                     !!q('#playing-now.dirty'))""")
        assert js("""(click('#save'),q('#dialog-actions .primary').textContent==='更新预设'&&
                     q('#preset-name').value==='编程'&&!q('#save-as').hidden)""")
        assert js("""(click('#preset-icon'),q('#dialog-body [data-symbol=moon]').offsetWidth>0)""")
        assert js("""(click('#dialog-body [data-symbol=moon]'),q('#preset-name').value==='编程')""")
        assert js("(ok(),true)")
        until("!q('#dialog').open")
        updated = app.read_presets()[0]
        assert updated['name']=='编程' and updated['icon']=='moon'
        assert updated['id'] == saved['id'] and updated['config'] != saved['config']
        assert not updated['pinned']
        assert js("(click('#save'),click('#save-as'),input('#preset-name','Copy'),ok(),true)")
        until("!q('#dialog').open")
        assert len(app.read_presets()) == 3 and app.read_presets()[1] == updated
        assert js("(click('#apply'),scope('combo')&&(toggle('matrix'),scope('aura')&&(ok(),true)))")
        until("!q('#dialog').open")
        assert sent[-1] == updated['config']['aura']
        before = app.engine.STATE.read_bytes()
        # The global command remains visible when the ordinary footer is hidden.
        assert js("""(click('nav [data-page=power]'),!!q('header #dark'))""")
        until("q('#power-model')&&q('#dark').offsetWidth>0&&!q('#dark').disabled")
        assert js("q('#dark').getBoundingClientRect().right<=q('#library').getBoundingClientRect().left && q('#library').getBoundingClientRect().right<=q('#settings').getBoundingClientRect().left")
        assert js("(click('#dark'),true)")
        until("!q('#dark').disabled&&q('#dark').textContent.includes('恢复灯光')")
        assert window.dark
        assert js("(click('#dark'),true)")
        until("!q('#dark').disabled&&q('#dark').textContent.includes('临时熄灯')")
        assert not window.dark
        assert js("(click('nav [data-page=aura]'),click('#dark'),true)")
        until("!q('#dark').disabled&&q('#dark').textContent.includes('恢复灯光')&&!q('#apply').disabled")
        assert window.dark
        assert js("(click('#library'),click('.load'),!q('#apply').disabled)")
        window.fail_next = True
        assert js("(click('#apply'),ok(),true)")
        until("q('#dialog').open&&q('#dialog-body').textContent.includes('保持熄灯')")
        assert window.dark and js("(click('#close'),true)")
        until("!q('#dark').disabled&&q('#dark').textContent.includes('恢复灯光')&&!q('#apply').disabled")
        assert apply() == updated['config']
        # Neither a failed switch nor the retry should restore the old scene first.
        assert actions[-3:]==['toggle_dark','apply_combo','apply_combo'] and not window.dark
        until("!q('#dark').disabled&&q('#dark').textContent.includes('临时熄灯')")
        assert app.engine.STATE.read_bytes() == before
        # A tray switch synchronizes unmodified pages and retains text edits.
        assert js("""(click('nav [data-page=matrix]'),click('#single-mode'),click('#modes [data-mode=text]'),
                     input('#words','Draft'),true)""")
        window.current.update(aura=saved['config']['aura'], matrix=clock)
        window.revisions += 1
        assert js("(window.rogLightsChanged(),true)")
        wait(250)
        assert js("q('#words').value==='Draft'")
        assert js("(click('nav [data-page=aura]'),on('#modes [data-mode=curtain]'))")
        # Matrix artwork and preset icons both use symbol choices. Editing the
        # preset's icon must never change the panel's artwork under the dialog.
        assert js("""(click('nav [data-page=matrix]'),click('#modes [data-mode=icon]'),
                     click('#controls [data-symbol=coffee]'),click('#save'),click('#preset-icon'),
                     click('#dialog-body [data-symbol=moon]'),click('#close'),
                     on('#controls [data-symbol=coffee]'))""")
        # The selected scope controls the saved payload, regardless of the page
        # that opened the dialog. Saving never sends the preview to the device.
        count = len(actions)
        assert js("""(click('#save'),select('aura'),click('[data-tag=book]'),
                     scope('aura')&&q('#pin-save').checked)""")
        assert js("""(click('#pin-save'),click('[data-tag=focus]'),!q('#pin-save').checked)""")
        assert js("(ok(),true)")
        until("!q('#dialog').open")
        rgb = app.read_presets()[0]
        assert rgb['config'] == saved['config']['aura'] and not rgb['pinned']
        assert js("""(click('nav [data-page=aura]'),click('#save'),select('matrix'),
                     input('#preset-name','Coffee'),scope('matrix')&&!q('#pin-save').checked)""")
        assert js("(ok(),true)")
        until("!q('#dialog').open")
        image = app.read_presets()[0]
        assert image['config']['target']=='matrix' and image['config']['icon']=='coffee'
        assert not image['pinned']
        # A fourth shortcut remains available, and a fifth can be added from
        # the library even when existing pins exceed the old limit.
        for tag in ('meeting','game','video','moon'):
            assert js(f"""(click('#save'),select('combo'),click('[data-tag={tag}]'),
                          scope('combo')&&!q('#pin-save').disabled&&q('#pin-save').checked)""")
            assert js("(ok(),true)")
            until("!q('#dialog').open")
            row = app.read_presets()[0]
            assert row['icon']==tag and row['pinned'] and row['config']['target']=='combo'
        assert js("""(click('#library'),document.querySelectorAll('.preset .pin[aria-pressed=true]').length===4)""")
        assert js("""(click('.preset .pin[aria-pressed=false]'),true)""")
        until("document.querySelectorAll('.preset .pin[aria-pressed=true]').length===5")
        assert sum(p['pinned'] for p in app.read_presets())==5
        assert len(actions)==count
        assert js("(click('#close'),click('nav [data-page=matrix]'),true)")
        assert js("""(click('#modes [data-mode=live]'),click('#save'),
                     scope('matrix')&&q('#pin-save').parentNode.hidden)""")
        # Live input cannot be pinned, but it should not block an RGB-only pin.
        assert js("""(click('[data-tag=coffee]'),scope('matrix')&&!q('#pin-save').checked)""")
        assert js("""(toggle('keyboard'),scope('keyboard')&&
                     !q('#pin-save').parentNode.hidden&&q('#pin-save').checked)""")
        assert js("""(toggle('matrix'),scope('matrix')&&q('#pin-save').parentNode.hidden&&
                     !q('#pin-save').checked)""")
        assert js("(ok(),true)")
        until("!q('#dialog').open")
        live = app.read_presets()[0]
        assert live['config']['mode']=='live' and not live['pinned']
        assert len(actions)==count
        test_subsets(rgb['config'], image['config'], updated['config']['aura'])
        passed.append(True)
        print('PASS daily text/clock cycles, preview blackout and replay, 15 zone combinations, partial apply, cross-page presets, playlist, tags, icons, tray pins and sync, global blackout and direct switch')
    except Exception:
        traceback.print_exc()
    window.quit()
    return False


window.connect_after('activate', lambda *_: G.timeout_add(400, test))
if window.run([]) or not passed:
    raise SystemExit(1)
