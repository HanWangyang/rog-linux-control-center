"""Versioned, portable desktop settings. No device, privilege or command data.

Only the native file picker reads external files. The tray receives normalized
JSON, serializes restore with other requests and regenerates its login entry
locally. Nothing in a backup can supply a filename or an executable.
"""
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile

FORMAT = 'rog-lighting.settings'
VERSION = 1
MAX_BYTES = 4 * 1024 * 1024
PREVIOUS = 'previous-settings.json'
LANGUAGES = ('zh-CN', 'zh-TW', 'en', 'ja')


class BackupError(ValueError):
    """Short stable codes, localized at the window."""


def _json(value, *, pretty=False):
    return json.dumps(value, ensure_ascii=False, allow_nan=False,
                      indent=2 if pretty else None, separators=None if pretty else (',', ':')).encode()


def _read(path, limit, *, private=False):
    # Never wait on FIFOs, or follow a symlink in place of a configuration.
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        st = os.fstat(fd)
        if (not stat.S_ISREG(st.st_mode) or st.st_size > limit or
                (private and st.st_uid != os.getuid())):
            raise BackupError('invalid')
        raw = stream.read(limit + 1)
        if len(raw) > limit:
            raise BackupError('invalid')
        return raw


def _invalid_number(_):
    raise BackupError('invalid')


