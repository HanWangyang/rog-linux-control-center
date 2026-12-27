"""Check the shared model projections and rendered light on all four edges offline."""
import importlib.util
import json
from pathlib import Path
import tempfile
import time
import traceback
from types import SimpleNamespace

spec = importlib.util.spec_from_file_location('app', Path(__file__).resolve().parents[1] / 'src' / 'app.py')
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
sandbox = tempfile.TemporaryDirectory()
app.engine.STATE = Path(sandbox.name) / 'presets.json'
app.DeviceSession = lambda: SimpleNamespace(close=lambda: None)
G = app.GLib
passed = []
requests = []


class Preview(app.Lighting):
    def receive(self, manager, value):
        msg = json.loads(value.to_string())
        requests.append(msg['op'])
        self.respond(msg['id'], dict(ok=True, preview=True, resident=False, presets=[],
                                     running={}, device=dict(aura=False, matrix=False)))


window = Preview(preview=True)
window.set_application_id('local.rog.Lighting.RingTest')
window.set_flags(app.Gio.ApplicationFlags.NON_UNIQUE)


def wait(ms):
    loop = G.MainLoop()
    G.timeout_add(ms, loop.quit)
    loop.run()


def result(start, finish):
    values = []

    def done(web, raw, *_):
        try:
            values.append(finish(raw))
        except Exception as exc:
            values.append(exc)

    start(done)
    deadline = time.monotonic() + 5
    while not values and time.monotonic() < deadline:
        wait(12)
    assert values, 'WebKit timeout'
    if isinstance(values[0], Exception):
        raise values[0]
    return values[0]


def js(expr):
    script = """JSON.stringify((()=>{
      const q=s=>document.querySelector(s), box=s=>q(s).getBoundingClientRect(),
          click=s=>q(s).click(), select=v=>{const e=q('#power-panel [data-mode-key=bar]');
            e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}))};
      return (""" + expr + """)??null;})())"""
    web = window.web
    return result(lambda cb: web.evaluate_javascript(script, -1, None, None, None, cb, None),
                  lambda raw: json.loads(web.evaluate_javascript_finish(raw).to_string()))


def until(expr):
    for _ in range(50):
        if js(expr):
            return
        wait(50)
    raise AssertionError(expr)


def check_light_surfaces():
    # Exercise the computed colours after transitions. The power page has
    # its own stage and footer; its picks should match the lighting editor.
    js("click('[data-appearance-choice=light]')")
    until("document.documentElement.dataset.theme==='light'")
    for page in ('aura', 'matrix', 'power'):
        js(f"click('nav [data-page={page}]')")
        if page == 'power':
            js("(click('[data-source=ac]'),click('[data-action=auto]'))")
        until("""(() => {
            const power=q('#shell').dataset.page==='power';
            const css=s=>getComputedStyle(q(s));
            const buttons=power?['#p-views [aria-pressed=true]', '[data-source][aria-pressed=true]',
                '[data-action][aria-pressed=true]']:['#modes .effect[aria-pressed=true]'];
            return css(power?'.p-stage':'#stage').backgroundImage.includes('rgb(224, 230, 236)') &&
                css(power?'#power-panel':'#editor').backgroundColor==='rgb(236, 238, 242)' &&
                css(power?'.p-footer':'footer').backgroundColor==='rgb(247, 248, 250)' &&
                buttons.every(s=>q(s) && css(s).backgroundColor==='rgb(244, 235, 238)' &&
                    getComputedStyle(q(s),'::after').backgroundColor==='rgb(179, 50, 75)');
        })()""")
    js("click('[data-appearance-choice=dark]')")
    until("document.documentElement.dataset.theme==='dark'")


def check_edges(on):
    # Check pixels as well as CSS. A visible SVG with an empty mask must fail.
    wait(120)
    w = app.WebKit
    texture = result(lambda cb: window.web.get_snapshot(w.SnapshotRegion.VISIBLE,
                     w.SnapshotOptions.NONE, None, cb, None), window.web.get_snapshot_finish)
    reader = app.Gdk.TextureDownloader.new(texture)
    reader.set_format(app.Gdk.MemoryFormat.R8G8B8A8)
    pixels, stride = reader.download_bytes()
    data = pixels.get_data()
    box, width, height = js("[box('#lid-ring > use'),innerWidth,innerHeight]")
    left, top, right, bottom = [box[k] for k in ('left', 'top', 'right', 'bottom')]
    assert left > 0 and right > left and bottom > top
    x, y = (left + right) / 2, (top + bottom) / 2
    for px, py in [(left, y), (right, y), (x, top), (x, bottom)]:
        u, v = round(px * texture.get_width() / width), round(py * texture.get_height() / height)
        samples = [(v + j) * stride + (u + i) * 4 for i in range(-4, 5) for j in range(-4, 5)]
        blue = max(data[n + 2] - data[n] for n in samples)
        assert (blue > 100 if on else blue < 45), (px, py, blue, on)
    return left, top, right, bottom


