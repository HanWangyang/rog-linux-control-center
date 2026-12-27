#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-only
"""Assemble the local amd64 package offline, with no privileged commands."""
import hashlib
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
APP = ROOT / 'src'
licenses = runpy.run_path(str(HERE/'licenses.py'))
source_path = licenses['source_path']
# The source archive also builds without a Git checkout (2026-01-01 UTC).
DEFAULT_EPOCH = 1767225600
FILES = ('app.py', 'app_icon.py', 'backup.py', 'backup_window.py', 'settings.js', 'engine.py', 'resident.py', 'access.py', 'startup.py', 'tray.py', 'dials.py', 'dials.js', 'gravity.py', 'gravity.js', 'pixel-font.js', 'PIXEL-FONTS-OFL.txt', 'bands.js','firmware.js', 'bridge.py', 'rog-lights.py', 'effects.py', 'session.py',
         'power.js', 'power.css', 'power.py', 'guide.js', 'queue.js', 'ui.js', 'style.css', 'index.html', 'taiwan.js','locale.js','deck.js', 'art.js', 'rog.svg','lid-logo.svg',
         'pixels.js', 'pixels.css', 'scenes.py', 'scenes.js', 'signage.py',
         'signage.js', 'studio.js', 'studio.css', 'live.py', 'LIVE.md',
         'MPL-2.0.txt', 'THIRD_PARTY.md', 'LICENSE', 'COPYRIGHT.md', 'REUSE.toml')
PROFILE = 'local.rog.Lighting'
POLICY = 'local.rog.lighting.account.policy'
HELPERS = {'account-lights': (), 'automatic-lights': ('-DAUTOMATIC',),
           'forget-lights': ('-DFORGET',), 'cleanup-lights': ('-DCLEANUP',)}
CONTROL = """Package: rog-linux-control-center
Provides: local-rog-lighting
Replaces: local-rog-lighting (<< 1.19.0)
Version: {version}
Architecture: amd64
Section: utils
Priority: optional
Maintainer: ROG Linux Control Center local build <local@localhost.invalid>
Pre-Depends: apparmor (>= 4.0), polkitd
Depends: tzdata, libc6, libx11-6, python3.12, libpython3.12t64, python3-gi, gir1.2-gtk-4.0, gir1.2-webkit-6.0, pkexec, python3-pil, librsvg2-common, fonts-noto-cjk, fonts-dejavu-core
Description: ROG Linux Control Center for the Strix SCAR 18 G835LW
 Dedicated desktop entry point for the local GTK and WebKitGTK application.
 Optional per-user lighting access requires explicit administrator approval.
 No access is granted by installation alone.
"""


def read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f'Expected a regular source file: {path}')
    return path.read_bytes()


def put(path, data, mode=0o644):
    path.write_bytes(data)
    path.chmod(mode)


def sha(path):
    return hashlib.sha256(read(path)).hexdigest()


