# SPDX-License-Identifier: GPL-3.0-only
"""Test selection, rasterization, storage and reset without using the desktop."""
from io import BytesIO
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import time
import traceback
from unittest.mock import Mock, patch

from PIL import Image

folder = tempfile.TemporaryDirectory()
root = Path(folder.name)
# GLib caches the data home on first use, including during GTK startup.
os.environ['XDG_DATA_HOME'] = str(root/'data')
base = Path(__file__).resolve().parents[1] / 'src'
spec = importlib.util.spec_from_file_location('app', base/'app.py')
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
art = app.artwork
G = app.GLib
app.engine.STATE = root/'presets.json'
choice = app.indicator.appearance = art.Choice(root/'data')

def until(fn):
    end = time.monotonic()+6
    while not fn():
        assert time.monotonic() < end, fn
        loop = G.MainLoop()
        G.timeout_add(25, loop.quit)
        loop.run()

# Exercise the same GIO notification Shell uses to refresh a *running*
# Dock icon. Never create or replace an application launcher to do this.
assert G.get_user_data_dir() == str(root/'data')
apps = root/'data/applications'
apps.mkdir(parents=True, exist_ok=True)
launcher = apps/(art.NAME + '.desktop')
launcher.write_text('[Desktop Entry]\nType=Application\nName=Test\nExec=/usr/bin/false\nIcon=personal\n')
original = launcher.read_bytes()
monitor = app.Gio.AppInfoMonitor.get()
changes = []
handler = monitor.connect('changed', lambda *_: changes.append(True))

def change_icon(pixels):
    app.Gio.AppInfo.get_all()  # Re-arm GAppInfoMonitor after each change.
    changes.clear()
    previous = int(choice.theme.stat().st_mtime) if choice.theme.exists() else None
    choice.apply(pixels)
    until(lambda: changes and int(choice.theme.stat().st_mtime) != previous)
    assert launcher.read_bytes() == original and list(apps.iterdir()) == [launcher]

icon = root/'art.svg'
icon.write_text('<svg viewBox="0 0 50 50" xmlns="http://www.w3.org/2000/svg">'
                '<path fill="red" d="M1 1H49V49H1Z"/></svg>')
png = art.raster(icon)
assert Image.open(BytesIO(png)).size == (256, 256)
assert not choice.entry.exists()
for fmt in ('png', 'jpeg'):
    photo = root/('photo.'+fmt)
    Image.new('RGB', (30, 60), 'blue').save(photo)
    pix = Image.open(BytesIO(art.raster(photo)))
    assert pix.getbbox() == (64, 0, 192, 256)
    choice.apply(art.raster(photo))
    assert choice.entry.resolve() == choice.current()[0]

def legacy_choice():
    # Simulate a previous version's per-account file and link using test artwork.
    original = choice.entry.readlink()
    legacy = original.rename(original.with_name('lid-' + original.name))
    choice.entry.unlink()
    choice.entry.symlink_to(legacy)
    return legacy

change_icon(png)
assert choice.selection()['kind'] == 'custom'
old = legacy_choice()
assert choice.current() == (old, png)
assert choice.selection()['kind'] == 'custom' and choice.entry.readlink() == old
change_icon(png)
assert not old.exists() and choice.entry.readlink().name == old.name.removeprefix('lid-')
assert len(list(choice.folder.iterdir())) == 1
change_icon(None)
monitor.disconnect(handler)
assert not choice.entry.exists() and not list(choice.folder.iterdir())
for ext in ('.png', '.svg'):
    foreign = choice.entry.with_suffix(ext)
    foreign.write_bytes(b'personal')
    try:
        choice.apply(png)
    except art.Conflict:
        assert foreign.read_bytes() == b'personal'
    else:
        raise AssertionError('Overwriting an existing icon')
    foreign.unlink()
choice.entry.symlink_to(icon)
for raw in (png, None):
    try:
        choice.apply(raw)
    except art.Conflict:
        assert choice.entry.readlink() == icon
    else:
        raise AssertionError('Foreign link was modified')
choice.entry.unlink()
for bad in (b'broken', b'x'*(art.LIMIT+1), b'<svg xmlns="http://www.w3.org/2000/svg"><image/></svg>'):
    path = root/'broken.svg'
    path.write_bytes(bad)
    try:
        art.raster(path)
    except ValueError:
        pass
    else:
        raise AssertionError('Invalid artwork accepted')

