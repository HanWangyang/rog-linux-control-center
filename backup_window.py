"""Desktop-only configuration transfer. Keep paths and raw backups out of WebKit."""
from datetime import date
import json
from pathlib import Path
import threading

from gi.repository import Gtk, GLib, Gio


class Window:
    def __init__(self, app, load, engine):
        self.app = app
        self.module = load('backup')
        self.settings = self.module.Settings(engine, load('power'))
        self.prepared = None
        self.prepared_source = None

    def request(self, num, op):
        self.app.busy = True
        self.source = self.app.web
        self.num = num
        if op == 'backup_commit':
            self.commit()
            return
        self.prepared = self.prepared_source = None
        if op in ('backup_status', 'backup_cancel'):
            previous = self.settings.previous
            self.done(dict(ok=True, previous=previous.is_file() and not previous.is_symlink()))
        elif op == 'backup_undo':
            self.transfer(self.settings.previous, False)
        else:
            export = op == 'backup_export'
            dialog = Gtk.FileDialog.new()
            selector = Gtk.FileFilter.new()
            selector.set_name('ROG Linux Control Center · JSON')
            selector.add_pattern('*.json')
            filters = Gio.ListStore.new(Gtk.FileFilter)
            filters.append(selector)
            dialog.set_filters(filters)
            if export:
                dialog.set_initial_name('rog-linux-control-center-' + date.today().isoformat() + '.json')
                dialog.save(self.app.window, None, self.picked, True)
            else:
                dialog.open(self.app.window, None, self.picked, False)

    def picked(self, dialog, result, export):
        try:
            file = dialog.save_finish(result) if export else dialog.open_finish(result)
            path = file.get_path()
        except GLib.Error as e:
            if (e.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED)
                    or e.matches(Gtk.dialog_error_quark(), Gtk.DialogError.CANCELLED)):
                self.done(dict(ok=True, cancelled=True))
            else:
                self.done(dict(ok=False, code='storage'))
            return
        if not path:
            self.done(dict(ok=False, code='location'))
            return
        self.transfer(Path(path), export)

    def transfer(self, path, export):
        def worker():
            try:
                if export:
                    self.settings.export(path)
                    reply = dict(ok=True, saved=True)
                else:
                    summary, self.prepared = self.settings.inspect(path)
                    reply = dict(ok=True, summary=summary)
            except self.module.BackupError as e:
                reply = dict(ok=False, code=str(e))
            except (ValueError, OSError, KeyError, TypeError, RecursionError, RuntimeError):
                reply = dict(ok=False, code='storage')
            GLib.idle_add(self.done, reply)
        threading.Thread(target=worker, daemon=True).start()

    def commit(self):
        data, self.prepared = self.prepared, None
        source, self.prepared_source = self.prepared_source, None
        if not data or source is not self.source:
            self.done(dict(ok=False, code='changed'))
            return
        app = self.app
        app.get_dbus_connection().call(app.owner, app.tray.PATH, app.tray.CONTROL, 'RestoreSettings',
            GLib.Variant('(ss)', data), GLib.VariantType.new('(s)'), Gio.DBusCallFlags.NO_AUTO_START,
            30000, None, self.committed)

    def committed(self, bus, result):
        try:
            reply = json.loads(bus.call_finish(result).unpack()[0])
        except (GLib.Error, ValueError, TypeError):
            reply = dict(ok=False, code='connection')
        if reply.get('ok') and not reply.get('unchanged'):
            self.app.language = reply['language']
            self.app.window.set_title(self.app.tray.LANGUAGES[self.app.language][0])
            self.app.refresh_labels()
        self.done(reply)

    def done(self, reply):
        self.app.busy = False
        if self.app.web is self.source:
            if self.prepared:
                self.prepared_source = self.source
            self.app.respond(self.num, reply)
        else:
            self.prepared = None
        self.source = None
        return GLib.SOURCE_REMOVE
