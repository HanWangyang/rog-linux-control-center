# SPDX-License-Identifier: GPL-3.0-only
"""Check desktop appearance and the native preference without a real tray or a device."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import time
import traceback
from unittest.mock import Mock, patch

base = Path(__file__).resolve().parents[1] / 'src'
spec = importlib.util.spec_from_file_location('app', base/'app.py')
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
G = app.GLib
folder = tempfile.TemporaryDirectory()
root = Path(folder.name)
app.engine.STATE = root/'presets.json'
path = root/'theme'
for value in (b'bad', b'LIGHT', b'light' + b' '*17, b'\xff'):
    path.write_bytes(value)
    assert app.read_theme(root) == 'dark'
path.unlink()

# On GNOME "Standard" has no explicit preference. In that case follow Yaru.
desktop = {'color-scheme': 'default', 'gtk-theme': 'Yaru-prussiangreen'}
settings = Mock()
settings.get_string.side_effect = desktop.get
changed = Mock()
with patch.dict(os.environ, XDG_CURRENT_DESKTOP='ubuntu:GNOME'), \
        patch.object(app.Gio.Settings, 'new_full', return_value=settings):
    fallback = app.DesktopScheme(None, changed)
    if fallback.gnome:  # The schemas are optional outside GNOME.
        assert not fallback.dark
        desktop['gtk-theme'] += '-dark'
        fallback.refresh()
        assert fallback.dark
        desktop['color-scheme'] = 'prefer-light'
        fallback.refresh()
        assert not fallback.dark and changed.call_count == 2
    fallback.close()

# A synthetic portal avoids touching the actual user's session or color scheme.
portal = Mock()
portal.signal_subscribe.return_value = 17
portal.call_sync.return_value = G.Variant('(v)', (G.Variant('v', G.Variant('u', 2)),))
scheme = app.DesktopScheme
app.DesktopScheme = lambda _bus, changed: scheme(portal, changed)


def signal(value, key='color-scheme'):
    args = G.Variant('(ssv)', (scheme.APPEARANCE, key, G.Variant('u', value)))
    portal.signal_subscribe.call_args.args[6](portal, None, None, None, None, args)


class Demo(app.Lighting):
    def receive(self, manager, raw):
        msg = json.loads(raw.to_string())
        if msg['op'] in ('toggle_dark', 'apply', 'apply_parts', 'apply_combo', 'power_save'):
            writes.append(msg['op'])
        if msg['op'] in ('theme', 'clock_offset'):
            return super().receive(manager, raw)
        self.respond(msg['id'], dict(ok=True, resident=True, preview=False, presets=[],
                     unlocked=True, device=dict(aura=True, matrix=True, brightness=3)))

    def respond(self, num, reply):
        if num == 90000:
            replies.append(reply)
        super().respond(num, reply)


app.PARK_DELAY_MS = 100
win = Demo(preview=True)
win.set_application_id('local.rog.Lighting.ThemeTest')
win.set_flags(app.Gio.ApplicationFlags.NON_UNIQUE)
replies = []
writes = []
passed = []


def until(fn):
    end = time.monotonic() + 6
    while not fn():
        assert time.monotonic() < end, fn
        loop = G.MainLoop()
        G.timeout_add(15, loop.quit)
        loop.run()


def js(text):
    values = []
    def done(web, raw, *_):
        values.append(web.evaluate_javascript_finish(raw).to_boolean())
    win.web.evaluate_javascript('!!(' + text + ')', -1, None, None, None, done)
    until(lambda: values)
    return values[0]


def send(theme, **extra):
    data = json.dumps(dict(id=90000, op='theme', theme=theme, **extra))
    js('window.webkit.messageHandlers.rog.postMessage(' + json.dumps(data) + ')')
    until(lambda: replies)
    return replies.pop()['ok']


def light():
    return win.window.has_css_class('rog-light')


def check(mode, effective):
    until(lambda: js(f"""document.documentElement.dataset.appearance==='{mode}'
        && document.documentElement.dataset.theme==='{effective}'
        && document.querySelector('#theme-options [data-appearance-choice={mode}][aria-pressed=true]')"""))
    assert light() == (effective == 'light')


def choose(mode, effective):
    js(f"document.querySelector('#theme-options [data-appearance-choice={mode}]').click()")
    check(mode, effective)


def test():
    try:
        until(lambda: js('window.rogParkReady'))
        assert js("window.rogInitialTheme==='dark' && window.rogSystemDark===false")
        check('dark', 'dark')
        js("document.querySelector('#settings').click()")
        choose('light', 'light')
        assert js("""(() => {
            const style=s=>getComputedStyle(document.querySelector(s));
            return style('#editor').colorScheme==='light' && style('#stage').colorScheme==='light'
                && style('#stage').backgroundImage.includes('radial-gradient')
                && style('#deck .daylight').display!=='none'
                && style('#deck .reflection').mixBlendMode==='normal'
                && style('#deck .reflection').fill.includes('desk')
                && style('#lid-lit .reflection').fill.includes('lid-desk')
                && style('#lid-ring-lit .reflection').fill.includes('lid-desk')
                && document.querySelectorAll('#lid-desk stop').length===16
                && document.querySelectorAll('#theme-options [aria-pressed=true]').length===1
                && document.querySelector('#theme-options').closest('#settings-panel')
                && !document.querySelector('#dark').closest('#settings-panel');
        })()""")
        assert not path.exists()  # preview
        win.preview = False
        choose('system', 'light')
        assert path.read_bytes() == b'system\n' and path.stat().st_mode & 0o777 == 0o600
        assert not send('blue') and not send({}) and not send('dark', path='other')
        with patch.object(app.startup, '_write', side_effect=OSError()):
            assert not send('dark')
        assert light() and app.read_theme(root) == 'system'
        signal(1, 'accent-color')
        assert light()
        signal(1)
        check('system', 'dark')
        choose('light', 'light')
        assert app.read_theme(root) == 'light'
        signal(2)
        signal(1)
        check('light', 'light')
        js("document.querySelector('#settings').click()")
        win.tray, win.owner = object(), ':fake'
        until(lambda: js('window.rogParkState?.()'))
        win._minimize(True)
        until(lambda: win.web is None)
        signal(2)
        assert win.web is None
        win._minimize(False)
        until(lambda: js('window.rogParkReady'))
        assert js("window.rogInitialTheme==='light' && window.rogSystemDark===false")
        check('light', 'light')
        signal(1)
        check('light', 'light')
        js("document.querySelector('#settings').click()")
        choose('system', 'dark')
        signal(2)
        check('system', 'light')
        # A stopped clock must change its backing immediately without a new frame.
        js("""(() => {
            const click=s=>document.querySelector(s).click();
            click('#settings');click('nav [data-page=matrix]');
            click('#modes [data-mode=clock]');click('#pause');click('#settings');
        })()""")
        board = "getComputedStyle(document.querySelector('#map')).backgroundImage.includes('svg')"
        until(lambda: js(board))
        choose('dark', 'dark')
        assert not js(board)
        assert js("getComputedStyle(document.querySelector('#deck .daylight')).display==='none'")
        assert app.read_theme(root) == 'dark'
        assert not writes, writes
        passed.append(True)
    except Exception:
        traceback.print_exc()
    finally:
        win.tray = None
        win.quit()
    return False


win.connect_after('activate', lambda *_: G.timeout_add(300, test))
assert win.run([]) == 0 and passed
portal.signal_unsubscribe.assert_called_once_with(17)
portal.call_sync.assert_called_once()
