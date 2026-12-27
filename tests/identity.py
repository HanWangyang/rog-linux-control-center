"""Exercise the real board and HID checks with private files and fake descriptors."""
import hashlib
import importlib.util
import os
from pathlib import Path
import stat
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1] / 'src'
spec = importlib.util.spec_from_file_location('identity_bridge', ROOT/'bridge.py')
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)
driver = bridge._driver()
RGB, MATRIX = '19b6', '193b'
DESCRIPTORS = {RGB: b'fixture RGB', MATRIX: b'fixture matrix'}


class Identity(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.board = root/'board_name'
        self.board.write_text('G835LW\n')
        self.nodes = root/'hidraw'
        self.nodes.mkdir()
        self.enterContext(patch.object(driver, 'ROOT', self.nodes))
        self.enterContext(patch.object(driver, 'Path', self.fake_sysfs))
        self.enterContext(patch.object(bridge, 'LED', root/'no-backlight'))
        # Substitute fixture hashes, leaving the production matching code intact.
        table = {pid: (hashlib.sha256(data).hexdigest(), driver.DEVICES[pid][1])
                 for pid, data in DESCRIPTORS.items()}
        self.enterContext(patch.object(driver, 'DEVICES', table))
        self.info = SimpleNamespace(st_mode=stat.S_IFCHR, st_rdev=os.makedev(240, 3))
        self.os = SimpleNamespace(
            uname=Mock(return_value=SimpleNamespace(machine='x86_64')),
            makedev=os.makedev, O_WRONLY=os.O_WRONLY, O_CLOEXEC=os.O_CLOEXEC,
            O_NOFOLLOW=os.O_NOFOLLOW, open=Mock(return_value=91),
            fstat=Mock(return_value=self.info), close=Mock())
        self.enterContext(patch.object(driver, 'os', self.os))
        self.ioctl = Mock(side_effect=self.read_info)
        self.enterContext(patch.object(driver, 'fcntl', SimpleNamespace(ioctl=self.ioctl)))
        self.identity = (3, 0x0b05, int(RGB, 16))

    def fake_sysfs(self, path):
        self.assertEqual(path, '/sys/class/dmi/id/board_name')
        return self.board

    def read_info(self, fd, request, buf, mutate):
        self.assertEqual((fd, request, len(buf), mutate), (91, 0x80084803, 8, True))
        struct.pack_into('=IHH', buf, 0, *self.identity)
        return 0

    def node(self, pid, number=3, *, interface='00', descriptor=None,
             vendor='0B05', bus='0003'):
        node = self.nodes/f'hidraw{number}'
        dev = node/'device'
        dev.mkdir(parents=True)
        (node/'dev').write_text(f'240:{number}\n')
        (node/'bInterfaceNumber').write_text(interface+'\n')
        (dev/'uevent').write_text(f'HID_ID={bus}:0000{vendor}:0000{pid.upper()}\n')
        (dev/'report_descriptor').write_bytes(
            DESCRIPTORS[pid] if descriptor is None else descriptor)
        return node

    def test_recognizes_only_the_requested_interface_and_checks_the_open_handle(self):
        self.node(RGB, 1, interface='01')
        self.node(MATRIX, 2)
        target = self.node(RGB)
        self.assertEqual(driver.identify(RGB), target)
        self.assertEqual(bridge.status(), dict(aura=True, matrix=True, brightness=None))
        self.os.open.assert_not_called()
        self.assertEqual(driver.open_device(RGB), 91)
        self.os.open.assert_called_once_with('/dev/hidraw3', os.O_WRONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
        self.ioctl.assert_called_once()
        self.info.st_rdev = os.makedev(240, 2)
        self.identity = (3, 0x0b05, int(MATRIX, 16))
        self.assertEqual(driver.open_device(MATRIX), 91)
        self.os.open.assert_called_with('/dev/hidraw2', os.O_WRONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
        self.os.close.assert_not_called()

    def test_dmi_and_architecture_must_match_before_open(self):
        self.node(RGB)
        self.node(MATRIX, 4)
        for board, machine in [('G835LX', 'x86_64'), ('G835LW', 'aarch64'),
                               ('', 'x86_64'), (None, 'x86_64')]:
            with self.subTest(board=board, machine=machine):
                if board is None:
                    self.board.unlink()
                else:
                    self.board.write_text(board)
                self.os.uname.return_value.machine = machine
                self.assertEqual(bridge.status(), dict(aura=False, matrix=False, brightness=None))
                with self.assertRaises((RuntimeError, FileNotFoundError)):
                    driver.open_device(RGB)
        self.os.open.assert_not_called()

    def test_mismatched_interfaces_are_rejected_individually(self):
        self.node(MATRIX, 4)
        cases = [dict(interface='01'), dict(vendor='0000'),
                 dict(bus='0005'), dict(descriptor=DESCRIPTORS[MATRIX])]
        for number, options in enumerate(cases):
            with self.subTest(options=options):
                self.node(RGB, number, **options)
                self.assertEqual(bridge.status(), dict(aura=False, matrix=True, brightness=None))
                with self.assertRaises(RuntimeError):
                    driver.open_device(RGB)
        self.os.open.assert_not_called()

    def test_duplicate_matching_nodes_are_ambiguous(self):
        self.node(RGB, 1)
        self.node(MATRIX, 2)
        self.node(MATRIX, 3)
        self.assertEqual(bridge.status(), dict(aura=True, matrix=False, brightness=None))
        with self.assertRaises(RuntimeError):
            driver.open_device(MATRIX)
        self.os.open.assert_not_called()

    def test_rejects_changed_handle_and_closes_it(self):
        self.node(RGB)
        for field, value in [('st_mode', stat.S_IFREG), ('st_rdev', os.makedev(240, 4)),
                             ('identity', (5, 0x0b05, int(RGB, 16))),
                             ('identity', (3, 0x0b05, int(MATRIX, 16))),
                             ('identity', (3, 0x1234, int(RGB, 16)))]:
            obj = self if field == 'identity' else self.info
            with self.subTest(field=field, value=value), patch.object(obj, field, value):
                self.os.close.reset_mock()
                with self.assertRaises(RuntimeError):
                    driver.open_device(RGB)
                self.os.close.assert_called_once_with(91)

    def test_rechecks_sysfs_after_open(self):
        node = self.node(RGB)

        def reenumerate(*args):
            node.rename(self.nodes/'hidraw8')
            return self.read_info(*args)

        self.ioctl.side_effect = reenumerate
        with self.assertRaises(RuntimeError):
            driver.open_device(RGB)
        self.os.close.assert_called_once_with(91)


if __name__ == '__main__':
    unittest.main()