aligned = """(()=>{
    const deck=box('#deck [data-part=chassis]'),lid=box('#lid-plate'),
        rim=box('#deck [data-hit=bar] path'),bar=box('#lid-hover-bar');
    // Preserve the original side margin and measure it on all four edges.
    const inset=deck.width*(106.5+7)/986;
    return ['width','top','bottom'].every(k=>Math.abs(deck[k]-lid[k])<.1)
        && ['left','top','right','bottom'].every(k=>Math.abs(Math.abs(deck[k]-rim[k])-inset)<.1)
        && Math.abs(rim.bottom-bar.bottom)<.1 && bar.top>box('#lid-vent').bottom
        && box('#lid-foot').width>0 && box('#lid-ring').width===0;
})()"""


def check_keycaps():
    until("""q('#deck .keyplate').style.display==='none' &&
          document.querySelectorAll('#deck .keyplate + image').length===1""")
    assert js("q('.keyplate + image').getAttribute('href').startsWith('data:image/png')")
    # Compare exactly the same scene, toggling just the static keyboard surface.
    if js("q('#pause').title==='暂停预览'"):
        js("click('#pause')")
    wait(250)
    def crop(cached):
        js("""(()=>{
            const p=q('.keyplate'), cache=p.nextElementSibling;
            const on=%s;
            cache.style.display=on?'':'none';
            p.style.display=on?'none':'';
        })()""" % json.dumps(cached))
        wait(90)
        texture=result(lambda cb:window.web.get_snapshot(app.WebKit.SnapshotRegion.VISIBLE,
                       app.WebKit.SnapshotOptions.NONE,None,cb,None),window.web.get_snapshot_finish)
        reader=app.Gdk.TextureDownloader.new(texture)
        reader.set_format(app.Gdk.MemoryFormat.R8G8B8A8)
        pixels,stride=reader.download_bytes()
        data=pixels.get_data()
        bounds,w,h=js("[box('#deck [data-hit=keyboard]'),innerWidth,innerHeight]")
        a,b=[round(bounds[k]*texture.get_width()/w)*4 for k in ('left','right')]
        y,z=[round(bounds[k]*texture.get_height()/h) for k in ('top','bottom')]
        assert b>a and z>y
        return b''.join(data[j*stride+a:j*stride+b] for j in range(y,z))
    a,b=crop(False),crop(True)
    assert len(a)==len(b)
    diff=[abs(u-v) for u,v in zip(a,b)]
    print('Plate error (mean, peak):',round(sum(diff)/len(a),3),max(diff))
    assert sum(diff)/len(a)<1 and sum(v>15 for v in diff)<len(a)*.01
    if js("q('#pause').title==='继续预览'"):
        js("click('#pause')")


def check_eye():
    # Exercise the rendered mask. A missing SVG can still have a valid DOM
    # colour and hit area, but makes the actual light invisible.
    js("""(()=>{
        const r=box('#mark');
        q('#lid').dispatchEvent(new MouseEvent('click',
            {clientX:r.left+r.width/2,clientY:r.top+r.height/2,bubbles:true}));
        return true;
    })()""")
    until("q('[data-zone=eye]').getAttribute('aria-pressed')==='true'")
    js("""(()=>{
        click('[data-mode=static]');
        const field=q('#hex');
        field.value='#29CAFF';
        field.dispatchEvent(new Event('input',{bubbles:true}));
        field.dispatchEvent(new Event('blur'));
        return true;
    })()""")
    until("q('#mark').getAttribute('color').toUpperCase()==='#29CAFF'")
    for lit in (True, False):
        if not lit:
            js("click('[data-mode=off]')")
            until("q('#mark').getAttribute('color')==='#101218'")
        wait(140)
        w = app.WebKit
        texture = result(lambda cb: window.web.get_snapshot(w.SnapshotRegion.VISIBLE,
                         w.SnapshotOptions.NONE, None, cb, None), window.web.get_snapshot_finish)
        reader = app.Gdk.TextureDownloader.new(texture)
        reader.set_format(app.Gdk.MemoryFormat.R8G8B8A8)
        pixels, stride = reader.download_bytes()
        data = pixels.get_data()
        box, width, height = js("[box('#lid-hover-eye'),innerWidth,innerHeight]")
        xs = range(*(round(box[key]*texture.get_width()/width) for key in ('left','right')))
        ys = range(*(round(box[key]*texture.get_height()/height) for key in ('top','bottom')))
        samples = (y*stride + 4*x for y in ys for x in xs)
        cyan = sum(data[i+2]-data[i] > 120 and data[i+1] > 140 for i in samples)
        assert (0.025 < cyan / (len(xs)*len(ys)) < .3 if lit else cyan == 0), (lit, cyan)


