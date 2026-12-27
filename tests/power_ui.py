"""Exercise WebKit, app.py's real message parser and two explicit confirmations offline."""
import importlib.util
import os
from pathlib import Path
import tempfile
import traceback
from types import SimpleNamespace

def module(name):
    path=Path(__file__).resolve().parents[1]/'src'/(name+'.py')
    spec=importlib.util.spec_from_file_location(name,path)
    obj=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj

app=module('app')
power=module('power')
G=app.GLib
sandbox=tempfile.TemporaryDirectory()
app.engine.STATE=Path(sandbox.name)/'config'/'presets.json'
events=[]
saved=power.defaults()
base=dict(target='matrix',brightness=2)
phrase=dict(base,mode='text',layout='horizontal',lines=1,rate=0,text='<b>第一项</b>')
slides=dict(base,mode='playlist',order='loop',interval=10,durations=[7,8,9,10,11],
            items=[phrase,dict(base,mode='icon',icon='heart',rate=100),
                   dict(phrase,text='稍后\n回复',lines=2,face='light',size='medium',
                        motion='sand',axis='physical',sandOrder='height',rate=120),
                   dict(base,mode='clock',seconds=True,layout='horizontal',face='bold',size='small'),
                   dict(base,mode='clock',seconds=False,layout='diagonal',timezone='UTC')])
app.validate_config(slides)
last_rgb=None
passed=[]
class Demo(app.Lighting):
    def receive(self,manager,value):
        self.tray=SimpleNamespace()
        try:
            super().receive(manager,value)
        finally:
            self.tray=None

    def remote(self,num,msg):
        global saved,last_rgb
        op=msg['op']
        assert 'id' not in msg
        events.append(op)
        res=dict(ok=True)
        if op=='status':
            res.update(unlocked=True,resident=True,preview=False,running={},
                       activeEffects=dict(matrix=slides),
                       device=dict(aura=True,matrix=True,brightness=3,autoAccess=True))
        elif op in ('power','set_power'):
            if op=='set_power':
                saved=power.validate(msg['config'],app.bridge)
            res.update(source='battery',available=True,config=saved,armed=False,autoLock=True,lastSleepRgb=last_rgb)
        elif op=='sleep_rgb':
            assert msg==dict(op='sleep_rgb',zones=dict(keyboard=False,bar=True,eye=True),confirmed=True)
            if events.count('sleep_rgb')==1:
                res.update(ok=False,code='write')
            else:
                last_rgb=dict(zones=msg['zones'],time=1798329600)
                res.update(last_rgb)
        else:
            raise AssertionError(msg)
        self.respond(num,res)
window=Demo()
window.set_application_id('local.rog.Lighting.PowerUITest')
window.set_flags(app.Gio.ApplicationFlags.NON_UNIQUE)
def wait(ms):
    loop=G.MainLoop()
    G.timeout_add(ms,loop.quit)
    loop.run()

def evaluate(code):
    values=[]
    def done(web,raw,*_):
        try:values.append(web.evaluate_javascript_finish(raw).to_boolean())
        except Exception as e:values.append(e)
    script="""(()=>{const q=s=>document.querySelector(s),click=s=>q(s).click(),
        ok=()=>click('#dialog-actions .primary'),cancel=()=>click('#dialog-actions .secondary');
        return ("""+code+");})()"
    window.web.evaluate_javascript(script,-1,None,None,None,done,None)
    while not values:G.MainContext.default().iteration(True)
    if isinstance(values[0],Exception):raise values[0]
    return values[0]

def check(expr):
    for _ in range(60):
        if evaluate(expr):return
        wait(40)
    raise AssertionError((expr,events))

def snap(name):
    folder=os.getenv('ROG_TEST_SNAPSHOTS')
    if not folder:return
    wait(230)
    done=[]
    def finish(web,result,*_):
        web.get_snapshot_finish(result).save_to_png(str(Path(folder)/(name+'.png')))
        done.append(True)
    w=app.WebKit
    window.web.get_snapshot(w.SnapshotRegion.VISIBLE,w.SnapshotOptions.NONE,None,finish,None)
    while not done:G.MainContext.default().iteration(True)

