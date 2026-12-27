"""Login and recovery integration. Temporary profile, fake USB, no app launch."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1] / 'src'
WAVE = dict(target='aura', mode='wave', speed=3, direction='up', brightness=2, color='#00CC99')
ART = dict(target='matrix', mode='custom', brightness=1, pixels='ab'+'00'*809)


def load(name):
    spec = importlib.util.spec_from_file_location(name, BASE/(name+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Restart(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        cfg = self.root/'cfg'
        self.enterContext(patch.dict(os.environ, HOME=str(self.root),
            XDG_CONFIG_HOME=str(cfg), XDG_RUNTIME_DIR=str(self.root),
            XDG_DATA_HOME=str(self.root/'data'), XDG_CACHE_HOME=str(self.root/'cache')))
        self.app = load('engine')
        self.app.access.available=lambda:False
        self.app.STATE = cfg/'rog-lighting'/'presets.json'
        self.device = dict(aura=True, matrix=True, brightness=0)
        self.app.bridge.status = self.device.copy
        self.prefs = self.app.startup.Preferences(self.app.STATE.parent, self.app.bridge)
        self.hid = self.root/'fake-hid.log'
        popen = subprocess.Popen
        def launch(cmd, **kwargs):
            self.assertEqual(cmd, ['/usr/bin/pkexec','--disable-internal-agent',
                '/usr/bin/python3','-I','-B','-S',str(BASE/'session.py')])
            return popen(['/usr/bin/python3','-I','-B','-S',str(Path(__file__).resolve().with_name('session.py')),
                          'child', str(self.hid)], **kwargs)
        self.enterContext(patch.object(subprocess, 'Popen', side_effect=launch))

    def window(self, preview=False):
        # Exercise the same dispatcher used by the desktop menu without a GUI.
        self.site = self.enterContext(load('browser').Window(self.app, preview))
        self.addCleanup(self.site.device.close)
        self.key = self.site.receive('/open', self.site.start_code, {})['key']

    def post(self, op, **kwargs):
        return self.site.receive('/api', self.key, dict(id=1, op=op, **kwargs))

    def test_cold_login_and_next_unlock(self):
        state = self.prefs.configure('login')
        self.assertTrue(self.prefs.registered())
        self.assertFalse(self.app.STATE.exists())
        self.assertEqual(state['effects'], {})
        self.window()
        self.assertFalse(self.post('status')['unlocked'])
        self.assertFalse(self.hid.exists())
        first = self.post('unlock')
        self.assertEqual(first['restored'], state['effects'])
        self.assertFalse(first['running'])
        self.assertTrue(first['device']['brightnessWritable'])
        self.assertTrue(self.post('status')['device']['brightnessWritable'])
        self.assertFalse(self.hid.exists())
        self.assertTrue(self.post('unlock')['ok'])
        self.assertFalse(self.hid.exists())
        self.assertTrue(self.post('apply', config=WAVE)['ok'])
        self.assertTrue(self.post('apply', config=ART)['ok'])
        self.site.device.close()
        self.window()
        again = self.post('unlock')
        self.assertEqual(again['restored'], {'aura':WAVE, 'matrix':ART})
        self.assertEqual(again['running'], {})
        self.assertTrue(self.hid.read_text().endswith('frame 171\n'))

    def test_interactive_connect_does_not_restore_unconfirmed_lights(self):
        initial=self.prefs.configure('login')['effects']
        self.window()
        opened=self.post('connect')
        self.assertTrue(opened['unlocked'])
        self.assertNotIn('restored', opened)
        self.assertFalse(self.site.device.good)
        self.assertFalse(self.hid.exists() and self.hid.read_text().strip())
        self.assertTrue(self.post('apply',config=ART)['ok'])
        self.assertNotIn('level 3',self.hid.read_text())
        self.assertEqual(self.prefs.read()['effects'],dict(initial,matrix=ART))

    def test_clock_zone_reaches_session_on_reopen(self):
        self.prefs.configure('open')
        self.window()
        self.assertTrue(self.post('unlock')['ok'])
        for zone in ('local', 'America/Puerto_Rico', 'Asia/Kathmandu'):
            cfg = dict(self.app.startup.CLOCK, timezone=zone)
            self.assertTrue(self.post('apply', config=cfg)['ok'])
            self.site.device.close()
            self.window()
            restored = self.post('unlock')
            self.assertEqual(restored['restored']['matrix'], cfg)
            self.assertEqual(restored['running']['matrix'], 'clock')

    def test_only_success_replaces_its_own_slot(self):
        self.window()
        self.assertFalse(self.post('set_startup', mode='open')['ok'])
        self.assertTrue(self.post('unlock')['ok'])
        self.assertTrue(self.post('apply', config=WAVE)['ok'])
        self.assertFalse(self.prefs.path.exists())
        self.assertEqual(self.post('startup')['planned'], {'aura': WAVE})
        self.assertTrue(self.post('set_startup', mode='open')['ok'])
        self.assertFalse(self.prefs.entry.exists())
        self.assertEqual(self.prefs.read()['effects'], {'aura': WAVE})
        self.assertTrue(self.post('apply', config=ART)['ok'])
        self.assertEqual(self.prefs.read()['effects'], dict(aura=WAVE, matrix=ART))
        before = self.prefs.path.read_bytes()
        with patch.object(self.site.device, '_send', return_value=dict(ok=False, error='USB')):
            self.assertFalse(self.post('apply', config=dict(WAVE, brightness=1))['ok'])
            self.assertFalse(self.post('apply', config=dict(ART, brightness=2))['ok'])
        self.assertEqual(self.prefs.path.read_bytes(), before)
        self.assertEqual(self.site.device.good, dict(aura=WAVE, matrix=ART))
        self.assertTrue(self.post('set_startup', mode='login')['registered'])
        self.assertTrue(self.post('set_startup', mode='off')['ok'])
        self.assertFalse(self.prefs.entry.exists())
        disabled = self.prefs.path.read_bytes()
        changed = dict(ART,brightness=2)
        self.assertTrue(self.post('apply', config=changed)['ok'])
        self.assertEqual(self.prefs.path.read_bytes(), disabled)
        self.assertEqual(self.prefs.read(), dict(mode='off', effects=dict(aura=WAVE,matrix=ART)))
        self.assertEqual(self.post('startup')['planned'], dict(aura=WAVE,matrix=changed))
        self.site.device.close()
        self.hid.unlink()
        self.window()
        self.assertTrue(self.post('unlock')['ok'])
        self.assertFalse(self.hid.exists())
        # Closing the session discards private submissions while recovery was off.
        self.assertEqual(self.post('set_startup',mode='open')['effects'],dict(aura=WAVE,matrix=ART))
        self.site.device.close()
        self.window()
        self.assertEqual(self.post('unlock')['restored'],dict(aura=WAVE,matrix=ART))

    def test_clear_requires_explicit_off_and_does_not_repopulate_on_enable(self):
        self.window()
        self.post('unlock')
        self.post('apply', config=WAVE)
        self.assertEqual(self.post('set_startup', mode='login')['effects'],{'aura': WAVE})
        for mode,clear in [('login',True),('off',1),('off','true')]:
            self.assertFalse(self.post('set_startup', mode=mode, clear=clear)['ok'])
            self.assertTrue(self.prefs.registered())
            self.assertEqual(self.prefs.read()['effects'],{'aura': WAVE})
        self.assertTrue(self.post('set_startup', mode='off', clear=True)['ok'])
        self.assertFalse(self.prefs.registered())
        self.assertFalse(self.post('startup')['planned'])
        self.assertEqual(self.post('set_startup',mode='open')['effects'],{})
        self.assertEqual(self.site.device.good,{'aura': WAVE})

    def test_only_matrix_saved_and_restored_without_waking_rgb(self):
        self.window()
        self.post('unlock')
        self.post('apply',config=ART)
        self.assertEqual(self.post('set_startup',mode='login')['effects'],{'matrix':ART})
        self.site.device.close()
        self.window()
        self.assertEqual(self.post('unlock')['restored'],{'matrix':ART})
        self.assertNotIn('level ',self.hid.read_text())

    def test_tray_preserves_saved_effects_without_replaying_or_recording(self):
        saved={'aura':WAVE, 'matrix':ART}
        self.prefs.configure('login',saved)
        self.window()
        # The two choices that never restore can be saved while disconnected.
        reply=self.post('set_startup',mode='tray')
        self.assertTrue(reply['registered'])
        self.assertEqual(reply['effects'],saved)
        self.assertFalse(self.hid.exists())
        before=self.prefs.path.read_bytes()
        self.assertIn('不恢复灯效',self.prefs.entry.read_text())
        self.assertNotIn('restored',self.post('unlock'))
        self.assertFalse(self.hid.exists())
        self.assertFalse(self.site.device.good)
        changed=dict(ART,brightness=2)
        self.assertTrue(self.post('apply',config=changed)['ok'])
        self.assertEqual(self.site.device.good,{'matrix':changed})
        self.assertEqual(self.prefs.path.read_bytes(),before)
        self.assertEqual(self.post('startup')['planned'],dict(saved,matrix=changed))
        self.assertEqual(self.post('set_startup',mode='tray')['effects'],saved)
        self.assertEqual(self.post('set_startup',mode='login')['effects'],dict(saved,matrix=changed))
        self.assertEqual(self.prefs.entry.read_bytes(),self.prefs.desktop())

    def test_tray_can_clear_history_and_keep_autostart_without_unlocking(self):
        self.prefs.configure('open',{'aura':WAVE})
        self.window()
        self.assertFalse(self.post('set_startup',mode='login')['ok'])
        self.assertFalse(self.prefs.registered())
        self.assertTrue(self.post('set_startup',mode='tray',clear=True)['ok'])
        self.assertEqual(self.prefs.read(),dict(mode='tray',effects={}))
        self.assertTrue(self.prefs.registered())
        self.assertFalse(self.hid.exists())
        self.assertTrue(self.post('set_startup',mode='off')['ok'])
        self.assertFalse(self.prefs.entry.exists())

    def test_turn_off_and_clear_without_reconnecting(self):
        self.prefs.configure('login',{'matrix':ART})
        self.window()
        self.assertTrue(self.post('set_startup',mode='off')['ok'])
        self.assertEqual(self.prefs.read()['effects'],{'matrix':ART})
        self.assertFalse(self.prefs.registered())
        self.assertTrue(self.post('set_startup',mode='off',clear=True)['ok'])
        self.assertEqual(self.prefs.read()['effects'],{})
        self.assertFalse(self.hid.exists())

    def test_broken_record_can_only_be_cleared_explicitly(self):
        self.prefs.configure('login',{'matrix':ART})
        self.prefs.path.write_text('{')
        with self.assertRaises(ValueError):
            self.prefs.configure('off')
        self.assertEqual(self.prefs.path.read_text(),'{')
        self.assertEqual(self.prefs.configure('off',clear=True)['effects'],{})
        other=self.root/'other'
        self.prefs.path.rename(other)
        self.prefs.path.symlink_to(other)
        with self.assertRaises(ValueError):
            self.prefs.configure('off',clear=True)
        self.assertTrue(self.prefs.path.is_symlink())

    def test_preview_cannot_restore_or_modify(self):
        self.prefs.configure('login')
        before = self.prefs.path.read_bytes()
        self.window(preview=True)
        self.assertTrue(self.post('status')['preview'])
        self.assertIsNone(self.site.device.prefs)
        for op in ('unlock', 'set_startup', 'apply'):
            self.assertFalse(self.post(op, mode='off', config=WAVE)['ok'])
        self.assertEqual(self.prefs.path.read_bytes(), before)
        self.assertTrue(self.prefs.registered())
        self.assertFalse(self.hid.exists())

    def test_live_never_restores_stream_private_history_or_placeholder(self):
        self.window()
        self.assertTrue(self.post('unlock')['ok'])
        self.assertTrue(self.post('set_startup', mode='open')['ok'])
        self.assertTrue(self.post('apply', config=WAVE)['ok'])
        self.assertTrue(self.post('apply', config=ART)['ok'])
        result = self.post('apply', config=dict(target='matrix', mode='live', brightness=1))
        self.assertTrue(result['live']['active'])
        expected = {'aura':WAVE}
        self.assertEqual(self.prefs.read()['effects'], expected)
        self.assertEqual(self.post('set_startup', mode='login')['effects'], expected)
        before = self.prefs.path.read_bytes()
        self.assertTrue(load('live').send(dict(mode='custom', pixels='ee'*810))['ok'])
        self.assertEqual(self.prefs.path.read_bytes(), before)
        self.site.device.close()
        self.window()
        restored = self.post('unlock')
        self.assertEqual(restored['restored'], expected)
        self.assertFalse(restored['live']['active'])
        self.assertNotIn('matrix',restored['running'])

    def test_invalid_or_redirected_effect_file_never_applied(self):
        self.prefs.path.parent.mkdir(parents=True)
        for cfg in (dict(WAVE, device='/dev/invalid'), ART):
            raw = json.dumps(dict(mode='login', effects={'aura':cfg})).encode()
            self.prefs.path.write_bytes(raw)
            self.window()
            self.assertTrue(self.post('unlock')['warning'])
            self.assertFalse(self.hid.exists())
            self.assertEqual(self.prefs.path.read_bytes(), raw)
            self.site.device.close()
        other = self.root/'other'
        self.prefs.path.rename(other)
        self.prefs.path.symlink_to(other)
        with self.assertRaises(ValueError):
            self.prefs.read()

    def test_missing_brightness_does_not_mask_matrix(self):
        self.prefs.configure('login', dict(aura=WAVE, matrix=ART))
        self.device['brightness'] = None
        self.window()
        session = self.site.device
        # Model a child that recognizes the HID but rejects a wrong LED path.
        read, send = session._read, session._send
        def no_led(timeout):
            result = read(timeout)
            if result.get('ready'):
                result['brightness'] = False
            return result
        def no_rgb(msg):
            if msg.get('config', {}).get('target') == 'aura':
                return dict(ok=False, error='LED unavailable')
            return send(msg)
        with patch.object(session, '_read', no_led), patch.object(session, '_send', no_rgb):
            opened = self.post('unlock')
            self.assertEqual(opened['restored'], {'matrix':ART})
            self.assertTrue(opened['warning'])
            self.assertFalse(self.post('status')['device']['brightnessWritable'])
            self.assertNotIn('level ', self.hid.read_text())
            self.assertIn('frame 171', self.hid.read_text())
            self.assertEqual(self.prefs.read()['effects']['aura'], WAVE)

    def test_login_launcher_and_foreign_entry(self):
        # Only the isolated copy of the bridge can be imported by main().
        folder = self.root/'my app'
        folder.mkdir()
        (folder/'bridge.py').write_text(
            "def validate(cfg): return cfg\n"
            "def status(): return dict(aura=True, matrix=True, brightness=0)\n")
        mod = self.app.startup
        with patch.object(mod, 'host_issue', return_value=''), patch.object(mod, 'BASE', folder), patch.object(sys, 'argv', ['startup.py','--login']), \
             patch.object(os, 'execv', side_effect=SystemExit(0)) as launch:
            for mode in ('off','tray','login','open','tray'):
                self.prefs.configure(mode)
                if mode in ('login','tray'):
                    with self.assertRaises(SystemExit):
                        mod.main()
                    launch.assert_called_once_with('/usr/bin/python3',
                        ['/usr/bin/python3','-I','-B',str(folder/'tray.py'),'--login'])
                    launch.reset_mock()
                else:
                    self.assertEqual(mod.main(),0)
                    launch.assert_not_called()
            self.prefs.entry.write_text('unrelated')
            self.assertEqual(mod.main(), 0)
            launch.assert_not_called()
            with self.assertRaises(ValueError):
                self.prefs.configure('off')
            self.assertEqual(self.prefs.entry.read_text(), 'unrelated')

    def test_tryexec_is_only_for_modern_installed_entries(self):
        installed=Path('/opt/rog-lighting')
        guard=b'TryExec=/opt/rog-lighting/roglighting\n'
        self.assertNotIn(b'TryExec=',self.prefs.desktop(installed,legacy=True))
        for mode in ('login','tray'):
            self.assertNotIn(b'TryExec=',self.prefs.desktop(self.root,mode=mode))
            old=self.prefs.desktop(installed,mode=mode,old_brand=True)
            self.assertNotIn(b'TryExec=',old)
            self.assertTrue(self.prefs.known_desktop(old,installed))
            entry=self.prefs.desktop(installed,mode=mode)
            self.assertEqual(entry.count(guard),1)
            self.assertIn(b'Exec=/usr/bin/python3 -I -B "/opt/rog-lighting/startup.py" --login\n',entry)
            self.assertTrue(self.prefs.known_desktop(entry,installed))
            self.assertTrue(self.prefs.known_desktop(entry.replace(guard,b''),installed))
            self.assertFalse(self.prefs.known_desktop(entry.replace(guard,b'TryExec=/usr/bin/false\n'),installed))
            self.assertFalse(self.prefs.known_desktop(entry+guard,installed))

    def test_existing_installed_entry_changes_only_on_explicit_request(self):
        mod=self.app.startup
        folder=self.root/'opt'/'rog-lighting'
        folder.mkdir(parents=True)
        (folder/'bridge.py').write_text('def validate(cfg): return cfg\n')
        (folder/'startup.py').write_bytes(Path(mod.__file__).read_bytes())
        guard=f'TryExec={folder}/roglighting\n'.encode()
        with patch.object(mod,'host_issue',return_value=''), patch.object(mod,'BASE',folder), \
             patch.object(mod,'INSTALLED',folder), patch.object(os,'execv',side_effect=SystemExit(0)) as launch:
            for mode in ('login','tray'):
                self.prefs.configure(mode,{'matrix':ART})
                saved=self.prefs.path.read_bytes()
                new=self.prefs.entry.read_bytes()
                self.assertIn(guard,new)
                previous=new.replace(guard,b'')
                self.prefs.entry.write_bytes(previous)
                self.assertTrue(self.prefs.registered())
                inode=self.prefs.entry.stat().st_ino
                with patch.object(sys,'argv',['startup.py','--login']), patch.object(mod,'_write') as write:
                    with self.assertRaises(SystemExit):
                        mod.main()
                    launch.assert_called_once()
                    launch.reset_mock()
                    write.assert_not_called()
                self.assertEqual(self.prefs.entry.stat().st_ino,inode)
                self.assertEqual(self.prefs.entry.read_bytes(),previous)
                with patch.object(sys,'argv',['startup.py','--migrate']):
                    self.assertEqual(mod.main(),0)
                self.assertEqual(self.prefs.entry.read_bytes(),new)
                self.assertEqual(self.prefs.path.read_bytes(),saved)
                self.prefs.entry.write_bytes(previous)
                self.prefs.configure(mode)
                self.assertEqual(self.prefs.entry.read_bytes(),new)
                foreign=new.replace(guard,b'TryExec=/usr/bin/other\n')
                self.prefs.entry.write_bytes(foreign)
                with self.assertRaises(ValueError):
                    self.prefs.configure(mode)
                with self.assertRaises(ValueError):
                    self.prefs.migrate(folder)
                self.assertEqual(self.prefs.entry.read_bytes(),foreign)
                self.prefs.entry.unlink()

    def test_old_brand_status_and_login_are_independent_of_migration_success(self):
        mod=self.app.startup
        folder=self.root/'opt'/'rog-lighting'
        folder.mkdir(parents=True)
        (folder/'bridge.py').write_text('def validate(cfg): return cfg\n')
        with patch.object(mod,'host_issue',return_value=''), patch.object(mod,'BASE',folder), patch.object(sys,'argv',['startup.py','--login']), \
             patch.object(os,'execv',side_effect=SystemExit(0)) as launch:
            for mode in ('login','tray'):
                self.prefs.configure(mode,{'matrix':ART})
                saved=self.prefs.path.read_bytes()
                old=self.prefs.desktop(mode=mode,old_brand=True)
                self.prefs.entry.write_bytes(old)
                with patch.object(sys,'argv',['startup.py','--status']), patch('builtins.print') as report:
                    self.assertEqual(mod.main(),0)
                    self.assertTrue(json.loads(report.call_args.args[0])['login'])
                self.assertEqual(self.prefs.entry.read_bytes(),old)
                with patch.object(mod,'_write',side_effect=PermissionError), self.assertRaises(SystemExit):
                    mod.main()
                self.assertEqual(self.prefs.entry.read_bytes(),old)
                with self.assertRaises(SystemExit):
                    mod.main()
                self.assertEqual(launch.call_count,2)
                launch.reset_mock()
                new=self.prefs.entry.read_bytes()
                self.assertEqual(new,self.prefs.desktop(mode=mode))
                self.assertEqual(old.split(b'Comment=')[1],new.split(b'Comment=')[1])
                for label in ('Name=ROG 控制中心','Name[en]=ROG Linux Control Center',
                              'Name[ja]=ROG コントロールセンター','Name[zh_TW]=ROG 控制中心'):
                    self.assertIn(label,new.decode().splitlines())
                with patch.object(mod,'_write') as write:
                    self.prefs.migrate(folder)
                    write.assert_not_called()
                self.assertEqual(self.prefs.path.read_bytes(),saved)

    def test_restore_accepts_exact_previous_autostart_entries(self):
        store=load('backup').Settings(self.app,load('power'))
        for mode in ('login','tray'):
            self.prefs.configure(mode,{'matrix':ART})
            self.prefs.entry.write_bytes(self.prefs.desktop(mode=mode,old_brand=True))
            raw,revision=store.snapshot()
            self.assertTrue(store.replace(store.current(raw),revision))
            self.assertEqual(self.prefs.entry.read_bytes(),self.prefs.desktop(mode=mode))
            self.assertEqual(self.prefs.path.read_bytes(),raw[self.prefs.path])

    def test_desktop_upgrade_preserves_settings_and_foreign_files(self):
        self.prefs.configure('login')
        data=self.prefs.path.read_bytes()
        target=self.root/'opt'/'rog-lighting'
        self.prefs.entry.write_bytes(self.prefs.desktop(legacy=True))
        self.prefs.migrate(target)
        self.prefs.migrate(target)
        self.assertEqual(self.prefs.entry.read_bytes(),self.prefs.desktop(target))
        self.assertEqual(self.prefs.path.read_bytes(),data)
        self.prefs.entry.write_bytes(b'custom')
        with self.assertRaises(ValueError):
            self.prefs.migrate(target)
        self.assertEqual(self.prefs.entry.read_bytes(),b'custom')
        self.prefs.entry.unlink()
        self.prefs.migrate(target)
        self.assertFalse(self.prefs.entry.exists())
        other=self.root/'foreign'
        old=self.prefs.desktop(old_brand=True)
        other.write_bytes(old)
        self.prefs.entry.symlink_to(other)
        self.assertFalse(self.prefs.registered())
        with self.assertRaises(ValueError):
            self.prefs.migrate(target)
        self.assertTrue(self.prefs.entry.is_symlink())
        self.assertEqual(other.read_bytes(),old)

    def test_autostart_rolls_back_if_config_cannot_be_saved(self):
        before = self.prefs.configure('open')
        with patch.object(self.prefs, 'save', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                self.prefs.configure('login')
        self.assertFalse(self.prefs.entry.exists())
        self.assertEqual(self.prefs.read(), before)

    def test_failed_mode_switch_rolls_back_login_entry(self):
        for old,new in [('login','tray'),('tray','login')]:
            state=self.prefs.configure(old)
            before=self.prefs.entry.read_bytes()
            with patch.object(self.prefs,'save',side_effect=OSError('disk full')):
                with self.assertRaises(OSError):
                    self.prefs.configure(new)
            self.assertEqual(self.prefs.entry.read_bytes(),before)
            self.assertEqual(self.prefs.read(),state)


if __name__ == '__main__':
    unittest.main(verbosity=2)
