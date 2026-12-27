"""Offline matrix rendering cache regressions. No HID or desktop access."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch


def local(name):
    path = Path(__file__).resolve().parents[1] / 'src' / (name + '.py')
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sign = local('signage')
fx = local('effects')


class MatrixCache(unittest.TestCase):
    def test_static_target_reused_without_freezing_animation(self):
        cfg = dict(mode='text', text='Coding', layout='diagonal', lines=1,
                   motion='sand', face='pixel', rate=100)
        sign._target.cache_clear()
        frames = [sign.render(cfg, i / 18) for i in range(126)]
        self.assertGreater(len(set(frames)), 30)
        self.assertEqual(sign._target.cache_info().misses, 1)
        # Rate, path and inverse use the same source, but rotation and the
        # optional per-letter depth map change the raster to be cached.
        sign.render(dict(cfg, rate=75, axis='physical', invert=True), 1)
        sign.render(dict(cfg, rotate180=True), 1)
        sign.render(dict(cfg, sandOrder='rows'), 1)
        self.assertEqual(sign._target.cache_info().misses, 3)
        for n in range(60):
            sign.render(dict(cfg, text=str(n)), 0)
        self.assertLessEqual(sign._target.cache_info().currsize, 8)
        self.assertEqual(sign.render(cfg, 1), frames[18])

    def test_clock_samples_time_even_with_a_warm_cache(self):
        dial = sign.dials
        dial._cached_frame.cache_clear()
        with patch.object(dial, 'time', side_effect=['12:00:00']*4 + ['12:00:01']*2):
            frames = [sign.render(dict(mode='clock'), i / 4) for i in range(5)]
            rotated = sign.render(dict(mode='clock', rotate180=True), 1.25)
        self.assertEqual(len(set(frames[:4])), 1)
        self.assertNotEqual(frames[3], frames[4])
        self.assertNotEqual(frames[4], rotated)
        self.assertEqual(dial._cached_frame.cache_info().misses, 3)

    def test_projection_preserves_exact_positions(self):
        for mode in ('scroll', 'alternate'):
            for angle in range(181):
                positions, span = fx._band_positions(mode, angle)
                values, scale, indexes = fx._band_projection(mode, angle)
                self.assertEqual(scale, span)
                if indexes is not None:
                    self.assertEqual(tuple(values[i] for i in indexes), positions)
                else:
                    self.assertEqual(values, positions)
                if angle in (0, 45, 90):
                    self.assertIsNotNone(indexes)
        self.assertLessEqual(fx._band_projection.cache_info().currsize, 8)


if __name__ == '__main__':
    unittest.main()
