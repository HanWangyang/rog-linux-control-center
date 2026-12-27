"""GTK + WebKit test of the resident app's UI. Fake IPC, no file or device I/O."""
import importlib.util
import json
from pathlib import Path
import time
import traceback


base = Path(__file__).resolve().parents[1] / 'src'
spec = importlib.util.spec_from_file_location('app', base/'app.py')
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
G = app.GLib
calls = []


class Demo(app.Lighting):
    fake_resident = False
    previous = False

    def receive(self, manager, raw):
        data = json.loads(raw.to_string())
        if data['op']=='clock_offset':
            # Offset calculation is local to the GTK window, never tray IPC.
            assert not self.tray
            return super().receive(manager,raw)
        calls.append(data['op'])
        reply = dict(ok=True, resident=self.fake_resident, preview=not self.fake_resident,
                     device=dict(aura=True, matrix=True, brightness=3, autoAccess=True),
                     unlocked=self.fake_resident, mode='login', registered=True, presets=[])
        if self.fake_resident:
            # Already playing a real-time stream: the UI should poll until hidden.
            clock = dict(target='matrix', mode='clock', brightness=2, seconds=True,
                         layout='diagonal')
            rgb = dict(target='aura', mode='wave', brightness=3, direction='up', speed=3, color='#FF3855')
            reply.update(activeEffects=dict(aura=rgb,matrix=dict(target='matrix', mode='live', brightness=2)),
                         running=dict(matrix='live'), live=dict(active=True, frame=clock, updates=0))
        if data['op']=='backup_status':
            reply.update(previous=self.previous)
        if data['op'] in ('backup_import', 'backup_undo'):
            reply.update(summary=dict(count=12,pinned=2,existing=1,mode='tray',language='zh-CN',
                                      ac='auto',battery='sleep'))
        if data['op']=='backup_commit':
            self.previous=True
            reply.update(language='zh-CN')
        if data['op']=='backup_export':
            reply.update(cancelled=True)
        self.respond(data['id'], reply)


window = Demo(preview=True)
window.set_application_id('local.rog.Lighting.ResidentUiTest')
window.set_flags(app.Gio.ApplicationFlags.NON_UNIQUE)
passed = []


def wait(ms):
    loop = G.MainLoop()
    G.timeout_add(ms, loop.quit)
    loop.run()


def check(code):
    results = []

    def done(web, raw, *_):
        results.append(web.evaluate_javascript_finish(raw).to_boolean())

    source = """(()=>{const q=s=>document.querySelector(s), click=s=>q(s).click();
       return (""" + code + ")})()"
    limit = time.monotonic() + 4
    while time.monotonic() < limit:
        window.web.evaluate_javascript(source, -1, None, None, None, done, None)
        while not results and time.monotonic() < limit:
            G.MainContext.default().iteration(True)
        if results and results.pop():
            return
        wait(40)
    raise AssertionError(code)


