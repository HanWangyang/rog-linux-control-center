"""Backlight ownership, handover and wake-up. All writes target a temporary tree."""
import importlib.util
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


base = Path(__file__).resolve().parents[1] / 'src'
spec = importlib.util.spec_from_file_location("lighting_session", base / "session.py")
session = importlib.util.module_from_spec(spec)
spec.loader.exec_module(session)
b = session.b


class Backlight(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.node = root / "hidraw0"
        (self.node / "device").mkdir(parents=True)
        self.wmi = root / "devices" / "platform" / "asus-nb-wmi"
        self.driver = root / "bus" / "platform" / "drivers" / "asus-nb-wmi"
        self.driver.mkdir(parents=True)
        self.real = self.wmi / "leds" / "asus::kbd_backlight"
        self.real.mkdir(parents=True)
        self.led = root / "asus::kbd_backlight"
        self.led.symlink_to(self.real)
        (self.real / "device").symlink_to(self.wmi)
        (self.wmi / "driver").symlink_to(self.driver)
        (self.driver / "asus-nb-wmi").symlink_to(self.wmi)
        (self.real / "max_brightness").write_text("3\n")
        self.level = self.real / "brightness"
        self.level.write_text("3\n")
        self.fake = SimpleNamespace(identify=lambda pid: self.node,
                                    Lights=lambda fds: SimpleNamespace())
        self.enterContext(patch.multiple(b, LED=self.led, WMI=self.wmi, WMI_DRIVER=self.driver))
        self.enterContext(patch.object(b, "_driver", return_value=self.fake))

    def test_platform_led_and_hid_led(self):
        self.assertEqual(b.status(), dict(aura=True, matrix=True, brightness=3))
        for owner in (self.wmi, self.node / "device"):
            (self.real / "device").unlink()
            (self.real / "device").symlink_to(owner)
            for value in (0, 1, 2, 3):
                self.level.write_text(str(value))
                self.assertEqual(b.status()["brightness"], value)
                fd = b._open_brightness(self.fake)
                try:
                    self.assertTrue(os.path.samestat(self.level.stat(), os.fstat(fd)))
                finally:
                    os.close(fd)

    def rejected(self):
        self.assertIsNone(b.status()["brightness"])
        with self.assertRaises((OSError, RuntimeError)):
            b._open_brightness(self.fake)

    def test_platform_requires_bound_driver_and_exact_led(self):
        bound = self.driver / "asus-nb-wmi"
        bound.unlink()
        self.rejected()
        bound.symlink_to(self.wmi)
        (self.wmi / "driver").unlink()
        (self.wmi / "driver").symlink_to(self.wmi)
        self.rejected()
        (self.wmi / "driver").unlink()
        (self.wmi / "driver").symlink_to(self.driver)
        other = self.real.with_name("another-led")
        self.real.rename(other)
        self.led.unlink()
        self.led.symlink_to(other)
        self.rejected()

    def test_no_fallback_if_hid_unverified(self):
        def missing(pid):
            if pid == "19b6":
                raise RuntimeError("unverified HID")
            return self.node
        self.fake.identify = missing
        self.assertEqual(b.status(), dict(aura=False, matrix=True, brightness=None))
        self.rejected()

    def test_invalid_or_redirected_brightness_rejected(self):
        self.level.write_text("4")
        self.rejected()
        self.level.unlink()
        self.level.symlink_to(self.real / "max_brightness")
        self.rejected()

    def test_remap_during_open_fails_closed(self):
        saved = os.open
        def changed(path,flags):
            fd = saved(path, flags)
            self.level.rename(self.real / "detached")
            self.level.write_text("3")
            return fd
        with patch.object(os, "open", side_effect=changed):
            with self.assertRaises(RuntimeError):
                b._open_brightness(self.fake)

    def test_reassert_even_if_level_appears_current(self):
        fd = b._open_brightness(self.fake)
        self.addCleanup(os.close, fd)
        with patch.object(os, "write", wraps=os.write) as write, \
             patch.object(b, "_aura"), patch.object(session.time, "sleep"):
            ctrl = session.Controller(self.fake, {"led":fd, "19b6":-1}, None)
            self.assertTrue(ctrl.report()["brightness"])
            write.assert_not_called()
            for n, level in enumerate((3, 3, 1), start=1):
                ctrl.apply(dict(session.DEFAULT_WAVE, brightness=level))
                write.assert_called_with(fd, str(level).encode()+b"\n")
                self.assertEqual(write.call_count, n)
                self.assertEqual(self.level.read_text(), f"{level}\n")
            ctrl.apply(dict(session.DEFAULT_WAVE, mode="off"))
            ctrl.close()
            self.assertEqual(write.call_count, 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