class Settings:
    def __init__(self, engine, power):
        self.engine, self.power = engine, power
        self.root = engine.STATE.parent
        self.prefs = engine.startup.Preferences(self.root, engine.bridge)
        self.previous = self.root / PREVIOUS
        self.limits = {engine.STATE: engine.MAX_PRESET_FILE,
                       self.root/'power.json': 16384, self.root/'language': 16,
                       self.prefs.path: engine.startup.MAX_CONFIG_BYTES,
                       self.prefs.entry: 4096}

    def parse(self, raw):
        return json.loads(raw.decode('utf-8'), object_pairs_hook=self.engine.bridge._unique,
                          parse_constant=_invalid_number, parse_float=_invalid_number)

    def checked(self, data):
        if type(data) is not dict or data.get('format') != FORMAT:
            raise BackupError('invalid')
        if type(data.get('version')) is not int or data['version'] != VERSION:
            raise BackupError('version')
        if set(data) != {'format', 'version', 'language', 'presets', 'startup', 'power'}:
            raise BackupError('invalid')
        if data['language'] not in LANGUAGES or type(data['presets']) is not list:
            raise BackupError('invalid')
        for row in data['presets']:
            if type(row) is not dict or set(row) - {'id', 'name', 'pinned', 'icon', 'config'}:
                raise BackupError('invalid')
        rows = self.engine.checked_presets(data['presets'])
        if len({row['name'].casefold() for row in rows}) != len(rows):
            raise BackupError('invalid')
        power = self.power.validate(data['power'], self.engine.bridge)
        startup = self.prefs.checked(data['startup'])
        result = dict(data, presets=rows, startup=startup, power=power)
        # Re-encode *after* validation and migration. The files must be readable
        # by their normal readers, including after the next user edit.
        for path, raw in self.files(result).items():
            if raw is not None and len(raw) > self.limits[path]:
                raise BackupError('invalid')
        if len(_json(result)) > MAX_BYTES:
            raise BackupError('invalid')
        return result

    def files(self, data):
        mode = data['startup']['mode']
        return {self.engine.STATE: _json(data['presets'], pretty=True),
                self.root/'power.json': _json(data['power']),
                self.root/'language': (data['language']+'\n').encode('ascii'),
                self.prefs.path: _json(data['startup'], pretty=True),
                self.prefs.entry: (self.prefs.desktop(mode=mode)
                                   if mode in self.engine.startup.AUTOSTART_MODES else None)}

    def decode(self, raw):
        if len(raw) > MAX_BYTES:
            raise BackupError('invalid')
        try:
            return self.checked(self.parse(raw))
        except BackupError:
            raise
        except (ValueError, TypeError, RecursionError, KeyError, AttributeError, OverflowError) as e:
            raise BackupError('invalid') from e

    def snapshot(self):
        raw = {}
        digest = hashlib.sha256()
        for path, limit in self.limits.items():
            try:
                value = _read(path, limit, private=True)
            except FileNotFoundError:
                value = None
            raw[path] = value
            digest.update(b'-' if value is None else hashlib.sha256(value).digest())
        return raw, digest.hexdigest()

    def current(self, raw):
        def item(path, default):
            return default if raw[path] is None else self.parse(raw[path])
        language = raw[self.root/'language']
        return self.checked(dict(format=FORMAT, version=VERSION,
            language=language.decode('ascii').strip() if language is not None else 'zh-CN',
            presets=item(self.engine.STATE, []),
            startup=item(self.prefs.path, dict(mode='off', effects={})),
            power=item(self.root/'power.json', self.power.defaults())))

    def _local(self, raw):
        # The source backup must always be valid. A damaged, bounded local
        # file, on the other hand, is a reason to allow a recovery.
        try:
            return self.current(raw)
        except (ValueError, TypeError, RecursionError, AttributeError, KeyError, OverflowError):
            return None

    def _quarantine(self, raw, undo):
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix='damaged-', dir=self.root))
        for path, content in raw.items():
            if content is not None and path != self.prefs.entry:
                self._write(folder / path.name, content)
        if undo is not None:
            self._write(folder / PREVIOUS, undo)

    def export(self, path):
        if path.suffix.lower() != '.json':
            raise BackupError('suffix')
        if (path.is_symlink() or path.resolve().is_relative_to(self.root.resolve())
                or (path.exists() and not path.is_file())):
            raise BackupError('location')
        raw, _ = self.snapshot()
        self.engine.startup._write(path, _json(self.current(raw)))

    def inspect(self, path):
        # Keep the exact validated data in the window until confirmation.
        # A later replacement of the user's file must not change the import.
        data = self.decode(_read(path, MAX_BYTES, private=path == self.previous))
        raw, rev = self.snapshot()
        before = self._local(raw)
        summary = dict(count=len(data['presets']), pinned=sum(r['pinned'] for r in data['presets']),
                       existing=len(before['presets']) if before else None, mode=data['startup']['mode'],
                       language=data['language'], ac=data['power']['ac']['action'],
                       battery=data['power']['battery']['action'])
        return summary, (_json(data).decode(), rev)

    def _write(self, path, value):
        if value is None:
            path.unlink(missing_ok=True)
        else:
            mode = 0o644 if path == self.prefs.entry else 0o600
            self.engine.startup._write(path, value, mode)

    def replace(self, data, revision):
        """Save an undo copy before replacing any setting. Roll back I/O errors."""
        raw, actual = self.snapshot()
        if revision != actual:
            raise BackupError('changed')
        if raw[self.prefs.entry] is not None and not self.prefs.known_desktop(raw[self.prefs.entry]):
            raise BackupError('conflict')
        updates = self.files(data)
        if self.previous.is_symlink():
            raise BackupError('conflict')
        before = self._local(raw)
        if before == data and raw[self.prefs.entry] == updates[self.prefs.entry]:
            return False
        # Restoring the undo file is itself reversible. A failed attempt
        # must leave the previous undo target available for another try.
        try:
            prior_undo = _read(self.previous, MAX_BYTES, private=True)
        except FileNotFoundError:
            prior_undo = None
        if before is not None:
            self._write(self.previous, _json(before))
        else:
            self._quarantine(raw, prior_undo)
        changed = []
        try:
            for path, value in updates.items():
                if value != raw[path]:
                    self._write(path, value)
                    changed.append(path)
            if before is None and prior_undo is not None:
                self.previous.unlink()
        except OSError as exc:
            failed = False
            for path in reversed(changed):
                try:
                    self._write(path, raw[path])
                except OSError:
                    failed = True
            if not failed and before is not None:
                try:
                    self._write(self.previous, prior_undo)
                except OSError:
                    failed = True
            raise BackupError('rollback' if failed else 'storage') from exc
        return True

    def restore(self, controller, payload, revision):
        """Called exclusively on the tray worker, never by a device helper."""
        try:
            with controller.session.lock:
                if controller.busy():
                    raise BackupError('busy')
                data = self.decode(payload.encode())
                power = controller.power
                failure = power.check_update(data['power'])
                if failure:
                    return failure
                if not self.replace(data, revision):
                    return dict(ok=True, unchanged=True)
                controller.session.prefs.pending.clear()
                controller.preferred = None
                power.config = data['power']
                power.warning = power.idle_warning = power.light_warning = ''
                # No hardware requests, firmware writes or login recovery.
                power.event('refresh', reported=True)
                return dict(ok=True, language=data['language'])
        except BackupError as e:
            return dict(ok=False, code=str(e))
        except (ValueError, OSError, KeyError, TypeError, RecursionError):
            return dict(ok=False, code='storage')
