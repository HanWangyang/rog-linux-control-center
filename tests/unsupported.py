"""Fail closed before tray startup, device IO and lid handling on other boards."""
import importlib.util
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import traceback
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]/'src'
spec=importlib.util.spec_from_file_location('app',ROOT/'app.py')
app=importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
G=app.GLib
check=app.startup.host_issue

with patch.object(os,'uname',return_value=SimpleNamespace(machine='x86_64')):
    for model,issue in [('G835LW\n',''),('G835LX','unsupported'),('','unknown'),('G835LW-2','unsupported')]:
        with patch.object(Path,'read_text',return_value=model):
            assert check()==issue
    with patch.object(Path,'read_text',side_effect=PermissionError):
        assert check()=='unknown'
with patch.object(os,'uname',return_value=SimpleNamespace(machine='aarch64')):
    assert check()=='unsupported'

def forbidden(*args,**kwargs):
    raise AssertionError('No tray, device, desktop policy or account changes expected')

for issue in ('unsupported','unknown'):
    with patch.object(app.startup,'host_issue',return_value=issue), \
         patch.object(sys,'argv',['startup.py','--login']), \
         patch.object(app.startup.Preferences,'registered',forbidden), patch.object(os,'execv',forbidden):
        assert app.startup.main()==0
    with patch.object(app.indicator.runpy,'run_path',return_value={'host_issue':lambda:issue}), \
         patch.object(app.indicator,'Tray',forbidden), patch.object(sys,'argv',['tray.py','--login']):
        assert app.indicator.main()==0
with patch.object(app.startup,'host_issue',return_value=''):
    assert not app.desktop().preview
    assert app.desktop(preview=True).preview

app.indicator.ensure=app.bridge.status=app.DeviceSession.request=app.startup._write=forbidden
app.access.available=app.access.account_supported=lambda:False
app.subprocess.Popen=forbidden
app.startup.host_issue=lambda:'unsupported'
window=app.desktop()
assert window.preview and window.tray is None and window.session.prefs is None
window.set_application_id('local.rog.Lighting.UnsupportedTest')
window.set_flags(app.Gio.ApplicationFlags.NON_UNIQUE)
result=[]

def js(expr):
    done=[]
    def cb(web,res,*_):
        try:
            done.append(web.evaluate_javascript_finish(res).to_boolean())
        except Exception as exc:
            done.append(exc)
    window.web.evaluate_javascript("(()=>{const q=s=>document.querySelector(s);return ("+expr+");})()",-1,None,None,None,cb,None)
    while not done:
        G.MainContext.default().iteration(True)
    if isinstance(done[0],Exception):
        raise done[0]
    return done[0]

def test():
    try:
        if not js('!!window.rogReady'):
            return True
        assert js("q('#model').textContent==='仅预览' && q('#unlock').hidden && q('#dark').hidden")
        assert js("q('#device').title.includes('暂未适配') && q('#apply').title.includes('暂未适配')")
        assert js("(q('#device').click(), q('.host-note').textContent.includes('仅开放预览') && !q('#grant-settings'))")
        assert js("(q('#dialog').close(),q('[data-page=power]').click(),q('#p-save').disabled)")
        assert not window.owner and not window.tray
        result.append(True)
    except Exception:
        traceback.print_exc()
    window.quit()
    return False

window.connect_after('activate',lambda *_:G.timeout_add(200,test))
G.timeout_add_seconds(15,window.quit)
if window.run([]) or not result:
    raise SystemExit(1)
print('PASS unsupported device preview and denied login/lighting/power')
