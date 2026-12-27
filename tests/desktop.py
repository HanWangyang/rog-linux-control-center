"""Exercise WebKit -> native dispatch -> validation in an isolated desktop; no pkexec."""
import json,sys,tempfile,traceback,importlib.util
from pathlib import Path
B=Path(__file__).resolve().parents[1]/'src'
spec=importlib.util.spec_from_file_location('app',B/'app.py')
a=importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)
spec=importlib.util.spec_from_file_location('test_live',B/'live.py')
live=importlib.util.module_from_spec(spec)
spec.loader.exec_module(live)
G=a.GLib
tmp=tempfile.TemporaryDirectory()
a.engine.STATE=Path(tmp.name)/'tests.json'
sent=[]
# Replace the only process launcher. First unlock is cancelled and retried.
attempts=[]
def forbidden(*a,**kw):raise AssertionError("real session forbidden")
a.subprocess.Popen=forbidden
class Demo(a.DeviceSession):
 def __init__(self):self.last={};self.proc=None;self.active=False
 def ready(self):return self.active
 def close(self):self.active=False
 def request(self,op,cfg=None):
  if op=='connect':
   attempts.append(op)
   if len(attempts)==1:return dict(ok=False,error='已取消认证。',unlocked=False)
   self.active=True
  else:
   assert self.active
   if op=='apply':
    sent.append(a.bridge.validate(cfg))
  return dict(ok=True,device=a.bridge.status(),running={},unlocked=self.active)
a.DeviceSession=Demo
a.bridge.status=lambda:{'aura':True,'matrix':True,'brightness':3}
app=a.Lighting()
app.set_application_id("local.rog.Lighting.Test")
app.set_flags(a.Gio.ApplicationFlags.NON_UNIQUE)
ex=[]
def send(code):
 end=[None]
 def done(w,r,*args):
  try:end[0]=json.loads(w.evaluate_javascript_finish(r).to_string())
  except Exception as e:end[0]=e
 app.web.evaluate_javascript('''JSON.stringify((()=>{const q=s=>document.querySelector(s), click=s=>q(s).click(), set=(s,v)=>{q(s).value=v;q(s).dispatchEvent(new Event('input',{bubbles:true}));}; '''+code+"})())",-1,None,None,None,done,None)
 import time
 start=time.monotonic()
 while end[0] is None and time.monotonic()-start<4:
  G.MainContext.default().iteration(True)
 if isinstance(end[0],Exception):raise end[0]
 return end[0]
