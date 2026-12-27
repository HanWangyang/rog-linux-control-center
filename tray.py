#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-only
"""StatusNotifierItem and single per-user owner of the lighting controller."""
import importlib.util
import os
from pathlib import Path
import runpy
import signal
import sys

from gi.repository import Gio, GLib

BASE = Path(__file__).resolve().parent
BUS = 'org.kde.StatusNotifierItem.ROGLighting'
ITEM = 'org.kde.StatusNotifierItem'
MENU = 'com.canonical.dbusmenu'
CONTROL = 'local.rog.Lighting.Tray'
WINDOW = 'local.rog.Lighting'
WATCHER = 'org.kde.StatusNotifierWatcher'
PATH = '/StatusNotifierItem'
MENU_PATH = '/Menu'
V = GLib.Variant
LANGUAGES = {
    'zh-CN': ('ROG 控制中心', '打开控制中心', '仅预览', '退出控制中心', '等待操作完成后即可关闭。', '预览意外退出，请重新打开窗口。'),
    'zh-TW': ('ROG 控制中心', '開啟控制中心', '僅預覽', '結束控制中心', '請等候操作完成後再關閉。', '預覽意外結束，請重新開啟視窗。'),
    'en': ('ROG Linux Control Center', 'Open Control Center', 'Preview only', 'Quit Control Center', 'Wait for the operation to finish before closing.', 'Preview stopped. Reopen the window.'),
    'ja': ('ROG コントロールセンター', 'コントロールセンターを開く', 'プレビューのみ', '終了', '処理が完了してから閉じてください。', 'プレビューが終了しました。開き直してください。')
}
QUICK = {
    'zh-CN': ('临时熄灯', '恢复灯光', '操作未完成，请打开控制中心查看。'),
    'zh-TW': ('暫時熄燈', '恢復燈光', '操作未完成，請開啟控制中心查看。'),
    'en': ('Lights off', 'Restore lights', 'Open Control Center to check the device.'),
    'ja': ('一時消灯', '点灯を再開', 'コントロールセンターを開いてデバイスを確認してください。'),
}
# Theme names, not paths or user-provided strings. The shell renders these
# at panel scale without loading a toolkit or a rasterizer in the tray.
PRESET_SYMBOLS = {
    'home': 'go-home-symbolic', 'code': 'utilities-terminal-symbolic',
    'work': 'folder-documents-symbolic', 'meeting': 'camera-video-symbolic',
    'book': 'user-bookmarks-symbolic', 'game': 'applications-games-symbolic',
    'video': 'audio-headphones-symbolic', 'focus': 'find-location-symbolic',
    'moon': 'weather-clear-night-symbolic', 'coffee': 'media-playback-pause-symbolic',
}
# Infer the closest icon for previously saved names without changing the file.
LEGACY_NAMES = {
    'home': ('日常', 'daily', 'home', '普段'),
    'code': ('编程', '寫程式', 'coding', '開発'),
    'work': ('工作', 'work', '仕事'),
    'meeting': ('会议', '會議', 'meeting', '会議'),
    'book': ('阅读', '閱讀', 'reading', '読書'),
    'game': ('游戏', '遊戲', 'gaming', 'game', 'ゲーム'),
    'video': ('影音', 'media', '音楽'),
    'focus': ('专注', '專注', 'focus', '集中'),
    'moon': ('夜间', '夜間', 'night'),
    'coffee': ('休息', 'break', '休憩'),
}


def preset_symbol(row):
    icon = row.get('icon')
    if icon is None:
        label = row['name'].casefold()
        icon = next((k for k, names in LEGACY_NAMES.items() if label in names), 'home')
    return PRESET_SYMBOLS.get(icon, PRESET_SYMBOLS['home'])


