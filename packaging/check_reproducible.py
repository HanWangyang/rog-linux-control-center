#!/usr/bin/python3
"""Compare offline desktop DEB builds in two disposable source trees."""
import argparse
import hashlib
import io
import os
from pathlib import Path
import runpy
import subprocess
import tarfile
import tempfile


HERE = Path(__file__).resolve().parent


def inputs(spec):
    # Explicitly stage only the desktop package inputs. A checkout can also
    # contain local backups, test logs or account-specific helper packages.
    files = [spec['source_path'](HERE.parent,name) for name in spec['FILES']]
    files += [HERE/name for name in (
        'build.py', 'licenses.py', 'launcher.c', 'account-lights.c', 'account.policy', 'rogcc',
        spec['PROFILE'], spec['PROFILE'] + '.desktop', 'preinst', 'postinst', 'prerm',
    )]
    return {p.relative_to(HERE.parent): spec['read'](p) for p in files}


def build(folder, sources, mtime, mask, timezone, default_epoch):
    for name, data in sources.items():
        path = folder/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    for path in (folder, *folder.rglob('*')):
        os.utime(path, (mtime, mtime))

    output = folder/'desktop.deb'
    env = dict(PATH='/usr/bin:/bin', LANG='C.UTF-8', TZ=timezone, HOME=str(folder))
    if 'SOURCE_DATE_EPOCH' in os.environ:
        env['SOURCE_DATE_EPOCH'] = os.environ['SOURCE_DATE_EPOCH']
    subprocess.run(['/usr/bin/python3', '-IB', 'packaging/build.py', output],
                   cwd=folder, env=env, umask=mask, check=True, stdout=subprocess.DEVNULL)

    # Also detect a missing timestamp override when builds finish in one second.
    expected = int(env.get('SOURCE_DATE_EPOCH', default_epoch))
    for part in ('--ctrl-tarfile', '--fsys-tarfile'):
        data = subprocess.check_output(['/usr/bin/dpkg-deb', part, output])
        with tarfile.open(fileobj=io.BytesIO(data), mode='r:') as archive:
            for member in archive:
                if member.mtime != expected:
                    raise SystemExit(f'Unexpected mtime in {part} for {member.name}: {member.mtime}')
    return output.read_bytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compare', type=Path, metavar='FILE.deb',
                        help='also compare with an existing DEB built using the same SOURCE_DATE_EPOCH')
    args = parser.parse_args()
    if os.geteuid() == 0 or os.getuid() != os.geteuid():
        parser.error('Run as a regular user.')
    spec = runpy.run_path(str(HERE/'build.py'))
    sources = inputs(spec)
    with tempfile.TemporaryDirectory(prefix='rogcc-repro-') as tmp:
        root = Path(tmp)
        first = build(root/'a', sources, 946684800, 0o022, 'UTC', spec['DEFAULT_EPOCH'])
        second = build(root/'第二次 build'/'source', sources, 1893456000, 0o077, 'JST-9',
                       spec['DEFAULT_EPOCH'])
        if first != second:
            raise SystemExit('The two builds differ.')
        if args.compare and first != spec['read'](args.compare):
            raise SystemExit(f'The supplied package differs from both builds: {args.compare}')
    print('PASS: identical desktop DEBs with different paths, mtimes, umasks and time zones.')
    print('SHA256', hashlib.sha256(first).hexdigest())


if __name__ == '__main__':
    main()
