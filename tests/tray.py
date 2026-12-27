"""Exercise the tray on a private session bus. Never touch the real desktop."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

HERE = Path(__file__).resolve()
if __name__ != '__main__':
    raise ImportError('Run as a standalone test')
if len(sys.argv) == 1:
    env = {k: v for k, v in os.environ.items() if not k.startswith('DBUS_') and
           k not in ('DISPLAY', 'WAYLAND_DISPLAY', 'SESSION_MANAGER', 'XDG_ACTIVATION_TOKEN')}
    result = subprocess.run(['/usr/bin/dbus-run-session', '--', '/usr/bin/python3',
                             '-I', '-B', str(HERE), '--isolated'],
                            env=env, timeout=18)
    sys.exit(result.returncode)
if sys.argv[1:] != ['--isolated'] or not os.getenv('DBUS_SESSION_BUS_ADDRESS'):
    sys.exit(2)

from gi.repository import Gio, GLib

spec = importlib.util.spec_from_file_location('tray', HERE.parents[1] / 'src' / 'tray.py')
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
context = GLib.MainContext.default()
registrations = []
attempts = []


def register(c, sender, path, interface, method, params, reply):
    assert method == 'RegisterStatusNotifierItem'
    address, = params.unpack()
    attempts.append((sender, address))
    if len(attempts) == 1:
        # The shell claimed its name a moment before its object was ready.
        reply.return_dbus_error('org.freedesktop.DBus.Error.UnknownObject', 'not ready')
        return
    registrations.append((sender, address))
    reply.return_value(None)


def wait(check):
    limit = time.monotonic() + 3
    while time.monotonic() < limit:
        while context.pending():
            context.iteration(False)
        if check():
            return
        time.sleep(.015)
    raise AssertionError('Missing expected tray event')


def call(iface, method, signature, *args):
    path = t.MENU_PATH if iface == t.MENU else t.PATH
    return bus.call_sync(t.BUS, path, iface, method, GLib.Variant(signature, args),
                         None, Gio.DBusCallFlags.NO_AUTO_START, 1000, None).unpack()


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp) / '含空格 tray'
    root.mkdir()
    config = root/'config'
    os.environ['XDG_CONFIG_HOME'] = str(config)
    os.environ['XDG_DATA_HOME'] = str(root/'data')
    (config/'rog-lighting').mkdir(parents=True)
    for filename in ('tray.py', 'rog.svg', 'app_icon.py'):
        shutil.copy(HERE.parents[1]/'src'/filename, root)
    default_icon = root/t.artwork.tray_filename((root/'rog.svg').read_bytes())
    shutil.copy(root/'rog.svg', default_icon)
    (root/'startup.py').write_text('def host_issue(): return ""\n')
    (root/'start.py').write_text("""from pathlib import Path
import sys, os
assert os.environ.get('ROG_LIGHTING_FROM_TRAY') == '1'
assert sys.argv[1:] == []
with Path(__file__).with_suffix('.events').open('a') as f:
    print(os.environ.get('XDG_ACTIVATION_TOKEN','open'),file=f)
