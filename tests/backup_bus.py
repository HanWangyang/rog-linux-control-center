"""Exercise the tray's large settings transfer on a private bus, without hardware."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time


HERE = Path(__file__).resolve()
PYTHON = ['/usr/bin/python3', '-I', '-B']
if __name__ != '__main__':
    raise ImportError('Run as a standalone test')

if len(sys.argv) == 1:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in ('tray.py', 'resident.py', 'backup.py', 'power.py', 'engine.py',
                     'startup.py', 'bridge.py', 'dials.py', 'rog.svg', 'app_icon.py'):
            shutil.copy(HERE.parents[1]/'src'/name, root)
        with (root/'startup.py').open('a') as stub:
            stub.write('\ndef host_issue(): return ""\n')
        shutil.copy(HERE, root/'test.py')
        (root/'access.py').write_text("""
from pathlib import Path
def account_supported(): return False
def remembered(): return False
def available(): return True
def command(*args, **kwargs):
    Path(__file__).with_name('attempt').touch()
    raise AssertionError('Unexpected hardware connection')
grant_command = command
""")
        with (root/'bridge.py').open('a') as file:
            file.write('\ndef status(): return dict(aura=True, matrix=True, brightness=3)\n')
        env = dict(PATH='/usr/bin:/bin', LANG='C.UTF-8', HOME=tmp, XDG_RUNTIME_DIR=tmp,
                   DBUS_SYSTEM_BUS_ADDRESS='unix:path='+tmp+'/absent',
                   XDG_CONFIG_HOME=str(root/'config'))
        result = subprocess.run(['/usr/bin/dbus-run-session', '--', *PYTHON,
                                 str(root/'test.py'), '--private'], env=env, timeout=20)
        sys.exit(result.returncode)


root = HERE.parent
if (sys.argv[1:] != ['--private'] or root != Path.home() or HERE.name != 'test.py'
        or not os.getenv('DBUS_SESSION_BUS_ADDRESS') or not (root/'access.py').is_file()):
    sys.exit(2)

from gi.repository import Gio, GLib


def load(name):
    spec = importlib.util.spec_from_file_location(name, root/(name+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tray, resident, backup = load('tray'), load('resident'), load('backup')
engine = resident.engine
settings = backup.Settings(engine, resident.power)
assert settings.root.parent == root/'config'
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
DBUS = 'org.freedesktop.DBus'


def bus_call(c, method, signature, *args):
    return c.call_sync(DBUS, '/org/freedesktop/DBus', DBUS, method,
                       GLib.Variant(signature, args), None, Gio.DBusCallFlags.NO_AUTO_START,
                       1500, None).unpack()[0]


def tray_call(c, method, signature, *args):
    result = c.call_sync(tray.BUS, tray.PATH, tray.CONTROL, method,
                         GLib.Variant(signature, args), GLib.VariantType.new('(s)'),
                         Gio.DBusCallFlags.NO_AUTO_START, 3000, None)
    return json.loads(result.unpack()[0])


def restore(c, payload, revision):
    return tray_call(c, 'RestoreSettings', '(ss)', payload, revision)


def denied(c, transfer):
    try:
        restore(c, *transfer)
    except GLib.Error as exc:
        error = Gio.DBusError.get_remote_error(exc)
        assert error in (tray.CONTROL+'.Denied', DBUS+'.Error.AccessDenied'), exc
    else:
        raise AssertionError('A peer without the window name reached the restore handler')


def current():
    return settings.current(settings.snapshot()[0])


def check():
    # 48 drawings exceed the normal 64 KiB request limit, without any single
    # preset exceeding the device limit. Exercise the real picker serialization.
    rows = [dict(id=f'{i:032x}', name=f'图案 {i}', pinned=i<4,
                 config=dict(target='matrix', mode='custom', brightness=2, pixels=f'{i:02x}'*810))
            for i in range(engine.MAX_PRESETS)]
    engine.save_presets(rows)
    settings.prefs.configure('tray')
    (settings.root/'language').write_text('ja\n')
    archive = root/'export.json'
    settings.export(archive)
    expected = current()
    engine.save_presets([])
    settings.prefs.configure('off')
    (settings.root/'language').write_text('en\n')
    before = current()
    summary, transfer = settings.inspect(archive)
    payload, revision = transfer
    assert summary['count'] == len(rows) and summary['pinned'] == 4
    assert engine.startup.MAX_CONFIG_BYTES < len(payload.encode()) < backup.MAX_BYTES

    deadline = time.monotonic() + 4
    while not bus_call(bus, 'NameHasOwner', '(s)', tray.BUS):
        if time.monotonic() >= deadline:
            raise AssertionError('Tray failed to start')
        time.sleep(.025)
    assert bus_call(bus, 'GetConnectionUnixProcessID', '(s)', tray.BUS) == proc.pid
    denied(bus, transfer)
    flags = Gio.DBusConnectionFlags
    window = Gio.DBusConnection.new_for_address_sync(os.environ['DBUS_SESSION_BUS_ADDRESS'],
             flags.AUTHENTICATION_CLIENT | flags.MESSAGE_BUS_CONNECTION, None, None)
    try:
        assert bus_call(window, 'RequestName', '(su)', tray.WINDOW, 4) == 1
        denied(bus, transfer)
        assert current() == before and not settings.previous.exists()
        # Only the dedicated path can accept a large payload. The ordinary
        # message limit and the backup's own bounds are still enforced.
        for call in [('Request','(s)',payload),
                     ('RestoreSettings','(ss)',payload,'short'),
                     ('RestoreSettings','(ss)',' ' * (backup.MAX_BYTES+1),revision)]:
            try:
                tray_call(window,*call)
            except GLib.Error as exc:
                assert Gio.DBusError.get_remote_error(exc) == tray.CONTROL+'.Error', exc
            else:
                raise AssertionError('Oversized request or invalid revision reached the worker')
        # Validate again on the trusted worker, even if the picker was bypassed.
        bad = json.dumps(dict(json.loads(payload), command='invalid'))
        assert not restore(window, bad, revision)['ok']
        assert current() == before and not settings.previous.exists()
        result = restore(window, *transfer)
        assert result['ok'] and current() == expected, result
        assert settings.prefs.registered()
        assert settings.previous.stat().st_mode & 0o077 == 0
        info = tray_call(window, 'Request', '(s)', '{"op":"startup"}')
        assert info['mode'] == 'tray' and info['registered']
        assert restore(window, *transfer)['code'] == 'changed'
        summary, undo = settings.inspect(settings.previous)
        assert summary['count'] == 0 and summary['existing'] == len(rows)
        denied(bus, undo)
        assert current() == expected
        result = restore(window, *undo)
        assert result['ok'] and current() == before, result
        assert not settings.prefs.entry.exists()
        # Restoring the prior state also preserves an undo of that action.
        assert settings.inspect(settings.previous)[1][0] == payload
        assert bus_call(window, 'ReleaseName', '(s)', tray.WINDOW) == 1
        denied(window, settings.inspect(archive)[1])
        assert current() == before
        assert not (root/'attempt').exists()
    finally:
        window.close_sync(None)


proc = subprocess.Popen([*PYTHON, str(root/'tray.py')])
try:
    check()
    proc.terminate()
    assert proc.wait(timeout=2) == 0
finally:
    if proc.poll() is None:
        proc.kill()
        proc.wait(timeout=1)
print('PASS private tray restore, large settings, window ownership, validation, stale revision and undo')
