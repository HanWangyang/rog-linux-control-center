"""Exercise the real WebKit language picker and native preferences without hardware."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import time
import traceback

base=Path(__file__).resolve().parents[1]/'src'
spec=importlib.util.spec_from_file_location('app',base/'app.py')
app=importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
G=app.GLib
sandbox=tempfile.TemporaryDirectory()
directory=Path(sandbox.name)/'rog-lighting'
app.engine.STATE=directory/'presets.json'
app.access.available=lambda:True
app.bridge.status=lambda:dict(aura=True,matrix=True,brightness=3)
events=[]

def deny(*args,**kw):
    raise AssertionError('No external device process allowed')
app.subprocess.Popen=deny
class Device(app.DeviceSession):
    def ready(self):
        return True
    def request(self,op,cfg=None):
        events.append(op)
        raise AssertionError('No device request expected')
app.DeviceSession=Device
class Demo(app.Lighting):
    def respond(self,num,reply):
        super().respond(num,dict(reply,resident=True))

window=Demo()
window.set_application_id('local.rog.Lighting.LocaleTest')
window.set_flags(app.Gio.ApplicationFlags.NON_UNIQUE)
window.session.last=dict(aura=True,matrix=True,brightness=3)
window.session.prefs.configure('login',dict(matrix=app.startup.CLOCK))
app.change_presets('save',dict(name='我的 <Preset> 星',config=app.startup.CLOCK))
before=[p.read_bytes() for p in (app.engine.STATE,window.session.prefs.path)]
passed=[]
def wait(ms):
    loop=G.MainLoop()
    G.timeout_add(ms,loop.quit)
    loop.run()

def evaluate(expr):
    results=[]
    def done(web,raw,*_):
        try:results.append(json.loads(web.evaluate_javascript_finish(raw).to_string()))
        except Exception as error:results.append(error)
    code="""JSON.stringify((()=>{const q=s=>document.querySelector(s), click=s=>q(s).click();
        const set=(id,v,event)=>{q(id).value=v;q(id).dispatchEvent(new Event(event,{bubbles:true}))};
        return ("""+expr+")??false;})())"
    window.web.evaluate_javascript(code,-1,None,None,None,done,None)
    end=time.monotonic()+5
    while not results and time.monotonic()<end: G.MainContext.default().iteration(True)
    assert results and not isinstance(results[0],Exception),(expr,results)
    return results[0]

def check(expr):
    for _ in range(45):
        if evaluate(expr):return
        wait(45)
    raise AssertionError(expr)

def check_indicator(selector):
    # The line ends where each 3px lower corner starts, with or without a border.
    check(f"""(()=>{{
        const el=q({json.dumps(selector)});
        if(!el)return false;
        const b=getComputedStyle(el),line=getComputedStyle(el,'::after');
        return b.borderBottomLeftRadius==='3px' && b.borderBottomRightRadius==='3px'
          && line.height==='3px' && Number(line.opacity)>.99
          && parseFloat(line.left)+parseFloat(b.borderLeftWidth)===3
          && parseFloat(line.right)+parseFloat(b.borderRightWidth)===3
          && parseFloat(line.bottom)+parseFloat(b.borderBottomWidth)===0;
    }})()""")

def check_editor():
    # The first field should not drift down when a mode has fewer settings.
    check("""(()=>{
        const pane=q('#controls'), top=n=>n.getBoundingClientRect().top;
        if(innerWidth<=710)return true;
        if(Math.abs(top(pane.firstElementChild)-top(q('#modes')))>1)return false;
        if(!q('#words') || pane.clientHeight<360)return true;
        return parseFloat(getComputedStyle(pane).rowGap)>=10 &&
               q('#controls .choice').offsetHeight>=36 &&
               pane.scrollHeight<=pane.clientHeight+1;
    })()""")

def snap(name):
    folder=os.getenv('ROG_TEST_SNAPSHOTS')
    if not folder:return
    wait(140)
    done=[]
    def finish(web,result,*_):
        web.get_snapshot_finish(result).save_to_png(str(Path(folder)/(name+'.png')))
        done.append(True)
    w=app.WebKit
    window.web.get_snapshot(w.SnapshotRegion.VISIBLE,w.SnapshotOptions.NONE,None,finish,None)
    while not done:G.MainContext.default().iteration(True)

def test():
    try:
        check("!!window.rogReady && q('#unlock').classList.contains('ready')")
        check_editor()
        original=evaluate("LiveGuide.keys.map(k=>LiveGuide.catalog[k].sample)")
        assert evaluate("""(click('[data-page=matrix]'),click('[data-mode=text]'),
          set('#words','开会中 Test','input'),true)""")
        tag_labels=set()
        for code,title,device,save in [('en','Startup','Device','Save'),('ja','起動設定','デバイス情報','保存'),('zh-TW','啟動設定','裝置資訊','儲存設定'),('zh-CN','启动设置','设备详情','保存设置')]:
            assert evaluate("""(click('#settings'),click('#language-toggle'),q('#language-menu').offsetWidth>0)""")
            check_indicator('#language-menu [aria-checked=true]')
            assert evaluate(f"""(click('[data-language="{code}"]'),q('#language-menu').hidden)""")
            check(f"""document.documentElement.lang==='{code}' && !q('#language').disabled &&
                      q('#startup').textContent.includes('{title}')""")
            assert app.indicator.read_language(directory)==code
            check(f"""q('#language-menu [aria-checked=true]').dataset.language==='{code}' &&
                q('#language-toggle').getAttribute('aria-expanded')==='false'""")
            assert window.window.get_title()==app.indicator.LANGUAGES[code][0]
            brand={'en':'ROG Linux Control Center','ja':'ROG コントロールセンター'}.get(code,'ROG 控制中心')
            check(f"""document.title==='{brand}' && q('.brand img').alt+' '+q('h1').textContent===document.title &&
                      LiveGuide.agent('').startsWith('# {brand} ·') &&
                      q('header').scrollWidth<=q('header').clientWidth+1""")
            check("q('#words').value==='开会中 Test' && !q('#expand')")
            check_editor()
            assert evaluate("LiveGuide.keys.map(k=>LiveGuide.catalog[k].sample)")==original
            if code=='zh-TW':
                check("""q('[data-language="zh-TW"]').textContent==='繁體中文（台灣）' &&
                    q('#language-toggle span').textContent==='繁體中文' &&
                    q('[data-page=power]').textContent.includes('電源與上蓋') &&
                    q('#apply span').textContent==='套用燈效' && q('#save').textContent.includes('儲存預設') &&
                    q('#words').placeholder.includes('按 Enter 換行') &&
                    q('[data-sample="0"]').textContent==='開會中' &&
                    !signs.some(([label,text])=>text==='开会中')""")
                check("""tr('简','EN','JP','正體')==='正體' && tr('北京','Beijing','北京')==='北京' &&
                    tr('确定删除「开会中 灯带」？')==='確定要刪除「开会中 灯带」嗎？' &&
                    tr('应用睡眠灯区')==='套用睡眠燈區' &&
                    LiveGuide.catalog.text.title==='文字短句' &&
                    LiveGuide.agent('/tmp/测试').includes('/tmp/测试') &&
                    LiveGuide.agent('/tmp/测试').includes('即時介面')""")
                check("""(()=>{const data={text:'开会中',name:'启用',timezone:'Asia/Taipei'};
                    const r=translateReply({warning:'已取消认证。',errors:{bar:'设备连接中断。'},config:data});
                    return r.config===data && r.config.text==='开会中' && r.config.name==='启用' &&
                      r.warning.includes('已取消驗證') && r.errors.bar.includes('連線已中斷');
                })()""")
                snap('matrix-zh-TW')
            check_indicator('#modes.sign-grid [aria-pressed=true]')
            check_indicator('#controls .choice [aria-pressed=true]')
            # Opening details from the settings menu should keep the panel
            # next to that button, including after the asynchronous refresh.
            assert evaluate("(click('#settings'),click('#settings-device'),true)")
            community={'zh-CN':'社区项目','en':'Community project','ja':'コミュニティ版','zh-TW':'社群專案'}[code]
            check(f"""q('#dialog').open && q('#dialog').dataset.panel==='device' &&
                q('#dialog-actions small').textContent===q('h1').title+' · {community}' &&
                q('#dialog-actions').scrollWidth<=q('#dialog-actions').clientWidth+1 &&
                q('h1').title.startsWith(document.title+' ') &&
                Math.abs(q('#dialog').getBoundingClientRect().right-
                    q('#settings').getBoundingClientRect().right)<14""")
            warranty={'zh-CN':'无担保','en':'No warranty','ja':'無保証','zh-TW':'不提供擔保'}[code]
            check(f"q('#show-licenses').textContent==='GPLv3 · {warranty}'")
            assert evaluate("(click('#show-licenses'),q('#dialog').dataset.panel==='licenses')")
            check("q('#license-text').textContent.includes('GNU GENERAL PUBLIC LICENSE')")
            disclaimer={'zh-CN':'未经华硕背书','en':'not endorsed by ASUS','ja':'非公式','zh-TW':'未獲華碩背書'}[code]
            check(f"q('#dialog-body p').textContent.includes('{disclaimer}')")
            snap('licenses-'+code)
            docs=app.engine.licenses()
            for key in ('gpl','notices','mpl','ofl'):
                assert evaluate(f"""(click('[data-license="{key}"]'),q('#license-text').textContent)""")==docs[key]
                check("""q('#license-text').childElementCount===0 && q('#license-text').scrollTop===0 &&
                    q('#license-text').scrollWidth<=q('#license-text').clientWidth+2 &&
                    q('#dialog').getBoundingClientRect().bottom<=innerHeight""")
                assert evaluate("""(q('#license-text').scrollTop=120,q('#license-text').scrollTop>0)""")
            assert evaluate("""(click('#dialog-actions .secondary'),q('#dialog').dataset.panel==='device' &&
                document.activeElement===q('#show-licenses'))""")
            assert evaluate("(click('#close'),click('#more-text'),!!q('[data-phrases=faces] button'))")
            check("""document.querySelectorAll('.phrases button').length===signs.length &&
                q('.phrases [aria-current=true]')===null""")
            assert evaluate("(click('#close'),q('#words').value==='开会中 Test')")
            assert evaluate("(click('#device'),true)")
            check(f"q('#dialog').open && q('#dialog-title').textContent==='{device}' && q('#dialog-body').textContent.includes('0b05:193b')")
            check("q('#dialog').getBoundingClientRect().bottom<=innerHeight && q('#dialog').getBoundingClientRect().right<=innerWidth")
            snap('device-'+code)
            assert evaluate("(click('#to-startup'),true)")
            check(f"""q('#restore-note') && q('input[value=login]').checked &&
                q('#dialog-actions .primary').textContent==='{save}' && q('#dialog-title').textContent==='{title}'""")
            check_indicator('.startup-option:has(:checked)')
            missing={'en':'Leave unchanged','ja':'変更しない','zh-TW':'不變更','zh-CN':'不更改'}[code]
            check(f"q('.startup-effect strong').textContent==='{missing}' && q('#restore-clear').hidden")
            snap('startup-'+code)
            assert evaluate("""(click('.startup-option [value=recover]'),q('.startup-option [value=login]').checked && q('#restore-summary').hidden &&
                !q('#restore-clear').hidden && !q('#restore-clear input').checked)""")
            assert evaluate("""(click('#restore-clear input'),click('.startup-option [value=login]'),click('.startup-option [value=recover]'),
                q('#restore-clear').hidden && !q('#restore-clear input').checked)""")
            assert evaluate("(click('#dialog-actions .secondary'),click('#library'),true)")
            check("q('.preset strong')?.textContent==='我的 <Preset> 星'")
            assert evaluate("(click('#close'),click('#apply'),true)")
            check("q('#dialog-body').textContent.includes('开会中 Test')")
            assert evaluate("(click('#dialog-actions .secondary'),click('#save'),true)")
            check("""!q('#preset-more') && q('#dialog-body [data-tag=code]').offsetWidth>0 &&
                     !q('#dialog [data-scope]') && ['keyboard','bar','eye','matrix'].every(k=>{
                        const tile=q('.scope-zones button[data-part='+k+']');
                        return tile?.offsetWidth>0 && !tile.disabled && tile.textContent.trim() &&
                          tile.getAttribute('aria-pressed')==='true' && tile.scrollWidth<=tile.clientWidth+2;
                     })""")
            assert evaluate("""(click('.scope-zones [data-part=bar]'),click('.scope-zones [data-part=eye]'),
                [...document.querySelectorAll('.scope-zones button[aria-pressed=true]')]
                    .map(el=>el.dataset.part).join(',')==='keyboard,matrix')""")
            tag=evaluate("q('#dialog-body [data-tag=code]').textContent.trim()")
            assert tag and tag not in tag_labels,(code,tag)
            tag_labels.add(tag)
            assert evaluate("(click('#dialog-body [data-tag=code]'),q('#preset-name').value)") == tag
            assert evaluate("q('#pin-save').checked")
            assert evaluate("q('#dialog').scrollWidth <= q('#dialog').clientWidth+2")
            snap('save-preset-'+code)
            assert evaluate("(click('#dialog-actions .secondary'),q('#words').value==='开会中 Test')")
            assert not events
            assert before==[p.read_bytes() for p in (app.engine.STATE,window.session.prefs.path)]
        assert evaluate("(click('#playlist-mode'),true)")
        check_editor()
        assert evaluate("""(click('#queue-uniform'),set('#interval','7','input'),true)""")
        check_indicator('#playlist-mode')
        check_indicator('[data-order][aria-pressed=true]')
        check("!q('#dialog-actions .primary').disabled")
        check("!q('[data-seconds-preset][aria-pressed=true]')")
        assert evaluate("""(set('#interval','1','input'),q('#dialog-actions .primary').disabled &&
            q('#uniform-range').classList.contains('invalid'))""")
        assert evaluate("""(click('[data-seconds-preset="10"]'),
            !q('#dialog-actions .primary').disabled && q('#interval').value==='10' &&
            q('[data-seconds-preset="10"]').getAttribute('aria-pressed')==='true')""")
        assert evaluate("""(click('#dialog-actions .secondary'),click('#single-mode'),
            click('[data-mode=clock]'),click('#zone-choose'),q('#zone-clear').hidden)""")
        assert evaluate("""(q('#zone-filter').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'})),
            q('#dialog').open && q('#dialog').dataset.panel==='zones')""")
        assert evaluate("""(set('#zone-filter','nonexistent-zone-xyz','input'),
            !q('#zone-clear').hidden && !q('#zone-options button'))""")
        assert evaluate("""(click('#zone-clear'),document.activeElement===q('#zone-filter') &&
            q('#zone-filter').value==='' && !!q('#zone-options button'))""")
        assert evaluate("(click('#close'),!q('#dialog').open)")
        assert not events
        assert (directory/'language').stat().st_mode&0o777==0o600
        (directory/'language').write_text('invalid')
        assert app.indicator.read_language(directory)=='zh-CN'
        passed.append(True)
        print('PASS native preferences, four languages, draft, device, startup, presets and confirmation')
    except Exception:traceback.print_exc()
    window.quit()
    return False

window.connect_after('activate',lambda *_:G.timeout_add(450,test))
if window.run([]) or not passed:raise SystemExit(1)
