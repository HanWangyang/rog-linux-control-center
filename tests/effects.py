"""Offline protocol tests. No file descriptors, root access or real HID writes."""
import importlib.util
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1] / 'src'


def load(name):
    spec = importlib.util.spec_from_file_location(name, APP / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fx = load('effects')
driver = load('rog-lights')
TURBO = dict(target='aura', mode='turbo', direction='right', color='#991122',
             speed=1, brightness=3, rate=100)
MATRIX = dict(target='matrix', mode='scroll', brightness=2, rate=100)


class Recorder(driver.Lights):
    def __init__(self):
        super().__init__({})
        self.aura_packets = []
        self.panel_packets = []

    def send(self, pid, data, feature):
        if not feature:
            raise AssertionError('Direct mode requires feature reports')
        if pid == '19b6' and data[:2] == b'\x5d\xbc' and len(data) <= 64:
            self.aura_packets.append(bytes(data))
        elif pid == '193b' and data[:1] == b'\x5e' and len(data) <= 640:
            self.panel_packets.append(bytes(data))
        else:
            raise AssertionError((pid, data[:9], len(data)))


class Effects(unittest.TestCase):
    def setUp(self):
        self.lamps = Recorder()
        # The transport's delay and effects.time.sleep point at the same module.
        self.pause = self.enterContext(patch.object(fx.time, 'sleep', lambda _: None))

    def rgb(self, direction='right', when=0, rate=100):
        reports = self.lamps.aura_packets
        reports.clear()
        fx.frame_aura(self.lamps, dict(TURBO, direction=direction, rate=rate), when)
        self.assertEqual(len(reports), 13)
        pixels = bytearray()
        for i, packet in enumerate(reports[:11]):
            n = 16 if i < 10 else 7
            self.assertEqual(packet[:9], bytes([93, 188, 0, 1, 1, 1, i*16, n, 0]))
            self.assertEqual(len(packet), 9 + 3*n)
            pixels.extend(packet[9:])
        self.assertEqual(reports[11][:9], bytes.fromhex('5d bc 02 01 00 00 00 00 00'))
        self.assertEqual(reports[12][:9], bytes.fromhex('5d bc 00 01 04 00 00 00 00'))
        pixels.extend(reports[12][9:])
        self.assertEqual(len(pixels), 178 * 3)
        lamps = [bytes(pixels[i:i+3]) for i in range(0, len(pixels), 3)]
        bends = [176, 176, 174, 173, 173, 172, 171, 171, 170, 169, 169, 177]
        self.assertEqual(reports[11][9:], b''.join(lamps[i] for i in bends))
        self.assertEqual(lamps[168], bytes(3))
        self.assertEqual(lamps[175], bytes(3))
        self.assertEqual(len(self.lamps.panel_packets), 0)
        return lamps

    def test_direct_setup_and_led_positions(self):
        fx.start_aura(self.lamps, TURBO)
        self.assertEqual(self.lamps.aura_packets, [bytes.fromhex('5d bc 00')])
        keys = self.rgb()
        self.assertEqual(keys[21], keys[42])  # Esc, backtick
        self.assertNotEqual(keys[42], keys[61])
        self.assertNotEqual(keys[167], bytes(3))
        self.assertGreaterEqual(len(set(keys[:167])), 30)
        self.assertEqual(len({keys[i] for i in (176,174,173,172,171,170,169,177)}), 8)
        vertical = self.rgb('down')
        self.assertEqual(vertical[42], vertical[61])
        self.assertNotEqual(vertical[21], vertical[42])
        self.assertEqual(vertical[176], vertical[177])

    def test_direction_and_rate(self):
        for forward, reverse in [('right','left'), ('up','down')]:
            self.assertEqual(self.rgb(forward, .25), self.rgb(reverse, .75))
            self.assertNotEqual(self.rgb(forward, .25), self.rgb(reverse, .25))
            self.assertEqual(self.rgb(forward, 0), self.rgb(forward, .5, 200))
            self.assertEqual(self.rgb(forward, 0), self.rgb(forward, 4, 25))
            self.assertEqual(self.rgb(forward, .5, 25), self.rgb(forward, .0625, 200))

    def test_preflight_rejects_bad_settings(self):
        for setting in (dict(mode='static'), dict(direction='cw'), dict(rate=24),
                        dict(rate=201), dict(rate=50.5), dict(rate=True)):
            for method, args in ((fx.start_aura, ()), (fx.frame_aura, (0.0,))):
                with self.assertRaises(ValueError):
                    method(self.lamps, dict(TURBO, **setting), *args)
        for setting in (dict(mode='invalid'), dict(mode='custom',pixels='0'*1619),
                        dict(mode='custom',pixels='GG'*810), dict(mode='custom',pixels=None),
                        dict(brightness=4),dict(brightness=True),dict(rate=0)):
            with self.assertRaises(ValueError):
                fx.start_matrix(self.lamps, dict(MATRIX, **setting))
        self.assertFalse(self.lamps.aura_packets or self.lamps.panel_packets)

    def unpack(self):
        a, b, c = self.lamps.panel_packets[-3:]
        self.assertEqual(a[:7], b'\x5e\xc0\x02' + struct.pack('<HH', 1, 490))
        self.assertEqual(b[:7], b'\x5e\xc0\x02' + struct.pack('<HH', 491, 320))
        self.assertEqual((len(a),len(b)), (497,327))
        self.assertEqual(c, b'\x5e\xc0\x03')
        self.assertFalse(self.lamps.aura_packets)
        return a[7:] + b[7:]

    def test_every_single_point_and_page_boundary(self):
        for i in range(810):
            self.lamps.panel_packets.clear()
            img = bytes(i) + b'\xff' + bytes(809 - i)
            cfg = dict(target='matrix',mode='custom',brightness=3,pixels=img.hex())
            fx.start_matrix(self.lamps, cfg)
            self.assertEqual(self.unpack(), img, f'LED {i+1}')
            self.assertEqual(self.lamps.panel_packets[-4], bytes.fromhex('5e c4 01 80'))

    def test_each_grayscale_value(self):
        img = bytes(i % 256 for i in range(810))
        cfg = dict(target='matrix',mode='custom',brightness=1,pixels=img.hex().upper())
        fx.start_matrix(self.lamps, cfg)
        self.assertEqual(self.unpack(), img)

    def test_matrix_modes_and_brightness(self):
        for mode in ('scroll', 'alternate', 'builtin'):
            for level in (1,2,3):
                reports = self.lamps.panel_packets
                reports.clear()
                fx.start_matrix(self.lamps, dict(MATRIX,mode=mode,brightness=level))
                tone = bytes([94, 196, 1, 0 if mode == 'builtin' else 128])
                self.assertEqual(reports, [b'\x5eASUS Tech.Inc.', b'\x5e\xc2', tone,
                                          bytes([94,195,1,0]), bytes([94,192,4,level]), tone])
        self.lamps.panel_packets.clear()
        fx.start_matrix(self.lamps, dict(target='matrix',mode='off',brightness=2))
        self.assertEqual(self.lamps.panel_packets[-1], bytes.fromhex('5e c3 01 80'))

    def test_repeated_frames_and_reflected_bands(self):
        def get(t, **kw):
            self.lamps.panel_packets.clear()
            fx.frame_matrix(self.lamps, dict(MATRIX, **kw), t)
            self.assertEqual(len(self.lamps.panel_packets), 3)
            return self.unpack()

        first = get(0)
        self.assertEqual(first[:1], bytes([225]))
        self.assertEqual(first, get(.5,rate=200))
        self.assertEqual(first, get(4,rate=25))
        self.assertNotEqual(first, get(.25))
        # Contrast controls reach both packet pages without affecting setup.
        for mode in ('scroll', 'alternate'):
            cfg = dict(MATRIX,mode=mode,peak=183,floor=11,direction='left',width=13,angle=34)
            self.assertEqual(get(.25,**cfg),fx.band_pixels(cfg,.25))
            self.assertNotEqual(get(.25,**cfg),get(.75,**cfg))
        # Adjacent locations in an unfolded row often lie in different packets.
        addresses = {(r-d,d):i for i,(r,d) in enumerate(
            (r,d) for r in range(68) for d in range(min(14,r//2),-1,-1))}
        pair = get(.25,mode='alternate')
        for d in range(15):
            self.assertEqual(pair[addresses[25,d]],225)
            self.assertEqual(pair[addresses[42,d]],225)
            self.assertEqual(pair[addresses[33,d]],0)
            self.assertEqual(pair[addresses[34,d]],0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
