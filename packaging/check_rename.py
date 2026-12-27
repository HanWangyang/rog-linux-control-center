#!/usr/bin/python3
"""Test ownership transfer with real dpkg and inert stand-ins for both .debs.

Only the file list and package relationships come from the input archives.
Install generated fixtures in an empty temporary root as an ordinary user.
No original maintainer script, executable, policy or user data is installed.
Run check.py separately for package integrity and maintainer-script checks.
"""
import io
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

OLD = 'local-rog-lighting'
NEW = 'rog-linux-control-center'
HELPER = 'local-rog-lighting-access'
MENU = 'usr/share/applications/local.rog.Lighting.desktop'
RULES = 'usr/share/polkit-1/rules.d'
HELPER_FILES = {f'{RULES}/48-local.rog.lighting.hardware.rules',
                'usr/share/polkit-1/actions/local.rog.lighting.hardware.policy',
                'usr/lib/rog-lighting-access/installed.json',
                'usr/lib/rog-lighting-access/open-lights'}


def run(folder, *args):
    env = dict(PATH='/usr/sbin:/usr/bin:/sbin:/bin', HOME=str(folder),
               TMPDIR=str(folder), LC_ALL='C')
    return subprocess.check_output(args, cwd=folder, env=env)


def describe(folder, archive, name):
    def field(key):
        value = run(folder, 'dpkg-deb', '-f', archive, key).decode().strip()
        if '\n' in value or '\r' in value:
            raise ValueError(f'Unexpected multi-line {key}')
        return value

    assert field('Package') == name and field('Architecture') == 'amd64'
    version = field('Version')
    relations = {k: field(k) for k in ('Replaces', 'Provides', 'Breaks', 'Conflicts')}
    paths = set()
    raw = run(folder, 'dpkg-deb', '--fsys-tarfile', archive)
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as source:
        for entry in source:
            if entry.isdir():
                continue
            path = Path(entry.name)
            assert not path.is_absolute() and '..' not in path.parts
            assert (path.parent == Path('opt/rog-lighting') or
                    str(path) in {MENU, 'usr/bin/rogcc', 'etc/apparmor.d/local.rog.Lighting',
                                  'usr/share/doc/rog-linux-control-center/copyright',
                                  'usr/share/icons/hicolor/scalable/apps/local.rog.Lighting.svg',
                                  'usr/share/polkit-1/actions/local.rog.lighting.account.policy'}), path
            assert entry.isfile() or (entry.issym() and str(path) == 'usr/bin/rogcc')
            assert str(path) not in paths
            paths.add(str(path))
    return version, paths, relations


def fixture(folder, name, version, paths, relations):
    stage = folder / name
    meta = stage/'DEBIAN'
    meta.mkdir(parents=True)
    # dpkg-deb requires a traversable control directory even with umask 077.
    meta.chmod(0o755)
    text = (f'Package: {name}\nVersion: {version}\nArchitecture: amd64\n'
            'Maintainer: Test <test@localhost.invalid>\nDescription: Rename test\n')
    (meta/'control').write_text(text + ''.join(f'{k}: {v}\n' for k, v in relations.items() if v))
    # Script bodies are fixed and operate only on the temporary root.
    for hook in ('preinst', 'postinst', 'prerm'):
        script = meta/hook
        script.write_text('#!/bin/sh\nset -eu\n'
                          f'echo "{name} {hook} $*" >> "${{DPKG_ROOT:?}}/calls"\n')
        script.chmod(0o755)
    for path in paths:
        target = stage/path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f'{name} {version}\n')
    package = folder/(name+'.deb')
    run(folder, 'dpkg-deb', '--build', stage, package)
    return package


def verify(folder, old, new):
    root = folder/'root'
    db = root/'var/lib/dpkg'
    db.mkdir(parents=True)
    (db/'status').touch()
    old_version, old_paths, _ = old
    new_version, new_paths, _ = new
    assert old_version == '1.18.0'
    assert old_paths <= new_paths, old_paths - new_paths
    assert {MENU, 'usr/bin/rogcc'} <= new_paths

    def install(deb):
        run(folder, 'dpkg', '--root='+str(root), '--admindir='+str(db),
            '--log='+str(folder/'dpkg.log'), '--force-not-root', '--force-script-chrootless',
            '--install', deb)

    def installed():
        return run(folder, 'dpkg-query', '--admindir='+str(db), '-W',
                   '-f=${Package} ${Version} ${Status}\\n').decode().splitlines()

    install(fixture(folder, HELPER, '0.9.6', HELPER_FILES, {}))
    install(fixture(folder, OLD, *old))
    assert f'{OLD} {old_version} install ok installed' in installed()
    grant = root/RULES/'49-local.rog.lighting.account-1234.rules'
    grant.write_text('test account grant\n')
    preserved = {p: (p.stat().st_ino, p.read_bytes()) for p in
                 [grant, *(root/name for name in HELPER_FILES)]}
    package = fixture(folder, NEW, *new)
    for attempt in range(2):
        install(package)
        log = (folder/'dpkg.log').read_text()
        assert log.count(f' disappear {OLD}:amd64 {old_version} ') == 1, log
        assert sorted(installed()) == sorted([f'{HELPER} 0.9.6 install ok installed',
                                              f'{NEW} {new_version} install ok installed'])
        assert not (db/'info'/f'{OLD}.list').exists()
        owned = (db/'info'/f'{NEW}.list').read_text().splitlines()
        assert all('/'+name in owned for name in new_paths)
        assert list((root/MENU).parent.glob('*.desktop')) == [root/MENU]
        assert preserved == {p: (p.stat().st_ino, p.read_bytes()) for p in preserved}
        calls = (root/'calls').read_text()
        assert f'{OLD} prerm remove' not in calls, calls
        assert f'{HELPER} prerm' not in calls, calls
        assert f'{NEW} preinst '+('upgrade' if attempt else 'install') in calls, calls
    print('PASS: dpkg rename and reinstallation, single app menu, no old removal hook, '
          'helper 0.9.6 and account grant unchanged (mock payloads).')


if __name__ == '__main__':
    if len(sys.argv) != 3 or not __debug__ or os.getuid() == 0 or os.geteuid() != os.getuid():
        sys.exit('Usage as a regular user: python3 -IB packaging/check_rename.py OLD.deb NEW.deb')
    with tempfile.TemporaryDirectory(prefix='rog-rename-') as tmp:
        work = Path(tmp)
        verify(work, describe(work, Path(sys.argv[1]).resolve(), OLD),
               describe(work, Path(sys.argv[2]).resolve(), NEW))
