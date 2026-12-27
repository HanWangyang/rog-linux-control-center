"""Exercise the restricted sleep and lid RGB operations without opening a device."""
import importlib.util
import io
import json
from pathlib import Path
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


spec = importlib.util.spec_from_file_location("sleep_session", Path(__file__).resolve().parents[1] / 'src' / "session.py")
session = importlib.util.module_from_spec(spec)
spec.loader.exec_module(session)
ONLY_KEYS = dict(keyboard=True, bar=False, eye=False)
ZONE = dict(mode="static", color="#8844FF", palette="mono", rate=50,
            direction="right", x=50, y=50, drift=0)
SCENE = dict(target="aura", mode="scene", brightness=1, keyboard=ZONE,
             bar=dict(ZONE, mode="off"), eye=ZONE)
OFF = dict(session.DEFAULT_WAVE, mode="off")


class SleepRGB(unittest.TestCase):
    def setUp(self):
        self.write = Mock(return_value=7)
        self.enterContext(patch.object(session, "os", SimpleNamespace(write=self.write)))
        self.ctrl = session.Controller(Mock(), {"19b6":10, "193b":11}, None)

    def pipe(self, msg):
        data = msg if isinstance(msg, str) else json.dumps(msg)
        stdin = SimpleNamespace(buffer=io.BytesIO((data + "\n").encode()))
        replies = []
        with patch.object(session, "sys", SimpleNamespace(stdin=stdin)), patch.object(session, "emit", replies.append):
            session.serve(self.ctrl)
        self.assertEqual(len(replies), 2)
        self.assertTrue(replies[0]["ready"])
        return replies[1]

    def test_all_masks_keep_other_stages_and_session_state(self):
        initial = self.ctrl.report()
        for flags, payload in {
            "000":"cf16", "100":"ef16", "010":"cf1e", "001":"df16",
            "110":"ef1e", "101":"ff16", "011":"df1e", "111":"ff1e",
        }.items():
            zones = dict(zip(("keyboard", "bar", "eye"), (bit == "1" for bit in flags)))
            self.write.reset_mock()
            self.assertEqual(self.pipe(dict(op="sleep_rgb", zones=zones)), initial)
            self.write.assert_called_once_with(10, bytes.fromhex("5dbd01" + payload + "0000"))
        self.assertEqual(self.ctrl.lights.mock_calls, [])

    def test_strict_schema_and_no_implicit_writes(self):
        self.assertTrue(self.pipe(dict(op="status"))["ok"])
        for msg in (
            dict(op="sleep_rgb"), dict(op="sleep_rgb", config=ONLY_KEYS),
            dict(op="sleep_rgb", zones=ONLY_KEYS, data="5dbd01"),
            dict(op="apply", config=dict(target="aura", mode="sleep_rgb", zones=ONLY_KEYS)),
            dict(op="push", config=dict(target="matrix", mode="sleep_rgb", zones=ONLY_KEYS)),
            '{"op":"status","op":"sleep_rgb","zones":{"keyboard":true,"bar":true,"eye":true}}',
            '{"op":"sleep_rgb","zones":{"keyboard":true,"bar":true,"eye":true,"eye":false}}',
        ):
            self.assertFalse(self.pipe(msg)["ok"])
        invalid = [None, [], "all", {}, dict(ONLY_KEYS, command=1)]
        for key in ONLY_KEYS:
            invalid.append({k:v for k,v in ONLY_KEYS.items() if k != key})
            invalid.extend(dict(ONLY_KEYS, **{key:v}) for v in (0, 1, 0.0, None, "true", [], {}))
        for zones in invalid:
            self.assertFalse(self.pipe(dict(op="sleep_rgb", zones=zones))["ok"])
        self.ctrl.close()
        self.write.assert_not_called()

    def test_unavailable_or_failed_device(self):
        msg = dict(op="sleep_rgb", zones=ONLY_KEYS)
        del self.ctrl.fds["19b6"]
        self.assertFalse(self.pipe(msg)["ok"])
        self.write.assert_not_called()
        self.ctrl.fds["19b6"] = 10
        self.write.side_effect = [6, OSError("disconnected")]
        for _ in range(2):
            self.assertFalse(self.pipe(msg)["ok"])
        self.assertEqual(self.write.call_count, 2)

    def test_lid_only_accepts_valid_scene_or_off_and_never_expands_push(self):
        self.ctrl.fds["led"] = 12
        self.ctrl._level = Mock()
        for msg in (
            dict(op="lid_rgb"), dict(op="lid_rgb", config=SCENE, extra=True),
            dict(op="lid_rgb", config=dict(SCENE, brightness=True)),
            dict(op="lid_rgb", config=dict(SCENE, keyboard=dict(ZONE, data="ff"))),
            dict(op="lid_rgb", config=dict(OFF, speed=4)),
            dict(op="lid_rgb", config=session.DEFAULT_WAVE),
            dict(op="lid_rgb", config=dict(target="matrix", mode="off", brightness=3)),
            dict(op="lid_rgb", config=dict(target="logo", color="#FF0000", bar="#000000", keyboard="#000000")),
            dict(op="push", config=SCENE), dict(op="push", config=OFF),
        ):
            self.assertFalse(self.pipe(msg)["ok"])
        del self.ctrl.fds["led"]
        self.assertFalse(self.pipe(dict(op="lid_rgb", config=SCENE))["ok"])
        del self.ctrl.fds["19b6"]
        self.assertFalse(self.pipe(dict(op="lid_rgb", config=OFF))["ok"])
        self.ctrl.close()
        self.ctrl._level.assert_not_called()
        self.assertEqual(self.ctrl.lights.mock_calls, [])
        self.write.assert_not_called()

    def test_lid_fallback_on_pipe_loss_for_static_dynamic_and_off(self):
        self.ctrl.fds["led"] = 12
        self.ctrl._level = Mock()
        original = dict(session.DEFAULT_WAVE, mode="static", brightness=2)
        self.ctrl.apply(original)
        for cfg in (SCENE, dict(SCENE, eye=dict(ZONE, mode="breathe")), OFF):
            with self.subTest(mode=cfg["mode"]):
                self.ctrl.lights.reset_mock()
                self.ctrl._level.reset_mock()
                self.assertTrue(self.pipe(dict(op="lid_rgb", config=cfg))["ok"])
                self.assertIs(self.ctrl.last_aura, original)
                self.assertTrue(self.ctrl.lights.mock_calls)
                self.assertFalse(self.ctrl.live)
                with patch.object(session.b, "_aura") as restore:
                    self.ctrl.close()
                    restore.assert_called_once_with(self.ctrl.lights, original, save=False)
                if cfg["mode"] == "off":
                    self.ctrl._level.assert_not_called()
                else:
                    self.assertEqual([c.args[0] for c in self.ctrl._level.call_args_list], [1, 2])
        self.write.assert_not_called()

    def test_lid_switch_and_regular_apply_clear_override_without_touching_matrix(self):
        self.ctrl.fds["led"] = 12
        self.ctrl._level = Mock()
        self.ctrl.apply(SCENE)
        matrix = self.ctrl.last_matrix
        self.assertTrue(self.pipe(dict(op="lid_rgb", config=OFF))["ok"])
        update = dict(target="matrix", mode="custom", pixels="00"*810, brightness=2)
        self.ctrl.fx = Mock()
        self.assertTrue(self.pipe(dict(op="push", config=update))["ok"])
        self.assertTrue(self.pipe(dict(op="lid_rgb", config=dict(SCENE, brightness=3)))["ok"])
        self.assertIs(self.ctrl.last_aura, SCENE)
        self.assertIs(self.ctrl.last_matrix, matrix)
        self.assertTrue(self.ctrl.live)
        self.assertTrue(self.pipe(dict(op="apply", config=SCENE))["ok"])
        self.ctrl.lights.reset_mock()
        self.ctrl.close()
        self.assertEqual(self.ctrl.lights.mock_calls, [])

    def test_lid_exit_keeps_daytime_brightness_independent_of_static_fallback(self):
        self.ctrl.fds["led"] = 12
        self.ctrl._level = Mock()
        self.ctrl.rgb = Mock()
        self.ctrl.apply(SCENE)
        self.ctrl.apply(dict(SCENE, brightness=2, keyboard=dict(ZONE, mode="wave")))
        self.assertTrue(self.pipe(dict(op="lid_rgb", config=dict(SCENE, brightness=3)))["ok"])
        self.assertTrue(self.pipe(dict(op="lid_rgb", config=OFF))["ok"])
        self.ctrl.close()
        self.assertEqual([c.args[0] for c in self.ctrl._level.call_args_list], [1, 2, 3, 2])
        self.ctrl.rgb.frame.assert_called_with(self.ctrl.lights, SCENE, 0)

    def test_write_waits_for_a_complete_frame_and_preserves_worker(self):
        frame, release, sent = threading.Event(), threading.Event(), threading.Event()
        def draw(lights, cfg, elapsed):
            if elapsed > 0:
                frame.set()
                release.wait(2)
        self.write.side_effect = lambda fd, data: sent.set() or 7
        self.ctrl._run("aura", {"mode":"scene"}, draw)
        self.addCleanup(self.ctrl._stop, "aura")
        self.addCleanup(release.set)
        self.assertTrue(frame.wait(1))
        before = self.ctrl.report()
        thread = threading.Thread(target=self.ctrl.sleep_rgb, args=(ONLY_KEYS,))
        thread.start()
        self.assertFalse(sent.wait(.06))
        release.set()
        thread.join(1)
        self.assertFalse(thread.is_alive())
        self.assertTrue(sent.is_set())
        self.assertEqual(self.ctrl.report(), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