# Never relay raw helper errors, preset contents or input to the notification daemon.
NOTICES = {
    'busy': ('设备忙，请稍后重试。', '裝置忙碌中，請稍後重試。',
             'The device is busy. Try again shortly.', 'デバイスが使用中です。しばらくしてからお試しください。'),
    'not_ready': ('请先打开控制中心连接设备。', '請先開啟控制中心連接裝置。',
                  'Open Control Center to connect the device.', 'コントロールセンターを開いてデバイスを接続してください。'),
    'no_baseline': ('请先应用一次完整 RGB 灯效，再切换部分灯区。', '請先套用一次完整 RGB 燈效，再切換部分燈區。',
                    'Apply a full RGB effect before changing individual zones.',
                    '先に RGB 全体にライトを適用してから、一部のゾーンを切り替えてください。'),
    'unavailable': ('此快捷方式已失效。', '此捷徑已失效。',
                    'This shortcut is no longer available.', 'このショートカットは利用できません。'),
    'rgb_failed': ('RGB 未能应用，点阵未更改。', 'RGB 套用失敗，點陣未變更。',
                   'RGB failed. AniMe was unchanged.', 'RGB の適用に失敗しました。AniMe の変更はありません。'),
    'rgb_rollback': ('RGB 应用失败，已恢复点阵。', 'RGB 套用失敗，已還原點陣。',
                     'RGB failed. AniMe was restored.', 'RGB の適用に失敗し、AniMe を元に戻しました。'),
    'rgb_partial': ('RGB 应用失败，点阵已更改。', 'RGB 套用失敗，點陣已變更。',
                    'RGB failed. AniMe changed.', 'RGB の適用に失敗しました。AniMe は変更されました。'),
    'matrix_failed': ('点阵应用失败，RGB 未更改。', '點陣套用失敗，RGB 未變更。',
                      'AniMe failed. RGB was unchanged.', 'AniMe の適用に失敗しました。RGB の変更はありません。'),
    'matrix_rollback': ('点阵未能应用，已恢复 RGB。', '點陣套用失敗，已還原 RGB。',
                        'AniMe failed. RGB was restored.', 'AniMe の適用に失敗し、RGB を元に戻しました。'),
    'matrix_partial': ('点阵未能应用，RGB 已更改。', '點陣套用失敗，RGB 已變更。',
                       'AniMe failed. RGB changed.', 'AniMe の適用に失敗しました。RGB は変更されました。'),
    'dark_failed': ('熄灯失败，已恢复灯光。', '熄燈失敗，已恢復燈光。',
                    'Could not turn off the lights. Lighting was restored.', '消灯に失敗し、点灯を再開しました。'),
    'dark_switch_failed': ('切换失败，已保持熄灯。', '切換失敗，已保持熄燈。',
                           'The switch failed. Lights remain off.', '切り替えに失敗しました。消灯を維持します。'),
    'dark_switch_partial': ('部分灯区未能熄灭，请检查设备。', '部分燈區未能熄滅，請檢查裝置。',
                            'Some lights may still be on. Check the device.', '一部のライトを消灯できません。デバイスを確認してください。'),
    'restore_failed': ('未能恢复全部灯效，请检查设备。', '無法還原所有燈效，請檢查裝置。',
                       'Some lights could not be restored. Check the device.', '一部の照明を元に戻せませんでした。デバイスを確認してください。'),
    'disconnected': ('连接已中断，请打开控制中心重新连接。', '連線中斷，請開啟控制中心重新連線。',
                     'Connection lost. Open Control Center to reconnect.', '接続が切れました。コントロールセンターを開いて再接続してください。'),
    'write': ('灯效应用失败，请检查设备。', '燈效套用失敗，請檢查裝置。',
              'Could not apply lighting. Check the device.', '照明を適用できませんでした。デバイスを確認してください。'),
    'startup_warning': ('灯效已发送，但未能保存到下次启动。', '燈效已傳送，但無法儲存至下次啟動。',
                        'Lighting applied but not saved for the next startup.', '照明は適用されましたが、次回起動用に保存できませんでした。'),
}


def read_language(folder):
    path = folder/'language'
    try:
        if path.is_file() and not path.is_symlink() and path.stat().st_size <= 16:
            value = path.read_text('ascii').strip()
            if value in LANGUAGES:
                return value
    except (OSError, UnicodeError):
        pass
    return 'zh-CN'


