#!/usr/bin/python3 -I
# SPDX-License-Identifier: GPL-3.0-only
"""GTK window. The controller and its playback outlive this process."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

if os.geteuid()==0 or os.getuid()!=os.geteuid():
    sys.exit("请以普通用户启动界面，不要使用 sudo。")

# The two independent previews run at 22 Hz. One Skia GPU painter is
# sufficient here and avoids duplicating tile buffers in WebKitGTK.
# This affects only the desktop process tree. Honour explicit overrides.
os.environ.setdefault("WEBKIT_SKIA_GPU_PAINTING_THREADS", "1")

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("WebKit", "6.0")
from gi.repository import Gtk, Gdk, GLib, Gio, WebKit

BASE = Path(__file__).resolve().parent
URI = (BASE/"index.html").as_uri()
# Short task switches should be instant. Only a minimized resident client
# may surrender its renderer; the tray owns hardware and animation timing.
PARK_DELAY_MS = 8000


def load(name):
    spec = importlib.util.spec_from_file_location(name, BASE/(name+".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


engine = load("engine")
indicator = load("tray")
artwork = indicator.artwork
DeviceSession = engine.DeviceSession
bridge, startup, access = engine.bridge, engine.startup, engine.access
validate_config, device_state = engine.validate_config, engine.device_state
read_presets, change_presets = engine.read_presets, engine.change_presets


THEMES = ('system', 'light', 'dark')


def read_theme(folder):
    path = folder/'theme'
    try:
        if path.is_file() and not path.is_symlink() and path.stat().st_size <= 16:
            value = path.read_text('ascii').strip()
            if value in THEMES:
                return value
    except (OSError, UnicodeError):
        pass
    # Keep the desktop's existing palette until a user chooses to follow the OS.
    return 'dark'


class DesktopScheme:
    """Read the portal once and watch for changes only while the UI is open."""
    SERVICE = 'org.freedesktop.portal.Desktop'
    PATH = '/org/freedesktop/portal/desktop'
    SETTINGS = 'org.freedesktop.portal.Settings'
    APPEARANCE = 'org.freedesktop.appearance'

    def __init__(self, bus, changed):
        self.bus = bus
        self.changed = changed
        self.portal = 0
        self.gnome = None
        source = Gio.SettingsSchemaSource.get_default()
        schema = source and source.lookup('org.gnome.desktop.interface', True)
        desktop = os.environ.get('XDG_CURRENT_DESKTOP', '').lower().split(':')
        if 'gnome' in desktop and schema and schema.has_key('color-scheme') and schema.has_key('gtk-theme'):
            self.gnome = Gio.Settings.new_full(schema, None, None)
            self.handlers = [self.gnome.connect('changed::'+key, self.refresh)
                             for key in ('color-scheme', 'gtk-theme')]
        if bus:
            self.watch = bus.signal_subscribe(self.SERVICE, self.SETTINGS, 'SettingChanged',
                self.PATH, self.APPEARANCE, Gio.DBusSignalFlags.NONE, self.setting_changed)
            try:
                # Read also works on older portals. Variant.unpack handles the nested variant.
                reply = bus.call_sync(self.SERVICE, self.PATH, self.SETTINGS, 'Read',
                    GLib.Variant('(ss)', (self.APPEARANCE, 'color-scheme')),
                    GLib.VariantType.new('(v)'), Gio.DBusCallFlags.NO_AUTO_START, 150, None)
                self.portal = reply.unpack()[0]
            except GLib.Error:
                pass
        self.dark = self.prefer_dark()

    def prefer_dark(self):
        if type(self.portal) is int and self.portal in (1, 2):
            return self.portal == 1
        if self.gnome:
            scheme = self.gnome.get_string('color-scheme')
            if scheme in ('prefer-light', 'prefer-dark'):
                return scheme == 'prefer-dark'
            # Ubuntu reports no preference for Standard. Read the desktop's
            # theme, never the per-process GTK override set by this window.
            name = self.gnome.get_string('gtk-theme').lower()
            if name:
                return 'dark' in name or name.endswith('inverse')
        return True

    def setting_changed(self, bus, sender, path, interface, name, parameters, *_):
        if parameters.get_type_string() == '(ssv)':
            namespace, key, value = parameters.unpack()
            if namespace == self.APPEARANCE and key == 'color-scheme':
                self.portal = value
                self.refresh()

    def refresh(self, *_):
        dark = self.prefer_dark()
        if self.dark != dark:
            self.dark = dark
            self.changed()

    def close(self):
        if self.bus:
            self.bus.signal_unsubscribe(self.watch)
        if self.gnome:
            for handler in self.handlers:
                self.gnome.disconnect(handler)


def _launch_area(display):
    # X11 knows the primary output and the space left by panels and docks.
    # Other backends may expose only monitor geometry and own all placement.
    primary = getattr(display, 'get_primary_monitor', None)
    monitor = (primary() if primary else None) or display.get_monitors().get_item(0)
    if not monitor:
        return None, 1160, 806
    screen = monitor.get_geometry()
    area = monitor.get_workarea() if hasattr(monitor, 'get_workarea') else screen
    if area.width <= 0 or area.height <= 0:
        area = screen
    w = min(1460, max(740, min(screen.width - 72, area.width - 32)))
    h = min(1100, max(540, min(screen.height - 98, area.height - 48)))
    return area, w, h


def _place_once(surface, area):
    # GTK4 has no portable position setter. Leave native Wayland to its compositor.
    if not area or not hasattr(surface, 'get_xid'):
        return

    def place(s, width, height):
        if width <= 1 or height <= 1:
            return
        s.disconnect(handler)
        state = Gdk.ToplevelState
        if not s.get_mapped() or s.get_state() & (state.MAXIMIZED | state.FULLSCREEN | state.TILED | state.MINIMIZED):
            return
        # Surface dimensions include GTK's client-side decorations. Leave 40%
        # of the spare height above the window and 60% below it.
        scale = s.get_scale_factor()
        x = (area.x + max(0, area.width - width) // 2) * scale
        y = (area.y + max(0, area.height - height) * 2 // 5) * scale
        import ctypes as c
        try:
            x11 = c.CDLL('libX11.so.6')
            x11.XOpenDisplay.argtypes = [c.c_char_p]
            x11.XOpenDisplay.restype = c.c_void_p
            x11.XMoveWindow.argtypes = [c.c_void_p, c.c_ulong, c.c_int, c.c_int]
            x11.XCloseDisplay.argtypes = [c.c_void_p]
        except (OSError, AttributeError):
            return
        display = s.get_display()
        display.flush()
        connection = x11.XOpenDisplay(display.get_name().encode())
        if connection:
            try:
                x11.XMoveWindow(connection, s.get_xid(), x, y)
            finally:
                x11.XCloseDisplay(connection)

    # Immediately after present() GTK may still report a 1x1 surface.
    handler = surface.connect('layout', place)
    place(surface, surface.get_width(), surface.get_height())


class Lighting(Gtk.Application):
    def __init__(self,preview=False, *, resident=False):
        super().__init__(application_id="local.rog.LightingPreview" if preview else "local.rog.Lighting",
                         flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.host_issue=''
        self.preview=preview
        self.tray=indicator if resident and not preview else None
        self.language=indicator.read_language(engine.STATE.parent)
        self.theme=read_theme(engine.STATE.parent)
        self.scheme=None
        self.watch=None
        self.change_watch=None
        self.owner=None
        self.waiting=[]
        self.pending=0
        self.backups=None
        if not self.tray:
            self.session=DeviceSession()
            if not preview:self.session.connect_settings()
        self.connect("shutdown",self.shutdown_session)
        self.busy=False
        self.window=None
        self.web=self.manager=None
        self.minimized=False
        self.park_timer=0
        self.parked=None
        self.visibility_id=0

    def shutdown_session(self,*_):
        self._cancel_park()
        if self.scheme:
            self.scheme.close()
        if self.watch:
            Gio.bus_unwatch_name(self.watch)
        if self.change_watch:
            self.get_dbus_connection().signal_unsubscribe(self.change_watch)
        if not self.tray:
            self.session.close()

    def connected(self, bus, name, owner):
        self.owner=owner
        # Only the tray that owns this session can request a UI refresh.
        # No payload is passed to WebKit. It reconciles via the normal status API.
        self.change_watch=bus.signal_subscribe(owner,self.tray.CONTROL,'LightsChanged',
            self.tray.PATH,None,Gio.DBusSignalFlags.NONE,self.lights_changed)
        waiting,self.waiting=self.waiting,[]
        for num,msg in waiting:
            self.remote(num,{key:value for key,value in msg.items() if key!='id'})

    def lights_changed(self,bus,sender,*_):
        if self.owner and sender==self.owner:
            self.javascript('window.rogLightsChanged?.()')

    def refresh_labels(self):
        if self.tray and self.owner:
            self.get_dbus_connection().call(self.owner,self.tray.PATH,self.tray.CONTROL,
                'RefreshLabels',None,None,Gio.DBusCallFlags.NO_AUTO_START,2000,None,None)

    def disconnected(self,*_):
        # Ignore initial discovery. Once attached, quitting the tray is the
        # explicit exit action for both the controller and its control window.
        if self.owner:
            self.quit()

    def timeout(self):
        if self.waiting and not self.owner:
            waiting,self.waiting=self.waiting,[]
            for num,_ in waiting:
                self.respond(num,dict(ok=False,error='灯控后台未启动，请关闭窗口后重试。'))
        return GLib.SOURCE_REMOVE

    def remote(self,num,msg):
        if not self.owner:
            if len(self.waiting)>=8:
                raise ValueError('正在连接灯控后台。')
            if not self.waiting:
                GLib.timeout_add_seconds(8,self.timeout)
            self.waiting.append((num,msg))
            return
        source=self.web
        def done(bus,result):
            try:
                reply=json.loads(bus.call_finish(result).unpack()[0])
            except (GLib.Error,ValueError,TypeError):
                reply=dict(ok=False,error='灯控后台连接中断，请重新打开控制中心。')
            if write:
                self.pending-=1
            # A newly loaded page has a fresh request-number sequence.
            if source is self.web:
                self.respond(num,reply)
        write=msg['op'] in ('apply','apply_combo','apply_parts','toggle_dark','set_startup','set_power','sleep_rgb','unlock','connect','remember','forget')
        if write:
            self.pending+=1
        raw=json.dumps(msg,ensure_ascii=False,separators=(',',':'))
        self.get_dbus_connection().call(self.owner,self.tray.PATH,self.tray.CONTROL,'Request',
            GLib.Variant('(s)',(raw,)),GLib.VariantType.new('(s)'),Gio.DBusCallFlags.NO_AUTO_START,
            180000,None,done)

    def do_activate(self):
        if self.window:
            self.window.present()
            return
        if self.tray:
            self.watch=Gio.bus_watch_name_on_connection(self.get_dbus_connection(),self.tray.BUS,
                Gio.BusNameWatcherFlags.NONE,self.connected,self.disconnected)
            self.tray.ensure()
        self.scheme=DesktopScheme(self.get_dbus_connection(), self._scheme_changed)
        self.window=win=Gtk.ApplicationWindow(application=self,title=indicator.LANGUAGES[self.language][0])
        win.add_css_class('rog-control')
        self.icon_theme = Gtk.IconTheme.get_for_display(win.get_display())
        self.icon_search = self.icon_theme.get_search_path()
        self.refresh_icon()
        css=Gtk.CssProvider()
        css.load_from_data(b"""window.rog-control, .rog-control headerbar { background-color:#121319; color:#e3e4ec; }
          .rog-control headerbar { min-height:34px; padding:0 6px; box-shadow:none; border:none;
                      border-bottom:1px solid #22242b; background-image:none; }
          .rog-control headerbar label { color:#a9abb6; font:600 12px 'Ubuntu Sans'; letter-spacing:0.7px; }
          .rog-control headerbar windowcontrols button { min-height:22px; min-width:22px; padding:2px; margin:0 1px; }
          .rog-control headerbar windowcontrols button image {background:transparent; }
          .rog-control headerbar windowcontrols button:hover image {background-color:#34353c;}
          window.rog-light, .rog-light headerbar { background-color:#eceef2; color:#191c26; }
          .rog-light headerbar { border-bottom-color:#c6cdd8; }
          .rog-light headerbar label { color:#586173; }
          .rog-light headerbar windowcontrols button { color:#41495b; }
          .rog-light headerbar windowcontrols button:hover image {background-color:#e5e9f0;}""")
        Gtk.StyleContext.add_provider_for_display(win.get_display(),css,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        header=Gtk.HeaderBar()
        header.set_title_widget(Gtk.Label(label='ROG Linux Control Center' if not self.preview else
                                          'ROG Linux Control Center    /    '+indicator.LANGUAGES[self.language][2]))
        win.set_titlebar(header)
        area,w,h=_launch_area(win.get_display())
        win.set_default_size(w,h)
        win.set_size_request(740,510)
        win.connect("close-request",self.close_request)
        self._mount()
        win.present()
        surface=win.get_surface()
        if isinstance(surface,Gdk.Toplevel):
            _place_once(surface,area)
            surface.connect('notify::state',self.visibility)

    def _apply_theme(self):
        dark = self.scheme.dark if self.theme == 'system' else self.theme == 'dark'
        Gtk.Settings.get_default().props.gtk_application_prefer_dark_theme = dark
        if dark:
            self.window.remove_css_class('rog-light')
        else:
            self.window.add_css_class('rog-light')
        if self.web is not None:
            bg = Gdk.RGBA()
            bg.parse('#111217' if dark else '#eceef2')
            self.web.set_background_color(bg)

    def _scheme_changed(self):
        if not self.window:
            return
        if self.theme == 'system':
            self._apply_theme()
        self.javascript('window.rogSystemDark='+json.dumps(self.scheme.dark)
                        +';window.rogThemeChanged?.(window.rogSystemDark)')

    def _scheme_loaded(self, web, event, initial):
        # A change between script injection and setupAppearance may have
        # arrived before the page registered its listener.
        if web is self.web and event == WebKit.LoadEvent.FINISHED and self.scheme.dark != initial:
            self._scheme_changed()

    def _mount(self,restore=None):
        self.manager=mgr=WebKit.UserContentManager()
        initial = 'window.rogInitialLanguage='+json.dumps(self.language)+';'
        initial += 'window.rogInitialTheme='+json.dumps(self.theme)+';'
        initial += 'window.rogSystemDark='+json.dumps(self.scheme.dark)+';'
        if not self.preview:
            selection = indicator.appearance.selection()
            initial += 'window.rogCustomIcon='+json.dumps(selection['icon'])+';'
        mgr.add_script(WebKit.UserScript.new(initial,
            WebKit.UserContentInjectedFrames.TOP_FRAME,WebKit.UserScriptInjectionTime.START,None,None))
        initial_page = os.environ.get('ROGCC_PAGE') or os.environ.get('ROG_LIGHTING_PAGE')
        if restore is not None:
            # Only editor navigation; the authoritative state comes from the tray.
            mgr.add_script(WebKit.UserScript.new('window.rogParkRestore='+json.dumps(restore,allow_nan=False)+';',
                WebKit.UserContentInjectedFrames.TOP_FRAME,WebKit.UserScriptInjectionTime.START,None,None))
        elif initial_page in ('power', 'matrix'):
            flag = 'rogOpenPower' if initial_page == 'power' else 'rogOpenMatrix'
            mgr.add_script(WebKit.UserScript.new(f'window.{flag}=true;',
                WebKit.UserContentInjectedFrames.TOP_FRAME, WebKit.UserScriptInjectionTime.START,None,None))
        mgr.register_script_message_handler("rog",None)
        mgr.connect("script-message-received::rog",self.receive)
        self.web=web=WebKit.WebView(web_context=WebKit.WebContext.new(),
                                   network_session=WebKit.NetworkSession.new_ephemeral(),
                                   user_content_manager=mgr)
        self._apply_theme()
        # One fixed local document. Do not keep a browser-sized resource
        # cache or history snapshots while the window is minimized.
        web.get_context().set_cache_model(WebKit.CacheModel.DOCUMENT_VIEWER)
        settings=web.get_settings()
        settings.set_enable_page_cache(False)
        settings.set_enable_developer_extras(False)
        settings.set_enable_media(False)
        settings.set_enable_webgl(False)
        settings.set_enable_back_forward_navigation_gestures(False)
        settings.set_enable_html5_local_storage(False)
        settings.set_allow_file_access_from_file_urls(False)
        settings.set_allow_universal_access_from_file_urls(False)
        web.connect('decide-policy',self.policy)
        web.connect('load-changed',self._scheme_loaded,self.scheme.dark)
        web.connect('context-menu',lambda *_:True)
        web.connect('web-process-terminated',self.terminated)
        self.window.set_child(web)
        web.load_uri(URI)

    def _cancel_park(self):
        self.visibility_id+=1
        if self.park_timer:
            GLib.source_remove(self.park_timer)
            self.park_timer=0

    def visibility(self,surface,*_):
        self._minimize(bool(surface.get_state() & Gdk.ToplevelState.MINIMIZED))

    def _minimize(self,hidden):
        if not self.window or hidden==self.minimized:
            return
        self.minimized=hidden
        self._cancel_park()
        if self.parked is not None:
            restore,self.parked=self.parked,None
            self._mount(restore)
            return
        self.javascript('window.rogVisibility?.('+json.dumps(not hidden)+')')
        if hidden and self.tray and self.owner:
            self.park_timer=GLib.timeout_add(PARK_DELAY_MS,self._try_park)

    def _can_park(self,web,generation):
        return (self.window and self.minimized and generation==self.visibility_id and
                self.tray and self.owner and not (self.busy or self.pending or self.waiting)
                and web is not None and self.web is web and web.get_uri()==URI
                and not web.is_loading())

    def _try_park(self):
        self.park_timer=0
        web,generation=self.web,self.visibility_id
        if self._can_park(web,generation):
            web.evaluate_javascript("JSON.stringify(window.rogParkState?.()??null)",
                                    -1,None,None,None,self._park_result,generation)
        return GLib.SOURCE_REMOVE

    def _park_result(self,web,result,generation):
        # Never throw away an editable document on a slow/failed JS reply,
        # a late callback after unminimize or an outstanding hardware write.
        try:
            raw=web.evaluate_javascript_finish(result).to_string()
            if len(raw)>1024:
                return
            state=json.loads(raw,object_pairs_hook=bridge._unique)
            if type(state) is not dict or state.get('page') not in ('aura','matrix','power'):
                return
            json.dumps(state,allow_nan=False)
        except (GLib.Error,ValueError,TypeError,RecursionError):
            return
        if not self._can_park(web,generation):
            return
        self.parked=state
        self.web=None
        self.manager.unregister_script_message_handler("rog")
        self.manager=None
        self.window.set_child(None)
        # This is a private context. It has no documents other than our UI.
        web.terminate_web_process()

    def terminated(self,web,*_):
        if not self.window or web is not self.web:return
        self._cancel_park()
        if not self.tray and not self.busy:self.session.close()
        self.window.set_child(Gtk.Label(label=indicator.LANGUAGES[self.language][5]))

    def policy(self,web,decision,kind):
        if kind==WebKit.PolicyDecisionType.NEW_WINDOW_ACTION:
            decision.ignore()
            return True
        if kind==WebKit.PolicyDecisionType.NAVIGATION_ACTION:
            if decision.get_navigation_action().get_request().get_uri()!=URI:
                decision.ignore()
                return True
        return False

    def close_request(self,*_):
        if self.busy or self.pending:
            self.notify(indicator.LANGUAGES[self.language][4])
            return True
        self._cancel_park()
        self.window=None
        return False

    def javascript(self,source):
        if self.window and self.web is not None and self.web.get_uri()==URI:
            self.web.evaluate_javascript(source,-1,None,None,None,None,None)
        return GLib.SOURCE_REMOVE

    def notify(self,text):
        self.javascript("window.rogNotice("+json.dumps(text)+")")

    def respond(self,num,reply):
        return self.javascript(f"window.rogResult({num},{json.dumps(reply,ensure_ascii=True)})")

    def complete(self,num,result):
        self.busy=False
        return self.respond(num,result)

    def submit(self,num,op,setting):
        def worker():
            try:
                reply=self.session.request(op,setting)
            except Exception:
                reply=dict(ok=False,error='未能确认设备状态，请重新检测。')
            GLib.idle_add(self.complete,num,reply)
        self.busy=True
        threading.Thread(target=worker,daemon=True).start()

    def refresh_icon(self):
        # GTK 4 and the shell can resolve duplicate hicolor names differently.
        # Prefer the personal choice in this window, keeping the desktop ID.
        path = str(indicator.appearance.icons)
        custom = not self.preview and indicator.appearance.current()[0] is not None
        self.icon_theme.set_search_path(self.icon_search + ([path] if custom else []))
        self.window.set_icon_name(None)
        self.window.set_icon_name(artwork.NAME)

    def choose_icon(self, num, op):
        source = self.web
        self.busy = True

        def finish(**result):
            self.busy = False
            if source is self.web:
                self.respond(num, result)
            return GLib.SOURCE_REMOVE

        def update(png):
            try:
                indicator.appearance.apply(png)
            except artwork.Conflict:
                return finish(ok=False, code='conflict')
            except (OSError, ValueError):
                return finish(ok=False, code='storage')
            self.refresh_icon()
            self.refresh_labels()
            return finish(ok=True, **indicator.appearance.selection())

        def decode(path):
            try:
                png = artwork.raster(Path(path))
            except Exception:
                GLib.idle_add(lambda: finish(ok=False, code='invalid'))
            else:
                GLib.idle_add(update, png)

        def picked(dialog, result):
            try:
                path = dialog.open_finish(result).get_path()
            except GLib.Error as err:
                if (err.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED) or
                        err.matches(Gtk.dialog_error_quark(), Gtk.DialogError.CANCELLED)):
                    return finish(ok=True, cancelled=True)
                return finish(ok=False, code='storage')
            if not path:
                return finish(ok=False, code='invalid')
            threading.Thread(target=decode, args=(path,), daemon=True).start()

        if op == 'icon_reset':
            update(None)
            return
        dialog = Gtk.FileDialog.new()
        images = Gtk.FileFilter.new()
        images.set_name('PNG · JPG · SVG')
        for extension in ('png', 'jpg', 'jpeg', 'svg'):
            images.add_suffix(extension)
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(images)
        dialog.set_filters(filters)
        dialog.open(self.window, None, picked)

    def receive(self,_manager,value):
        if self.web is None or _manager!=self.manager or self.web.get_uri()!=URI or not value.is_string():
            return
        raw=value.to_string()
        if len(raw)>startup.MAX_CONFIG_BYTES:
            return
        num=None
        try:
            msg=json.loads(raw,object_pairs_hook=bridge._unique)
            num=msg['id']
            if type(num) is not int or not 0<num<10**9:
                return
            op=msg["op"]
            if op in ('icon_pick', 'icon_reset'):
                if self.preview or not self.tray or self.busy or self.pending or set(msg) != {'op','id'}:
                    self.respond(num,dict(ok=False,code='busy'))
                    return
                self.choose_icon(num, op)
                return
            if op in ('backup_status','backup_export','backup_import','backup_undo','backup_commit','backup_cancel'):
                if self.preview or not self.tray or not self.owner or self.busy or self.pending:
                    self.respond(num,dict(ok=False,code='busy'))
                    return
                if self.backups is None:
                    self.backups=load('backup_window').Window(self,load,engine)
                self.backups.request(num,op)
                return
            if self.tray and op in ('status','power','set_power','sleep_rgb','startup','set_startup','apply','apply_combo','apply_parts','toggle_dark','unlock','connect','remember','forget','stream_status'):
                self.remote(num,{key:value for key,value in msg.items() if key!='id'})
                return
            if op=='licenses':
                response=engine.licenses()
            elif op=='clock_offset':
                response=engine.clock_offset(msg['timezone'],msg['minute'])
            elif op=='theme':
                if set(msg) != {'id','op','theme'} or msg['theme'] not in THEMES:
                    raise ValueError('无效的外观设置。')
                theme=msg['theme']
                if not self.preview:
                    startup._write(engine.STATE.parent/'theme',(theme+'\n').encode('ascii'))
                self.theme=theme
                self._apply_theme()
                response=dict(ok=True)
            elif op=='language':
                language=msg['language']
                if self.preview or language not in indicator.LANGUAGES:
                    raise ValueError('无法保存语言设置。')
                startup._write(engine.STATE.parent/'language',(language+'\n').encode('ascii'))
                self.language=language
                self.window.set_title(indicator.LANGUAGES[language][0])
                self.refresh_labels()
                response=dict(ok=True)
            elif op=="status":
                device = (dict(aura=False, matrix=False, brightness=None, hostIssue=self.host_issue)
                          if self.host_issue else device_state(self.session))
                response=dict(ok=True,device=device,preview=self.preview,**self.session.status())
            elif op in ('startup','set_startup'):
                if self.preview or self.busy:
                    raise ValueError('请在可控制设备的窗口完成认证后再试。')
                response=self.session.settings(op,msg)
            elif op=="list":
                response=dict(ok=True,presets=read_presets())
            elif op in ('save','remove','pin'):
                if self.preview:
                    raise ValueError('仅预览状态下不写入预设。')
                response=dict(ok=True,presets=change_presets(op,msg))
                self.refresh_labels()
            elif op in ('apply_combo','apply_parts','toggle_dark'):
                raise ValueError('请在桌面应用中使用整机预设和临时熄灯。')
            elif op in ('apply','unlock','connect','remember','forget','stream_status'):
                if self.preview:
                    raise ValueError('仅预览状态下不会写入设备。')
                if self.busy:
                    raise ValueError('有一项操作正在进行。')
                self.submit(num,op,validate_config(msg['config']) if op=='apply' else None)
                return
            else:
                raise ValueError('不支持的操作。')
        except (ValueError,KeyError,TypeError,OSError,RuntimeError,RecursionError) as err:
            if type(num) is not int:
                return
            response=dict(ok=False,error=str(err) if isinstance(err,(ValueError,RuntimeError)) else '操作失败，请检查文件与设备状态。')
        self.respond(num,response)

def desktop(preview=False):
    issue=startup.host_issue()
    window=Lighting(preview or bool(issue), resident=True)
    window.host_issue=issue
    return window


if __name__=='__main__':
    if sys.argv[1:] not in ([],['--preview']):
        sys.exit('用法：/usr/bin/python3 -I -B app.py [--preview]')
    GLib.set_prgname("local.rog.Lighting")
    GLib.set_application_name(indicator.LANGUAGES[indicator.read_language(engine.STATE.parent)][0])
    sys.exit(desktop('--preview' in sys.argv).run([sys.argv[0]]))