def test():
    global last_rgb
    try:
        check('window.rogReady')
        assert evaluate("(click('nav [data-page=power]'),true)")
        check("q('[data-source=battery]').getAttribute('aria-pressed')==='true'")
        assert evaluate("q('[data-source=ac]').textContent.includes('系统管理中')&&!q('[data-sleep]')&&!q('[data-matrix]')")
        assert evaluate("(click('[data-action=auto]'),click('[data-interval=\"30\"]'),!q('#p-save').disabled&&!q('[data-mode-key]'))")
        assert evaluate("q('#p-save').textContent.includes('保存电池设置')&&!q('[data-source=battery] .p-draft').hidden&&q('[data-source=ac] .p-draft').hidden")
        assert evaluate("q('.p-footer').textContent.includes('防止空闲挂起')")
        assert evaluate("!!q('#p-caption #device')&&!!q('#p-caption #unlock')&&q('[data-facing=self]').getAttribute('aria-pressed')==='true'")
        assert evaluate("(q('#p-duration').value=14,q('#p-duration').dispatchEvent(new Event('input',{bubbles:true})),q('#p-duration').max==='29')")
        assert evaluate("(click('[data-action=sleep]'),!q('#sleep-rgb')&&!q('[data-sleep-zone]')&&!q('#p-duration'))")
        assert evaluate("(click('[data-sleep=off]'),click('[data-action=auto]'),q('#p-duration').value==='14')")
        # The old Zzz… cycle must not make the other two modes intermittent.
        assert evaluate("(click('[data-matrix=clock]'),q('[data-cadence=always]').getAttribute('aria-pressed')==='true'&&!q('#p-duration')&&!q('#p-countdown'))")
        assert evaluate("(click('[data-cadence=pulse]'),click('[data-interval=\"60\"]'),q('#p-duration').max==='59'&&!!q('#p-countdown'))")
        assert evaluate("(q('#p-duration').value=1,q('#p-duration').dispatchEvent(new Event('input',{bubbles:true})),q('#p-duration').getAttribute('aria-valuetext').includes('59'))")
        check("q('#p-countdown').textContent.includes('下次亮灯')")
        assert evaluate("(click('#p-replay'),q('#p-countdown').textContent.includes('亮灯中'))")
        assert evaluate("(click('[data-matrix=text]'),!q('#p-duration')&&!q('#p-countdown'))")
        assert evaluate("(click('[data-cadence=pulse]'),click('[data-interval=\"30\"]'),q('#p-duration').value==='3')")
        assert evaluate("(q('#p-duration').value=25,q('#p-duration').dispatchEvent(new Event('input',{bubbles:true})),click('[data-interval=\"10\"]'),q('#p-duration').value==='9')")
        assert evaluate("(click('[data-matrix=zzz]'),q('#p-duration').value==='14')")
        assert evaluate("(click('[data-cadence=always]'),!q('#p-countdown')&&!q('#p-duration'))")
        assert evaluate("(click('[data-cadence=pulse]'),q('#p-duration').value==='14')")
        assert evaluate("(click('[data-matrix=off]'),!q('[data-cadence]')&&!q('#p-duration'))")
        assert evaluate("(click('[data-matrix=keep]'),!!q('#p-keep-note')&&!q('[data-cadence]'))")
        assert evaluate("q('#p-keep-note').textContent.includes('每项时长')&&!q('#p-keep-note').textContent.includes('10 秒')")
        assert evaluate("(click('[data-matrix=clock]'),q('#p-duration').value==='1')")
        assert evaluate("(click('[data-matrix=clock]'),click('#p-clock-zone'),click('[data-tz=UTC]'),click('[data-secs=no]'),!q('#dialog').open)")
        assert evaluate("(click('[data-matrix=zzz]'),click('[data-facing=other]'),click('[data-view=lid]'),!q('#power-model').classList.contains('self-view'))")
        assert evaluate("(click('[data-source=ac]'),click('[data-action=auto]'),click('#power-copy'),click('[data-view=deck]'),!q('#deck').hidden)")
        assert evaluate("(click('[data-matrix=text]'),q('#power-text').value=' ',q('#power-text').dispatchEvent(new Event('input',{bubbles:true})),q('#p-save').disabled)")
        assert evaluate("(click('#p-phrases'),click('.phrases button'),!!q('#power-text').value.trim())")
        assert evaluate("q('#p-style').getAttribute('aria-expanded')==='false'&&!q('#p-motion')&&!!q('#p-style small')")
        assert evaluate("(click('#p-style'),q('#p-style').getAttribute('aria-expanded')==='true'&&q('#p-motion').offsetWidth>0)")
        assert evaluate("q('#p-save').textContent.includes('保存两组设置')&&!q('[data-source=ac] .p-draft').hidden")
        assert evaluate("(click('#p-import'),click('[data-pfont=light]'),click('[data-psize=medium]'),q('#p-motion').value='sand',q('#p-motion').dispatchEvent(new Event('change',{bubbles:true})),!!q('[data-porder=rows]'))")
        assert evaluate("(click('[data-paxis=physical]'),click('[data-porder=height]'),click('#p-invert'),q('[data-porder=height]').getAttribute('aria-pressed')==='true')")
        assert evaluate("(q('#power-text').value='工作中',q('#power-text').dispatchEvent(new Event('input',{bubbles:true})),click('#p-save'),q('#dialog').open)")
        assert evaluate("(cancel(),click('nav [data-page=aura]'),!!q('#stage .device-stack')&&!!q('#visual #deck')&&!!q('#visual #lid'))")
        assert evaluate("(click('nav [data-page=power]'),q('#power-text').value==='工作中')")
        wait(180)
        assert not {'sleep_rgb','set_power','apply'}.intersection(events)
        assert evaluate("(click('#p-save'),ok(),true)")
        check("!q('#dialog').open&&q('#p-save').disabled")
        assert evaluate("q('#p-discard').hidden&&!q('[data-source] .p-draft:not([hidden])')")
        assert saved['battery']['matrix']['timing']['zzz']['interval']==30 and saved['ac']['matrix']['text']=='工作中'
        assert events.count('set_power')==1 and 'sleep_rgb' not in events
        assert saved['battery']['matrix']['timing']['zzz']['duration']==14 and not saved['battery']['matrix']['rotate180']
        assert saved['battery']['matrix']['timing']['clock']==dict(intermittent=True,interval=60,duration=1)
        assert saved['battery']['matrix']['timing']['text']==dict(intermittent=True,interval=10,duration=9)
        assert saved['ac']['matrix']['timing']['text']==dict(intermittent=False,interval=10,duration=3)
        assert saved['battery']['matrix']['clock']['timezone']=='UTC' and not saved['battery']['matrix']['clock']['seconds']
        assert saved['battery']['sleepMatrix']=='off' and saved['ac']['sleepMatrix']=='keep'
        style=saved['ac']['matrix']['style']
        assert (style['face'],style['size'],style['motion'],style['axis'],style['sandOrder'],style['invert'])==('light','medium','sand','physical','height',True)
        # Ordinary profile saves must never write the separate RGB table.
        assert evaluate("(click('[data-action=sleep]'),click('#p-save'),ok(),true)")
        check("!q('#dialog').open&&q('#p-save').disabled")
        assert saved['ac']['action']=='sleep' and saved['battery']['action']=='auto'
        assert events.count('set_power')==2 and 'sleep_rgb' not in events
        assert evaluate("!q('[data-sleep-zone]')&&!q('#sleep-rgb')&&q('#p-zone-status').textContent.includes('无法读取')")
        assert evaluate("(click('#p-edit-zones'),q('#p-zone-status').textContent.includes('草稿')&&q('#p-save').disabled)")
        assert evaluate("!q('[data-source] .p-draft:not([hidden])')&&q('#p-discard').textContent.includes('灯区')")
        # Toggling the keyboard, in either direction, jumps to the deck.
        # Toggling the lid logo or ring from the deck brings the lid back.
        for view in ('self','lid'):
            assert evaluate(f"(click('[data-view={view}]'),click('[data-sleep-zone=keyboard]'),!q('#deck').hidden&&q('#lid').hidden&&q('[data-view=deck]').getAttribute('aria-pressed')==='true')")
        for key in ('bar','eye'):
            assert evaluate(f"(click('[data-view=deck]'),click('[data-sleep-zone={key}]'),q('#deck').hidden&&!q('#lid').hidden)")
            assert evaluate(f"(click('[data-sleep-zone={key}]'),q('[data-sleep-zone={key}]').checked)")
        assert evaluate("(click('[data-sleep-zone=keyboard]'),!q('#p-discard').disabled&&q('#p-save').disabled)")
        assert evaluate("(click('#p-discard'),!q('[data-sleep-zone=keyboard]')&&q('#p-discard').disabled)")
        assert evaluate("(click('#p-edit-zones'),click('[data-sleep-zone=keyboard]'),click('#sleep-rgb'),q('#dialog-body').textContent.includes('整张灯区表'))")
        assert evaluate("(cancel(),click('[data-sleep=off]'),click('#p-save'),q('#dialog-body').textContent.includes('不会随电源设置写入'))")
        assert evaluate("(ok(),true)")
        check("!q('#dialog').open&&q('#p-save').disabled")
        assert saved['ac']['sleepMatrix']=='off' and events.count('set_power')==3
        assert 'sleep_rgb' not in events
        assert evaluate("(click('#sleep-rgb'),ok(),true)")
        check("q('#dialog').open&&!q('#dialog-error').hidden&&q('#p-zone-status').textContent.includes('未确认')")
        assert last_rgb is None
        assert evaluate("(ok(),true)")
        check("!q('#dialog').open")
        assert events.count('sleep_rgb')==2 and events.count('set_power')==3
        assert evaluate("q('#p-zone-status').textContent.includes('上次发送')&&q('#p-zone-status').textContent.includes('无法回读')&&!q('[data-sleep-zone=keyboard]').checked")
        assert evaluate("(click('[data-sleep-zone=keyboard]'),click('#p-discard'),!q('[data-sleep-zone=keyboard]').checked&&q('#p-discard').disabled)")
        assert evaluate("(click('nav [data-page=matrix]'),q('#deck').hidden&&!q('#lid').hidden&&!!q('#visual #lid'))")
        # Re-entering honours the tray's receipt. It is not a device readback.
        last_rgb=dict(zones=dict(keyboard=True,bar=False,eye=False),time=1798329690)
        assert evaluate("(click('nav [data-page=power]'),true)")
        check("q('[data-sleep-zone=keyboard]').checked&&!q('[data-sleep-zone=bar]').checked&&q('#p-zone-status').textContent.includes('上次发送')")
        # A restarted tray has no reliable receipt. Do not keep old switches.
        last_rgb=None
        assert evaluate("(click('nav [data-page=matrix]'),click('nav [data-page=power]'),true)")
        check("!q('[data-sleep-zone]')&&!!q('#p-edit-zones')")
        assert events.count('sleep_rgb')==2 and events.count('set_power')==3
        # The picker has independent copies of matching slides only, indexed
        # by playlist position. It never overwrites per-profile timer choices.
        assert evaluate("!q('#p-import-slide')")
        assert evaluate("(click('[data-source=battery]'),click('#p-import-slide'),q('#dialog').open&&q('[data-p-slide=\"1\"]').textContent.includes('爱心'))")
        assert evaluate("document.querySelectorAll('[data-p-slide]').length===5&&q('[data-p-slide=\"0\"]').textContent.includes('<b>第一项</b>')&&!q('[data-p-slide] b b')")
        snap('power-slides')
        assert evaluate("(click('[data-p-slide=\"0\"]'),!q('#dialog').open&&q('#power-text').value==='<b>第一项</b>'&&!q('#p-motion'))")
        assert evaluate("(click('#p-style'),q('#p-motion').value==='still')")
        assert evaluate("(click('#p-import-slide'),click('[data-p-slide=\"2\"]'),q('#power-text').value==='稍后\\n回复'&&q('#p-duration').value==='9'&&q('#p-motion').value==='sand')")
        assert evaluate("q('[data-porder=height]').getAttribute('aria-pressed')==='true'&&q('[data-facing=other]').getAttribute('aria-pressed')==='true'")
        assert evaluate("(click('#p-import-slide'),click('[data-p-slide=\"4\"]'),q('#p-duration').value==='1'&&q('[data-secs=no]').getAttribute('aria-pressed')==='true')")
        assert evaluate("(click('#p-import-slide'),click('[data-p-slide=\"3\"]'),q('#p-duration').value==='1'&&q('[data-secs=yes]').getAttribute('aria-pressed')==='true')")
        assert events.count('set_power')==3
        assert evaluate("(click('#p-save'),ok(),true)")
        check("!q('#dialog').open&&q('#p-save').disabled")
        m=saved['battery']['matrix']
        assert m['clock']==dict(face='bold',size='small',layout='horizontal',seconds=True,timezone='Asia/Shanghai')
        assert m['text']=='稍后\n回复' and m['style']['lines']==2 and m['style']['rate']==120
        assert m['style']['face']=='light' and m['style']['axis']=='physical' and m['style']['size']=='medium'
        assert not m['rotate180'] and m['timing']['clock']==dict(intermittent=True,interval=60,duration=1)
        assert saved['ac']['matrix']['text']=='工作中' and events.count('sleep_rgb')==2 and 'apply' not in events
        # Each power source gets a snapshot. Copying a second icon must leave
        # its lid-specific timing untouched, even when the source has no timer.
        before=saved['ac']
        assert evaluate("""(click('[data-matrix=custom]'),click('[data-cadence=pulse]'),
            click('[data-interval="30"]'),click('[data-matrix=icon]'),click('[data-cadence=pulse]'),
            click('[data-interval="60"]'),click('#p-import-slide'),click('[data-p-slide="1"]'),
            q('#p-duration').max==='59' && q('.p-art').textContent.includes('箭头追光')
            && q('[data-facing=other]').getAttribute('aria-pressed')==='true')""")
        snap('power-icon')
        assert evaluate("""(click('[data-matrix=custom]'),q('#p-duration').max==='29'
            && !q('#power-text') && !q('#p-motion') && !q('#p-clock-zone'))""")
        snap('power-custom')
        assert evaluate("(click('#p-save'),ok(),true)")
        check("!q('#dialog').open&&q('#p-save').disabled")
        art=saved['battery']['matrix']
        assert saved['ac']==before and art['mode']=='custom' and not art['rotate180']
        assert art['icon']==dict(icon='heart',motion='arrows',rate=100,invert=False)
        assert len(art['custom']['pixels'])==1620 and art['timing']['custom']['interval']==30
        assert art['timing']['icon']==dict(intermittent=True,interval=60,duration=3)
        assert events.count('set_power')==5 and events.count('sleep_rgb')==2 and 'apply' not in events
        passed.append(True)
        print('PASS power profiles, hidden drafts, separate explicit firmware write and model ownership')
    except Exception:
        traceback.print_exc()
    window.quit()
    return False
window.connect_after('activate',lambda *_:G.timeout_add(400,test))
if window.run([]) or not passed:raise SystemExit(1)