""")
    events = root/'start.events'
    cmd = ['/usr/bin/python3', '-I', '-B', str(root/'tray.py')]
    with patch.object(t.Gio.Subprocess, 'new') as run, patch.dict(
            os.environ, ROG_LIGHTING_FROM_TRAY='0'):
        t.ensure()
        run.assert_not_called()
        os.environ['DISPLAY'] = ':mock'
        os.environ['ROG_LIGHTING_FROM_TRAY'] = '1'
        t.ensure()
        run.assert_not_called()
        del os.environ['ROG_LIGHTING_FROM_TRAY']
        with patch.object(t, 'BASE', root):
            t.ensure()
            run.assert_called_once_with(['/usr/bin/systemd-run', '--user', '--collect',
                                         '--quiet', '--property=PartOf=graphical-session.target', *cmd],
                                        Gio.SubprocessFlags.NONE)
            run.side_effect = OSError()
            t.ensure()
    subprocess.run(cmd + ['--quit'], check=True)
    watcher = t.interface(t.WATCHER, {}, {'RegisterStatusNotifierItem': ('s', '')})
    bus.register_object('/StatusNotifierWatcher', watcher, register, None, None)
    tray = subprocess.Popen(cmd)
    try:
        def own():
            return Gio.bus_own_name_on_connection(bus, t.WATCHER,
                   Gio.BusNameOwnerFlags.DO_NOT_QUEUE, None, None)
        owner = own()
        wait(lambda: len(registrations) == 1)
        first = (t.owner(bus, t.BUS), t.PATH)
        assert registrations == [first] and attempts == [first, first]
        with patch.object(t.Gio.Subprocess, 'new') as run, patch.dict(
                os.environ, DISPLAY=':mock', ROG_LIGHTING_FROM_TRAY='0'):
            t.ensure()
            run.assert_not_called()
        props = call('org.freedesktop.DBus.Properties', 'GetAll', '(s)', t.ITEM)[0]
        assert props['Status'] == 'Active' and props['Menu'] == t.MENU_PATH
        assert props['IconName'] == str(default_icon)
        subprocess.run(cmd, check=True, timeout=2)
        assert tray.poll() is None
        Gio.bus_unown_name(owner)
        time.sleep(.08)
        owner = own()
        wait(lambda: len(registrations) == 2)
        assert registrations == [first, first]
        revision, layout = call(t.MENU, 'GetLayout', '(iias)', 0, -1, ['type','children-display'])
        assert revision == 1 and layout[1]['children-display'] == 'submenu'
        items = [x[0] for x in layout[2]]
        result = call(t.MENU, 'GetGroupProperties', '(aias)', items, [])[0]
        assert [p.get('label', p.get('type')) for _,p in result] == [
            '临时熄灯', 'separator', '打开控制中心', '退出控制中心']
        assert result[0][1]['enabled'] is False
        assert result[0][1]['icon-name'] == 'view-conceal-symbolic'
        try:
            call(t.CONTROL, 'RefreshLabels', '()')
        except GLib.Error as exc:
            assert t.CONTROL + '.Denied' in str(exc),exc
        else:
            raise AssertionError('Only the control window may refresh tray labels')
        name_owner = bus.call_sync('org.freedesktop.DBus','/org/freedesktop/DBus',
                    'org.freedesktop.DBus','RequestName',t.V('(su)',(t.WINDOW, 4)),
                    None,Gio.DBusCallFlags.NONE,1000,None).unpack()
        assert name_owner == (1,)
        choice = t.artwork.Choice(root/'data')
        custom = root/'test.svg'
        custom.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24">'
                          '<circle cx="12" cy="12" r="9" fill="cyan"/></svg>')
        for img in (root/'rog.svg', custom, None):
            choice.apply(t.artwork.raster(img) if img else None)
            call(t.CONTROL, 'RefreshLabels', '()')
            props = call('org.freedesktop.DBus.Properties', 'GetAll', '(s)', t.ITEM)[0]
            assert props['IconName'] == str(choice.current()[0] if img else default_icon)
        for rev,lang in enumerate(('en','ja','zh-TW','zh-CN'),start=2):
            (config/'rog-lighting'/'language').write_text(lang+'\n')
            call(t.CONTROL, 'RefreshLabels', '()')
            revision, updated = call(t.MENU, 'GetLayout', '(iias)', 0, -1, [])
            assert revision == rev
            assert [row[0] for row in updated[2]] == items
            assert updated[2][0][1]['label'] == t.QUICK[lang][0]
            assert updated[2][-2][1]['label'] == t.LANGUAGES[lang][1]
            assert updated[2][-1][1]['label'] == t.LANGUAGES[lang][3]
            props = call('org.freedesktop.DBus.Properties', 'GetAll', '(s)', t.ITEM)[0]
            assert props['Title'] == t.LANGUAGES[lang][0]
        print('PASS tray language changes and window permission check')
        assert not call(t.MENU, 'AboutToShow', '(i)', 0)[0]
        call(t.MENU, 'Event', '(isvu)', 1, 'opened', t.V('i',0), 0)
        call(t.MENU, 'Event', '(isvu)', 99, 'clicked', t.V('i',0), 0)
        call(t.ITEM, 'ProvideXdgActivationToken', '(s)', 'test-focus')
        # A stale GNOME menu item must not launch a window or consume the token.
        call(t.MENU, 'Event', '(isvu)', 2, 'clicked', t.V('i',0), 0)
        call(t.MENU, 'Event', '(isvu)', 1, 'clicked', t.V('i',0), 0)
        wait(lambda: events.exists() and len(events.read_text().splitlines()) == 1)
        call(t.ITEM, 'Activate', '(ii)', 15, 24)
        call(t.MENU, 'Event', '(isvu)', 1, 'clicked', t.V('i',0), 0)
        wait(lambda: len(events.read_text().splitlines()) == 3)
        assert events.read_text().splitlines() == ['test-focus', 'open', 'open']
        subprocess.run(cmd + ['--quit'], check=True, timeout=2)
        assert tray.wait(timeout=2) == 0
        tray = subprocess.Popen(cmd)
        wait(lambda: len(registrations) == 3)
        # Simulate GNOME keeping the old icon in its map during teardown:
        # this connection must have a distinct key even before that expires.
        second = (t.owner(bus, t.BUS), t.PATH)
        assert registrations[-1] == second and first != second
        call(t.MENU, 'Event', '(isvu)', 4, 'clicked', t.V('i',0), 0)
        assert tray.wait(timeout=2) == 0
        print('PASS private D-Bus registration, retry, fast relaunch, watcher restart, singleton, open/quit menu')
        (root/'resident.py').write_text("""from pathlib import Path
