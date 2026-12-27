"""Exercise the resident controller across window lifetimes on a private bus."""
from contextlib import contextmanager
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

if sys.argv[1:2] == ['child']:
    # tests/session.py assigns descriptor 10 to its fake RGB device.
    import runpy
    assert Path(sys.argv[2]) == Path.home()/'hid' and (Path.home()/'harness.py').is_file()
    with (Path.home()/'sleep-reports').open('ab') as reports:
        os.dup2(reports.fileno(), 10)
        runpy.run_path(str(HERE.with_name('session.py')), run_name='__main__')
    sys.exit(0)

if len(sys.argv) == 1:
    # Only the private copy has an access module pointing to the fake transport.
    # The desktop bus, user profile, display and session manager are not inherited.
    src = HERE.parents[1] / 'src'
    with tempfile.TemporaryDirectory(dir=src.parents[1]) as tmp:
        root = Path(tmp)
        for script in ('tray.py', 'resident.py', 'power.py', 'engine.py', 'startup.py', 'bridge.py', 'dials.py', 'rog.svg', 'app_icon.py'):
            shutil.copy(src/script, root)
        with (root/'startup.py').open('a') as stub:
            stub.write('\ndef host_issue(): return ""\n')
        shutil.copy(HERE, root/'harness.py')
        with (root/'bridge.py').open('a') as file:
            file.write('\ndef status(): return dict(aura=True, matrix=True, brightness=3)\n')
        (root/'access.py').write_text(f"""from pathlib import Path
BASE = Path(__file__).resolve().parent
def account_supported(): return False
def remembered(): return False
def available():
    return not (BASE/'disabled').exists()
def command(automatic):
    assert automatic and available()
    with (BASE/'starts').open('a') as log:
        print('start', file=log)
    return {PYTHON!r} + ['-S', {str(HERE)!r}, 'child', str(BASE/'hid')]
""")
        env = dict(PATH='/usr/bin:/bin', LANG='C.UTF-8', HOME=tmp, XDG_RUNTIME_DIR=tmp,
                   DBUS_SYSTEM_BUS_ADDRESS='unix:path='+tmp+'/no-system-bus',
                   XDG_CONFIG_HOME=str(root/'config'))
        result = subprocess.run(['/usr/bin/dbus-run-session', '--', *PYTHON,
                                 str(root/'harness.py'), '--private'], env=env, timeout=17)
        sys.exit(result.returncode)

root = HERE.parent
if (sys.argv[1:] != ['--private'] or root != Path.home()
        or not os.getenv('DBUS_SESSION_BUS_ADDRESS') or not (root/'access.py').is_file()):
    sys.exit(2)

from gi.repository import Gio, GLib
spec = importlib.util.spec_from_file_location('tray', root/'tray.py')
tray = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tray)
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
GUI = 'local.rog.Lighting'
DBUS = 'org.freedesktop.DBus'
HID = root/'hid'
REPORTS = root/'sleep-reports'


def dbus(c, method, signature, *args):
    return c.call_sync(DBUS, '/org/freedesktop/DBus', DBUS, method,
                       GLib.Variant(signature, args), None, Gio.DBusCallFlags.NO_AUTO_START,
                       1000, None).unpack()[0]


def wait(check):
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(.025)
    raise AssertionError('Resident controller did not reach the expected state')


@contextmanager
def resident(*args):
    proc = subprocess.Popen([*PYTHON, str(root/'tray.py'), *args])
    try:
        wait(lambda: dbus(bus, 'NameHasOwner', '(s)', tray.BUS))
        assert dbus(bus, 'GetConnectionUnixProcessID', '(s)', tray.BUS) == proc.pid
        yield
        # The headless controller should never map the rendering stack.
        maps = Path(f'/proc/{proc.pid}/maps').read_text().lower()
        assert 'libwebkit' not in maps and 'libgtk-' not in maps
        proc.terminate()
        assert proc.wait(timeout=2) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=1)


@contextmanager
def window():
    # Give each simulated GTK instance its own connection and unique name.
    flags = Gio.DBusConnectionFlags
    c = Gio.DBusConnection.new_for_address_sync(os.environ['DBUS_SESSION_BUS_ADDRESS'],
            flags.AUTHENTICATION_CLIENT | flags.MESSAGE_BUS_CONNECTION, None, None)
    try:
        assert dbus(c, 'RequestName', '(su)', GUI, 4) == 1
        yield c
    finally:
        c.close_sync(None)
    wait(lambda: not dbus(bus, 'NameHasOwner', '(s)', GUI))