class Demo(app.Lighting):
    def receive(self, manager, value):
        data = json.loads(value.to_string())
        if data['op'].startswith('icon_') or data['op']=='clock_offset':
            return super().receive(manager, value)
        self.respond(data['id'], dict(ok=True, resident=True, preview=False, presets=[],
                     unlocked=True, device=dict(aura=True, matrix=True, brightness=3)))

win = Demo(preview=True)
win.set_application_id('local.rog.Lighting.IconTest')
win.set_flags(app.Gio.ApplicationFlags.NON_UNIQUE)
app.PARK_DELAY_MS = 100
passed = []

def js(expr):
    result = []
    def done(web, reply, *_):
        try:
            result.append(web.evaluate_javascript_finish(reply).to_boolean())
        except Exception as exc:
            result.append(exc)
    win.web.evaluate_javascript('(()=>{const q=s=>document.querySelector(s);return !!('+expr+');})()',
                                -1,None,None,None,done,None)
    until(lambda: result)
    if isinstance(result[0], Exception):
        raise result[0]
    return result[0]

class Picker:
    selected = None
    calls = 0
    def open(self, window, cancel, callback):
        self.calls += 1
        callback(self, None)
    def open_finish(self, result):
        if not self.selected:
            raise G.Error.new_literal(app.Gtk.dialog_error_quark(),'dismiss',app.Gtk.DialogError.DISMISSED)
        return app.Gio.File.new_for_path(str(self.selected))
    def set_filters(self, filters):
        assert filters.get_n_items()==1

def test():
    try:
        win.tray = app.indicator
        win.preview = False
        win.owner = ":1.999"
        until(lambda: js('window.rogParkReady'))
        default = "q('.brand img').src.endsWith('/rog.svg')"
        custom = "q('.brand img').src.startsWith('data:image/png;base64,')"
        settings = "q('#settings').click(),q('#settings-icon').click(),q('#icon-pick')"
        assert js(default) and js(settings)
        assert js("q('#dialog').open && q('#settings-panel').hidden")
        assert js("q('#icon-reset').getAttribute('aria-pressed')==='true'")
        assert js("document.querySelectorAll('.app-icons button').length===2 && !q('#icon-lid')")
        # An old web view must not be able to set the bundled mark via IPC.
        stale = Mock()
        stale.is_string.return_value = True
        stale.to_string.return_value = json.dumps({'id':410,'op':'icon_lid'})
        with patch.object(win,'choose_icon') as pick, patch.object(win,'respond') as reply:
            win.receive(win.manager,stale)
            pick.assert_not_called()
            reply.assert_called_once()
            assert reply.call_args.args[0]==410 and reply.call_args.args[1]['ok'] is False
        assert not choice.entry.exists()
        assert js("q('#icon-reset span').textContent==='弯刃'")
        until(lambda: js("q('#icon-reset img').naturalWidth>0"))
        picker = Picker()
        with patch.object(app.Gtk.FileDialog, 'new', return_value=picker):
            def choose(file):
                picker.selected = file
                js("q('#icon-pick').click()")
                until(lambda: js("!q('#icon-pick').disabled"))
            choose(None)
            assert js(default+" && q('#dialog-error').hidden") and not choice.entry.exists()
            choose(root/'broken.svg')
            assert js(default+" && !q('#dialog-error').hidden")
            choose(icon)
            assert picker.calls==3 and choice.entry.read_bytes()==png
        assert js(custom+" && q('#icon-pick').getAttribute('aria-pressed')==='true'")
        assert js("q('.brand img').src===q('link[rel=icon]').href")
        icon.unlink()
        js("q('#close').click()")
        until(lambda: js("window.rogParkState?.()"))
        win._minimize(True)
        until(lambda: win.web is None)
        old = legacy_choice()
        win._minimize(False)
        until(lambda: js('window.rogParkReady'))
        assert js(custom) and js(settings)
        assert js("q('#icon-pick').getAttribute('aria-pressed')==='true'")
        assert choice.current() == (old, png)
        js("q('#icon-reset').click()")
        until(lambda: js(default))
        assert not old.exists() and not choice.entry.exists() and choice.selection()==dict(icon='',kind='default')
        passed.append(True)
    except Exception:
        traceback.print_exc()
    finally:
        win.tray = None
        win.quit()
    return False

win.connect_after('activate', lambda *_: G.timeout_add(350,test))
if win.run([]) or not passed:
    raise SystemExit(1)
print('PASS account icon selection, cancellation, normalizing, Dock notification, cache eviction and reset')
