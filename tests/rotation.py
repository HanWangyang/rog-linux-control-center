"""Drive the actual browser transport and desktop scheduler with a mock controller."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import traceback
from unittest.mock import patch

BASE=Path(__file__).resolve().parents[1]/'src'


def module(name):
    spec=importlib.util.spec_from_file_location(name,BASE/(name+'.py'))
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def exercise(window,site,app):
    g=app.GLib
    def run(code):
        values=[]
        script="""JSON.stringify((()=>{
          const q=s=>document.querySelector(s),click=s=>q(s).click(),
            set=(s,v)=>{q(s).value=v;q(s).dispatchEvent(new Event('input',{bubbles:true}))},
            rows=()=>Array.from(document.querySelectorAll('.queue-row')),
            row=(i)=>'.queue-row[data-index="'+i+'"]',
            edit=i=>click(row(i)+' .queue-select'),
            add=m=>{click('#queue-add');click('[data-add="'+m+'"]')},
            remove=i=>click('[data-remove="'+i+'"]'),
            duration=i=>'[data-duration="'+i+'"]',
            seconds=(i,n)=>{
              const field=q(duration(i));field.focus();set(duration(i),n);
              if(field.isConnected)field.dispatchEvent(new Event('change',{bubbles:true}));
              field.blur();
            },
            move=(i,key)=>q('[data-move="'+i+'"]').dispatchEvent(
              new KeyboardEvent('keydown',{key,bubbles:true,cancelable:true})),
            uniform=n=>{click('#queue-uniform');set('#interval',n);click('#dialog-actions .primary')};
        """+code+"})())"
        def done(w,result,*args):
            try:values.append(json.loads(w.evaluate_javascript_finish(result).to_string()))
            except Exception as e:values.append(e)
        window.web.evaluate_javascript(script,-1,None,None,None,done,None)
        end=time.monotonic()+4
        while not values and time.monotonic()<end:g.MainContext.default().iteration(True)
        if not values:raise AssertionError('WebKit evaluation timed out: '+code)
        if isinstance(values[0],Exception):raise AssertionError(code) from values[0]
        return values[0]
    def expect(code):
        assert run(code), code
    def until(code,timeout=4):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            if run('return !!('+code+')'):return
            time.sleep(.025)
        raise AssertionError((code,run("return document.body.innerText.slice(-500)")))
    until("window.rogReady&&q('#unlock').classList.contains('previewing')")
    assert not site.device.ready()
    expect("""click('[data-page=matrix]');click('[data-mode=text]');set('#words','Hello');
      q('#map').dispatchEvent(new MouseEvent('pointerenter'));
      return q('#draw-hint').offsetWidth>0&&q('#draw-hint').textContent==='逐点绘制'""")
    expect("""click('#map');click('#px-clear');click('#px-cancel');
      return q('#words').value==='Hello'&&q('#controls').dataset.mode==='text'""")
    until("!q('#px-modal')")
    expect("""q('#map').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}));
      click('#px-clear');click('#px-dot');click('#px-done');
      return q('#controls').dataset.mode==='custom'&&q('#point-count').textContent==='1 / 810'""")
    expect("""click('[data-mode=text]');click('#controls [data-cadence=pulse]');
      click('[data-mode=icon]');click('[data-symbol=coffee]');click('#invert');
      click('[data-mode=clock]');click('[data-size=small]');click('[data-layout=horizontal]');
      click('#zone-choose');click('[data-tz="America/New_York"]');
      click('[data-mode=alternate]');set('#angle',65);click('[data-mode=scroll]');set('#angle',130);
      click('[data-mode=custom]');click('#playlist-mode');
      return rows().length===1&&q(row(0)).dataset.track==='custom'""")
    # The queue takes a snapshot of each draft. It must not enable live input
    # during preview, or copy the single-page intermittent timer into a slide.
    expect("""for(const m of ['icon','clock','text','alternate','scroll','live','builtin'])add(m);
      click('[data-order=random]');click('[data-level="3"]');
      return rows().map(r=>r.dataset.track).join()==='custom,icon,clock,text,alternate,scroll,live,builtin'""")
    expect("""click('#queue-uniform');
      for(const n of [1,3601,2.5]){
        set('#interval',n);
        if(!q('#dialog-actions .primary').disabled)return false;
      }
      set('#interval',6);click('#dialog-actions .primary');
      return rows().every((r,i)=>q(duration(i)).value==='6')""")
    expect("""edit(3);
      return q('#words').value==='Hello'&&!q('#controls [data-cadence]')""")
    expect("""click('[data-duplicate="3"]');edit(4);set('#words','Second');
      click('#invert');seconds(4,9);move(4,'ArrowUp');edit(3);
      return rows().length===9&&q('#words').value==='Second'&&
         q(duration(3)).value==='9'&&q(duration(4)).value==='6'""")
    expect("""edit(4);return q('#words').value==='Hello'&&!!q('#invert[aria-pressed=false]')""")
    expect("""move(3,'ArrowDown');edit(4);click('#single-mode');click('[data-mode=text]');
      return q('#words').value==='Hello'&&!!q('#controls [data-cadence=pulse][aria-pressed=true]')""")
    expect("""set('#words','Standalone');click('#playlist-mode');edit(3);
      return q('#words').value==='Hello'&&q(duration(4)).value==='9'""")
    expect("""uniform(2);seconds(1,3);seconds(4,4);click('#queue-preview');
      click('#save');set('#preset-name','顺序与图案');click('#dialog-actions .primary');return true""")
    until("!q('dialog[open]')")
    saved=app.read_presets()[0]['config']
    assert saved['order']=='random' and saved['interval']==2
    assert saved['durations']==[2,3,2,2,4,2,2,2,2]
    assert 'syncIcon' not in saved and all(item['brightness']==3 and 'timing' not in item for item in saved['items'])
    drawing,icon,clock,text,second,a,b,live,firm=saved['items']
    assert bytes.fromhex(drawing['pixels']).count(255)==1 and icon['icon']=='coffee' and icon['invert']
    assert text['text']=='Hello' and clock['layout']=='horizontal' and clock['size']=='small'
    assert second['text']=='Second' and second['invert'] and not text['invert']
    assert clock['timezone']=='America/New_York' and 'timezone' not in text
    assert a['angle']==65 and b['angle']==130 and live['mode']=='live' and firm['mode']=='builtin'
    assert not site.device.status()['live']['active']
    expect("""remove(4);click('#single-mode');click('[data-mode=text]');click('#reset');click('#library');return true""")
    until("q('.load')")
    expect("""click('.load');if(rows().length!==9||q(duration(4)).value!=='4')return false;
      click('#apply');return q('#dialog-body').innerText.includes('随机播放')&&q('#dialog-body').innerText.includes('实时接口')""")
    expect("""click('#dialog-actions .primary');return true""")
    until("!q('dialog[open]')")
    assert saved==site.device.good['matrix']
    state=site.device.status()['playlist']
    until(f"q(row({state['index']})+'[aria-current=true]')")
    assert state['index']!=state['next']
    assert state['interval']==saved['durations'][state['index']]
    # Two adjacent text slides share a mode. Check their actual outgoing
    # payloads as well as the playing highlight, not just the mode label.
    with patch.object(site.device,'_send',wraps=site.device._send) as sends:
        expect("""click('[data-order=loop]');for(const i of [8,7,6,5,2])remove(i);
          click('#apply');click('#dialog-actions .primary');return true""")
        until("!q('dialog[open]')")
        sequence=[drawing,icon,text,second]
        assert site.device.good['matrix']['items']==sequence
        for i,(item,n) in enumerate(zip(sequence,[2,3,2,4])):
            until(f"q(row({i})+'[aria-current=true]')",timeout=6)
            # Preview may predict the next frame just before the HID reply.
            end=time.monotonic()+1
            while time.monotonic()<end:
                state=site.device.status()['playlist']
                if state['index']==i:break
                time.sleep(.02)
            assert (state['index'],state['mode'],state['interval'])==(i,item['mode'],n),state
        outgoing=[call.args[0]['config'] for call in sends.call_args_list if call.args[0]['op']=='push']
        assert outgoing[-len(sequence):]==sequence
    expect("""click('#single-mode');click('[data-mode=off]');click('#apply');click('#dialog-actions .primary');return true""")
    until("!q('dialog[open]')")
    assert not site.device.status()['playlist'] and not site.device.status()['live']['active']
    expect("""click('#reset');click('[data-mode=text]');set('#words','Coding');
      const effect=q('#motion');effect.value='sand';effect.dispatchEvent(new Event('change'));
      click('[data-axis=physical]');click('[data-pour=rows]');set('#rate',75);click('[data-mode=icon]');
      click('[data-symbol=coffee]');
      return q('#icon-follow[aria-pressed=true]')&&q('#rate').value==='75'&&q('#motion').value==='sand'&&
        q('[data-axis=physical][aria-pressed=true]')&&q('[data-pour=rows][aria-pressed=true]').textContent==='逐行同步'""")
    expect("""click('#icon-follow');return q('#motion').value==='bounce'&&q('#rate').value==='100'""")
    expect("""click('#icon-follow');click('[data-mode=text]');click('[data-pour=height]');click('#invert');set('#rate',80);
      click('[data-mode=icon]');return q('#invert[aria-pressed=true]')&&q('#motion').value==='sand'&&
        q('[data-axis=physical][aria-pressed=true]')&&q('[data-pour=height][aria-pressed=true]')&&q('#rate').value==='80'""")
    expect("""set('#rate',65);click('[data-mode=text]');return q('#rate').value==='80'&&q('#icon-follow').hidden""")
    expect("""click('[data-mode=icon]');click('#icon-follow');click('#playlist-mode');
      const old=rows().length;add('text');add('icon');
      for(let i=old-1;i>=0;i--)remove(i);
      uniform(6);edit(1);
      return (!q('#icon-follow')||q('#icon-follow').hidden)&&q('#motion').value==='sand'""")
    expect("""click('#queue-preview');
      click('#save');set('#preset-name','图标跟随流沙');click('#dialog-actions .primary');return true""")
    until("!q('dialog[open]')")
    linked=app.read_presets()[0]['config']
    assert 'syncIcon' not in linked and linked['interval']==6 and linked['durations']==[6,6]
    text,icon=linked['items']
    assert icon['icon']=='coffee' and icon['mode']=='icon' and text['mode']=='text'
    assert all(text[k]==icon[k]==v for k,v in dict(
        motion='sand',axis='physical',sandOrder='height',invert=True,rate=80).items())
    expect("""remove(1);click('#library');return true""")
    until("q('.load')")
    expect("""click('.load');edit(1);
      return q(duration(1)).value==='6'&&q('#motion').value==='sand'&&q('#rate').value==='80'""")
    expect("""click('#queue-preview');click('#apply');click('#dialog-actions .primary');return true""")
    until("!q('dialog[open]')")
    assert site.device.good['matrix']==linked
    expect("""click('#single-mode');click('[data-mode=icon]');click('[data-axis=strip]');click('[data-pour=sweep]');click('#invert');
      click('#apply');click('#dialog-actions .primary');return true""")
    until("!q('dialog[open]')")
    assert site.device.good['matrix']==dict(icon,axis='strip',sandOrder='sweep',invert=False)
    expect("""click('[data-mode=text]');return q('[data-axis=physical][aria-pressed=true]')&&
      q('[data-pour=height][aria-pressed=true]')&&!!q('#invert[aria-pressed=true]')""")
    # Verify both paths. Loading a legacy timer must not silently rewrite
    # it, and changing an item must deliberately switch to playlist timing.
    original=next(r for r in app.read_presets() if r['name']=='Old')
    expect("click('#library');return true")
    until("q('dialog[open] .load')")
    expect("""[...document.querySelectorAll('.load')].find(el=>el.querySelector('strong').textContent==='Old').click();
      edit(0);edit(1);click('#apply');click('#dialog-actions .primary');return true""")
    until("!q('dialog[open]')")
    assert site.device.good['matrix']==original['config']
    expect("""edit(0);set('#words','New');seconds(0,1);
      return q('#apply').disabled && q('#save').disabled""")
    expect("""seconds(0,8);click('#apply');click('#dialog-actions .primary');return true""")
    until("!q('dialog[open]')")
    new=site.device.good['matrix']
    assert new['durations']==[8,7] and new['items'][0]['text']=='New' and 'timing' not in new['items'][0]
    assert original in app.read_presets()
    expect("""remove(1);remove(0);
      return q('#apply').disabled&&q('#save').disabled&&!!q('#queue-empty')""")
    expect("""add('text');return !q('#apply').disabled&&!!q('#words')""")
    print('PASS legacy 7s playlist, blink migration on edits, duration validation and empty queue')
    print('PASS duplicate, reorder, independent edits, per-item timing, icon snapshots and saved playlists')
    print('PASS map tooltip + edit/cancel, per-mode drafts, save/reload, mock-HID playhead and stop')


def test():
    app=module('app')
    browser=module('browser')
    app.access.available=lambda:False
    app.bridge.status=lambda:dict(aura=True,matrix=True,brightness=3)
    child=subprocess.Popen
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        def fake(cmd,**kw):
            assert cmd[0]=='/usr/bin/pkexec'
            return child(['/usr/bin/python3','-I','-S','-B',str(Path(__file__).resolve().with_name('session.py')),'child',str(root/'pipe')],**kw)
        app.engine.STATE=root/'cfg'/'rog-lighting'/'presets.json'
        base=dict(target='matrix',brightness=3)
        old=dict(base,mode='playlist',order='random',interval=7,items=[
            dict(base,mode='text',text='Legacy',lines=1,rate=0,layout='diagonal',
                 timing=dict(intermittent=True,interval=30,duration=3)),
            dict(base,mode='clock',seconds=True,layout='diagonal')])
        app.change_presets('save',dict(name='Old',config=old))
        errors=[]
        with patch.dict(os.environ,XDG_RUNTIME_DIR=tmp),patch.object(subprocess,'Popen',side_effect=fake),browser.Window(app) as site:
            service=threading.Thread(target=site.serve,daemon=True)
            service.start()
            app.URI=site.origin+'/#'+site.start_code
            window=app.Lighting()
            window.set_application_id('local.rog.Lighting.RotationCheck')
            window.set_flags(app.Gio.ApplicationFlags.NON_UNIQUE)
            def start():
                try:exercise(window,site,app)
                except Exception:errors.append(traceback.format_exc())
                window.quit()
                return False
            window.connect_after('activate',lambda _:app.GLib.timeout_add(500,start))
            window.run([])
            site.done.set()
            service.join(4)
            if errors:raise AssertionError(errors[0])
            assert not service.is_alive()


if __name__=='__main__':test()