def request(c, op, **fields):
    payload = json.dumps(dict(op=op, **fields))
    result = c.call_sync(tray.BUS, tray.PATH, tray.CONTROL, 'Request',
                         GLib.Variant('(s)', (payload,)), GLib.VariantType.new('(s)'),
                         Gio.DBusCallFlags.NO_AUTO_START, 2000, None)
    return json.loads(result.unpack()[0])


def denied(op):
    try:
        reply = request(bus, op)
    except GLib.Error as exc:
        error = Gio.DBusError.get_remote_error(exc)
        assert error in (tray.CONTROL + '.Denied', DBUS + '.Error.AccessDenied'), exc
    else:
        assert reply.get('ok') is False and reply.get('error'), reply


def check_sleep_guards(fields):
    # No real logind sleep signals or helper failures are needed on the private bus.
    from unittest.mock import Mock
    spec = importlib.util.spec_from_file_location('resident', root/'resident.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    ctrl = object.__new__(mod.Controller)
    ctrl.power = Mock(active=None, locking=None, sleeping=False, restore_pending=False, timers={})
    ctrl.session = device = mod.engine.DeviceSession()
    device.ready = Mock(return_value=True)
    device._send = Mock(return_value=dict(ok=False, error='private detail'))
    device._close = Mock()
    raw = json.dumps(dict(op='sleep_rgb', **fields))
    for key in ('active', 'locking', 'sleeping', 'restore_pending'):
        setattr(ctrl.power, key, True)
        assert ctrl.handle(raw)['code'] == 'busy'
        setattr(ctrl.power, key, False)
    ctrl.power.timers['suspend'] = (1,None)
    assert ctrl.handle(raw)['code'] == 'busy'
    ctrl.power.timers.clear()
    assert ctrl.handle(raw)['code'] == 'not_ready'  # Helper lacks an open RGB descriptor.
    device._send.assert_not_called()
    device.last = dict(aura=True)
    failure = ctrl.handle(raw)
    assert failure['code'] == 'write' and 'private detail' not in failure['error']
    device._send.assert_called_once_with(dict(op='sleep_rgb', zones=fields['zones']))
    device._close.assert_not_called()
    device._send.side_effect = TimeoutError
    assert ctrl.handle(raw)['code'] == 'not_ready'
    device._close.assert_called_once_with()
    ctrl.power.event.assert_called_once_with('refresh')


matrix = dict(target='matrix', brightness=2)
zones = dict(keyboard=True, bar=False, eye=False)
sleep = dict(confirmed=True, zones=zones)
packet = bytes.fromhex('5d bd 01 ef 16 00 00')
check_sleep_guards(sleep)
zone = dict(mode='static',palette='mono',rate=25,color='#332244',direction='up',x=50,y=50,drift=0)
keyboard_only = dict(target='parts',zones=dict(keyboard=zone))
playlist = dict(matrix, mode='playlist', order='loop', interval=2, items=[
    dict(matrix, mode='custom', pixels='00'*809+'ef'), dict(matrix, mode='builtin')])
with resident():
    denied('unlock')
    denied('set_power')
    denied('sleep_rgb')
    denied('apply_combo')
    denied('apply_parts')
    denied('toggle_dark')
    with window() as first:
        denied('status')
        p = request(first, 'power')
        assert p['ok'] and not p['available'] and not p['armed'] and p['source']=='unknown'
        assert request(first, 'set_power', config={})['code']=='invalid'
        cfg = p['config']
        assert cfg['ac']['action']=='system' and cfg['battery']['sleepMatrix']=='keep'
        assert request(first, 'set_power', config=cfg)['ok']
        cfg['ac']['action']='awake'
        assert request(first, 'set_power', config=cfg)['code']=='unavailable'
        state = request(first, 'status')
        assert state['resident'] and not state['unlocked']
        assert request(first, 'sleep_rgb', **sleep)['code'] == 'not_ready'
        assert not (root/'starts').exists()
        assert request(first,'apply_parts',config=keyboard_only)['code']=='not_ready'
        assert request(first, 'unlock')['unlocked']
        assert request(first,'apply_parts',config=keyboard_only)['code']=='no_baseline'
        for invalid in (dict(zones=zones), dict(sleep, confirmed=False), dict(sleep, confirmed=1),
                        dict(sleep, extra=True), dict(sleep, zones=dict(bar=True, eye=False)),
                        dict(sleep, zones=dict(zones, bar=0)), dict(sleep, zones=dict(zones, boot=True))):
            assert request(first, 'sleep_rgb', **invalid)['code'] == 'invalid'
        assert request(first, 'set_startup', mode='login')['registered']
        assert not request(first, 'apply', config=dict(playlist, interval=0))['ok']
        assert request(first, 'apply', config=playlist)['ok']
        assert request(first, 'startup')['effects']['matrix'] == playlist
        playing = request(first, 'stream_status')
        assert playing['running']['matrix'] == 'playlist'
        assert 'frame 239' in HID.read_text()
        before = request(first, 'startup')
        assert REPORTS.read_bytes() == b''
        assert request(first, 'power')['lastSleepRgb'] is None
        receipt = request(first, 'sleep_rgb', **sleep)
        assert receipt['ok'] and receipt['zones'] == zones
        assert abs(receipt['time'] - time.time()) < 5
        assert REPORTS.read_bytes() == packet
        assert request(first, 'startup') == before
    # No client remains. A real timer must submit the next slide to the fake HID.
    denied('status')
    wait(lambda: 'matrix c40100' in HID.read_text())
    with window() as second:
        state = request(second, 'status')
        assert request(second,'power')['lastSleepRgb'] == dict(zones=zones,time=receipt['time'])
        assert state['unlocked'] and state['activeEffects']['matrix'] == playlist
        assert state['playlist']['generation'] == playing['playlist']['generation']
        assert (root/'starts').read_text().splitlines() == ['start']

HID.unlink()
with resident('--login'):
    # Login restoration must complete without any GUI or explicit unlock.
    wait(lambda: HID.exists() and 'frame 239' in HID.read_text())
    with window() as reopened:
        state = request(reopened, 'status')
        assert request(reopened,'power')['lastSleepRgb'] is None
        assert state['unlocked'] and state['running']['matrix'] == 'playlist'
        assert state['activeEffects']['matrix'] == playlist
        assert 'aura' not in state['activeEffects']
        assert (root/'starts').read_text().splitlines() == ['start', 'start']

(root/'disabled').touch()
with resident('--login'), window() as locked:
    state = request(locked, 'status')
    assert not state['unlocked'] and not state['activeEffects']
    assert (root/'starts').read_text().splitlines() == ['start', 'start']

(root/'disabled').unlink()
(root/'config'/'autostart'/'local.rog.Lighting.desktop').unlink()
with resident('--login'), window() as unregistered:
    assert not request(unregistered, 'startup')['registered']
    assert not request(unregistered, 'status')['unlocked']
    assert (root/'starts').read_text().splitlines() == ['start', 'start']

assert REPORTS.read_bytes() == packet  # No replay across reconnect, exit or login.
print('PASS private resident D-Bus, explicit sleep RGB, owner checks, playback without window, reconnect and login restore')


def menu():
    result = bus.call_sync(tray.BUS, tray.MENU_PATH, tray.MENU, 'GetLayout',
                           GLib.Variant('(iias)', (0, -1, [])), None,
                           Gio.DBusCallFlags.NO_AUTO_START, 1000, None)
    return {p['label']: (item, p) for item, p, _ in result.unpack()[1][2] if 'label' in p}


def click(name):
    # Exercise the same menu and worker queue as a panel with no open window.
    assert not dbus(bus, 'NameHasOwner', '(s)', GUI)
    item, row = menu()[name]
    assert row['enabled'], row
    event = GLib.Variant('(isvu)', (item, 'clicked', GLib.Variant('i', 0), 0))
    bus.call_sync(tray.BUS, tray.MENU_PATH, tray.MENU, 'Event', event,
                  None, Gio.DBusCallFlags.NO_AUTO_START, 1000, None)


assert dbus(bus, 'RequestName', '(su)', tray.WATCHER, 4) == 1
effects = dict(aura=dict(target='aura', mode='wave', speed=3, direction='up',
                         brightness=2, color='#00CC99'),
               matrix=dict(playlist, interval=7, order='random'))
config_dir = root/'config'/'rog-lighting'
pins = config_dir/'presets.json'
meeting = dict(aura=dict(effects['aura'],mode='static',color='#332244'),
               matrix=dict(matrix,mode='custom',pixels='00'*809+'7f'))
partial = dict(target='parts',zones=dict(keyboard=dict(zone,color='#0022ff')),
               matrix=dict(meeting['matrix'],pixels='00'*809+'42'))
pins.write_text(json.dumps([
    dict(id='a'*32, name='工作', pinned=True, config=dict(target='combo', **effects)),
    dict(id='c'*32, name='阅读', pinned=True, config=effects['aura']),
    dict(id='d'*32, name='编程', pinned=True, config=effects['matrix']),
    dict(id='e'*32, name='休息', pinned=False, config=meeting['matrix']),
    dict(id='b'*32, name='会议', pinned=True, config=dict(target='combo', **meeting)),
    dict(id='f'*32, name='部分', pinned=True, config=partial)]))
with resident('--login'):
    wait(lambda: '工作' in menu() and menu()['工作'][1]['enabled'])
    assert list(menu())[1:5] == ['工作', '阅读', '编程', '会议'] and '休息' not in menu()
    click('工作')
    wait(lambda: menu()['工作'][1]['toggle-state'] == 1)
    with window() as c:
        status = request(c, 'status')
        assert status['activeEffects'] == effects and status['canDark']
        assert status['preferredPreset'] == 'a'*32
        before = request(c, 'startup')
        assert before['effects'] == effects
    def settings_files():
        return {path.name: path.read_bytes() for path in config_dir.glob('*.json')}
    saved = settings_files()
    click('临时熄灯')
    wait(lambda: '恢复灯光' in menu())
    assert menu()['工作'][1]['enabled'] and 'frame 0' in HID.read_text()
    assert list(menu())[0]=='恢复灯光' and menu()['会议'][1]['enabled']
    with window() as c:
        dark = request(c, 'status')
        assert dark['dark'] and dark['playlist'] is None
        assert request(c, 'startup') == before and settings_files() == saved
    click('恢复灯光')
    wait(lambda: '临时熄灯' in menu())
    with window() as c:
        state = request(c, 'status')
        assert state['activeEffects'] == effects and not state['dark']
        assert state['running']['matrix'] == 'playlist'
        for field in ('generation', 'index', 'next'):
            assert state['playlist'][field] == status['playlist'][field]
        assert request(c, 'startup') == before and settings_files() == saved
    assert menu()['工作'][1]['toggle-state'] == 1
    click('临时熄灯')
    wait(lambda: '恢复灯光' in menu())
    pos = HID.stat().st_size
    click('会议')
    wait(lambda: '临时熄灯' in menu() and menu()['会议'][1]['toggle-state']==1)
    packets = HID.read_bytes()[pos:].decode()
    assert 'frame 127' in packets and 'aura 5db30000332244' in packets, packets
    assert 'frame 239' not in packets and 'matrix c40100' not in packets, packets
    assert 'aura 5db30003' not in packets, packets
    with window() as c:
        state = request(c, 'status')
        assert state['preferredPreset'] == 'b'*32 and not state['dark']
        assert state['activeEffects'] == meeting and state['playlist'] is None
        assert request(c,'startup')['effects']==meeting
        assert settings_files()['presets.json']==saved['presets.json']
    # The preset has no brightness, strip or badge data. The background
    # resolves it against the active meeting, not the earlier Work look.
    click('部分')
    wait(lambda: menu()['部分'][1]['toggle-state']==1)
    with window() as c:
        state = request(c, 'status')
        rgb = dict(target='aura',mode='scene',brightness=2,bar=zone,eye=zone,**partial['zones'])
        expected = dict(aura=rgb,matrix=partial['matrix'])
        assert state['activeEffects']==expected and state['preferredPreset']=='f'*32
        assert request(c,'startup')['effects']==expected and 'frame 66' in HID.read_text()
        # Window command updates just one of the two previously untouched zones.
        eye = dict(zone,color='#00AA55')
        update = request(c,'apply_parts',config=dict(target='parts',zones=dict(eye=eye)))
        expected['aura']['eye']=eye
        assert update['ok'] and update['activeEffects']==expected
        assert request(c,'startup')['effects']==expected
        assert settings_files()['presets.json']==saved['presets.json']
        assert menu()['部分'][1]['toggle-state']==1
        # A complete drawing list exceeds the original 16 KiB desktop limit.
        # Only its first slide crosses the isolated, single-frame helper pipe.
        drawings = dict(playlist,interval=10,durations=list(range(15,39)),
                        items=[dict(matrix,mode='custom',pixels=f'{v:02x}'*810) for v in range(1,25)])
        pos = HID.stat().st_size
        applied = request(c,'apply',config=drawings)
        assert applied['ok'] and applied['activeEffects']['matrix']==drawings
        assert applied['playlist']['interval']==15 and applied['playlist']['index']==0
        assert request(c,'startup')['effects']['matrix']==drawings
        sent = HID.read_bytes()[pos:].decode()
        assert [s for s in sent.splitlines() if s.startswith('frame ')]==['frame 810'], sent
assert REPORTS.read_bytes() == packet
print('PASS per-zone presets through D-Bus and the tray, full resolved login state')
print('PASS headless tray combo, temporary blackout, resume same shuffle and switch directly without old frames')
