"""Deterministic RGB work and packet checks, without timers or HID devices."""
from importlib import util
from pathlib import Path
import unittest
from unittest.mock import patch

spec = util.spec_from_file_location("rgb", Path(__file__).resolve().parents[1] / 'src' / "scenes.py")
rgb = util.module_from_spec(spec)
spec.loader.exec_module(rgb)

WINGS = dict(mode="curtain", palette="neon", rate=65, direction="right",
             x=50, y=50, drift=90, color="#FF3855")
BAR = dict(WINGS, palette="sunset", drift=0, direction="left")
EYE = dict(WINGS, mode="static", palette="mono", color="#FF3767")


class RGBTests(unittest.TestCase):
    def test_cached_rows_equal_independent_sampling(self):
        for mode in ("curtain", "cycle", "breathe", "wave", "static", "off"):
            for palette, drift in (("mono", -100), ("neon", 90)):
                zone = dict(WINGS, mode=mode, palette=palette, direction="up",
                            drift=drift, x=19, y=75)
                for t in (0, .3, .73, 4.9):
                    expected = [rgb.color(zone, *p, t) if p else bytes(3)
                                for p in rgb._LAYOUT._KEYS]
                    pixels = rgb.pixels(dict(keyboard=zone, bar=BAR, eye=EYE), t)
                    self.assertEqual(pixels[:167], expected, (mode, palette, t))

    def test_palette_work_and_transport_cadence(self):
        # Count actual interpolations rather than gating CI on host CPU speed.
        events = []
        class Device:
            def send(self, pid, packet, feature):
                events.append((pid, packet[0:2], feature))

        with patch.object(rgb._LAYOUT.time, "sleep", events.append), \
                patch.object(rgb, "_shade", wraps=rgb._shade) as shade:
            rgb.frame(Device(), dict(keyboard=WINGS, bar=BAR, eye=EYE), .35)
        report = ("19b6", bytes.fromhex("5d bc"), True)
        self.assertEqual(events, [report, .001] * 12 + [report])
        lamps = sum(bool(p) for p in rgb._LAYOUT._KEYS) + len(rgb._LAYOUT._STRIP)
        self.assertLess(shade.call_count, lamps // 2)


if __name__ == "__main__":
    unittest.main()