def test():
    try:
        check("window.rogReady && q('#model').textContent==='仅预览'")
        check("""[...document.querySelectorAll('#modes .effect .art path')].length===12 &&
                 !q('#modes [d="undefined"]')""")
        check("""(() => {
            click('[data-page=matrix]');
            const snapshot=()=>JSON.stringify(['#visual','#modes','#controls','footer'].map(s=>{
                const b=q(s).getBoundingClientRect(); return [b.y,b.height];
            }));
            const first=snapshot();
            const choices=[...document.querySelectorAll('#modes [data-mode]'),q('#matrix-off'),q('#playlist-mode')];
            const ok=choices.length===10 && choices.every(b=>{
                const mode=b.dataset.mode;
                click('[data-mode="'+mode+'"]');
                return (mode==='playlist'?q('.queue-row')&&q('#queue-add'):q('#controls').dataset.mode===mode) && snapshot()===first &&
                    !q('#modes [d="undefined"]');
            });
            click('[data-page=aura]');
            return ok;
        })()""")
        check("(click('#save'),q('#preset-name').value='仅预览',click('#dialog-actions .primary'),true)")
        check("!q('dialog[open]') && q('.count').textContent==='1'")
        check("(click('#library'),q('.preset strong').textContent==='仅预览')")
        assert set(calls) == {'status'}, calls
        window.fake_resident = True
        window.web.reload()
        check("window.rogReady && q('#unlock').classList.contains('ready')")
        check("(click('#settings'),click('#startup'), true)")
        check("q('#restore-note')?.textContent.includes('登录后在后台恢复')")
        check("(click('.startup-option [value=recover]'),q('#restore-summary').hidden)")
        check("q('#restore-note').textContent.includes('合盖动作')")
        check("(click('#close'),click('#settings'),click('#settings-backup'),true)")
        check("q('[data-backup=import]') && !q('[data-backup=undo]') && q('#settings-panel').hidden")
        check("(click('[data-backup=export]'),true)")
        check("!q('[data-backup=import]').disabled && q('#dialog').open")
        check("(click('[data-backup=import]'),true)")
        check("q('.backup-summary')?.textContent.includes('1 → 12') && q('.backup-summary').textContent.includes('仅启动托盘')")
        check("(click('#dialog-actions .secondary'),true)")
        check("!!q('[data-backup=import]')")
        assert 'backup_commit' not in calls and 'backup_cancel' in calls
        check("(click('[data-backup=import]'),true)")
        check("q('.backup-summary') && q('#dialog-actions .primary').offsetWidth")
        check("(click('#dialog-actions .primary'),true)")
        check("!q('#dialog').open && q('#notice').textContent.includes('已恢复')")
        check("(click('#settings'),click('#settings-backup'),true)")
        check("!!q('[data-backup=undo]')")
        check("(click('[data-backup=undo]'),true)")
        check("q('.backup-summary') && q('#dialog-title').textContent.includes('撤回')")
        check("(click('#close'),click('[data-page=aura]'),true)")
        assert calls.count('backup_commit') == 1
        check("!q('[data-pending]')&&q('[data-dir=up]').getAttribute('aria-pressed')==='true'")
        check("(click('[data-zone=bar]'),click('[data-mode=static]'),click('[data-page=matrix]'),true)")
        wait(200)  # Let the tray reply to both status requests.
        check("q('#bar-caption small').textContent==='待应用'&&q('#eye-caption small').textContent==='本次已应用'")
        check("(click('#goto-bar'),click('#revert-rgb'),true)")
        check("q('#revert-rgb').hidden&&!q('.zone[data-pending]')&&q('[data-dir=up]').getAttribute('aria-pressed')==='true'")
        check("(click('[data-page=matrix]'),true)")
        check("q('#controls').dataset.mode==='live' && q('#explain').textContent.includes('托盘')")
        check("""(window.queued=0,window.raf=requestAnimationFrame,
                 window.requestAnimationFrame=f=>{queued++;return raf(f)},
                 q('#pause').title==='继续预览'&&click('#pause'),true)""")
        wait(1150)
        check("queued>0")
        assert 'stream_status' in calls, calls
        check("(rogVisibility(false), window.stopped=queued, true)")
        before = calls.copy()
        wait(1100)
        check("stopped===queued")
        assert calls == before, calls
        check("(rogVisibility(true),true)")
        check("queued>stopped")
        wait(1000)
        assert 'stream_status' in calls[len(before):], calls
        assert set(calls) == {'status', 'list', 'startup', 'stream_status', 'backup_status', 'backup_export',
                              'backup_import', 'backup_commit', 'backup_undo', 'backup_cancel'}, calls
        print('PASS local preview preset, resident state, no frame or IPC while hidden, resume')
        passed.append(True)
    except Exception:
        traceback.print_exc()
    window.quit()
    return False


window.connect_after('activate', lambda *_: G.timeout_add(250, test))
if window.run([]) or not passed:
    raise SystemExit(1)
