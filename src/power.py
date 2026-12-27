"""User-session power profiles. Only the tray worker may change device state."""
import copy
import json
import os
import stat
import subprocess
import threading
import time

from gi.repository import Gio, GLib

LOGIN = 'org.freedesktop.login1'
ROOT = '/org/freedesktop/login1'
MANAGER = LOGIN + '.Manager'
SEAT = ROOT + '/seat/seat0'
SESSION = LOGIN + '.Session'
UPOWER = 'org.freedesktop.UPower'
POWER_PATH = '/org/freedesktop/UPower'
DISPLAY_DEVICE = POWER_PATH + '/devices/DisplayDevice'
GNOME = 'org.gnome.SessionManager'
GNOME_PATH = '/org/gnome/SessionManager'
GNOME_SUSPEND = 4
IDLE_FAILED = '未能阻止空闲挂起，合盖任务可能中断。'
LOW_BATTERY = '电量低，已恢复系统空闲策略。'
LIGHT_LIMIT = '合盖动作不受影响，部分灯效暂不可用。'
RESTORE_FAILED = '灯效恢复未完成，请检查设备。'
DEVICE_ERRORS = (OSError, RuntimeError, GLib.Error, TypeError, ValueError, KeyError, subprocess.TimeoutExpired)
PROPS = 'org.freedesktop.DBus.Properties'
BUS = 'org.freedesktop.DBus'
SOURCES = ('ac', 'battery')
SLEEP_TEXT = 'Zzz…'
ART_FIELDS = {'icon': {'icon', 'rate', 'motion', 'invert', 'axis', 'sandOrder'},
              'custom': {'pixels'}}
RUN = ('awake', 'auto')  # 'awake' and 'system' preserve older profiles until edited
SLEEP_FAILED = '系统未确认睡眠，请检查电源状态。'
NO_SLEEP = '系统暂不允许挂起。'
LOCK_MISSED = '未确认锁屏，已停止接管合盖。请检查锁屏和睡眠状态。'
LOCK_DISABLED = '自动锁屏不可用，合盖由系统处理。'


def matrix_defaults():
    return dict(mode='zzz', text=SLEEP_TEXT, rotate180=True,
                timing={mode:dict(intermittent=mode=='zzz', interval=10, duration=3)
                        for mode in ('zzz','text','clock')},
                style=dict(face='pixel', size='large', layout='diagonal', lines=1,
                           motion='still', axis='strip', sandOrder='sweep', invert=False, rate=100),
                clock=dict(face='clean', size='large', seconds=True,
                           layout='diagonal', timezone='local'))


def defaults():
    def zone(mode, color):
        return dict(mode=mode, color=color, rate=50, palette='mono',
                    direction='right', x=50, y=50, drift=0)
    rgb = dict(target='aura', mode='scene', brightness=3,
               keyboard=zone('off', '#8844FF'), bar=zone('static', '#0066FF'),
               eye=zone('breathe', '#0066FF'))
    profile = dict(action='system', rgb=rgb, sleepMatrix='keep', matrix=matrix_defaults())
    return {s: copy.deepcopy(profile) for s in SOURCES}


def sign_config(matrix, mode, brightness):
    """Build only the fields accepted by bridge.validate for this mode."""
    base = dict(target='matrix', brightness=brightness)
    if mode in ART_FIELDS:
        return dict(base, mode=mode, **matrix[mode])
    if mode == 'clock':
        return dict(base, mode='clock', **matrix['clock'])
    style = matrix['style'].copy()
    if style['motion'] == 'still':
        style['rate'] = 0
    if style['motion'] not in ('rise', 'sand'):
        del style['axis']
    if style['motion'] != 'sand':
        del style['sandOrder']
    if mode == 'zzz':
        style['lines'] = 1
    text = SLEEP_TEXT if mode == 'zzz' else matrix['text']
    return dict(base, mode='text', text=text, **style)