from gi.repository import GLib
class Controller:
    def __init__(self, login):
        assert login
        self.dark = False
        self.active = 'a'
    def tray_state(self):
        pins = [dict(id='a',name='Home',icon='code'), dict(id='b',name='Work')]
        if Path(__file__).with_name('many').exists():
            pins.extend(dict(id=str(i), name='Preset '+str(i)) for i in range(3,49))
        if Path(__file__).with_name('replacement').exists():
            pins = [dict(id='c',name='New'), pins[1]]
        return dict(pinned=pins, active=self.active, dark=self.dark, canDark=True, enabled=True)
    def shortcut(self, key, callback):
        with Path(__file__).with_name('keys').open('a') as f:
            print(key,file=f)
        if key == 'c':
            code = 'dark_switch_failed' if self.dark else 'matrix_rollback'
            GLib.idle_add(callback,dict(ok=False,code=code,error='private'))
            return
        if key == 'toggle_dark':
            self.dark = not self.dark
        else:
            self.active = key
            self.dark = False
        GLib.idle_add(self.on_change)
        GLib.idle_add(callback,dict(ok=True))
    def close(self): pass
""")
        tray = subprocess.Popen([*cmd, '--login'])
        wait(lambda: len(registrations) == 4)
        def menu():
            return {p['label']: (i,p) for i,p,_ in call(t.MENU, 'GetLayout', '(iias)', 0, -1, [])[1][2]
                    if 'label' in p}
        def click(item):
            call(t.MENU, 'Event', '(isvu)', item, 'clicked', t.V('i', 0), 0)
        def listen(iface, signal, path, notify):
            bus.signal_subscribe(t.BUS, iface, signal, path, None, Gio.DBusSignalFlags.NONE,
                                 lambda *args: notify.append(args[5].unpack()))
        props, changes, layouts, notices = [], [], [], []
        listen(t.CONTROL, 'LightsChanged', t.PATH, changes)
        listen(t.MENU, 'LayoutUpdated', t.MENU_PATH, layouts)
        listen(t.MENU, 'ItemsPropertiesUpdated', t.MENU_PATH, props)
        daemon = 'org.freedesktop.Notifications'
        def notify(c, sender, path, iface, method, params, reply):
            notices.append(params.unpack()[4])
            reply.return_value(t.V('(u)',(1,)))
        bus.register_object('/org/freedesktop/Notifications',
                            t.interface(daemon, {}, {'Notify': ('s u s s s as a{sv} i', 'u')}),
                            notify, None, None)
        Gio.bus_own_name_on_connection(bus, daemon, Gio.BusNameOwnerFlags.DO_NOT_QUEUE, None, None)
        wait(lambda: t.owner(bus,daemon)==bus.get_unique_name())
        items = menu()
        assert list(items) == ['临时熄灯', 'Home', 'Work', '打开控制中心', '退出控制中心']
        assert [p.get('label', p.get('type')) for _, p, _ in
                call(t.MENU, 'GetLayout', '(iias)', 0, -1, [])[1][2]] == [
            '临时熄灯', 'separator', 'Home', 'Work', 'separator', '打开控制中心', '退出控制中心']
        assert items['Home'][1]['icon-name'] == t.PRESET_SYMBOLS['code']
        assert items['Work'][1]['icon-name'] == t.PRESET_SYMBOLS['work']
        assert items['Home'][1]['toggle-state'] == 1
        home, work, dark = [items[name][0] for name in ('Home','Work','临时熄灯')]
        peer = Gio.DBusConnection.new_for_address_sync(
            os.environ['DBUS_SESSION_BUS_ADDRESS'], Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT |
            Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
        for method, params in [('Event',t.V('(isvu)',(work,'clicked',t.V('i',0),0))),
                               ('EventGroup',t.V('(a(isvu))',([(dark,'clicked',t.V('i',0),0)],)))]:
            peer.call_sync(t.BUS, t.MENU_PATH, t.MENU, method, params, None,
                           Gio.DBusCallFlags.NO_AUTO_START, 1000, None)
        peer.close_sync(None)
        keys = root/'keys'
        assert not keys.exists()
        click(work)
        wait(lambda: len(changes)==1 and len(props)==1)
        assert dict(props[-1][0])[home]['toggle-state']==0 and menu()['Work'][1]['toggle-state']==1
        click(dark)
        wait(lambda: len(changes)==2 and layouts)
        assert menu()['Home'][1]['enabled'] and menu()['Work'][1]['toggle-state']==0
        assert list(menu())[0]=='恢复灯光' and menu()['恢复灯光'][1]['icon-name']=='display-brightness-symbolic'
        resume = menu()['恢复灯光'][0]
        assert resume != dark
        click(dark)  # stale
        assert keys.read_text().splitlines()==['b','toggle_dark']
        click(home)  # switch directly, no implicit restore
        wait(lambda: len(changes)==3)
        assert list(menu())[0]=='临时熄灯' and menu()['Home'][1]['toggle-state']==1
        click(resume)  # stale
        assert keys.read_text().splitlines()==['b','toggle_dark','a']
        click(menu()['临时熄灯'][0])
        wait(lambda: len(changes)==4)
        resume = menu()['恢复灯光'][0]
        call(t.MENU, 'EventGroup', '(a(isvu))', [(resume,'clicked',t.V('i',0),0)]*2)
        wait(lambda: len(changes)==5)
        assert menu()['Home'][1]['toggle-state']==1
        (root/'many').touch()
        call(t.CONTROL,'RefreshLabels','()')
        expanded = menu()
        assert len(expanded)==51 and expanded['Home'][0]==home
        last = expanded['Preset 48'][0]
        (root/'replacement').touch()
        call(t.CONTROL,'RefreshLabels','()')
        assert 'Home' not in menu() and menu()['New'][0] not in (home, last)
        click(last)
        click(home)
        click(menu()['New'][0])
        wait(lambda: len(changes)==6 and len(notices)==1)
        assert notices[0]==t.NOTICES['matrix_rollback'][0]
        click(menu()['临时熄灯'][0])
        wait(lambda: len(changes)==7)
        click(menu()['New'][0])
        wait(lambda: len(changes)==8 and len(notices)==2)
        assert notices[1]==t.NOTICES['dark_switch_failed'][0] and list(menu())[0]=='恢复灯光'
        assert keys.read_text().splitlines()==['b','toggle_dark','a','toggle_dark','toggle_dark','c','toggle_dark','c']
        print('PASS secure shortcuts, ordering, icons, direct switch from dark, stale rows, restore and notices')
    finally:
        if tray.poll() is None:
            tray.terminate()
            tray.wait(timeout=2)