def _load_artwork():
    spec = importlib.util.spec_from_file_location('app_icon', BASE/'app_icon.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


artwork = _load_artwork()
appearance = artwork.Choice(GLib.get_user_data_dir())


def default_icon():
    original = BASE / 'rog.svg'
    # The installer supplies a content-specific path. Source runs use the SVG directly.
    packaged = BASE / artwork.tray_filename(original.read_bytes())
    return packaged if packaged.is_file() else original


DEFAULT_ICON = default_icon()


ITEM_PROPS = {
    'Category': V('s', 'Hardware'),
    # Stable GNOME tray identity. The localized name comes from Title.
    'Id': V('s', 'rog-lighting'),
    'Title': V('s', 'ROG 控制中心'),
    'Status': V('s', 'Active'),
    'WindowId': V('i', 0),
    'ItemIsMenu': V('b', False),
    'Menu': V('o', MENU_PATH),
    'IconName': V('s', str(DEFAULT_ICON)),
    'IconThemePath': V('s', ''),
    'ToolTip': V('(sa(iiay)ss)', ('', [], 'ROG 控制中心', '双击打开控制中心')),
}
MENU_PROPS = {
    'Version': V('u', 3), 'TextDirection': V('s', 'ltr'),
    'Status': V('s', 'normal'), 'IconThemePath': V('as', []),
}


def interface(name, props, methods):
    xml = [f'<node><interface name="{name}">']
    for key, value in props.items():
        xml.append(f'<property name="{key}" type="{value.get_type_string()}" access="read"/>')
    for method, (inputs, outputs) in methods.items():
        xml.append(f'<method name="{method}">')
        for direction, args in (('in', inputs), ('out', outputs)):
            xml.extend(f'<arg type="{t}" direction="{direction}"/>' for t in args.split())
        xml.append('</method>')
    xml.append('</interface></node>')
    return Gio.DBusNodeInfo.new_for_xml(''.join(xml)).interfaces[0]


ITEM_INFO = interface(ITEM, ITEM_PROPS, {
    'Activate': ('i i', ''), 'SecondaryActivate': ('i i', ''),
    'ContextMenu': ('i i', ''), 'Scroll': ('i s', ''),
    'ProvideXdgActivationToken': ('s', ''),
})
MENU_INFO = interface(MENU, MENU_PROPS, {
    'GetLayout': ('i i as', 'u (ia{sv}av)'),
    'GetGroupProperties': ('ai as', 'a(ia{sv})'),
    'GetProperty': ('i s', 'v'),
    'Event': ('i s v u', ''), 'EventGroup': ('a(isvu)', 'ai'),
    'AboutToShow': ('i', 'b'), 'AboutToShowGroup': ('ai', 'ai ai'),
})
CONTROL_INFO = interface(CONTROL, {}, {'Quit': ('', ''), 'Request': ('s', 's'), 'RestoreSettings': ('s s', 's'), 'RefreshLabels': ('', '')})


def owner(bus, name):
    try:
        return bus.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus',
                             'org.freedesktop.DBus', 'GetNameOwner', V('(s)', (name,)),
                             None, Gio.DBusCallFlags.NONE, 1500, None).unpack()[0]
    except GLib.Error:
        return None


def launch(activation=None):
    if BASE == Path('/opt/rog-lighting'):
        argv = ['/usr/bin/rogcc']
    else:
        argv = ['/usr/bin/python3', '-I', '-B', str(BASE / 'start.py')]
    # Entry points have a fixed path and arguments. The tray never receives
    # browser tokens, coordinates as command arguments, or shell commands.
    launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.NONE)
    launcher.setenv('ROG_LIGHTING_FROM_TRAY', '1', True)
    if activation:
        launcher.setenv('XDG_ACTIVATION_TOKEN', activation, True)
    launcher.spawnv(argv)


def ensure():
    """Run outside the window's cgroup, including on the first manual launch."""
    if (os.geteuid() == 0 or os.getuid() != os.geteuid() or
            os.environ.get('ROG_LIGHTING_FROM_TRAY') == '1' or
            not (os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY')) or
            not os.getenv('DBUS_SESSION_BUS_ADDRESS')):
        return
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        owned, = bus.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus',
                               'org.freedesktop.DBus', 'NameHasOwner', V('(s)', (BUS,)),
                               None, Gio.DBusCallFlags.NONE, 1000, None).unpack()
        if owned:
            return
        # RequestName in main also covers simultaneous activation at login.
        Gio.Subprocess.new(['/usr/bin/systemd-run', '--user', '--collect', '--quiet',
                            '--property=PartOf=graphical-session.target', '/usr/bin/python3', '-I', '-B',
                            str(BASE / 'tray.py')], Gio.SubprocessFlags.NONE)
    except (GLib.Error, OSError):
        # The UI checks ownership before sending any device request.
        pass