def validate_matrix(m, bridge):
    if type(m) is not dict:
        raise ValueError('invalid matrix')
    template = matrix_defaults()
    # v1.3 and v1.4 only timed Zzz…. Keep other modes continuous and leave the
    # on-disk profiles untouched until the user explicitly saves them.
    if set(m) in ({'mode','text','interval'},
                  {'mode','text','interval','duration','rotate180','style','clock'}):
        legacy = m.copy()
        zzz = template['timing']['zzz']
        zzz.update(interval=legacy.pop('interval'), duration=legacy.pop('duration',zzz['duration']))
        m = {**template, **legacy}
    # Store each artwork and its timer only after it has been chosen. Existing
    # AC/battery profiles keep their shape and never require migration on load.
    art = ART_FIELDS.keys() & m.keys()
    if (set(m) != set(template) | art
            or m['mode'] not in ('keep','off','zzz','text','clock',*art)
            or type(m['rotate180']) is not bool
            or type(m['text']) is not str or not m['text'].replace('\n','').isprintable()):
        raise ValueError('invalid matrix')
    for key in ('style','clock','timing'):
        expected = set(template[key]) | (art if key == 'timing' else set())
        if type(m[key]) is not dict or set(m[key]) != expected:
            raise ValueError('invalid matrix options')
    for timing in m['timing'].values():
        if (type(timing) is not dict or set(timing) != {'intermittent','interval','duration'}
                or type(timing['intermittent']) is not bool
                or type(timing['interval']) is not int or timing['interval'] not in (10,30,60)
                or type(timing['duration']) is not int or not 1 <= timing['duration'] < timing['interval']):
            raise ValueError('invalid matrix timing')
    style = m['style']
    # Check inactive controls too. The bridge receives only fields appropriate
    # to the selected motion, and permits a zero rate outside power profiles.
    if (style['axis'] not in ('physical','strip') or style['sandOrder'] not in ('rows','sweep','height')
            or type(style['rate']) is not int or not 1 <= style['rate'] <= 200):
        raise ValueError('invalid text options')
    for mode in art:
        if type(m[mode]) is not dict or not m[mode].keys() <= ART_FIELDS[mode]:
            raise ValueError('invalid lid artwork')
    for mode in ('text','clock',*art):
        bridge.validate(sign_config(m, mode, 1))
    return m


