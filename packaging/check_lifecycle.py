#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-only
"""Check desktop file ownership and removal with dpkg in an empty local root.

Rebuild a data-only fixture from the real payload. Never install the supplied
archive, copy its control scripts, run its programs or enable chrootless hooks.
Use check.py for hook simulations and a separate desktop for real login tests.
"""
import argparse
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile


PACKAGE = 'rog-linux-control-center'
APP = Path('opt/rog-lighting')
MENU = Path('usr/share/applications/local.rog.Lighting.desktop')
COPYRIGHT = Path('usr/share/doc')/PACKAGE/'copyright'
SYSTEM_FILES = {MENU, Path('usr/bin/rogcc'), Path('etc/apparmor.d/local.rog.Lighting'),
                Path('usr/share/icons/hicolor/scalable/apps/local.rog.Lighting.svg'),
                Path('usr/share/polkit-1/actions/local.rog.lighting.account.policy')}


def run(work, *args):
    env = dict(PATH='/usr/sbin:/usr/bin:/sbin:/bin', HOME=str(work), TMPDIR=str(work),
               LC_ALL='C', DPKG_COLORS='never')
    return subprocess.check_output(args, cwd=work, env=env, stdin=subprocess.DEVNULL)


def fixture(work, archive):
    def field(key):
        return run(work, 'dpkg-deb', '-f', archive, key).decode().strip()

    version = field('Version')
    if (field('Package') != PACKAGE or field('Architecture') != 'amd64' or
            not re.fullmatch(r'[0-9]+(?:[.][0-9]+){1,3}', version)):
        raise ValueError('Expected an amd64 desktop package with a numeric version')
    files = {}
    raw = run(work, 'dpkg-deb', '--fsys-tarfile', archive)
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as src:
        for member in src:
            if member.isdir():
                continue
            path = Path(member.name)
            app_file = path.parent == APP and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', path.name)
            if not member.isfile() or path in files or not (path in SYSTEM_FILES or path == COPYRIGHT or app_file):
                raise ValueError('Unexpected path, duplicate file, or non-regular payload')
            files[path] = src.extractfile(member).read()
    manifest = APP/'SHA256SUMS'
    assert SYSTEM_FILES | {manifest, APP/'roglighting', APP/'app.py'} <= files.keys()
    if tuple(map(int, version.split('.'))) >= (1, 21):
        assert {COPYRIGHT, APP/'COPYRIGHT.md', APP/'LICENSE', APP/'THIRD_PARTY.md'} <= files.keys()
        assert files[COPYRIGHT] == files[APP/'COPYRIGHT.md'] and files[COPYRIGHT]
        assert files[APP/'LICENSE'] and files[APP/'THIRD_PARTY.md']
    expected = sorted(f'{hashlib.sha256(body).hexdigest()}  {path}'
                      for path, body in files.items() if path != manifest)
    assert sorted(files[manifest].decode().splitlines()) == expected

    stage = work/'data'
    (stage/'DEBIAN').mkdir(parents=True)
    (stage/'DEBIAN/control').write_text(
        f'Package: {PACKAGE}\nVersion: {version}\nArchitecture: amd64\n'
        'Maintainer: Fixture <test@localhost.invalid>\nDescription: Offline file lifecycle\n')
    for name, body in files.items():
        dest = stage/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
        dest.chmod(0o644)
    package = work/'fixture.deb'
    run(work, 'dpkg-deb', '--build', stage, package)
    return package, version, files


def verify(work, archive):
    package, version, files = fixture(work, archive)
    root = work/'root'
    db = root/'var/lib/dpkg'
    db.mkdir(parents=True)
    (db/'status').touch()
    home = root/'home/fixture/.config'
    preserved = {}

    def step(operation):
        installing = operation == '--install'
        run(work, 'dpkg', '--root='+str(root), '--admindir='+str(db),
            '--log='+str(work/'dpkg.log'), '--force-not-root', '--no-triggers',
            operation, package if installing else PACKAGE)
        states = run(work, 'dpkg-query', '--admindir='+str(db), '-W',
                     '-f=${Package} ${Version} ${Status}\\n').decode().splitlines()
        actual = {p.relative_to(root): p.read_bytes() for p in root.rglob('*')
                  if not p.is_relative_to(db) and not p.is_relative_to(home) and p.is_file()}
        owned = db/'info'/(PACKAGE+'.list')
        if installing:
            assert states == [f'{PACKAGE} {version} install ok installed']
            assert actual == files, 'Installed files differ from the desktop archive'
            assert {'/'+str(p) for p in files} <= set(owned.read_text().splitlines())
            assert list((root/MENU).parent.glob('*.desktop')) == [root/MENU]
        else:
            assert not states and not owned.exists()
            assert not actual and not (root/APP).exists(), 'Leftover application files'
        assert preserved == {p: (p.stat().st_ino, p.read_bytes())
                             for p in home.rglob('*') if p.is_file()}

    step('--install')
    # Simulate the user creating settings and enabling startup after first use.
    for name in ('rog-lighting/startup.json', 'rog-lighting/presets.json',
                 'rog-lighting/language', 'rog-lighting/power.json',
                 'autostart/local.rog.Lighting.desktop'):
        path = home/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('user-owned fixture '+name+'\n')
        preserved[path] = path.stat().st_ino, path.read_bytes()
    for operation in ('--install', '--remove', '--install', '--purge'):
        step(operation)
    print(f'PASS: private dpkg root, {len(files)} desktop files, install, overwrite, '
          'remove, reinstall, purge. Synthetic settings unchanged (data only, no hooks).')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path, metavar='APP.deb')
    args = parser.parse_args()
    if not __debug__ or os.getuid() == 0 or os.getuid() != os.geteuid():
        parser.error('Run as an ordinary user without -O.')
    os.umask(0o022)
    with tempfile.TemporaryDirectory(prefix='rog-lifecycle-') as tmp:
        try:
            verify(Path(tmp), args.archive.resolve(strict=True))
        except (ValueError, OSError, tarfile.TarError, subprocess.CalledProcessError) as exc:
            parser.error(str(exc))