class Tray:
    def __init__(self, bus, login=False):
        self.bus = bus
        self.revision = 0
        self.backend = None
        self.rows = {}
        self.actions = {}
        self.next_id = 10
        self.pending = False
        self.language = None
        self.labels()
        self.loop = GLib.MainLoop()
        self.activation = None
        for path, info, props in ((PATH, ITEM_INFO, ITEM_PROPS),
                                  (PATH, CONTROL_INFO, {}),
                                  (MENU_PATH, MENU_INFO, MENU_PROPS)):
            bus.register_object(path, info, self.call,
                                lambda c, s, p, i, key, table=props: table[key], None)
        # Handles a late or restarted GNOME Shell watcher, including login.
        self.watcher = None
        self.retry = None
        self.watch = Gio.bus_watch_name_on_connection(
            bus, WATCHER, Gio.BusNameWatcherFlags.NONE, self.register, self.unwatch)
        if login:
            self.controller(login=True)

    def labels(self):
        language = read_language(Path(GLib.get_user_config_dir())/'rog-lighting')
        changed = self.language is not None and language != self.language
        self.language = language
        image = str(appearance.current()[0] or DEFAULT_ICON)
        if ITEM_PROPS['IconName'].unpack() != image:
            prop = ITEM_PROPS['IconName'] = V('s', image)
            self.bus.emit_signal(None, PATH, 'org.freedesktop.DBus.Properties', 'PropertiesChanged',
                                 V('(sa{sv}as)', (ITEM, {'IconName': prop}, [])))
            self.bus.emit_signal(None, PATH, ITEM, 'NewIcon', None)
        title, launch, *_ = LANGUAGES[language]
        ITEM_PROPS['Title'] = V('s', title)
        ITEM_PROPS['ToolTip'] = V('(sa(iiay)ss)', ('', [], title, launch))
        self.refresh_menu()
        if changed:
            self.bus.emit_signal(None, PATH, ITEM, 'NewTitle', None)
            self.bus.emit_signal(None, PATH, ITEM, 'NewToolTip', None)

    def refresh_menu(self):
        state = self.backend.tray_state() if self.backend else {}
        _, launch, _, quit_label, *_ = LANGUAGES[self.language]
        rows = {0: {'children-display': V('s', 'submenu')}}
        actions = {}
        separator = {'type': V('s', 'separator')}

        def add(action, label, symbol, enabled, checked=None):
            # A cached click must never switch to a replacement in the same slot,
            # nor turn the lights off when the user clicked "resume".
            item = next((i for i, old in self.actions.items() if old == action), None)
            if item is None:
                item = self.next_id
                self.next_id += 1
            actions[item] = action
            rows[item] = {'label': V('s', label), 'icon-name': V('s', symbol), 'enabled': V('b', enabled)}
            if checked is not None:
                rows[item].update({'toggle-type': V('s', 'checkmark'),
                                   'toggle-state': V('i', int(checked))})

        dark = bool(state.get('dark'))
        add(('toggle_dark', dark), QUICK[self.language][int(dark)],
            'display-brightness-symbolic' if dark else 'view-conceal-symbolic', bool(state.get('canDark')))
        if state.get('pinned'):
            rows[5] = separator
            for preset in state['pinned']:
                name = preset['name'].replace('_', '__')
                add((preset['id'], preset), name, preset_symbol(preset), state['enabled'],
                    not dark and preset['id'] == state.get('active'))
        rows[3] = separator
        rows[1] = {'label': V('s', launch), 'icon-name': V('s', 'preferences-color-symbolic')}
        rows[4] = {'label': V('s', quit_label), 'icon-name': V('s', 'application-exit-symbolic')}
        old, self.rows, self.actions = self.rows, rows, actions
        if list(old.items()) == list(rows.items()):
            return
        self.revision += 1
        if not old:
            return
        # AppIndicator caches label, enabled and toggle-state separately from layout.
        updates = [(i, props) for i, props in rows.items() if i in old and old[i] != props]
        if updates:
            self.bus.emit_signal(None, MENU_PATH, MENU, 'ItemsPropertiesUpdated',
                                 V('(a(ia{sv})a(ias))', (updates, [])))
        if list(rows) != list(old):
            self.bus.emit_signal(None, MENU_PATH, MENU, 'LayoutUpdated', V('(ui)', (self.revision, 0)))

    def controller(self, login=False):
        if self.backend is None:
            spec = importlib.util.spec_from_file_location('resident', BASE/'resident.py')
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            self.backend = module.Controller(login)
            self.backend.on_change = self.refresh_menu
            self.refresh_menu()
        return self.backend

    def unwatch(self, *_):
        if self.watcher:
            self.watcher.cancel()
            self.watcher = None
        if self.retry:
            GLib.source_remove(self.retry)
            self.retry = None

    def register(self, bus, name, owner):
        self.unwatch()
        self.watcher = Gio.Cancellable()
        self.announce(owner, 0)

    def announce(self, owner, attempt):
        self.retry = None
        # Use the sender's unique connection plus object path, like AppIndicator.
        # GNOME may still be removing the previous process for ~500 ms. Sharing
        # its well-known name as an icon ID loses the icon on a fast restart.
        self.bus.call(owner, '/StatusNotifierWatcher', WATCHER, 'RegisterStatusNotifierItem',
                      V('(s)', (PATH,)), None, Gio.DBusCallFlags.NO_AUTO_START,
                      10000, self.watcher, self.registered, (owner, attempt, self.watcher))
        return GLib.SOURCE_REMOVE

    def registered(self, bus, result, context):
        owner, attempt, watcher = context
        try:
            bus.call_finish(result)
        except GLib.Error as exc:
            if watcher.is_cancelled():
                return
            # A watcher may acquire its name before exporting its object.
            # Retry transient failure only, with no steady-state polling.
            if attempt < 3:
                self.retry = GLib.timeout_add(750 * 2**attempt, self.announce, owner, attempt+1)
            else:
                print('无法注册桌面托盘。', exc, file=sys.stderr)

    def open(self, sender):
        # Pass GNOME's one-shot Wayland focus hint only to the next launch
        # from the same sender. This is unrelated to device authorization.
        activation, self.activation = self.activation, None
        token = None
        if activation and activation[0] == sender and GLib.get_monotonic_time() < activation[1]:
            token = activation[2]
        launch(token)

    def shortcut_done(self, reply):
        self.pending = False
        self.refresh_menu()
        window = owner(self.bus, WINDOW)
        if window:
            self.bus.emit_signal(window, PATH, CONTROL, 'LightsChanged', None)
        if reply.get('ok') and not reply.get('warning'):
            return
        texts = NOTICES.get(reply.get('code'))
        detail = texts[('zh-CN', 'zh-TW', 'en', 'ja').index(self.language)] if texts else QUICK[self.language][2]
        title = LANGUAGES[self.language][0]
        self.bus.call('org.freedesktop.Notifications', '/org/freedesktop/Notifications',
                      'org.freedesktop.Notifications', 'Notify',
                      V('(susssasa{sv}i)', (title, 0, ITEM_PROPS['IconName'].unpack(), title,
                                            GLib.markup_escape_text(detail), [], {}, -1)),
                      None, Gio.DBusCallFlags.NO_AUTO_START, 2000, None, None)

    def event(self, sender, item, action):
        # GNOME AppIndicator owns the watcher and sends menu clicks over the
        # same session connection. Other menu clients can only inspect rows.
        if action != 'clicked' or sender != owner(self.bus, WATCHER):
            return
        if item == 1:
            self.open(sender)
        elif item == 4:
            GLib.idle_add(self.loop.quit)
        elif not self.pending and item in self.actions and self.rows[item]['enabled'].unpack():
            self.pending = True
            try:
                self.backend.shortcut(self.actions[item][0], self.shortcut_done)
            except (ValueError, RuntimeError):
                self.shortcut_done({'ok': False})

    def menu(self, sender, method, args):
        def properties(item, names):
            return {k: v for k, v in self.rows[item].items() if not names or k in names}

        if method == 'GetLayout':
            root, depth, names = args
            children = []
            if root == 0 and depth != 0:
                children = [V('(ia{sv}av)', (i, properties(i, names), []))
                            for i in self.rows if i]
            return V('(u(ia{sv}av))', (self.revision, (root, properties(root, names), children)))
        if method == 'GetGroupProperties':
            ids, names = args
            rows = [(i, properties(i, names)) for i in (ids or self.rows) if i in self.rows]
            return V('(a(ia{sv}))', (rows,))
        if method == 'GetProperty':
            return V('(v)', (self.rows[args[0]][args[1]],))
        if method == 'AboutToShow':
            return V('(b)', (False,))
        if method == 'AboutToShowGroup':
            return V('(aiai)', ([], [i for i in args[0] if i not in self.rows]))
        if method == 'Event':
            self.event(sender, *args[:2])
        if method == 'EventGroup':
            errors = []
            for item, action, _, _ in args[0]:
                if item not in self.rows:
                    errors.append(item)
                else:
                    self.event(sender, item, action)
            return V('(ai)', (errors,))
        return None

    def call(self, connection, sender, path, iface, method, params, request):
        result = None
        try:
            if iface == MENU:
                result = self.menu(sender, method, params.unpack())
            elif iface == CONTROL and method == 'Quit':
                GLib.idle_add(self.loop.quit)
            elif iface == CONTROL and method in ('Request', 'RefreshLabels', 'RestoreSettings'):
                # Never grant a preview, a menu client, or a different session
                # bus peer control via an existing unlocked device handle.
                if sender != owner(connection, WINDOW):
                    request.return_dbus_error(CONTROL + '.Denied', '仅允许本机灯控窗口操作。')
                    return
                if method == 'RefreshLabels':
                    self.labels()
                    request.return_value(None)
                    return
                if method == 'RestoreSettings':
                    self.controller().submit_restore(*params.unpack(), request)
                else:
                    self.controller().submit(params.unpack()[0], request)
                return
            elif iface == ITEM and method == 'ProvideXdgActivationToken':
                token, = params.unpack()
                if 0 < len(token) <= 2048:
                    self.activation = sender, GLib.get_monotonic_time()+2_000_000, token
            elif iface == ITEM and method in ('Activate', 'SecondaryActivate'):
                self.open(sender)
        except (KeyError, GLib.Error, ValueError):
            request.return_dbus_error(CONTROL + '.Error', '菜单点击或启动应用失败。')
            return
        request.return_value(result)

    def run(self):
        for sig in (signal.SIGTERM, signal.SIGINT):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, self.loop.quit)
        self.loop.run()
        Gio.bus_unwatch_name(self.watch)
        self.unwatch()
        if self.backend:
            self.backend.close()
        self.bus.flush_sync(None)


