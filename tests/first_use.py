"""GTK first-use consent and revocation, with isolated preferences and a mock transport."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import time
import traceback

root=Path(__file__).resolve().parents[1]/'src'
spec=importlib.util.spec_from_file_location('app',root/'app.py')
app=importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
sandbox=tempfile.TemporaryDirectory()
prefs=Path(sandbox.name)/'config'
app.engine.STATE=prefs/'presets.json'
app.access.available=lambda:False
app.access.account_supported=lambda:True
app.access.remembered=lambda:False
app.bridge.status=lambda:dict(aura=True,matrix=True,brightness=3)
events=[]
passed=[]
G=app.GLib

def deny(*args,**kwargs):
    raise AssertionError('Cannot launch any external commands')
app.subprocess.Popen=deny

class Controller(app.DeviceSession):
    active=False
    def ready(self):
        return self.active
    def request(self,op,cfg=None):
        events.append(op)
        if events==['remember']:
            return dict(ok=False,unlocked=False,error='已取消认证。')
        if op=='remember':
            self.remembered=self.automatic=True
            if getattr(self,'disconnected',False):
                return dict(ok=False,error='设备未连接。',device=app.device_state(self),**self.status())
            self.active=True
        elif op=='forget':
            self.remembered=self.automatic=self.active=False
        elif op=='apply':
            assert cfg['target']=='matrix' and cfg['mode']=='text' and cfg['text']=='开会中 Test'
            assert self.active
        else:
            raise AssertionError(op)
        return dict(ok=True,device=app.device_state(self),**self.status())

app.DeviceSession=Controller
class Demo(app.Lighting):
    def respond(self,num,reply):
        super().respond(num,dict(reply,resident=True))
window=Demo()
window.set_application_id('local.rog.Lighting.FirstUseTest')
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
    try:
        check("window.rogReady && q('#unlock').classList.contains('previewing') && !q('#apply').disabled")
        assert evaluate("(click('[data-page=matrix]'),click('[data-mode=text]'),q('#words').value='开会中 Test',q('#words').dispatchEvent(new Event('input')),true)")
        assert evaluate("""(click('#save'),click('.scope-zones [data-part=keyboard]'),
            click('.scope-zones [data-part=bar]'),click('.scope-zones [data-part=eye]'),
            q('#preset-name').value='A',
            q('#preset-name').dispatchEvent(new Event('input')),ok(),true)""")
        check("!q('#dialog').open && q('.count').textContent==='1'")
        config=app.read_presets()[0]['config']
        assert config['target']=='matrix' and config['text']=='开会中 Test'
        for code in ('en','ja','zh-TW','zh-CN'):
            assert evaluate(f"""(click('#settings'),click('#language-toggle'),click('[data-language="{code}"]'),true)""")
            check(f"document.documentElement.lang==='{code}'&&!q('#language').disabled")
            assert evaluate("(click('#apply'),q('#remember-access').checked && !q('input[type=password]'))")
            # Even a long effect summary should not push the persistent
            # consent or the final buttons out of view on small displays.
            assert evaluate("""(()=>{
                const review=q('.review-effects'), box=s=>q(s).getBoundingClientRect();
                const original=review.innerHTML;
                review.insertAdjacentHTML('beforeend','<div style="height:2000px"></div>');
                const ok=review.scrollHeight>review.clientHeight && review.clientHeight>0 &&
                  box('#remember-access').top>=box('.review-effects').bottom &&
                  box('#grant-scope').bottom<=box('#dialog-actions').top &&
                  box('#dialog-actions').bottom<=innerHeight;
                review.innerHTML=original;
                return ok;
            })()""")
            snap('permission-'+code)
            assert evaluate("(click('#remember-access'),!q('#remember-access').checked)")
            assert evaluate("(cancel(),!q('#dialog').open)")
        assert not events
        assert evaluate("(click('#apply'),ok(),true)")
        check("!q('#dialog').open&&!q('#apply').disabled")
        assert events==['remember']
        assert evaluate("q('#words').value==='开会中 Test'")
        assert evaluate("(click('#apply'),ok(),true)")
        check("!q('#dialog').open&&q('#unlock').innerText.includes('免密')")
        assert events==['remember','remember','apply']
        assert evaluate("(click('#apply'),!q('#remember-access'))")
        assert evaluate("(ok(),true)")
        check("!q('#dialog').open")
        assert events[-2:]==['apply','apply']
        assert evaluate("(click('#device'),true)")
        check("!!q('#grant-settings')")
        assert evaluate("(click('#grant-settings'),true)")
        snap('permission-revoke')
        assert evaluate("(cancel(),click('#unlock'),ok(),true)")
        check("!q('#dialog').open && q('#unlock').classList.contains('previewing')")
        assert events==['remember','remember','apply','apply','forget']
        assert app.read_presets()[0]['config']['text']=='开会中 Test'
        # Authorization can succeed just as the USB controller disappears.
        window.session.disconnected=True
        assert evaluate("(click('#apply'),ok(),true)")
        check("!q('#dialog').open && !q('#settings-access').hidden && q('#unlock').innerText.includes('管理授权')")
        assert evaluate("(click('#unlock'),ok(),true)")
        check("!q('#dialog').open && q('#settings-access').hidden && q('#unlock').classList.contains('previewing')")
        assert events[-2:]==['remember','forget']
        passed.append(True)
        print('PASS consent: preview/save, 4 languages, cancel, retry, apply only matrix, reuse, revoke')
    except Exception:
        traceback.print_exc()
    window.quit()
    return False
window.connect_after('activate',lambda *_:G.timeout_add(400,test))
if window.run([]) or not passed:raise SystemExit(1)
