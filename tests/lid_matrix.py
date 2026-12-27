"""Offline orientation, preview parity and closed-lid matrix pipe tests."""
import importlib.util
import io
import itertools
import json
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1] / 'src'
spec = importlib.util.spec_from_file_location("lid_session", ROOT / "session.py")
session = importlib.util.module_from_spec(spec)
spec.loader.exec_module(session)
sign = session.local_module("signage")
TEXT = dict(target="matrix", mode="text", text="Zzz…", face="pixel", size="large",
            lines=1, layout="diagonal", rate=0, motion="still", brightness=2)
CLOCK = dict(target="matrix", mode="clock", timezone="UTC", layout="diagonal",
             seconds=True, face="clean", size="large", brightness=3)


def clocks():
    for layout, face, size, seconds in itertools.product(
            ("diagonal", "horizontal"), ("clean", "digital", "bold"),
            ("small", "large"), (True, False)):
        yield dict(CLOCK, layout=layout, face=face, size=size, seconds=seconds)


class Orientation(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(sign.dials, "time", return_value="12:34:56"))

    def test_physical_half_turn_preserves_each_lit_led(self):
        # Compute the hardware coordinates independently from row and column.
        points = [(row-2*d, row) for row in range(68)
                  for d in reversed(range(min(15, row//2+1)))]
        def lit(frame):
            return {pt:value for pt,value in zip(points, frame) if value}
        cases = list(clocks())
        for layout, word, size in itertools.product(
                ("diagonal", "horizontal", "vertical"),
                ("F2", "Zzz…", "开会中", "A1中", "F\n2", "工作中\n12:34"),
                ("small", "medium", "large")):
            cases.append(dict(TEXT, text=word, layout=layout, size=size, lines=1+word.count("\n")))
        for cfg in cases:
            frame = sign.render(cfg, 0)
            self.assertEqual(frame, sign.render(dict(cfg, rotate180=False), 0))
            turned = sign.render(dict(cfg, rotate180=True), 0)
            self.assertEqual(len(turned), 810)
            self.assertTrue(any(turned))
            self.assertEqual(lit(turned), {(53-x, 81-y):n for (x,y),n in lit(frame).items()}, cfg)
        z = sign.render(dict(TEXT, rotate180=True), 0)
        self.assertNotEqual(z, sign.render(TEXT, 0)[::-1])
        for word in ("ZZZ…", "Zzz", "Zzz..."):
            self.assertNotEqual(z, sign.render(dict(TEXT, text=word, rotate180=True), 0))

    def test_bounce_preserves_complete_glyphs_at_tapered_ends(self):
        for layout in ("diagonal", "horizontal", "vertical"):
            cfg = dict(TEXT, rotate180=True, layout=layout, motion="bounce", rate=100)
            center = sign.render(cfg, 0)
            for wall in (.65, 1.95):
                self.assertEqual(sorted(sign.render(cfg, wall)), sorted(center))

    @unittest.skipUnless(shutil.which("node"), "Node.js unavailable")
    def test_preview_matches_device(self):
        cases = [(dict(c, rotate180=True), 0) for c in clocks()]
        for layout, word, motion, invert in itertools.product(
                ("diagonal", "horizontal", "vertical"), ("Zzz…", "开会中\nF2"),
                ("still", "scroll", "bounce", "type", "rise", "sand", "pulse"),
                (False, True)):
            cfg = dict(TEXT, layout=layout, text=word, lines=1+word.count("\n"),
                       motion=motion, invert=invert, rate=100)
            for axis in (("strip", "physical") if motion in ("rise", "sand") else (None,)):
                if axis:
                    cfg["axis"] = axis
                for rotate, t in ((False, .37), (True, .37), (True, 1.15), (True, 2.45)):
                    cases.append((dict(cfg, rotate180=rotate), t))
        script = """global.window=global; Date.now=()=>Date.parse('2026-12-26T12:34:56Z');
        for(const file of ['art','gravity','pixel-font','dials','signage'])require('./'+file+'.js');
        for(const [cfg,t] of JSON.parse(require('fs').readFileSync(0,'utf8')))
          process.stdout.write(Buffer.from(Signage.render(cfg,t)));"""
        result = subprocess.check_output(["node", "-e", script], cwd=ROOT, input=json.dumps(cases).encode())
        self.assertEqual(len(result), 810*len(cases))
        for i, (cfg,t) in enumerate(cases):
            self.assertEqual(sign.render(cfg,t), result[810*i:810*(i+1)], (cfg,t))


class LidPipe(unittest.TestCase):
    def setUp(self):
        self.ctrl = session.Controller(Mock(), {"193b":11}, Mock())
        self.ctrl.sign = sign
        self.addCleanup(self.ctrl.close)

    def pipe(self, config, op="lid_matrix", **extra):
        msg = json.dumps(dict(op=op, config=config, **extra)) + "\n"
        replies = []
        stdin = SimpleNamespace(buffer=io.BytesIO(msg.encode()))
        with patch.object(session, "sys", SimpleNamespace(stdin=stdin)), patch.object(session, "emit", replies.append):
            session.serve(self.ctrl)
        self.assertEqual(len(replies), 2)
        return replies[-1]

    def test_only_valid_temporary_text_and_clocks(self):
        valid = dict(TEXT, rotate180=True)
        for invalid in (None, [], TEXT, CLOCK, dict(valid, extra=1),
                        dict(valid, brightness=0), dict(valid, text=""),
                        dict(CLOCK, timezone="invalid", rotate180=False),
                        dict(session.DEFAULT_WAVE, rotate180=True),
                        dict(target="matrix", mode="off", brightness=3, rotate180=True),
                        dict(target="matrix", mode="custom", pixels="00"*810, brightness=3, rotate180=True)):
            self.assertFalse(self.pipe(invalid)["ok"])
        for value in (0, 1, "true", None, {}, []):
            self.assertFalse(self.pipe(dict(valid, rotate180=value))["ok"])
        for op in ("push", "apply", "lid_rgb"):
            self.assertFalse(self.pipe(valid, op)["ok"])
        self.assertFalse(self.pipe(valid, extra=True)["ok"])
        self.ctrl.fds.clear()
        self.assertFalse(self.pipe(valid)["ok"])
        self.assertEqual(self.ctrl.fx.mock_calls, [])
        self.assertEqual(self.ctrl.lights.mock_calls, [])

    def test_temporary_frame_and_restore(self):
        original = dict(target="matrix", mode="custom", brightness=3, pixels="00"*809+"42")
        self.ctrl.apply(original)
        for cfg in (dict(TEXT, rotate180=True), dict(CLOCK, rotate180=False),
                    dict(CLOCK, rotate180=True), dict(TEXT, rotate180=False)):
            with patch.object(sign.dials, "time", return_value="12:34:56"):
                self.assertTrue(self.pipe(cfg)["ok"])
                self.ctrl.lights.frame.assert_called_with(sign.render(cfg, 0))
            self.assertIs(self.ctrl.last_matrix, original)
            self.assertTrue(self.ctrl.live)
        self.ctrl.close()
        self.ctrl.lights.frame.assert_called_with(bytes.fromhex(original["pixels"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