def turn_drawing(pixels):
    """Rotate around the readable centre of the trapezoid, not USB byte order.

    Use exact LED positions wherever possible. An edge-to-edge sketch on the
    long side would be clipped on the short side. In that case only, compress
    horizontally to fit the widest stroke. Keep faint strokes on dark (and
    inverted) backgrounds when two points land at the same address.
    """
    raw = bytes.fromhex(pixels)
    address = {(r - d, d): i for i, (r, d) in enumerate(
        (r, d) for r in range(68) for d in reversed(range(min(15, 1 + r // 2))))}
    corners = {raw[address[pt]] for pt in ((0, 0), (67, 0), (14, 14), (53, 14))}
    # Four lit corners alone do not make an inverted canvas.
    background = raw[0] if len(corners) == 1 and raw.count(raw[0]) > len(raw)//2 else 0
    scale = min([1.] + [(39 + 2*d) / abs(67 - 2*u) for (u,d), i in address.items()
                        if raw[i] != background])
    out = bytearray([background]) * 810
    for (u, d), i in address.items():
        if raw[i] != background:
            dest = address[int(34 + (33.5-u)*scale), 14-d]
            if abs(raw[i] - background) > abs(out[dest] - background):
                out[dest] = raw[i]
    return out.hex()


def validate(config, bridge):
    if type(config) is not dict or set(config) != set(SOURCES):
        raise ValueError('invalid power config')
    result = {}
    for source, item in config.items():
        if (type(item) is not dict or set(item) != {'action','rgb','matrix','sleepMatrix'}
                or item['action'] not in ('system', 'sleep', *RUN)
                or item['sleepMatrix'] not in ('keep','off')):
            raise ValueError('invalid action')
        rgb = item['rgb']
        if type(rgb) is not dict or rgb.get('target') != 'aura' or rgb.get('mode') != 'scene':
            raise ValueError('invalid RGB')
        bridge.validate(rgb)
        result[source] = dict(item, matrix=validate_matrix(item['matrix'], bridge))
    return result


def enabled(config):
    return any(p['action'] != 'system' or p['sleepMatrix'] == 'off' for p in config.values())


def preferences(name, keys):
    source = Gio.SettingsSchemaSource.get_default()
    schema = source.lookup(name, True) if source else None
    if schema and all(schema.has_key(key) for key in keys):
        return Gio.Settings.new_full(schema, None, None)
    return None


class IdleGuard:
    """A private D-Bus connection owns the GNOME cookie, even on a timeout.

    GNOME 46's idle flag alone does not cancel the sleep timer once the screen
    shield is active (gsd-power-manager.c, idle_configure). Use the suspend
    action only while an automatic sleep timer is configured. No GSettings
    writes, synthetic input or permanent change to systemd-logind.
    """
    def __init__(self, desktop, needs_session):
        self.fd = self.conn = self.cookie = None
        self.needs_session = needs_session
        try:
            self.fd = desktop.acquire('idle')
            if needs_session:
                address = Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION, None)
                flags = Gio.DBusConnectionFlags
                self.conn = Gio.DBusConnection.new_for_address_sync(address,
                    flags.AUTHENTICATION_CLIENT | flags.MESSAGE_BUS_CONNECTION, None, None)
                self.conn.set_exit_on_close(False)
                self.cookie, = self.call('Inhibit', '(susu)', (
                    'local.rog.Lighting', 0, 'ROG Linux Control Center · Closed lid task', GNOME_SUSPEND), '(u)')
                if not self.call('IsInhibited', '(u)', (GNOME_SUSPEND,), '(b)')[0]:
                    raise RuntimeError('GNOME did not confirm inhibition')
        except Exception:
            self.close()
            raise

    def call(self, method, sig, args, reply):
        return self.conn.call_sync(GNOME, GNOME_PATH, GNOME, method, GLib.Variant(sig, args),
            GLib.VariantType.new(reply), Gio.DBusCallFlags.NO_AUTO_START, 1200, None).unpack()

    def close(self):
        if self.fd is not None:
            fd, self.fd = self.fd, None
            os.close(fd)
        if self.conn is not None:
            try:
                if self.cookie is not None:
                    self.call('Uninhibit', '(u)', (self.cookie,), '()')
            except DEVICE_ERRORS:
                pass
            finally:
                conn, self.conn = self.conn, None
                self.cookie = None
                try:
                    conn.close_sync(None)
                except GLib.Error:
                    pass


class Desktop:
    """A small event-only adapter. No changes to logind or GNOME settings."""
    def __init__(self, post):
        self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        self.ids = []
        self.post = post
        self.screen = None
        self.watch = self.watch_lock = self.session_watch = self.watch_idle = None
        self.lockdown = self.idle = None
        self.local = None
        if 'GNOME' in os.getenv('XDG_CURRENT_DESKTOP','').split(':'):
            self.lockdown = preferences('org.gnome.desktop.lockdown', ['disable-lock-screen'])
            self.idle = preferences('org.gnome.settings-daemon.plugins.power',
                ['sleep-inactive-'+k+'-'+item for k in SOURCES for item in ('type','timeout')])
            try:
                self.screen = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            except GLib.Error:
                pass

    def start(self):
        if self.ids:
            return
        flags = Gio.DBusSignalFlags.NONE
        sub = self.bus.signal_subscribe
        self.ids.append(sub(LOGIN, MANAGER, 'PrepareForSleep', ROOT, None, flags, self.signal))
        for owner, path in ((LOGIN, None), (UPOWER, POWER_PATH), (UPOWER, DISPLAY_DEVICE)):
            self.ids.append(sub(owner, PROPS, 'PropertiesChanged', path, None, flags, self.signal))
        for name in (LOGIN, UPOWER):
            self.ids.append(sub(BUS, BUS, 'NameOwnerChanged', '/org/freedesktop/DBus',
                                name, flags, self.signal))
        if self.screen and self.lockdown:
            self.watch = self.screen.signal_subscribe(BUS, BUS, 'NameOwnerChanged',
                '/org/freedesktop/DBus', 'org.gnome.Shell', flags, lambda *_: self.post('refresh'))
            self.session_watch = self.screen.signal_subscribe(BUS, BUS, 'NameOwnerChanged',
                '/org/freedesktop/DBus', GNOME, flags, lambda *_: self.post('session-manager'))
            if self.idle:
                self.watch_idle = self.idle.connect('changed', lambda *_: self.post('refresh'))
            self.watch_lock = self.lockdown.connect('changed::disable-lock-screen',
                lambda *_: self.post('refresh'))

    def stop(self):
        for item in self.ids:
            self.bus.signal_unsubscribe(item)
        self.ids.clear()
        if self.watch:
            self.screen.signal_unsubscribe(self.watch)
            self.watch = None
        if self.session_watch:
            self.screen.signal_unsubscribe(self.session_watch)
            self.session_watch = None
        if self.watch_idle:
            self.idle.disconnect(self.watch_idle)
            self.watch_idle = None
        if self.watch_lock:
            self.lockdown.disconnect(self.watch_lock)
            self.watch_lock = None

    def signal(self, bus, sender, path, interface, name, args, *extra):
        if name == 'PrepareForSleep':
            self.post('sleep' if args.unpack()[0] else 'resume')
        elif name == 'NameOwnerChanged':
            self.post('reset')
        else:
            iface, changes, invalidated = args.unpack()
            fields = set(changes) | set(invalidated)
            if iface == UPOWER+'.Device' and 'WarningLevel' in fields:
                self.post('refresh')
            if (iface in (MANAGER, SESSION, LOGIN+'.Seat', UPOWER)
                    and fields &
                    {'LidClosed','LidIsClosed','OnExternalPower','OnBattery',
                     'ActiveSession','Active','LockedHint'}):
                self.post('lid' if fields & {'LidClosed','LidIsClosed'} else 'refresh')

    def prop(self, path, iface, key):
        return self.bus.call_sync(UPOWER if iface in (UPOWER, UPOWER+'.Device') else LOGIN, path, PROPS, 'Get',
            GLib.Variant('(ss)', (iface,key)), GLib.VariantType.new('(v)'),
            Gio.DBusCallFlags.NO_AUTO_START, 900, None).unpack()[0]

    def state(self):
        self.local = None
        path = self.prop(SEAT, LOGIN+'.Seat', 'ActiveSession')[1]
        if (path == '/' or self.prop(path, SESSION, 'User')[0] != os.getuid()
                or not self.prop(path, SESSION, 'Active')
                or self.prop(path, SESSION, 'Remote')):
            raise RuntimeError('no active local session')
        source = 'battery' if self.prop(POWER_PATH, UPOWER, 'OnBattery') else 'ac'
        self.local = path
        return (source, self.prop(ROOT, MANAGER, 'LidClosed'),
                self.prop(path, SESSION, 'LockedHint'), path)

    def idle_suspend(self):
        """GNOME's idle setting. No countdown starts when the lid closes."""
        result = {}
        if self.idle:
            for key in SOURCES:
                name = 'sleep-inactive-'+key+'-'
                action = self.idle.get_string(name+'type')
                seconds = self.idle.get_int(name+'timeout')
                if action == 'nothing' or seconds == 0:
                    result[key] = 0
                elif action == 'suspend' and seconds > 0:
                    result[key] = seconds
        return result

    def idle_policy(self, source):
        if source == 'battery':
            warning = self.prop(DISPLAY_DEVICE, UPOWER+'.Device', 'WarningLevel')
            if warning >= 3:  # UPower Low, Critical or Action.
                return None
            if warning == 0:
                raise RuntimeError('unknown battery state')
        if not self.idle or not self.screen:
            raise RuntimeError('no GNOME power manager')
        prefix = 'sleep-inactive-' + source + '-'
        return (self.idle.get_string(prefix+'type') in ('suspend','hibernate') and
                self.idle.get_int(prefix+'timeout') > 0)

    def guard(self, needs_session):
        return IdleGuard(self, needs_session)

    def can_lock(self):
        if not (self.screen and self.lockdown and self.local):
            return False
        try:
            return (not self.lockdown.get_boolean('disable-lock-screen')
                    and self.prop(self.local, SESSION, 'Type') in ('wayland','x11')
                    and self.screen.call_sync(BUS, '/org/freedesktop/DBus', BUS, 'NameHasOwner',
                        GLib.Variant('(s)', ('org.gnome.Shell',)), GLib.VariantType.new('(b)'),
                        Gio.DBusCallFlags.NO_AUTO_START, 800, None).unpack()[0])
        except (GLib.Error, OSError, RuntimeError):
            return False

    def lock(self, path):
        # Only this user's active local session. A returned call merely requests
        # the lock; the controller waits for the session's separate LockedHint.
        if path != self.local or self.prop(SEAT, LOGIN+'.Seat', 'ActiveSession')[1] != path:
            raise RuntimeError('session changed')
        self.bus.call_sync(LOGIN, path, SESSION, 'Lock', None, GLib.VariantType.new('()'),
                           Gio.DBusCallFlags.NO_AUTO_START, 1000, None)

    def can_suspend(self):
        try:
            return self.bus.call_sync(LOGIN, ROOT, MANAGER, 'CanSuspend', None,
                GLib.VariantType.new('(s)'), Gio.DBusCallFlags.NO_AUTO_START, 1200, None).unpack()[0] == 'yes'
        except (GLib.Error, OSError, RuntimeError):
            return False

    def suspend(self, path, token):
        # Never force through a sleep inhibitor, raise a password dialog on a
        # closed screen or block this worker while it must process PrepareForSleep.
        if (path != self.local or self.prop(SEAT, LOGIN+'.Seat', 'ActiveSession')[1] != path
                or self.prop(ROOT, MANAGER, 'PreparingForSleep')
                or not self.prop(ROOT, MANAGER, 'LidClosed')):
            raise RuntimeError('lid or session changed')

        def finish(bus, result, *_):
            try:
                bus.call_finish(result)
            except GLib.Error:
                self.post(('suspend', token))

        self.bus.call(LOGIN, ROOT, MANAGER, 'Suspend', GLib.Variant('(b)', (False,)),
                      GLib.VariantType.new('()'), Gio.DBusCallFlags.NO_AUTO_START, 5000, None, finish)

    def lid_defaults(self):
        """Normal undocked defaults for the editor, never a request to sleep."""
        actions = {}
        try:
            actions['battery'] = self.prop(ROOT, MANAGER, 'HandleLidSwitch')
            external = self.prop(ROOT, MANAGER, 'HandleLidSwitchExternalPower')
            actions['ac'] = external or actions['battery']
        except (GLib.Error, OSError, RuntimeError):
            # Older logind may not export the external-power override.
            pass
        return actions

    def acquire(self, kind):
        mode = 'delay' if kind == 'sleep' else 'block'
        reason = {'idle': 'Closed lid task', 'sleep': 'Prepare the lid display for sleep',
                  'handle-lid-switch': 'Apply the selected lid action'}[kind]
        handle, fdlist = self.bus.call_with_unix_fd_list_sync(LOGIN, ROOT, MANAGER, 'Inhibit',
            GLib.Variant('(ssss)', (kind, 'ROG Linux Control Center', reason, mode)),
            GLib.VariantType.new('(h)'), Gio.DBusCallFlags.NONE, 1500, None, None)
        fds = fdlist.steal_fds()
        if len(fds) != 1 or handle.unpack() != (0,):
            for fd in fds:
                os.close(fd)
            raise RuntimeError('missing inhibitor')
        return fds[0]


class Playback:
    """Temporarily replace only the requested outputs. Caller holds DeviceSession.lock."""
    def __init__(self, session):
        self.d = session
        self.keys = set()
        # The daily pause (if any) is underneath the independent lid overlay.
        self.underlay = None
        self.player = None
        self.was_live = self.pulsing = False

    def available(self, key):
        d = self.d
        if not d.ready() or not d.last.get(key) or not d.good.get(key):
            return False
        return key not in d.last.get('errors', {}) and (key != 'aura' or bool(d.last.get('brightness')))

    def missing(self, p):
        run = p['action'] in RUN
        matrix = p['sleepMatrix']=='off' or (run and p['matrix']['mode'] != 'keep')
        return (run and not self.available('aura')) or (matrix and not self.available('matrix'))

    def send(self, config, op='apply'):
        try:
            result = self.d._send(dict(op=op, config=config))
        except DEVICE_ERRORS:
            # Do not reuse a pipe with an outstanding or malformed reply.
            self.d._close()
            raise
        if not result.get('ok') or result.get('errors', {}).get(config['target']):
            raise RuntimeError('device failed')

    def start(self, profile, sleep=False, battery=False):
        # An unavailable lamp never changes the requested computer power action.
        failed = False
        self.pulsing = False
        if not sleep:
            if self.available('aura'):
                self.keys.add('aura')
                try:
                    # On battery a single black frame stops the software worker.
                    rgb = dict(target='aura', mode='off', brightness=3, color='#000000',
                               speed=2, direction='right') if battery else profile['rgb']
                    self.send(rgb, 'lid_rgb')
                except DEVICE_ERRORS:
                    failed = True
            else:
                failed = True
        mode = 'off' if sleep else profile['matrix']['mode']
        if mode == 'keep':
            return self.restore(matrix_only=True) and not failed
        if not self.available('matrix'):
            return False
        try:
            self.override_matrix(profile['matrix'], mode)
        except DEVICE_ERRORS:
            return False
        self.pulsing = mode != 'off'
        return not failed

    def capture_matrix(self):
        d = self.d
        if 'matrix' in self.keys:
            return
        self.keys.add('matrix')
        self.level = d.good['matrix']['brightness']
        self.was_live = bool(d.server)
        if d.playlist:
            self.player = copy.copy(d.playlist)
            self.elapsed = d.playlist.status()['elapsed']
            self.player.stop = threading.Event()
            d.playlist.stop.set()
            d.playlist = None
        # Invalidate earlier callbacks and timers before sending a temporary frame.
        if self.was_live:
            d._end_live()

    def black_frame(self, key):
        if key == 'aura':
            self.send(dict(target='aura', mode='off', brightness=3, color='#000000',
                           speed=2, direction='right'), 'lid_rgb')
        elif self.d.good['matrix']['mode'] == 'off':
            # Direct-frame mode would wake a panel that was already disabled.
            self.send(self.d.good['matrix'])
        else:
            self.pulse(False)

    def override_matrix(self, matrix, mode):
        self.capture_matrix()
        if mode == 'off':
            self.send(dict(target='matrix', mode='off', brightness=self.level))
        else:
            self.sign = sign_config(matrix, mode, self.level)
            if mode == 'custom':
                if matrix['rotate180']:
                    self.sign['pixels'] = turn_drawing(self.sign['pixels'])
            else:
                self.sign['rotate180'] = matrix['rotate180']
            self.pulse(True)

    def resume_live(self, cfg):
        try:
            result = self.d._show_matrix(cfg, temporary=True)
        except DEVICE_ERRORS:
            self.d._close()
            raise
        if not result.get('ok'):
            raise RuntimeError('live restore failed')

    def pulse(self, show):
        if show:
            # Recreate the renderer so text starts at frame zero and clocks
            # read the current wall time, even after a long dark interval.
            self.send(self.sign, 'push' if self.sign['mode'] == 'custom' else 'lid_matrix')
        else:
            # A single black frame stops any active text or clock worker.
            self.send(dict(target='matrix', mode='custom', brightness=self.level,
                           pixels='00'*810), 'push')

    def restore(self, matrix_only=False, retry=False, *, skip=()):
        d = self.d
        self.pulsing = False
        failed = False
        for key in ('aura', 'matrix'):
            if key not in self.keys or key in skip or (matrix_only and key != 'matrix'):
                continue
            try:
                if not d.ready() or not d.good.get(key):
                    raise RuntimeError('device unavailable')
                if self.underlay and key in self.underlay.keys:
                    self.underlay.black_frame(key)
                elif key == 'matrix' and self.player:
                    player = self.player
                    cfg = player.items[player.index]
                    if cfg['mode']=='live':
                        self.resume_live(cfg)
                    else:
                        self.send(cfg, 'apply' if cfg['mode'] == 'builtin' else 'push')
                    player.started = time.monotonic() - min(self.elapsed,player.interval)
                    d.playlist = player
                    if len(player.items) > 1:
                        threading.Thread(target=d._advance, args=(player,), daemon=True).start()
                elif key == 'matrix' and self.was_live:
                    self.resume_live(dict(target='matrix', mode='live', brightness=self.level))
                else:
                    self.send(d.good[key])
            except DEVICE_ERRORS:
                failed = True
                if retry and d.ready():
                    continue
            self.keys.discard(key)
            if key == 'matrix':
                self.player, self.was_live = None, False
        return not failed


def failure(code, message):
    return dict(ok=False, code=code, error=message)


class Power:
    """Run all transitions and user requests serially on the tray worker."""
    def __init__(self, session, engine, post, desktop=Desktop):
        self.session = session
        self.engine = engine
        self.post = post
        self.factory = desktop
        self.desktop = None
        self.path = engine.STATE.parent/'power.json'
        self.warning = ''
        self.idle_guard = None
        self.idle_warning = ''
        self.light_warning = ''
        self.last_sleep_rgb = None
        self.config = defaults()
        self.source = 'unknown'
        self.armed = False
        self.fds = {}
        self.owner = None
        self.locking = None
        self.lock_on_close = False
        self.sleep_on_close = False
        self.active = None
        self.sleeping = False
        self.restore_pending = False
        self.play = Playback(session)
        self.timers = {}
        self.sequence = 0
        try:
            self.check_path()
            self.config = validate(json.loads(self.path.read_bytes(),
                                   object_pairs_hook=engine.bridge._unique), engine.bridge)
        except FileNotFoundError:
            pass
        except (ValueError, TypeError, OSError, RecursionError, KeyError):
            self.warning = '电源设置读取失败，当前跟随系统。'

    def check_path(self):
        st = self.path.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_size > 16384:
            raise ValueError('power file')

    def state(self):
        self.source = 'unknown'
        if self.desktop is None:
            self.desktop = self.factory(self.post)
        source, closed, locked, path = self.desktop.state()
        self.source = source
        return closed, locked, path

    def cancel(self, key):
        timer = self.timers.pop(key,None)
        if timer:
            timer[1].cancel()

    def schedule(self, key, seconds):
        self.cancel(key)
        self.sequence += 1
        token = self.sequence
        timer = threading.Timer(seconds, self.post, args=((key,token),))
        timer.daemon = True
        self.timers[key] = (token, timer)
        timer.start()

    def release(self, kind):
        fd = self.fds.pop(kind, None)
        if fd is not None:
            os.close(fd)
        if kind == 'handle-lid-switch':
            self.release_idle()
            self.cancel('lock')
            self.cancel('suspend')
            self.sleep_on_close = False
            self.locking = None
            self.lock_on_close = False
            self.owner = None

    def acquire(self, kind):
        if kind not in self.fds:
            self.fds[kind] = self.desktop.acquire(kind)

    def release_idle(self):
        if self.idle_guard:
            guard, self.idle_guard = self.idle_guard, None
            guard.close()
            print('Lid idle protection released', flush=True)

    def protect_idle(self):
        previous = self.idle_warning
        try:
            required = self.desktop.idle_policy(self.source)
            if required is None:
                self.release_idle()
                self.idle_warning = LOW_BATTERY
            else:
                if self.idle_guard and self.idle_guard.needs_session != required:
                    self.release_idle()
                if not self.idle_guard:
                    self.idle_guard = self.desktop.guard(required)
                    print('Lid closed and locked:', self.source,
                          'idle protection active, GNOME timer:', required, flush=True)
                self.idle_warning = ''
        except DEVICE_ERRORS:
            self.release_idle()
            self.idle_warning = IDLE_FAILED
        if self.idle_warning and previous != self.idle_warning:
            print(self.idle_warning, flush=True)

    def restore(self, *, wake=False):
        self.release_idle()
        self.cancel('pulse')
        self.active = None
        if self.light_warning == LIGHT_LIMIT:
            self.light_warning = ''
        if not self.play.restore(retry=wake):
            # A waking controller may reject the first frame. Retry only a
            # rejected output on the existing connection. Keep the playlist
            # snapshot and block competing writes until the final attempt.
            if wake and self.play.keys:
                if self.session.ready():
                    self.restore_pending = True
                    self.schedule('wake-retry', .8)
                    return
                # A later channel closed the pipe. Discard any earlier
                # pending output too, without attempting to reconnect.
                self.play.restore()
            self.light_warning = RESTORE_FAILED

    def pulse_timing(self):
        if not self.active or not self.play.pulsing or 'matrix' not in self.play.keys:
            return None
        matrix = self.config[self.active]['matrix']
        timing = matrix['timing'].get(matrix['mode'])
        return timing if timing and timing['intermittent'] else None

    def clear(self):
        self.release('handle-lid-switch')
        self.release('sleep')
        self.armed = False
        self.cancel('wake')
        self.cancel('wake-retry')
        self.cancel('settle')
        self.restore_pending = False
        self.restore()

    def stop(self):
        try:
            if self.desktop:
                self.desktop.stop()
        finally:
            with self.session.lock:
                self.sleeping = False
                self.clear()

    def yield_lid(self, warning=''):
        self.release('handle-lid-switch')
        self.restore()
        if warning:
            self.armed = False
            self.warning = warning

    def sleep_action(self, closed, path, settled):
        # Only an observed open lid arms the next close. Changing power
        # source, relaunching or waking with the lid shut must never suspend.
        if not closed:
            self.cancel('suspend')
            self.cancel('lock')
            self.locking = None
            self.lock_on_close = False
            if self.active:
                self.restore()
            if not self.sleep_on_close and not self.desktop.can_suspend():
                return self.yield_lid(NO_SLEEP)
            self.acquire('handle-lid-switch')
            self.owner = path
            self.sleep_on_close = True
            if self.warning == NO_SLEEP:
                self.warning = ''
            return
        if 'suspend' in self.timers:
            return
        if self.owner != path or not self.sleep_on_close:
            return self.yield_lid()
        if not settled:
            return
        self.sleep_on_close = False
        self.schedule('suspend', 8)
        try:
            self.desktop.suspend(path, self.timers['suspend'][0])
        except (GLib.Error, RuntimeError, OSError):
            self.yield_lid(SLEEP_FAILED)

    def reconcile(self, reported=False, expired=False, settled=False):
        # No subscriptions, inhibitors or timers for an untouched installation.
        if not enabled(self.config):
            self.stop()
            if reported:
                self.state()
            return
        if not self.desktop:
            self.desktop = self.factory(self.post)
        self.desktop.start()
        if self.sleeping or self.restore_pending:
            return
        closed, locked, path = self.state()
        if not closed or self.config[self.source]['action'] not in RUN:
            if self.idle_warning == IDLE_FAILED:
                self.idle_warning = '上次合盖未能阻止空闲挂起，请检查桌面电源服务。'
            elif self.idle_warning == LOW_BATTERY:
                self.idle_warning = ''
        if self.warning in ('电源控制暂不可用，已交还系统。', LOCK_DISABLED):
            self.warning = ''
        p = self.config[self.source]
        auto = p['action'] == 'auto'
        self.armed = p['action'] == 'sleep' or p['action'] in RUN
        if p['sleepMatrix']=='off' and self.play.available('matrix'):
            try:
                self.acquire('sleep')
            except DEVICE_ERRORS:
                self.light_warning = LIGHT_LIMIT
        else:
            self.release('sleep')
        if not self.armed or self.owner not in (None,path):
            return self.yield_lid()
        if p['action'] == 'sleep':
            return self.sleep_action(closed, path, settled)
        if closed and (self.sleep_on_close or 'suspend' in self.timers):
            return self.yield_lid()
        self.sleep_on_close = False
        self.cancel('suspend')
        if auto and not self.desktop.can_lock():
            return self.yield_lid(LOCK_DISABLED)
        if not closed:
            # Auto has to claim the open switch ahead of the closing event.
            # A legacy 'awake' profile still requires a lock *before* closing.
            if not auto and not locked:
                return self.yield_lid()
            self.cancel('lock')
            self.locking = None
            if self.active:
                self.restore()
            self.acquire('handle-lid-switch')
            self.owner = path
            # An unlock and a lid event may arrive together. Evaluate whether
            # a lock is needed at close, not from the last open-lid snapshot.
            self.lock_on_close = auto
            return
        # A lid already closed at startup, after resume or at a session
        # change never authorizes a lock, even if a delayed signal arrives.
        if self.owner != path:
            return
        if self.locking and not auto:
            return self.yield_lid()
        if not locked:
            if not auto or self.active or not self.lock_on_close:
                return self.yield_lid()
            if expired:
                return self.yield_lid(LOCK_MISSED)
            if not self.locking:
                self.locking = path
                try:
                    self.desktop.lock(path)
                except (OSError, RuntimeError, GLib.Error):
                    return self.yield_lid(LOCK_MISSED)
                self.schedule('lock', 4)
            return
        self.cancel('lock')
        self.locking = None
        self.lock_on_close = False
        if self.warning == LOCK_MISSED:
            self.warning = ''
        self.protect_idle()
        if self.active == self.source:
            return
        # Replace temporary scenes directly. Cycling through the normal profile
        # would briefly restart its animation and lose the paused playlist.
        self.cancel('pulse')
        self.active = self.source
        self.light_warning = ''
        if not self.play.start(p, battery=self.source == 'battery'):
            self.light_warning = LIGHT_LIMIT
        timing = self.pulse_timing()
        if timing:
            self.shown = True
            self.schedule('pulse', timing['duration'])

    def event(self, key, reported=False):
        with self.session.lock:
            try:
                if type(key) is tuple:
                    key, token = key
                    if self.timers.get(key,(None,))[0] != token:
                        return
                    del self.timers[key]
                if key != 'refresh' and not enabled(self.config):
                    # Discard signals already queued before the user disabled profiles.
                    return
                if key == 'session-manager':
                    self.release_idle()
                if key == 'reset':
                    self.clear()
                    self.sleeping = False
                if key == 'suspend':
                    # The call failed, or no PrepareForSleep arrived. A stale
                    # callback cannot consume a newer request's timeout token.
                    return self.yield_lid(SLEEP_FAILED)
                if key == 'lid' and enabled(self.config):
                    # UPower and logind can publish the same transition in either order.
                    self.schedule('settle',.4)
                if key == 'sleep':
                    if self.sleeping:
                        return
                    resleep = self.restore_pending
                    if self.warning == SLEEP_FAILED:
                        self.warning = ''
                    self.sleeping = True
                    self.armed = False
                    self.release('handle-lid-switch')
                    self.cancel('wake')
                    self.cancel('wake-retry')
                    self.cancel('settle')
                    self.cancel('pulse')
                    self.active = None
                    self.restore_pending = False
                    try:
                        # If another sleep begins inside the wake delay, the
                        # old sleep delay lock is already gone. Keep the saved
                        # overlay until wake instead of restarting it now.
                        if resleep:
                            return
                        # Defer any RGB restoration to wake, particularly when
                        # RGB was stopped on battery. Never block manual sleep.
                        if 'sleep' in self.fds and self.play.available('matrix'):
                            if not self.play.start(self.config[self.source],sleep=True):
                                self.light_warning = LIGHT_LIMIT
                        elif not self.play.restore(matrix_only=True):
                            self.light_warning = RESTORE_FAILED
                    finally:
                        self.release('sleep')
                    return
                if key == 'resume':
                    if self.restore_pending:
                        return
                    self.sleeping = False
                    self.restore_pending = True
                    self.schedule('wake',1.1)
                    return
                if key in ('wake', 'wake-retry'):
                    self.restore_pending = False
                    # The EC can relight either area even when the sleep profile
                    # did not write to it. Reassert the pause once, after resume.
                    if key == 'wake' and self.play.underlay:
                        self.play.keys.update(self.play.underlay.keys)
                    self.restore(wake=key == 'wake')
                self.reconcile(reported, expired=key=='lock', settled=key=='settle')
                if key == 'pulse' and 'pulse' not in self.timers:
                    timing = self.pulse_timing()
                    if not timing:
                        return
                    self.shown = not self.shown
                    try:
                        self.play.pulse(self.shown)
                    except DEVICE_ERRORS:
                        self.light_warning = LIGHT_LIMIT
                        self.play.pulsing = False
                        return
                    delay = timing['duration'] if self.shown else timing['interval'] - timing['duration']
                    self.schedule('pulse', delay)
            except (OSError, RuntimeError, GLib.Error, ValueError, KeyError, TypeError):
                self.warning = '电源控制暂不可用，已交还系统。'
                try:
                    self.clear()
                except Exception:
                    pass

    def check_update(self, config):
        """Preflight an already validated config under session.lock, without applying it."""
        if self.active or self.locking or 'suspend' in self.timers or self.sleeping or self.restore_pending:
            return failure('busy','请在开盖恢复后再保存。')
        if enabled(config):
            try:
                closed, _, _ = self.state()
            except (OSError,GLib.Error,RuntimeError):
                return failure('unavailable','系统电源服务暂不可用。')
            if closed:
                return failure('busy','请在开盖恢复后再保存。')
            if any(config[k]['action']=='auto' and self.config[k]['action']!='auto'
                    for k in SOURCES) and not self.desktop.can_lock():
                return failure('no_lock',LOCK_DISABLED)
            if any(config[k]['action']=='sleep' and self.config[k]['action']!='sleep'
                    for k in SOURCES) and not self.desktop.can_suspend():
                return failure('no_sleep',NO_SLEEP)
        return None

    def handle(self, msg):
        with self.session.lock:
            if msg['op'] == 'set_power':
                try:
                    config = validate(msg.get('config'),self.engine.bridge)
                except (ValueError, TypeError, KeyError, RecursionError):
                    return failure('invalid','请检查电源和合盖参数。')
                error = self.check_update(config)
                if error:
                    return error
                try:
                    try:
                        self.check_path()
                    except FileNotFoundError:
                        pass
                    self.engine.startup._write(self.path,json.dumps(config,ensure_ascii=False).encode())
                except (ValueError, OSError):
                    return failure('storage','无法保存电源设置。')
                self.config = config
                self.warning = self.idle_warning = self.light_warning = ''
            self.event('refresh',reported=True)
            warning = self.warning or self.idle_warning or self.light_warning
            if not warning and self.source in SOURCES and self.play.missing(self.config[self.source]):
                warning = LIGHT_LIMIT
            return dict(ok=True, source=self.source, config=self.config,
                        idleProtected=self.idle_guard is not None, lastSleepRgb=self.last_sleep_rgb,
                        lidDefaults=self.desktop.lid_defaults() if self.desktop else {},
                        idleSuspend=self.desktop.idle_suspend() if self.desktop else {},
                        autoLock=bool(self.desktop and self.desktop.can_lock()),
                        armed=self.armed, available=self.source in SOURCES, warning=warning)