def check_dots():
    def alphas():
        return js("""(()=>{
            const all=[...document.querySelectorAll('#matrix-dots circle')];
            const off=all.filter(e=>!e.hasAttribute('opacity')),on=all.filter(e=>e.hasAttribute('opacity'));
            const valid=off.every(e=>+getComputedStyle(e).fillOpacity===.06&&+getComputedStyle(e).opacity===1)
                 && on.every(e=>+getComputedStyle(e).fillOpacity===1&&+getComputedStyle(e).opacity>.06);
            return [off.length,on.length,valid];
        })()""")
    js("(click('nav [data-page=matrix]'),click('[data-mode=scroll]'),true)")
    wait(240)
    for i in range(5):
        off,on,valid=alphas()
        assert off+on==810 and off and on and valid,(off,on,valid)
        wait(60)
    js("click('nav [data-page=aura]')")
    wait(250)
    assert alphas()==[810,0,True]


def test():
    try:
        until('window.rogReady')
        for width, height in [(1460, 1060), (1120, 850)]:
            window.window.set_default_size(width, height)
            wait(180)
            until(aligned)
            check_keycaps()
            target = js("box('#lid-hover-bar').height")
            js("click('nav [data-page=matrix]')")
            until(f"""Math.abs(box('#lid-hover-bar').height-{target})<.1 &&
                box('#lid-hover-bar').top>box('#lid-vent').bottom && box('#lid-ring').width===0""")
            js("click('nav [data-page=aura]')")
        check_light_surfaces()
        until("box('#lid-foot').width===0 && box('#lid-ring').width>0")
        front = check_edges(True)
        js("click('[data-view=lid]')")
        back = check_edges(True)
        assert all(abs(a-b) < 1 for a, b in zip(front, back)), (front, back)
        # The light desk uses a separate reflection. Check real pixels
        # with all four sides enabled, then with the whole ring off.
        js("click('[data-appearance-choice=light]')")
        until("document.documentElement.dataset.theme==='light'")
        check_edges(True)
        js("select('off')")
        check_edges(False)
        js("click('[data-appearance-choice=dark]')")
        until("document.documentElement.dataset.theme==='dark'")
        js("select('wave')")
        until("new Set([...document.querySelectorAll('#lid-strip stop')].map(e=>e.getAttribute('stop-color'))).size>3")
        js("select('off')")
        check_edges(False)
        js("(select('static'),click('[data-action=sleep]'))")
        until("!q('[data-sleep-zone]') && q('#lid-ring-lit').getAttribute('opacity')==='0'")
        js("(click('#p-edit-zones'),click('[data-sleep-zone=bar]'))")
        until("q('#lid-ring-lit').getAttribute('opacity')==='0'")
        js("click('[data-sleep-zone=bar]')")
        until("+q('#lid-ring-lit').getAttribute('opacity')>0")
        js("(click('[data-source=battery]'),click('[data-action=auto]'))")
        check_edges(False)
        js("click('[data-view=deck]')")
        until("q('#lid').hidden && box('#deck svg').width>0")
        js("click('nav [data-page=aura]')")
        until(aligned)
        check_eye()
        check_dots()
        until(aligned)
        assert set(requests) <= {'status', 'list', 'stream_status', 'theme'}, requests
        passed.append(True)
        print('PASS matching plate bounds, fixed ring centre, four edges, sleep, battery and page exit')
    except Exception:
        traceback.print_exc()
    window.quit()
    return False


window.connect_after('activate', lambda *_: G.timeout_add(400, test))
if window.run([]) or not passed:
    raise SystemExit(1)