def main():
    if os.geteuid() == 0 or os.getuid() != os.geteuid() or sys.argv[1:] not in ([], ['--quit'], ['--login']):
        return 2
    # Direct tray starts, including restored sessions, need the same gate.
    if sys.argv[1:] != ['--quit'] and runpy.run_path(str(BASE/'startup.py'))['host_issue']():
        return 0
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    if sys.argv[1:] == ['--quit']:
        try:
            bus.call_sync(BUS, PATH, CONTROL, 'Quit', None, None,
                          Gio.DBusCallFlags.NO_AUTO_START, 2000, None)
        except GLib.Error as exc:
            if not (exc.matches(Gio.dbus_error_quark(), Gio.DBusError.NAME_HAS_NO_OWNER)
                    or exc.matches(Gio.dbus_error_quark(), Gio.DBusError.SERVICE_UNKNOWN)):
                raise
        return 0
    code, = bus.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus',
                          'org.freedesktop.DBus', 'RequestName', V('(su)', (BUS, 4)),
                          None, Gio.DBusCallFlags.NONE, 2000, None).unpack()
    if code == 1:  # DBUS_REQUEST_NAME_REPLY_PRIMARY_OWNER. Never queue duplicates.
        Tray(bus, '--login' in sys.argv).run()
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except GLib.Error as exc:
        sys.exit(str(exc))