def test():
 try:
  if not send("return !!window.rogReady"):return True
  def check(statement):
   assert send(statement),statement
   print('OK',statement[:64],flush=True)
  def save_page(name):
   check("""const scope=q('#shell').dataset.page;
     click('#save');
     const buttons=[...document.querySelectorAll('.scope-zones button[data-part]')];
     const selected=b=>b.getAttribute('aria-pressed')==='true';
     const wanted=b=>(b.dataset.part==='matrix')===(scope==='matrix');
     if(buttons.length!==4||buttons.some(b=>!b.offsetWidth))return false;
     for(const b of buttons)if(selected(b)!==wanted(b))b.click();
     if(!buttons.every(b=>selected(b)===wanted(b)))return false;
     set('#preset-name',"""+json.dumps(name)+""");
     click('#dialog-actions .primary');return true""")
   wait()
  def wait():
   import time
   limit=time.monotonic()+4
   while time.monotonic()<limit:
    if app.busy:G.MainContext.default().iteration(True)
    elif send("return !q('#dialog').open"):return
   raise AssertionError(send("return q('#dialog-body').innerText"))
  wait()
  check("return q('#unlock').classList.contains('previewing')&&q('#apply span').textContent==='应用灯效'")
  assert attempts==[] and not sent
  check("""click('#apply');return q('#dialog-body').innerText.includes('Ubuntu')
    &&q('#dialog-body').innerText.includes('覆盖键盘、底部灯带和背盖徽标')&&q('#revert-rgb').hidden""")
  check("click('#dialog-actions .secondary');return true")
  assert not attempts and not sent
  check("click('#apply');click('#dialog-actions .primary');return true")
  wait()
  check("return q('#notice').innerText.includes('取消')&&!q('#dialog').open")
  assert attempts==['connect'] and not sent
  check("return q('#light').classList.contains('ok')&&q('#apply').disabled===false")
  check("click('#pause');return !q('#expand') && !q('#editor').inert")
  check("click('[data-level=\"2\"]');click('[data-speed=\"1\"]');click('[data-dir=up]');return q('#brightness output').textContent.trim()==='2/3'")
  check("click('#apply');return q('#dialog').open&&q('#dialog-body').innerText.includes('向上')")
  check("click('#dialog-actions .secondary');return !q('#dialog').open")
  assert sent==[]
  save_page('我的 <灯光>')
  check("return !q('#dialog').open && q('.count').textContent==='1'")
  assert a.read_presets()[0]['config']['direction']=='up' and a.read_presets()[0]['config']['speed']==1
  check("click('#reset');click('#library');return q('.preset strong').textContent==='我的 <灯光>'")
  check("click('.load');return q('[data-dir=up]').getAttribute('aria-pressed')==='true'")
  check("click('#library');click('[title=删除预设]');click('#dialog-actions .primary');return true")
  check("return q('.empty')!==null")
  assert a.read_presets()==[]
  def submit():
   check("click('#apply');click('#dialog-actions .primary');return true")
   wait()
   check("return !q('#dialog').open")
   if sent[-1]['target']=='matrix' and sent[-1]['mode'] not in ('live','builtin','off'):
    data=send("click('#export-style');const data=JSON.parse(q('#guide-json').value);click('#close');return data")
    assert live.validate(data)==(sent[-1],0),data
  check("click('#close');click('[data-zone=eye]');click('[data-mode=static]');set('#hex','#xxx');return q('#apply').disabled")
  check("set('#hex','fFbB22');q('#hex').dispatchEvent(new Event('blur'));return q('#hex').value==='#FFBB22'")
  submit()
  scene=sent[-1]
  assert scene['mode']=='scene' and scene['eye']['color']=='#FFBB22' and scene['eye']['mode']=='static'
  assert scene['keyboard']==scene['bar'] and scene['bar']['mode']=='wave' and scene['bar']['direction']=='up'
  # RGB has one pending combination across both views. A matrix preview does not
  # discard edits, mark them as applied, or send them to the controller.
  before=len(sent)
  check("""click('[data-zone=keyboard]');click('[data-mode=off]');click('[data-zone=eye]');set('#hex','33ccff');
    return q('[data-zone=eye][data-pending]')&&q('[data-zone=keyboard][data-pending]')&&
     !q('[data-zone=bar][data-pending]')&&q('#apply span').textContent==='应用 2 处更改'&&
     q('#explain').textContent.includes('键盘、背盖徽标')""")
  check("""click('[data-page=matrix]');return q('#eye-caption small').textContent==='待应用'&&
    q('#eye-caption code').textContent==='#33CCFF'&&q('#bar-caption small').textContent==='本次已应用'
    &&q('#revert-rgb').hidden&&q('#apply span').textContent==='应用灯效'""")
  check("""click('#apply');const scope=q('#dialog-body').innerText;click('#close');
    return scope.includes('仅应用点阵')&&scope.includes('RGB')""")
  check("""click('#goto-eye');click('#apply');return q('#dialog-body').innerText.includes('键盘、背盖徽标')&&
    q('#dialog-body').innerText.includes('三个 RGB 区域一起写入')&&
    document.querySelectorAll('.dialogbox [data-pending]').length===2""")
  check("""click('#close');click('#revert-rgb');return !q('.zone[data-pending]')&&q('#hex').value==='#FFBB22'&&
    q('#revert-rgb').hidden&&q('#apply span').textContent==='应用灯效'""")
  check("""click('[data-level="1"]');return q('#brightness[data-pending]')&&!q('.zone[data-pending]')&&
    q('#explain').textContent.includes('整体亮度')""")
  check("""click('[data-page=matrix]');return !q('#brightness[data-pending]')&&
    ['eye','bar'].every(k=>q('#'+k+'-caption small').textContent==='待应用')""")
  check("""click('#goto-eye');click('#revert-rgb');return q('#brightness output').textContent==='2/3'""")
  assert len(sent)==before
  check("""click('[data-page=matrix]');return q('#mark').getAttribute('color').toUpperCase()==='#FFBB22' && q('#words').value==='开会中'
    && !q('#zones button') && q('#eye-caption code').textContent==='#FFBB22'
    && q('#bar-caption span').textContent==='彩虹波' && !q('#pause').hidden
    && ['eye','bar'].every(k=>q('#'+k+'-caption small').textContent==='本次已应用')""")
  check("click('[data-layout=horizontal]');return q('#rate').value==='80'")
  check("set('#words','嗨');return q('#rate').value==='0'")
  check("set('#words','开会中');click('[data-layout=vertical]');click('[data-lines=\"2\"]');set('#rate','85');return true")
  submit()
  assert sent[-1]==dict(target='matrix',mode='text',text='开会中',face='pixel',size='large',layout='vertical',lines=2,rate=85,motion='scroll',invert=False,brightness=2)
  check("click('[data-mode=icon]');click('[data-symbol=car]');return q('#motion').value==='bounce' && q('#rate').value==='100'")
  submit()
  assert sent[-1]['icon']=='car' and sent[-1]['motion']=='bounce'
  check("click('[data-mode=clock]');click('[data-layout=horizontal]');click('[data-seconds=no]');click('[data-face=digital]');click('[data-size=small]');return /^[0-9]{2}:[0-9]{2}:[0-9]{2}$/.test(q('#clock-now').textContent)")
  submit()
  assert sent[-1]==dict(target='matrix',mode='clock',layout='horizontal',seconds=False,face='digital',size='small',brightness=2)
  check("""click('#zone-choose');set('#zone-filter','加德满都');
    click('[data-tz="Asia/Kathmandu"]');
    return !q('#dialog').open&&q('#zone-offset').textContent==='UTC+5:45'""")
  submit()
  assert sent[-1]==dict(sent[-2],timezone='Asia/Kathmandu')
  check("""click('#local-zone');return q('#local-zone').getAttribute('aria-checked')==='true'""")
  submit()
  assert sent[-1]==dict(sent[-2],timezone='local')
  check("""click('[data-mode=text]');if(!q('#local-zone').hidden)return false;
    click('[data-mode=clock]');click('#local-zone');return q('#zone-offset').textContent==='UTC+5:45'""")
  check("""click('#zone-choose');click('[data-tz="Asia/Almaty"]');return !q('#dialog').open""")
  # The WebKit packaged for Ubuntu 24.04 can still report UTC+6. The LED
  # renderer and the preview must agree even when their tzdata differ.
  import time
  end=time.monotonic()+3
  while not send("return q('#zone-offset').textContent==='UTC+5'"):
   assert time.monotonic()<end
  check("""click('#reset');return q('#zone-offset').textContent==='UTC+8'&&q('#zone-choose span').textContent==='北京时间'""")
  check("click('[data-mode=text]');q('#motion').value='type';q('#motion').dispatchEvent(new Event('change'));click('#invert');click('[data-mode=icon]');return q('#invert').getAttribute('aria-pressed')==='false'")
  check("click('[data-mode=text]');return q('#motion').value==='type'&&q('#invert').getAttribute('aria-pressed')==='true'&&q('[data-layout=vertical][aria-pressed=true]')!==null")
  check("click('[data-layout=diagonal]');click('[data-lines=\"1\"]');set('#words','开会中请稍候');return !q('#use-scroll').hidden")
  check("click('#use-scroll');return q('#motion').value==='scroll' && q('#use-scroll').hidden")
  check("click('[data-face=light]');click('[data-size=medium]');return !!q('[data-face=light][aria-pressed=true]')&&!!q('[data-size=medium][aria-pressed=true]')")
  check("q('#motion').value='sand';q('#motion').dispatchEvent(new Event('change'));click('[data-axis=physical]');return q('#map-title').textContent.includes('背盖方向')")
  check("click('[data-pour=rows]');return q('[data-pour=rows]').textContent==='整行逐层'")
  check("click('#invert');return q('[data-pour=rows]').textContent==='各字同步'&&q('[data-pour=rows]').getAttribute('aria-pressed')==='true'")
  check("click('#invert');click('[data-pour=height]');return q('[data-pour=height]').getAttribute('aria-pressed')==='true'")
  submit()
  assert sent[-1]==dict(target='matrix',mode='text',text='开会中请稍候',face='light',size='medium',layout='diagonal',lines=1,rate=85,motion='sand',axis='physical',sandOrder='height',invert=True,brightness=2)
  check("click('[data-mode=icon]');q('#motion').value='rise';q('#motion').dispatchEvent(new Event('change'));return q('[data-axis=strip][aria-pressed=true]')!==null")
  check("click('[data-axis=physical]');return q('#map-title').textContent.includes('背盖方向')")
  submit()
  assert sent[-1]['axis']=='physical' and sent[-1]['motion']=='rise'
  check("q('#motion').value='sand';q('#motion').dispatchEvent(new Event('change'));return q('[data-pour=sweep]').getAttribute('aria-pressed')==='true'")
  check("click('[data-pour=rows]');click('[data-axis=strip]');return q('[data-pour=rows]').textContent==='逐行同步'")
  submit()
  assert sent[-1]['sandOrder']=='rows' and sent[-1]['axis']=='strip'
  check("click('[data-mode=text]');return q('[data-pour=height]').getAttribute('aria-pressed')==='true' && q('[data-axis=physical]').getAttribute('aria-pressed')==='true'")
  check("""click('[data-mode=text]');click('#more-text');click('.phrases button');
    click('[data-mode=custom]');return !q('dialog[open]')&&!q('#to-pixels')&&!!q('#from-frame')""")
  # Reuse one canvas across theme and projection changes. Only the light
  # expanded view has a backing, independently of the current LED frame.
  check("""const root=document.documentElement,theme=root.dataset.theme,map=document.createElement('canvas');
    map.width=960;map.height=280;map.id='map';
    const draw=flat=>{Pixels.plot(map,new Uint8Array(810),1,flat);return map.style.getPropertyValue('--led-board')};
    root.dataset.theme='light';
    const strip=draw(false),lid=draw(true);
    root.dataset.theme='dark';
    const dark=draw(true);
    root.dataset.theme=theme;
    return strip.includes('svg')&&lid.includes('svg')&&strip!==lid&&!dark""")
  check("""const root=document.documentElement,theme=root.dataset.theme;
    const thumbs=()=>Array.from(q('#drawing-tools').querySelectorAll('canvas'),c=>getComputedStyle(c).backgroundImage);
    root.dataset.theme='light';
    const backed=thumbs().filter(bg=>bg.includes('svg')).length===2;
    click('#edit-pixels');
    const plate=q('#px-plate'),dots=q('#px-board').querySelectorAll('[data-dot]');
    const aligned=dots.length===810&&[0,809,795,210].every((dot,i)=>{
      const p=plate.points.getItem(i);
      return Math.abs(p.x-dots[dot].cx.baseVal.value)<.001&&Math.abs(p.y-dots[dot].cy.baseVal.value)<.001;
    });
    const width=plate.getBoundingClientRect().width;
    click('#px-zoom');
    const enlarged=width>0&&plate.getBoundingClientRect().width>1.8*width;
    root.dataset.theme='dark';
    const hidden=getComputedStyle(plate).display==='none'&&thumbs().every(bg=>bg==='none');
    click('#px-cancel');root.dataset.theme=theme;
    return backed&&aligned&&enlarged&&hidden""")
  check("""window.previewPic=id=>q(id+' canvas').toDataURL();
    window.currentPic=previewPic('#edit-pixels');window.lastPic=previewPic('#from-frame');
    const before=q('#point-count').textContent;click('#from-frame');click('#px-clear');click('#px-cancel');
    return !q('dialog[open]')&&q('#point-count').textContent===before&&currentPic!==lastPic
      &&previewPic('#edit-pixels')===currentPic&&previewPic('#from-frame')===lastPic""")
  check("click('#from-frame');click('#px-clear');click('#px-dot');click('#px-done');return true")
  check("""return previewPic('#edit-pixels')!==currentPic&&previewPic('#from-frame')===lastPic
    &&q('#point-count').textContent==='1 / 810'""")
  submit()
  assert bytes.fromhex(sent[-1]['pixels']).count(255)==1
  assert bytes.fromhex(sent[-1]['pixels']).count(0)==809
  save_page('单点')
  check("return !q('#dialog').open")
  assert a.read_presets()[0]['config']==sent[-1]
  check("click('#reset');click('#library');click('.load');return q('[data-mode=custom]').getAttribute('aria-pressed')==='true'")
  check("""return !!q('#edit-pixels canvas')&&!q('#from-frame')&&q('#point-count').textContent==='1 / 810'""")
  check("click('[data-mode=scroll]');click('[data-travel=left]');set('#angle',90);set('#width',15);set('#floor',240);return q('#peak').value==='241' && q('[data-travel=left]').textContent==='向上'")
  check("set('#peak',201);set('#rate',125);return q('#floor').value==='200'")
  submit()
  assert sent[-1]==dict(target='matrix',mode='scroll',direction='left',angle=90,width=15,gap=0,floor=200,peak=201,rate=125,brightness=2)
  check("click('[data-mode=alternate]');set('#angle',45);set('#width',3);set('#gap',5);return q('#map-title').textContent.includes('每 8 列一条') && q('[data-travel=right]').textContent==='向外展开'")
  submit()
  assert sent[-1]==dict(target='matrix',mode='alternate',direction='right',angle=45,width=3,gap=5,floor=0,peak=225,rate=80,brightness=2)
  save_page('密集对向')
  check("set('#gap',20);click('#library');click('.load');return q('#gap').value==='5' && q('#angle').value==='45'")
  check("click('[data-mode=scroll]');return q('#gap').value==='0'")
  check("click('[data-mode=builtin]');return q('#map-title').textContent.includes('二进制滚屏')&&q('#preview-label').textContent.includes('暂停')")
  start=len(sent)
  for phase,item in [('boot','StaticEmergence'),('sleep','Starfield'),('awake','RogLogoGlitch'),('shutdown','SeeYa')]:
   check(f'''click('[data-stage={phase}]');click('[data-variant="1"]');return q('.fw-status code').textContent==='{item}'&&q('#map-title').textContent.includes('示意')''')
  assert len(sent)==start
  check("click('#apply');return q('#dialog-body').textContent.includes('不改写固件动画')")
  check("click('#dialog-actions .primary');return true")
  wait()
  assert sent[-1]==dict(target='matrix',mode='builtin',brightness=2)
  check("return q('#fw-owner').textContent.includes('已发送')")
  check("click('[data-mode=scroll]');set('#width',15);set('#angle',90);set('#rate',125);return q('#width').value==='15' && q('#angle').value==='90' && q('#rate').value==='125'")
  check("""click('[data-mode=live]');
    Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async s=>{window.recorded=s;}}});
    click('#agent-copy');return !q('#dialog').open&&recorded.includes('live.py')""")
  check("""const a=q('#agent-copy'),b=q('#examples');
   return [a,b].every(n=>Math.abs(n.offsetWidth-n.offsetHeight)<2&&n.offsetWidth<=136
     &&n.querySelector('i:not([hidden])').offsetWidth<=26&&!n.querySelector('small'))&&a.offsetTop===b.offsetTop""")
  reference=send('return recorded')
  assert all(s in reference for s in ('schema',' map','check','status','send','LIVE.md','16384','50 毫秒','sandOrder'))
  check("click('#examples');return !q('select#guide-mode')&&q('#dialog-body').textContent.includes('live.py')")
  examples=send("""return Array.from(document.querySelectorAll('[data-guide]'),o=>{
    o.click();
    if(o.getAttribute('aria-pressed')!=='true'||q('#guide-id').textContent!==o.dataset.guide||!o.offsetWidth)throw Error(o.dataset.guide);
    click('#guide-single');return JSON.parse(recorded);
  })""")
  assert {v['mode'] for v in examples}==set(live.capabilities()['modes'])
  assert [json.loads(line) for line in reference.splitlines() if line.startswith('{')]==examples
  for sample in examples:
   frame,ttl=live.validate(sample)
   frame.setdefault('brightness',2)
   assert a.bridge.validate(frame)==frame
  assert send("click('#guide-agent');return recorded")==reference
  check("""click('#close');click('[data-mode=text]');set('#words','Private draft <tag>');click('#export-style');
    click('#guide-single');return JSON.parse(recorded).text==='Private draft <tag>'""")
  assert send("click('#guide-agent');return recorded")==reference
  check("""navigator.clipboard.writeText=()=>{throw Error('copy disabled')};
    document.execCommand=()=>false;click('#guide-agent');const t=q('#copy-text');
    return t.value===recorded&&t.selectionStart===0&&t.selectionEnd===recorded.length""")
  check("""click('#guide-single');return JSON.parse(q('#copy-text').value).text==='Private draft <tag>'""")
  check("click('#close');click('[data-page=aura]');click('#recipes');click('.recipe-list button');return true")
  submit()
  assert sent[-1]['keyboard']['mode']=='curtain' and sent[-1]['bar']['mode']=='curtain'
  assert sent[-1]['eye']['color']=='#FF3767'
  check("click('[data-mode=sweep]');click('[data-dir=se]');set('#rate','190');set('#drift','90');return q('#rate').value==='190'")
  submit()
  assert sent[-1]['keyboard']['direction']=='se' and sent[-1]['keyboard']['rate']==190 and sent[-1]['keyboard']['drift']==90
  assert sent[-1]['bar']==sent[-2]['bar'] and sent[-1]['eye']==sent[-2]['eye']
  check("click('#device');return true")
  check("return q('#dialog-body').innerText.includes('0b05:193b')")
  assert len(attempts)==2
  check("click('#close');return !q('.cross') && !!q('#zone-tip')")
  point="""function point(id,x,y,kind){
    const svg=q('#'+id+' svg'),pt=new DOMPoint(x,y).matrixTransform(svg.getScreenCTM());
    svg.dispatchEvent(new MouseEvent(kind,{bubbles:true,clientX:pt.x,clientY:pt.y}));
  }"""
  for view,x,y,part,label in [('deck',520,305,'keyboard','键盘'),('deck',520,-55,'bar','底部灯带'),
       ('deck',-35,150,'bar','底部灯带'),('deck',1070,150,'bar','底部灯带'),('deck',520,804,'bar','底部灯带'),
       ('lid',490,106,'eye','背盖徽标'),('lid',320,325,'bar','底部灯带'),('lid',320,346,'bar','底部灯带'),
       ('deck',-50,150,'bar','底部灯带'),('deck',520,-70,'bar','底部灯带'),
       ('deck',1090,150,'bar','底部灯带'),('deck',520,817,'bar','底部灯带'),
       ('deck',-63,220,'bar','底部灯带'),('deck',520,-83,'bar','底部灯带'),
       ('deck',1103,220,'bar','底部灯带'),('deck',520,830,'bar','底部灯带'),
       ('deck',-80,220,'bar','底部灯带'),('deck',1120,220,'bar','底部灯带'),
       ('deck',520,-100,'bar','底部灯带'),('deck',520,847,'bar','底部灯带'),
       ('deck',-50,-70,'bar','底部灯带'),('deck',1090,817,'bar','底部灯带'),
       ('lid',30,340,'bar','底部灯带'),('lid',286,355,'bar','底部灯带'),
       ('lid',320,359,'bar','底部灯带'),('lid',606,352,'bar','底部灯带')]:
   args=f"'{view}',{x},{y}"
   check(point+f"""point({args},'pointermove');
     return !q('#zone-tip').hidden&&q('#zone-tip b').textContent==='{label}'&&
       q('.zone.pointed').dataset.zone==='{part}'&&
       (q('#deck [data-hit=bar]').getAttribute('opacity')==='1')==={str(part=='bar').lower()}&&
       (q('#lid-hover-bar').getAttribute('opacity')==='1')==={str(part=='bar').lower()}""")
   check(point+f"""point({args},'click');return q('.zone[aria-pressed=true]').dataset.zone==='{part}'""")
  check("""window.aligned=()=>{
      const a=q('#deck [data-hit=bar] path').getBoundingClientRect(),b=q('#lid-hover-bar').getBoundingClientRect();
      const d=q('#deck').getBoundingClientRect();
      return (b.left-a.right)>q('#visual').clientWidth*.065&&Math.abs(a.bottom-b.bottom)<.1
        &&a.left>d.left&&a.right<d.right&&a.top>d.top&&a.bottom<d.bottom;
    };
    return aligned()""")
  check("""const rim=q('#deck [data-hit=bar] path');
    const lit=(x,y)=>rim.isPointInFill(new DOMPoint(x,y));
    return lit(-65,-85)&&!lit(-80,-100)&&lit(32,250)&&!lit(44,250)
      &&lit(520,12)&&!lit(520,24)&&lit(520,735)&&!lit(520,723)""")
  check("""const box=s=>q(s).getBoundingClientRect(),plate=box('#lid-plate'),panel=box('#lid-hover-matrix'),
      vent=box('#lid-vent'),bar=box('#lid-hover-bar');
    return Math.abs(panel.left-plate.left)<.1&&Math.abs(panel.bottom-plate.bottom)<.1
      &&Math.abs(vent.top-plate.bottom)<.1&&bar.top>vent.bottom&&bar.bottom<box('#lid svg').bottom""")
  check("""const path=q('#lid-band').getAttribute('d').match(/-?[0-9.]+/g).map(Number);
    const slope=(path[3]-path[1])/(path[2]-path[0]),lower=(path[6]-path[3])/(path[5]-path[4]);
    const a=q('[data-led="1"]'),b=q('[data-led="2"]');
    const row=(+b.getAttribute('cy')-a.getAttribute('cy'))/(+b.getAttribute('cx')-a.getAttribute('cx'));
    return Math.abs(row-slope)<1e-6&&Math.abs(row-lower)<1e-6""")
  for view,x,y in [('lid',15,30),('lid',320,423),('lid',301,123),('lid',370,82),('lid',530,268),
       ('lid',36,262),('lid',92,307),('lid',320,307),('lid',570,303),('lid',73,8),
       ('deck',432,600),('deck',811,600),('deck',410,110),('deck',60,250),('deck',980,250),
       ('deck',520,36),('deck',520,712),('deck',-92,220),('deck',520,-112),('deck',-80,-100),
       ('deck',520,865),('lid',320,374)]:
   check(point+f"""point('{view}',{x},{y},'pointermove');point('{view}',{x},{y},'click');
     return q('#zone-tip').hidden&&!q('.zone.pointed')&&q('.zone[aria-pressed=true]').dataset.zone==='bar'""")
  check("return aligned()")
  check(point+"""point('deck',100,290,'click');
    return !q('#shell').classList.contains('expanded')&&q('.zone[aria-pressed=true]').dataset.zone==='keyboard'""")
  check("""const dots=[...document.querySelectorAll('#matrix-dots [data-led]')];
    return dots.length===810&&dots.every(dot=>q('#lid-hover-matrix').isPointInFill(
      new DOMPoint(+dot.getAttribute('cx'),+dot.getAttribute('cy'))))""")
  check(point+"""return [[53,172],[72,284],[74,294],[318,294]].every(([x,y])=>{
    point('lid',x,y,'pointermove');
    return q('#lid-hover-matrix').getAttribute('opacity')==='1'&&q('#lid-hover-bar').getAttribute('opacity')==='0'
      &&q('#zone-tip b').textContent==='AniMe 点阵';
  })""")
  check(point+"""window.lidState=()=>JSON.stringify([q('#lid svg').getAttribute('viewBox'),q('#lid-plate').outerHTML,
    q('#mark').getAttribute('transform'),q('#lid-strip').innerHTML,q('#lid-lit').getAttribute('opacity')]);
    window.barHeight=q('#lid-hover-bar').getBoundingClientRect().height;
    window.beforeLid=lidState();point('lid',72,294,'pointermove');
    return q('#lid-hover-matrix').getAttribute('opacity')==='1'&&q('#zone-tip b').textContent==='AniMe 点阵'
      && !q('.zone.pointed')&&q('nav [data-page=matrix]').classList.contains('pointed')""")
  check(point+"""point('lid',72,294,'click');
    return q('#shell').dataset.page==='matrix'&&!q('#editor').inert&&lidState()===beforeLid
      && q('#words').value==='Private draft <tag>' && getComputedStyle(q('#lid-foot')).display!=='none'""")
  # Wait for layout and the artwork's resize observer, not the animation clock.
  loop=G.MainLoop()
  G.timeout_add(100,lambda:loop.quit())
  loop.run()
  check("""const bar=q('#lid-hover-bar').getBoundingClientRect();
    return Math.abs(bar.height-barHeight)<.1&&bar.top>q('#lid-vent').getBoundingClientRect().bottom
      &&bar.bottom<q('#lid').getBoundingClientRect().bottom""")
  check(point+"""click('[data-mode=custom]');point('lid',301,90,'click');point('lid',320,307,'click');point('lid',490,83,'pointermove');
    return !q('dialog[open]')&&q('#goto-eye').classList.contains('pointed')&&q('#zone-tip b').textContent==='背盖徽标'""")
  check(point+"""point('lid',490,83,'click');return !q('dialog[open]')&&q('.zone[aria-pressed=true]').dataset.zone==='eye'""")
  check(point+"""point('lid',217,217,'click');point('lid',234,331,'pointermove');
    return q('#goto-bar').classList.contains('pointed')&&q('#bar-caption span').textContent==='双翼开合'""")
  check(point+"""point('lid',234,331,'click');return !q('dialog[open]')&&q('.zone[aria-pressed=true]').dataset.zone==='bar'""")
  check(point+"""point('lid',217,217,'click');point('lid',217,217,'click');
    return q('#px-modal').open""")
  for part in ('bar','eye'):
   check(f"""if(q('#px-modal[open]'))click('#px-cancel');click('[data-page=matrix]');click('#goto-{part}');
     return !q('#editor').inert&&q('.zone[aria-pressed=true]').dataset.zone==='{part}'""")
  check(point+"""click('[data-mode=off]');point('lid',143,201,'click');
    return q('#eye-caption span').textContent==='关闭'&&q('#mark').getAttribute('color')==='#101218'
      &&q('#eye-caption small').textContent==='待应用'&&q('#bar-caption small').textContent==='本次已应用'""")
  check(point+"""point('lid',490,83,'click');return q('[data-mode=off]').getAttribute('aria-pressed')==='true'""")
  # Open each collection in the real UI. Only the fake device sees Apply.
  check("""click('[data-level="2"]');const tabs=[...document.querySelectorAll('#zones .zone,#modes.scene-grid .effect')];
    return tabs.length===16&&tabs.every(t=>{
      const b=getComputedStyle(t), line=getComputedStyle(t,'::after');
      return b.borderTopLeftRadius==='8px'&&b.borderBottomLeftRadius==='3px'&&b.borderBottomRightRadius==='3px'&&
        parseFloat(line.left)+parseFloat(b.borderLeftWidth)===parseFloat(b.borderBottomLeftRadius)&&
        parseFloat(line.right)+parseFloat(b.borderRightWidth)===parseFloat(b.borderBottomRightRadius)&&
        parseFloat(line.bottom)===-parseFloat(b.borderBottomWidth)&&line.borderRadius==='0px'&&
        line.height===getComputedStyle(q('nav button'),'::after').height;
    })""")
  for mode in ('curtain','sweep','ripple','vortex','wave','aurora','stars','comet','breathe'):
   start=len(sent)
   check(f"""click('#recipes');const b=q('[data-recipe={mode}]');
     const shape=b.querySelector('.art path').getAttribute('d');
     b.click();click('#recipes');
     const selected=q('.recipe-list [aria-current=true]');
     return selected.dataset.recipe==='{mode}' && selected.querySelectorAll('.recipe-colors i').length===3 &&
      q('[data-mode={mode}] .art path').getAttribute('d')===shape &&
      q('[data-zone=keyboard]').getAttribute('aria-pressed')==='true'""")
   check("click('#close');return !q('#dialog').open")
   assert len(sent)==start
   submit()
   chosen=sent[-1]
   assert chosen['keyboard']['mode']==mode and chosen['brightness']==2
   assert chosen['eye']['mode']=='static'
   if mode=='stars':assert chosen['bar']['mode']=='static' and chosen['bar']['color']=='#59CDFF'
   if mode=='wave':assert chosen['keyboard']['direction']=='right' and chosen['bar']['direction']=='left'
  check("""click('[data-zone=eye]');click('[data-mode=off]');click('#recipes');
           return !q('.recipe-list [aria-current=true]')""")
  check("click('#close');return true")
  print('ALL PASSED. Mocked',len(sent),'operations')
 except Exception:
  ex.append(traceback.format_exc());print(ex[-1])
 app.quit()
 return False
def active(app):
 app.web.get_settings().set_enable_write_console_messages_to_stdout(True)
 G.timeout_add(580,test)
 G.timeout_add_seconds(45,lambda:(ex.append("timeout"),app.quit()))
app.connect_after('activate',active)
code=app.run([])
tmp.cleanup()
if ex or code or len(sent)!=24:sys.exit(1)
