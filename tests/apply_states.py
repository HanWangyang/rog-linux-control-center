"""Exercise blocked, retry, recovered and ready buttons with a fake IPC endpoint."""
import importlib.util
import json
from pathlib import Path
import sys
import time
import traceback

base = Path(__file__).resolve().parents[1] / 'src'
spec = importlib.util.spec_from_file_location("app", base / "app.py")
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
G = app.GLib


def denied(*args, **kwargs):
    raise AssertionError("No hardware or system prompts during this test")


app.subprocess.Popen = app.bridge.status = denied
device = dict(aura=True, matrix=True, brightness=3, brightnessWritable=False)
requests = []


class Demo(app.Lighting):
    def receive(self, manager, value):
        msg = json.loads(value.to_string())
        requests.append(msg["op"])
        ok = requests.count("connect") > 1
        if msg["op"] == "connect" and not ok:
            self.respond(msg["id"], dict(ok=False, unlocked=False, error="认证已取消。"))
        else:
            self.respond(msg["id"], dict(ok=True, preview=False, device=device,
                                         presets=[], unlocked=ok, running={}))


window = Demo()
window.set_application_id("local.rog.Lighting.ApplyStates")
window.set_flags(app.Gio.ApplicationFlags.NON_UNIQUE)
passed = []


def check(expr):
    """Wait for any pending GTK/WebKit round trip before testing a state."""
    answer = []
    def done(web, result, *_):
        try:
            answer.append(web.evaluate_javascript_finish(result).to_boolean())
        except Exception as err:
            answer.append(err)
    source = """(()=>{const q=s=>document.querySelector(s),click=s=>q(s).click(),
        apply=q('#apply'), label=apply.innerText, note=q('#explain').innerText,
        recheck=q('#recheck');return (""" + expr + ")})()"
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        window.web.evaluate_javascript(source, -1, None, None, None, done, None)
        while not answer and time.monotonic() < deadline:
            G.MainContext.default().iteration(True)
        if not answer:
            break
        result = answer.pop()
        if isinstance(result, Exception):
            raise result
        if result:
            return
    raise AssertionError(expr)


def test():
    try:
        check("window.rogReady && !apply.disabled && label.includes('应用灯效')")
        assert requests==['status','list'],requests
        check("(apply.click(),click('#dialog-actions .primary'),true)")
        check("note.includes('取消') && !apply.disabled")
        check("(apply.click(),click('#dialog-actions .primary'),true)")
        check("apply.disabled && label.includes('无法应用') && note.includes('写入权限') && !recheck.hidden")
        check("getComputedStyle(apply).cursor==='not-allowed' && apply.getAttribute('aria-describedby')==='explain'")
        check("(apply.click(), !q('#dialog').open && !q('#save').disabled)")
        device.update(brightnessWritable=True, brightness=None)
        check("(recheck.click(),true)")
        check("note.includes('背光亮度') && !recheck.hidden && !recheck.disabled && apply.disabled")
        check("(click('[data-page=matrix]'),true)")
        check("!apply.disabled && recheck.hidden && label.includes('应用灯效')")
        check("(click('[data-page=aura]'),true)")
        check("apply.disabled && note.includes('背光亮度')")
        device.update(brightness=0)
        check("(recheck.click(),true)")
        check("!apply.disabled && recheck.hidden && label.includes('应用灯效')")
        check("(apply.click(),q('#dialog').open && q('#dialog-title').innerText.includes('确认应用'))")
        check("(click('#close'),click('[data-mode=static]'),q('#hex').value='#Z',q('#hex').dispatchEvent(new Event('input')),true)")
        check("apply.disabled && note.includes('颜色') && recheck.hidden && q('#save').disabled")
        device.update(matrix=False)
        check("(click('[data-page=matrix]'),true)")
        check("apply.disabled && note.includes('点阵控制器') && !recheck.hidden")
        assert requests.count("connect")==2 and 'unlock' not in requests and "apply" not in requests
        passed.append(True)
        print("PASS auth retry, blocked RGB, independent matrix, zero brightness, confirmation and input validation")
    except Exception:
        traceback.print_exc()
    window.quit()
    return False


window.connect_after("activate", lambda *_: G.timeout_add(300, test))
result = window.run([])
if not passed or result:
    sys.exit(1)
