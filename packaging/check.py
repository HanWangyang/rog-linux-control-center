"""Offline check. Extract a local .deb into a disposable working directory.
The AppArmor parser is only called with -Q -K. The hook tests replace it with echo.
"""
from hashlib import sha256
import os
import re
import runpy
from pathlib import Path
import subprocess
import sys
import tempfile
from xml.etree import ElementTree

if len(sys.argv)!=3 or os.geteuid()==0 or not __debug__:
    raise SystemExit('Usage as ordinary user: python3 -I -B check.py local.deb scratch_directory')

pkg = Path(sys.argv[1]).resolve()
scratch = Path(sys.argv[2]).resolve()


def run(*args, success=True, **kwargs):
    result=subprocess.run(args, capture_output=True,text=True,**kwargs)
    if (result.returncode==0) != success:
        raise RuntimeError((result.returncode,result.stderr,result.stdout))
    return result.stdout


with tempfile.TemporaryDirectory(dir=scratch) as temp:
    root = Path(temp)/'root'
    run('dpkg-deb','--raw-extract',pkg,root)
    app = root/'opt/rog-lighting'
    launch = app/'roglighting'
    cli = root/'usr/bin/rogcc'
    profile = root/'etc/apparmor.d/local.rog.Lighting'
    policy = root/'usr/share/polkit-1/actions/local.rog.lighting.account.policy'
    rules = root/'usr/share/polkit-1/rules.d'
    helpers = [app/(name+'-lights') for name in ('account','automatic','forget','cleanup')]
    menu = root/'usr/share/applications/local.rog.Lighting.desktop'
    icon = root/'usr/share/icons/hicolor/scalable/apps/local.rog.Lighting.svg'
    doc = root/'usr/share/doc/rog-linux-control-center/copyright'
    meta = root/'DEBIAN'
    tray_asset = 'tray-' + sha256(icon.read_bytes()).hexdigest()[:16] + '.svg'
    assert run('dpkg-deb','--field',pkg,'Package').strip()=='rog-linux-control-center'
    assert run('dpkg-deb','--field',pkg,'Provides').strip()=='local-rog-lighting'
    assert run('dpkg-deb','--field',pkg,'Replaces').strip()=='local-rog-lighting (<< 1.19.0)'
    version=run('dpkg-deb','--field',pkg,'Version').strip()
    run('dpkg','--compare-versions',version,'ge','1.19.0')
    deps=run('dpkg-deb','--field',pkg,'Depends').strip().split(', ')
    assert {'gir1.2-gtk-4.0','gir1.2-webkit-6.0','python3-pil','librsvg2-common','fonts-noto-cjk','fonts-dejavu-core','pkexec','libx11-6'} <= set(deps)
    assert 'polkitd' in run('dpkg-deb','--field',pkg,'Pre-Depends').strip().split(', ')
    for row in run('dpkg-deb','--contents',pkg).splitlines():
        assert row.split()[1]=='root/root' and row.split()[0] in ('drwxr-xr-x','-rwxr-xr-x','-rw-r--r--')
    assert {str(p.relative_to(root)) for p in root.rglob('*') if p.is_file()} == {
        'usr/bin/rogcc','etc/apparmor.d/local.rog.Lighting','DEBIAN/preinst','DEBIAN/prerm','DEBIAN/postinst','DEBIAN/control',
        str(menu.relative_to(root)),str(icon.relative_to(root)),str(policy.relative_to(root)),
        *(str(p.relative_to(root)) for p in helpers),
        *('opt/rog-lighting/'+n for n in 'roglighting SHA256SUMS app.py app_icon.py backup.py backup_window.py settings.js engine.py resident.py access.py startup.py tray.py dials.py dials.js gravity.py gravity.js pixel-font.js PIXEL-FONTS-OFL.txt bands.js firmware.js bridge.py effects.py session.py rog-lights.py power.js power.css power.py guide.js queue.js ui.js style.css index.html taiwan.js locale.js deck.js art.js rog.svg lid-logo.svg pixels.js pixels.css scenes.py scenes.js signage.py signage.js live.py LIVE.md studio.js studio.css MPL-2.0.txt THIRD_PARTY.md LICENSE COPYRIGHT.md REUSE.toml'.split()),
        'opt/rog-lighting/'+tray_asset, str(doc.relative_to(root))}
    run('desktop-file-validate',menu)
    assert re.findall(r'^Exec=(.*)$',menu.read_text(),re.MULTILINE)==['/usr/bin/rogcc']
    assert cli.stat().st_mode & 0o7777 == 0o755
    assert cli.read_text() == '#!/bin/sh\nexec /opt/rog-lighting/roglighting "$@"\n'
    assert 'Name=ROG 控制中心\n' in menu.read_text() and 'Name[en]=ROG Linux Control Center\n' in menu.read_text()
    assert 'Actions=' not in menu.read_text() and '[Desktop Action' not in menu.read_text()
    assert b'--preview\0' in launch.read_bytes()
    assert 'Icon=local.rog.Lighting' in menu.read_text() and icon.read_bytes()==(app/'rog.svg').read_bytes()
    assert (app/tray_asset).read_bytes()==icon.read_bytes() and tray_asset in (meta/'preinst').read_text()
    lid=(app/'lid-logo.svg').read_bytes()
    repo=Path(__file__).resolve().parents[1]
    source_dir=repo/'src'
    source_path=runpy.run_path(str(repo/'packaging/licenses.py'))['source_path']
    assert lid==(source_dir/'lid-logo.svg').read_bytes() and lid!=icon.read_bytes()
    assert icon.read_bytes()==(source_dir/'rog.svg').read_bytes()
    # Keep the device emblem separate from the desktop, title and tray icons.
    for file in ('index.html','tray.py','startup.py'):
        text=(app/file).read_text()
        assert 'rog.svg' in text and 'lid-logo.svg' not in text, file
    # Only the hardware diagram may reference the lid mark in the installed app.
    uses = set()
    for file in app.iterdir():
        if file.suffix not in {'.html', '.css', '.js', '.py'}:
            continue
        text = file.read_text()
        assert 'icon_lid' not in text and 'icon-lid' not in text, file
        if 'lid-logo.svg' in text:
            uses.add(file.name)
    assert uses == {'art.js'}, uses
    assert b'SPDX-License-Identifier: MPL-2.0' in lid
    assert b'MPL-2.0.txt' in lid
    for name in ('MPL-2.0.txt','PIXEL-FONTS-OFL.txt','THIRD_PARTY.md','LICENSE','COPYRIGHT.md','REUSE.toml'):
        source=source_path(repo,name)
        assert (app/name).read_bytes()==source.read_bytes()
    assert doc.read_bytes()==(app/'COPYRIGHT.md').read_bytes()
    assets=re.findall(r'(?:href|src)="([^"]+)"',(app/'index.html').read_text())
    assert assets and all(Path(name).name==name and (app/name).is_file() for name in assets)
    manifest=app/'SHA256SUMS'
    current=manifest.read_text()
    covered=[row.split('  ',1)[1] for row in current.splitlines()]
    expected=[p for p in root.rglob('*') if p.is_file() and p.parent!=meta and p!=manifest]
    assert sorted(covered)==sorted(str(p.relative_to(root)) for p in expected)
    run('sha256sum','-c','--strict','opt/rog-lighting/SHA256SUMS',cwd=root)
    run('/usr/sbin/apparmor_parser','-Q','-K',profile)
    assert run('/usr/sbin/apparmor_parser','-Q','-K','-N',profile).strip()=='local.rog.Lighting'
    assert launch.read_bytes().startswith(b'\x7fELF') and b'/opt/rog-lighting/app.py\0' in launch.read_bytes()
    assert subprocess.run([launch,'-c','exit()']).returncode==64
    assert subprocess.run([launch,'--not-a-mode']).returncode==64

    # No static rule is distributed. Only the two consent operations may
    # prompt the local active account. Automatic use defaults to denial.
    tree=ElementTree.parse(policy)
    assert tree.getroot().tag=='policyconfig' and len(tree.findall('action'))==3
    for name,permission in [('account','auth_admin'),('automatic','no'),('forget','auth_admin')]:
        node=tree.find(f"action[@id='local.rog.lighting.{name}']")
        assert node is not None and len(node.findall('defaults'))==1
        assert sorted((child.tag,child.text) for child in node.find('defaults'))==[
            ('allow_active',permission),('allow_any','no'),('allow_inactive','no')]
        assert [(a.get('key'),a.text) for a in node.findall('annotate')]==[
            ('org.freedesktop.policykit.exec.path',f'/opt/rog-lighting/{name}-lights')]
    assert len({p.read_bytes() for p in helpers})==4
    for helper in helpers:
        assert helper.stat().st_mode & 0o7777 == 0o755
        assert helper.read_bytes().startswith(b'\x7fELF')
        elf=run('/usr/bin/readelf','-W','-h','-l','-d',helper,env={'LC_ALL':'C'})
        assert re.search(r'Type:\s+DYN',elf) and 'GNU_RELRO' in elf and 'BIND_NOW' in elf
        assert not re.search(r'GNU_STACK[^\n]*RWE',elf)
        run(helper,success=False,env={})
        run(helper,'unexpected',success=False,env={'PKEXEC_UID':str(os.getuid())})

    # Mirror filesystem checks using the current user and a mock profile inventory.
    # polkitd provides the rules directory. This package must never ship a grant.
    rules.mkdir()
    rules.chmod(0o755)
    legacy=rules/'48-local.rog.lighting.hardware.rules'
    legacy.write_text('separate package')
    inventory=root/'profiles'
    inventory.write_text('')
    def hook(name, action, success=True):
        body=(meta/name).read_text()
        body=body.replace('dpkg-query -S /opt/rog-lighting/SHA256SUMS', 'cat "$scope/owner"')
        body=re.sub(r'dpkg-query -W .* local-rog-lighting', 'cat "$scope/status"', body)
        assert 'dpkg-query' not in body
        body=body.replace('/usr/sbin/apparmor_parser','echo parser-stub')
        body=body.replace('/sys/kernel/security/apparmor/profiles','"$scope/profiles"')
        body=body.replace('app=/opt/','app="$scope"/opt/').replace('profile=/etc/','profile="$scope"/etc/')
        body=body.replace('cleanup=/opt/','cleanup="$scope"/opt/')
        body=body.replace('for path in /opt /opt/','for path in "$scope"/opt "$scope"/opt/')
        body=body.replace('\n"$cleanup"\n','\necho cleanup-stub "$cleanup"\n')
        body=body.replace('"/$f"', '"$scope/$f"')
        body=body.replace('trusted_dir /','trusted_dir "$scope"/').replace('cd / &&','cd "$scope" &&')
        body=body.replace(' -r /etc/', ' -r "$scope"/etc/')
        body=body.replace('-uid 0 ',f'-uid {os.getuid()} ').replace(' = 0 ]',f' = {os.getuid()} ]')
        assert '/usr/sbin/apparmor_parser' not in body
        assert name!='prerm' or 'echo cleanup-stub "$cleanup"' in body
        return run('/bin/sh','-c',body,name,action,env=dict(scope=str(root)),success=success)

    hook('preinst','install',False)
    hook('preinst','upgrade')
    # Simulate a renamed package, including an unmanaged CLI collision.
    (root/'status').write_text('install ok installed 1.18.0')
    (root/'owner').write_text('foreign: /opt/rog-lighting/SHA256SUMS')
    hook('preinst','install',False)
    (root/'owner').write_text('local-rog-lighting: /opt/rog-lighting/SHA256SUMS')
    manifest.write_text(''.join(row for row in current.splitlines(True) if '  usr/bin/rogcc' not in row))
    hook('preinst','install',False)
    cli.rename(root/'rogcc')
    hook('preinst','install')
    for status in ('install ok installed 1.19.0', 'install ok unpacked 1.18.0'):
        (root/'status').write_text(status)
        hook('preinst','install',False)
    (root/'owner').unlink()
    (root/'rogcc').rename(cli)
    manifest.write_text(current)
    # Upgrade from a version with neither the account helpers nor the policy.
    # Earlier versions also lacked the icon and the menu. New paths must be free.
    for additions in ([doc],[*helpers,policy],[*helpers,policy,menu,icon]):
        names={str(p.relative_to(root)) for p in additions}
        manifest.write_text(''.join(row for row in current.splitlines(True) if row.rstrip().split('  ',1)[1] not in names))
        for p in additions:
            p.rename(root/p.name)
        hook('preinst','upgrade')
        for p in additions:
            p.write_text('not owned by this package')
            hook('preinst','upgrade',False)
            p.unlink()
        for p in additions:
            (root/p.name).rename(p)
        manifest.write_text(current)
    rules.chmod(0o777)
    hook('preinst','upgrade',False)
    rules.chmod(0o755)
    policy.chmod(0o666)
    hook('preinst','upgrade',False)
    policy.chmod(0o644)
    assert hook('postinst','configure').strip()==f'parser-stub -K -r {profile}'
    cleanup=app/'cleanup-lights'
    assert hook('prerm','remove').strip()==f'cleanup-stub {cleanup}'
    inventory.write_text('local.rog.Lighting (unconfined)\n')
    assert not hook('prerm','upgrade')
    assert hook('prerm','remove').splitlines()==[f'cleanup-stub {cleanup}',f'parser-stub -K -R {profile}']
    backup=root/'cleaner'
    cleanup.rename(backup)
    cleanup.symlink_to(backup)
    hook('prerm','remove',False)
    cleanup.unlink()
    cleanup.write_text('changed')
    cleanup.chmod(0o755)
    hook('prerm','remove',False)
    backup.replace(cleanup)
    profile.write_text('changed')
    hook('preinst','upgrade',False)
    hook('prerm','remove',False)
    app.rename(root/'backup')
    hook('preinst','install',False)
    profile.unlink()
    cli.unlink()
    doc.unlink()
    menu.unlink()
    icon.unlink()
    policy.unlink()
    hook('preinst','install',False)
    inventory.write_text('')
    hook('preinst','install')
    for path in (menu,icon,policy,cli,doc):
        path.write_text('other app')
        hook('preinst','install',False)
        path.unlink()
    # Reinstall on a minimal system where remove also dropped /opt.
    app.parent.rmdir()
    hook('preinst','install')
    app.parent.symlink_to(root/'missing')
    hook('preinst','install',False)
    app.parent.unlink()
    app.parent.symlink_to(root/'usr')
    hook('preinst','install',False)
    app.parent.unlink()
    app.parent.mkdir()
    app.parent.chmod(0o777)
    hook('preinst','install',False)
    app.parent.chmod(0o755)
    app.symlink_to(root/'missing')
    hook('preinst','install',False)
    assert legacy.read_text()=='separate package'
    print('PASS: package and manifest, hardened launchers, opt-in polkit actions, upgrade conflicts, simulated removal and legacy rule preservation.')
