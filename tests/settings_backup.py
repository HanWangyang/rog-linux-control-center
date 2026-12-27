"""Portable backups in a temporary profile. Never start D-Bus, a helper or a device."""
import importlib.util
import json
import os
from pathlib import Path
import queue
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


def load(name):
    source = Path(__file__).resolve().parents[1] / 'src' / (name + '.py')
    spec = importlib.util.spec_from_file_location(name, source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


backup = load('backup')
resident = load('resident')
engine, power = resident.engine, resident.power


def sample():
    effects = engine.startup.defaults()
    effects['matrix']['timezone'] = 'Asia/Tokyo'
    profile = power.defaults()
    profile['ac'].update(action='sleep', sleepMatrix='off')
    profile['battery']['action'] = 'auto'
    profile['battery']['matrix'].update(mode='text', text='会議中')
    partial = dict(target='parts', zones={'keyboard': effects['aura']['keyboard']},
                   matrix=effects['matrix'])
    return dict(format='rog-lighting.settings', version=1, language='zh-TW',
                presets=[dict(id='a'*32, name='工作', pinned=True, icon='code', config=partial),
                         dict(id='b'*32, name='Home', pinned=False, config=effects['aura'])],
                startup=dict(mode='login', effects=effects), power=profile)


class Backups(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.base / '便携设置.json'
        self.root = self.base / 'config' / 'rog-lighting'
        self.enterContext(patch.object(engine, 'STATE', self.root/'presets.json'))
        for module, names in ((engine.bridge, ('status', 'apply', '_driver')),
                              (engine.access, ('command', 'grant_command', 'remembered')),
                              (engine.subprocess, ('Popen',))):
            for name in names:
                self.enterContext(patch.object(module, name, side_effect=AssertionError(name)))
        self.store = backup.Settings(engine, power)
        self.prefs = self.store.prefs
        self.prefs.pending['matrix'] = engine.startup.CLOCK
        self.desktop = Mock()
        self.desktop.state.return_value = ('ac', False, False, '/test')
        session = SimpleNamespace(lock=threading.RLock(), prefs=self.prefs)
        self.power = power.Power(session, engine, Mock(), desktop=lambda post: self.desktop)
        self.power.event = Mock()
        self.power.last_sleep_rgb = {'keyboard': False, 'bar': True, 'eye': True}
        self.controller = SimpleNamespace(busy=Mock(return_value=False), power=self.power,
                                          session=session, preferred='current')
        self.data = sample()
        self.file.write_text(json.dumps(self.data))

    def tearDown(self):
        self.assertEqual(self.power.last_sleep_rgb, {'keyboard': False, 'bar': True, 'eye': True})
        self.desktop.lock.assert_not_called()
        self.desktop.suspend.assert_not_called()

    def restore(self, file=None):
        _, request = self.store.inspect(file or self.file)
        return self.store.restore(self.controller, *request)

    def test_preview_can_be_cancelled_and_confirmation_uses_the_inspected_copy(self):
        summary, request = self.store.inspect(self.file)
        self.assertEqual(summary, dict(count=2, pinned=1, existing=0, mode='login',
                                       language='zh-TW', ac='sleep', battery='auto'))
        self.assertFalse(self.root.exists())
        self.assertFalse(self.prefs.entry.exists())
        self.assertTrue(self.prefs.pending)
        self.power.event.assert_not_called()
        self.file.write_text('changed externally')
        reply = self.store.restore(self.controller, *request)
        self.assertEqual(reply, dict(ok=True, language='zh-TW'))
        self.assertEqual(engine.read_presets(), self.data['presets'])
        self.assertEqual(self.prefs.read(), self.data['startup'])
        self.assertEqual(self.prefs.entry.read_bytes(), self.prefs.desktop())
        self.assertEqual(self.power.config, self.data['power'])
        self.assertEqual(json.loads((self.root/'power.json').read_bytes()), self.power.config)
        self.assertEqual((self.root/'language').read_bytes(), b'zh-TW\n')
        self.assertEqual(self.prefs.pending, {})
        self.assertIsNone(self.controller.preferred)
        self.power.event.assert_called_once_with('refresh', reported=True)
        for path in (*self.store.limits, self.store.previous):
            self.assertEqual(path.stat().st_mode & 0o777, 0o644 if path == self.prefs.entry else 0o600)

    def test_restore_undo_repeat_and_export_only_allowed_settings(self):
        self.assertTrue(self.restore()['ok'])
        private = self.root/'device.json'
        private.write_text('private helper credential')
        self.store.export(self.file)
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(self.file.read_bytes()), self.data)
        original = self.store.previous.read_bytes()
        with patch.object(self.store, '_write', side_effect=AssertionError('no-op must not write')):
            self.assertEqual(self.restore(), dict(ok=True, unchanged=True))
        self.assertEqual(self.store.previous.read_bytes(), original)
        self.assertTrue(self.restore(self.store.previous)['ok'])
        self.assertFalse(self.prefs.entry.exists())
        self.assertEqual(self.prefs.read(), dict(mode='off', effects={}))
        self.assertEqual(engine.read_presets(), [])
        self.assertEqual(self.power.config, power.defaults())
        self.assertEqual(json.loads(self.store.previous.read_bytes()), self.data)
        self.assertTrue(self.restore(self.store.previous)['ok'])
        self.assertEqual(private.read_text(), 'private helper credential')

    def preview_window(self):
        import gi
        gi.require_version('Gtk', '4.0')
        native = load('backup_window')
        app = Mock(web=object(), busy=False)
        window = native.Window(app, load, engine)
        self.assertEqual(window.settings.root, self.root)
        window.settings.previous = self.file  # exercise the same picker-free preview as undo
        with patch.object(native.threading, 'Thread',
                          side_effect=lambda target, daemon: SimpleNamespace(start=target)), \
             patch.object(native.GLib, 'idle_add', side_effect=lambda callback, arg: callback(arg)):
            window.request(1, 'backup_undo')
        self.assertTrue(window.prepared)
        self.assertEqual(set(app.respond.call_args.args[1]), {'ok', 'summary'})
        return app, window

    def test_window_cancel_discards_prepared_data_without_dbus_or_file_writes(self):
        app, window = self.preview_window()
        window.request(2, 'backup_cancel')
        self.assertIsNone(window.prepared)
        window.request(3, 'backup_commit')
        app.respond.assert_called_with(3, dict(ok=False, code='changed'))
        app.get_dbus_connection.assert_not_called()
        self.assertFalse(self.root.exists())
        self.assertFalse(app.busy)

    def test_recreated_webview_cannot_commit_the_previous_renderers_confirmation(self):
        app, window = self.preview_window()
        app.web = object()
        window.request(2, 'backup_commit')
        app.respond.assert_called_with(2, dict(ok=False, code='changed'))
        self.assertIsNone(window.prepared)
        app.get_dbus_connection.assert_not_called()
        self.assertFalse(self.root.exists())

    def test_confirmation_sends_only_the_validated_copy_once(self):
        app, window = self.preview_window()
        request = window.prepared
        window.request(2, 'backup_commit')
        self.assertIsNone(window.prepared)
        send = app.get_dbus_connection.return_value.call
        send.assert_called_once()
        self.assertEqual(send.call_args.args[3], 'RestoreSettings')
        self.assertEqual(send.call_args.args[4].unpack(), request)
        app.get_dbus_connection.return_value.call_finish.return_value.unpack.return_value = (
            json.dumps(dict(ok=True, unchanged=True)),)
        window.committed(app.get_dbus_connection.return_value, Mock())
        window.request(3, 'backup_commit')
        app.respond.assert_called_with(3, dict(ok=False, code='changed'))
        send.assert_called_once()

    def test_autostart_uses_local_command_and_tracks_independent_restore(self):
        for mode in ('tray', 'login', 'open', 'tray', 'off'):
            with self.subTest(mode=mode):
                self.data['startup']['mode'] = mode
                self.file.write_text(json.dumps(self.data))
                self.assertTrue(self.restore()['ok'])
                self.assertEqual(self.prefs.read(), self.data['startup'])
                if mode in ('tray', 'login'):
                    self.assertEqual(self.prefs.entry.read_bytes(), self.prefs.desktop(mode=mode))
                else:
                    self.assertFalse(self.prefs.entry.exists())

    def test_legacy_normalization_does_not_modify_source_profiles(self):
        engine.save_presets([dict(id='a'*32, name='1.0', config=engine.startup.CLOCK)])
        old = power.defaults()
        old['ac']['matrix'] = dict(mode='zzz', text='夜間', interval=30)
        (self.root/'power.json').write_text(json.dumps(old))
        raw = self.store.snapshot()
        self.store.export(self.file)
        self.assertEqual(self.store.snapshot(), raw)
        data = json.loads(self.file.read_bytes())
        self.assertFalse(data['presets'][0]['pinned'])
        self.assertEqual(data['power']['ac']['matrix']['timing']['zzz']['interval'], 30)

    def test_full_library_of_drawings_round_trip(self):
        slides = [dict(target='matrix', mode='custom', brightness=3, pixels=f'{i:02x}'*810)
                  for i in range(24)]
        playlist = dict(target='matrix', mode='playlist', brightness=3, interval=7,
                        order='random', items=slides, durations=list(range(2, 26)))
        self.data['startup']['effects']['matrix'] = playlist
        self.data['presets'] = [dict(id=f'{i:032x}', name=f'画集 {i}', config=playlist, pinned=True)
                                for i in range(engine.MAX_PRESETS)]
        self.file.write_text(json.dumps(self.data))
        self.assertGreater(self.file.stat().st_size, engine.startup.MAX_CONFIG_BYTES)
        _, (payload, revision) = self.store.inspect(self.file)
        tray = resident.Controller.__new__(resident.Controller)
        tray.inbox, tray.stopping = queue.Queue(), threading.Event()
        tray.session, tray.power = self.controller.session, self.power
        with self.assertRaises(ValueError):
            tray.submit(payload, 'request')  # ordinary commands retain their own small limit
        tray.submit_restore(payload, revision, 'request')
        message, ticket = tray.inbox.get_nowait()
        self.assertEqual(ticket, 'request')
        self.assertTrue(tray.restore_settings(message)['ok'])
        self.assertEqual(engine.read_presets(), self.data['presets'])
        self.assertEqual(self.prefs.read(), self.data['startup'])
        self.store.export(self.file)
        self.assertEqual(json.loads(self.file.read_bytes()), self.data)

    def test_changed_profiles_or_login_entry_abort_confirmation(self):
        for path in self.store.limits:
            with self.subTest(file=path.name):
                _, request = self.store.inspect(self.file)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'edited')
                self.assertEqual(self.store.restore(self.controller, *request), dict(ok=False, code='changed'))
                self.assertEqual(path.read_bytes(), b'edited')
                self.assertFalse(self.store.previous.exists())
                path.unlink()
        self.assertTrue(self.prefs.pending)
        self.power.event.assert_not_called()

    def test_conflicting_desktop_entry_or_undo_link_is_preserved(self):
        self.prefs.entry.parent.mkdir(parents=True)
        self.prefs.entry.write_bytes(b'unrelated application')
        self.assertEqual(self.restore(), dict(ok=False, code='conflict'))
        self.assertEqual(self.prefs.entry.read_bytes(), b'unrelated application')
        self.prefs.entry.unlink()
        self.root.mkdir()
        self.store.previous.symlink_to(self.file)
        self.assertEqual(self.restore(), dict(ok=False, code='conflict'))
        self.assertTrue(self.store.previous.is_symlink())
        self.assertFalse(engine.STATE.exists())

    def test_busy_lid_or_missing_system_capability_leaves_files_untouched(self):
        self.controller.busy.return_value = True
        self.assertEqual(self.restore()['code'], 'busy')
        self.controller.busy.return_value = False
        self.desktop.state.return_value = ('battery', True, True, '/test')
        self.assertEqual(self.restore()['code'], 'busy')
        self.desktop.state.return_value = ('battery', False, False, '/test')
        self.desktop.can_lock.return_value = False
        self.assertEqual(self.restore()['code'], 'no_lock')
        self.desktop.can_lock.return_value = True
        self.desktop.can_suspend.return_value = False
        self.assertEqual(self.restore()['code'], 'no_sleep')
        self.assertFalse(self.root.exists())
        self.power.event.assert_not_called()

    def test_storage_failure_restores_missing_and_existing_files_byte_for_byte(self):
        engine.save_presets([])
        self.prefs.configure('open')
        self.prefs.pending['matrix'] = engine.startup.CLOCK
        original = self.store.snapshot()
        write = self.store._write
        for broken in (*self.store.limits, self.store.previous):
            def fail_at(path, value):
                if path == broken:
                    raise OSError('simulated disk full')
                write(path, value)
            with self.subTest(file=broken.name), patch.object(self.store, '_write', side_effect=fail_at):
                self.assertEqual(self.restore(), dict(ok=False, code='storage'))
                self.assertEqual(self.store.snapshot(), original)
        self.assertEqual(self.power.config, power.defaults())
        self.assertTrue(self.prefs.pending)
        self.power.event.assert_not_called()

    def test_rollback_error_is_reported_and_preserves_undo_copy(self):
        engine.save_presets([])
        write = self.store._write
        def fail(path, value):
            if path == self.prefs.entry or (path == engine.STATE and value == b'[]'):
                raise OSError('simulated failure')
            write(path, value)
        with patch.object(self.store, '_write', side_effect=fail):
            self.assertEqual(self.restore(), dict(ok=False, code='rollback'))
        self.assertEqual(json.loads(self.store.previous.read_bytes())['presets'], [])
        self.assertTrue(self.restore(self.store.previous)['ok'])
        self.assertEqual(engine.read_presets(), [])

    def test_failed_undo_preserves_the_original_backup_for_a_retry(self):
        self.assertTrue(self.restore()['ok'])
        current = self.store.snapshot()
        previous = self.store.previous.read_bytes()
        write = self.store._write

        def fail(path, value):
            if path == self.prefs.entry:
                raise OSError('cannot remove desktop entry')
            write(path, value)

        with patch.object(self.store, '_write', side_effect=fail):
            self.assertEqual(self.restore(self.store.previous), dict(ok=False, code='storage'))
        self.assertEqual(self.store.snapshot(), current)
        self.assertEqual(self.store.previous.read_bytes(), previous)
        self.assertTrue(self.restore(self.store.previous)['ok'])
        self.assertEqual(engine.read_presets(), [])
        self.assertFalse(self.prefs.entry.exists())

    def test_truncated_local_settings_can_be_recovered_after_preserving_original(self):
        self.root.mkdir(parents=True)
        engine.STATE.write_bytes(b'[{"id":')
        self.prefs.path.write_bytes(b'{"mode":')
        self.store.previous.write_bytes(self.file.read_bytes())
        summary, request = self.store.inspect(self.store.previous)
        self.assertIsNone(summary['existing'])
        self.assertEqual(list(self.root.glob('damaged-*')), [])
        self.assertTrue(self.store.restore(self.controller, *request)['ok'])
        damaged, = self.root.glob('damaged-*')
        self.assertEqual(damaged.stat().st_mode & 0o777, 0o700)
        self.assertEqual((damaged/'startup.json').read_bytes(), b'{"mode":')
        self.assertEqual((damaged/'presets.json').read_bytes(), b'[{"id":')
        self.assertEqual((damaged/backup.PREVIOUS).read_bytes(), self.file.read_bytes())
        self.assertFalse(self.store.previous.exists())
        self.assertEqual(engine.read_presets(), self.data['presets'])
        self.assertEqual(self.prefs.read(), self.data['startup'])

    def test_import_stops_pending_login_even_if_timer_was_already_queued(self):
        _, (payload, revision) = self.store.inspect(self.file)
        tray = resident.Controller.__new__(resident.Controller)
        tray.session, tray.power = self.controller.session, self.power
        tray.retry = timer = Mock()
        tray.resume_login = True
        tray.restore = Mock()
        self.assertTrue(tray.restore_settings(dict(payload=payload, revision=revision))['ok'])
        timer.cancel.assert_called_once()
        self.assertFalse(tray.resume_login)
        tray.login_step(2, 1)
        tray.restore.assert_not_called()

    def test_invalid_input_and_version(self):
        valid = self.file.read_bytes()
        for bad in (b'', b'{', b'\xff', b'[]', b'['*2000+b']'*2000,
                    b' '*(backup.MAX_BYTES + 1), b'{"format":"rog-lighting.settings"}',
                    b'{"version":1,'+valid[1:], valid.replace(b'"version": 1', b'"version": NaN')):
            with self.assertRaises(backup.BackupError):
                self.store.decode(bad)
        for version in (0, 2, True, '1'):
            with self.subTest(version=version), self.assertRaisesRegex(backup.BackupError, '^version$'):
                self.store.decode(json.dumps(dict(self.data, version=version)).encode())

    def test_restore_revalidates_caller_and_rejects_privilege_or_firmware_fields(self):
        _, (_, revision) = self.store.inspect(self.file)
        row, other = self.data['presets']
        ac = self.data['power']['ac']
        live = dict(target='matrix', mode='live', brightness=3)
        for fields in (dict(language='xx'), dict(grant=True), dict(sleepRGB={}),
                       dict(startup=dict(self.data['startup'], command='unexpected')),
                       dict(startup=dict(mode='login', effects=dict(matrix=live))),
                       dict(power=dict(self.data['power'], ac=dict(ac, lastSleepRgb={}))),
                       dict(presets=[dict(row, pinned=1)]), dict(presets=[dict(row, uid=1)]),
                       dict(presets=[dict(row, config=live)]), dict(presets=[dict(row, icon='../other')]),
                       dict(presets=[row, dict(other, id=row['id'])]),
                       dict(presets=[row, dict(other, name=' 工作 ')])):
            payload = json.dumps(dict(self.data, **fields))
            self.assertEqual(self.store.restore(self.controller, payload, revision), dict(ok=False, code='invalid'))
        self.assertFalse(self.root.exists())

    def test_unsafe_paths_and_bad_local_settings_are_not_overwritten(self):
        link = self.base/'link.json'
        link.symlink_to(self.file)
        os.mkfifo(self.base/'pipe.json')
        for path in (self.base/'bad.txt', engine.STATE, self.store.previous, link, self.base/'pipe.json'):
            with self.subTest(path=path.name), self.assertRaises(backup.BackupError):
                self.store.export(path)
        for path in (link, self.base/'pipe.json'):
            with self.subTest(path=path.name), self.assertRaises((backup.BackupError, OSError)):
                self.store.inspect(path)
        original = self.file.read_bytes()
        engine.save_presets([])
        engine.STATE.write_bytes(b'broken')
        with self.assertRaises(ValueError):
            self.store.export(self.file)
        self.assertEqual(self.file.read_bytes(), original)
        self.assertEqual(engine.STATE.read_bytes(), b'broken')


if __name__ == '__main__':
    unittest.main()