def build(output, version):
    if os.geteuid() == 0:
        raise SystemExit('Build the package as a regular user.')
    if not re.fullmatch(r'[0-9]+(?:[.][0-9]+){1,3}', version):
        raise SystemExit('Use a numeric version, for example 1.25.0')
    if output.suffix != '.deb' or output.is_symlink():
        raise SystemExit('Expected a regular .deb output path')
    timestamp = os.environ.get('SOURCE_DATE_EPOCH', str(DEFAULT_EPOCH))
    if not re.fullmatch(r'[0-9]{1,10}', timestamp) or int(timestamp) > 0o77777777777:
        raise SystemExit('SOURCE_DATE_EPOCH must be a non-negative Unix timestamp that fits a tar header.')
    epoch = int(timestamp)
    if subprocess.check_output(['/usr/bin/dpkg', '--print-architecture']).strip() != b'amd64':
        raise SystemExit('Only amd64 is supported.')
    source = {name: read(source_path(ROOT,name)) for name in FILES}
    licenses['validate'](source)
    tray_asset = runpy.run_path(str(APP/'app_icon.py'))['tray_filename'](source['rog.svg'])
    source[tray_asset] = source['rog.svg']
    for name, body in source.items():
        if name.endswith('.py'):
            compile(body, name, 'exec')
    os.umask(0o022)
    with tempfile.TemporaryDirectory(prefix='.rog-build-', dir=output.parent) as tmp:
        stage = Path(tmp)/'package'
        binary = stage/'opt'/'rog-lighting'
        meta = stage/'DEBIAN'
        policy = stage/'etc'/'apparmor.d'/PROFILE
        actions = stage/'usr/share/polkit-1/actions'/POLICY
        menu = stage/'usr/share/applications'/(PROFILE+'.desktop')
        icon = stage/'usr/share/icons/hicolor/scalable/apps'/(PROFILE+'.svg')
        cli = stage/'usr/bin/rogcc'
        copyright = stage/'usr/share/doc/rog-linux-control-center/copyright'
        for directory in (binary, meta, copyright.parent, cli.parent, policy.parent, actions.parent, menu.parent, icon.parent):
            directory.mkdir(parents=True)
        for name, body in source.items():
            put(binary/name, body)
        put(copyright, source['COPYRIGHT.md'])
        put(policy, read(HERE/PROFILE))
        # Keep the single, existing AppArmor entry point for the WebKit sandbox.
        put(cli, read(HERE/'rogcc'), 0o755)
        put(actions, read(HERE/'account.policy'))
        put(menu, read(HERE/menu.name))
        put(icon, source['rog.svg'])
        env = dict(PATH='/usr/bin:/bin', LANG='C.UTF-8', TMPDIR=tmp,
                   TZ='UTC', SOURCE_DATE_EPOCH=str(epoch))
        def compile_binary(name, body, flags=(), libs=()):
            path = binary/name
            subprocess.run(['/usr/bin/gcc',*flags,'-std=gnu17','-O2','-fPIE','-pie',
                            '-fstack-protector-strong','-D_FORTIFY_SOURCE=3',
                            '-Wl,-z,relro,-z,now','-Wall','-Wextra','-Werror',
                            '-x','c','-',*libs,'-o',str(path)],
                           env=env, input=body, check=True)
            path.chmod(0o755)
        compile_binary('roglighting',read(HERE/'launcher.c'),['-I/usr/include/python3.12'],['-lpython3.12'])
        helper = read(HERE/'account-lights.c')
        for name, flags in HELPERS.items():
            compile_binary(name,helper,flags)
        subprocess.run(['/usr/sbin/apparmor_parser','-K','-Q',str(policy)],env=env,check=True)
        manifest = ''.join(f'{sha(p)}  {p.relative_to(stage)}\n'
                           for p in [policy, actions, cli, menu, icon, copyright, *sorted(binary.iterdir())])
        put(binary/'SHA256SUMS', manifest.encode())
        put(meta/'control', CONTROL.format(version=version).encode())
        for name in ('preinst','postinst','prerm'):
            body = read(HERE/name).decode().replace('@PROFILE_HASH@',sha(policy))
            body = body.replace('@PAYLOAD@',' '.join((*source, *HELPERS)))
            body = body.replace('@CLEANUP_HASH@',sha(binary/'cleanup-lights'))
            subprocess.run(['/bin/sh','-n'],input=body.encode(),env=env,check=True)
            put(meta/name,body.encode(),0o755)
        # dpkg-deb clamps newer mtimes only. Give every member the same time
        # even when the build machine's clock is behind the chosen epoch.
        for member in (stage, *stage.rglob('*')):
            os.utime(member, (epoch, epoch))
        pkg = Path(tmp)/'output.deb'
        subprocess.run(['/usr/bin/dpkg-deb','--root-owner-group','--threads-max=1',
                        '-Zzstd','-z19','--build',str(stage),str(pkg)],
                       env=env, check=True)
        os.replace(pkg,output)
    print(f'{sha(output)}  {output}')


if __name__ == '__main__':
    if len(sys.argv) not in (2,3):
        raise SystemExit('Usage: /usr/bin/python3 -I -B build.py app.deb [1.25.0]')
    build(Path(sys.argv[1]).absolute(),sys.argv[2] if len(sys.argv)==3 else '1.25.0')
