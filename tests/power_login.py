"""No user settings, D-Bus service, real timer, helper or hardware needed."""
from pathlib import Path
from unittest.mock import Mock, patch
import importlib.util
import os
import tempfile
import threading
import unittest

spec = importlib.util.spec_from_file_location("resident", Path(__file__).resolve().parents[1] / "src" / "resident.py")
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)

class Login(unittest.TestCase):
    def setUp(self):
        self.c = r.Controller.__new__(r.Controller)
        self.c.power = Mock(active=None, sleeping=False, locking=False, restore_pending=False, timers={})
        self.c.stopping = Mock()
        self.c.stopping.is_set.return_value = False
        self.c.session = Mock(automatic=True)
        self.c.session.ready.return_value = False
        self.c.session.prefs.read.return_value = dict(mode="login", effects={"matrix":r.engine.startup.CLOCK})
        self.c.session.request.return_value = {"ok":True}
        self.timer = self.enterContext(patch.object(r.threading,"Timer"))
        self.usb = self.enterContext(patch.object(r.engine.bridge,"status",return_value=dict(matrix=False)))

    def test_wait_does_not_block(self):
        self.c.login_step()
        self.c.session.request.assert_not_called()
        self.timer.return_value.start.assert_called_once()
        self.c.power.event.assert_called_once_with("refresh")
        self.c.power.active="battery"
        self.c.login_step(1,0)
        self.assertTrue(self.c.resume_login)
        self.c.session.request.assert_not_called()
        self.usb.return_value=dict(matrix=True)
        self.c.power.active=None
        self.c.login_step()
        self.c.session.request.assert_called_once_with("unlock",background=True)

    def test_no_replay_after_user_action(self):
        self.c.login_step()
        self.c.session.ready.return_value=True
        self.c.login_step(1,0)
        self.c.session.request.assert_not_called()

    def test_tray_mode_skips_login_and_stale_retries_without_disabling_power(self):
        self.c.session.prefs.read.return_value["mode"]="tray"
        for automatic in (False,True):
            self.c.session.automatic=automatic
            self.c.warning=''
            self.c.login_step()
            self.c.login_step(2,1)
            self.assertFalse(self.c.warning)
            self.assertFalse(self.c.resume_login)
        self.assertEqual(self.c.power.event.call_count,4)
        self.c.session.request.assert_not_called()
        self.usb.assert_not_called()
        self.timer.assert_not_called()

    def test_tray_lid_and_wake_use_no_unknown_lighting(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(r.engine,'STATE',root/'presets.json'))
        d=self.c.session
        d.lock=threading.RLock()
        d.good={}
        d.prefs.read.return_value["mode"]="tray"
        desktop=Mock()
        desktop.acquire.side_effect=lambda _: os.open(os.devnull,os.O_RDONLY)
        desktop.state.return_value=('ac',False,False,'seat')
        desktop.idle_policy.return_value=True
        p=self.c.power=r.power.Power(d,r.engine,self.c.post,lambda _:desktop)
        self.addCleanup(p.stop)
        p.config['ac'].update(action='auto',sleepMatrix='off')
        self.c.reset_pause()
        self.c.login_step()
        self.assertTrue(p.armed)
        self.assertFalse(self.c.can_dark())
        desktop.state.return_value=('ac',True,False,'seat')
        p.event('lid')
        desktop.lock.assert_called_once_with('seat')
        desktop.state.return_value=('ac',True,True,'seat')
        p.event('refresh')
        self.assertEqual(p.active,'ac')
        self.assertIsNotNone(p.idle_guard)
        p.event('sleep')
        p.event('resume')
        desktop.state.return_value=('ac',False,False,'seat')
        p.event(('wake',p.timers['wake'][0]))
        self.assertIsNone(p.active)
        self.assertIsNone(p.idle_guard)
        self.assertTrue(p.armed)
        d.request.assert_not_called()
        d._send.assert_not_called()
        self.assertFalse(self.c.can_dark())

    def test_auth_never_leaves_unmanaged_inhibitors(self):
        self.c.session.automatic=False
        self.c.session.request.side_effect=RuntimeError("failed")
        with self.assertRaises(RuntimeError):
            self.c.handle('{"op":"connect"}')
        self.c.power.release.assert_any_call("handle-lid-switch")
        self.c.power.release.assert_any_call("sleep")
        self.c.power.event.assert_called_with("refresh")

if __name__=="__main__":
    unittest.main()
