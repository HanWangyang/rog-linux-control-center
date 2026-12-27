#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-only
"""Build and verify a private candidate from a clean local commit. Never publish."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
NAME = 'rog-linux-control-center'


def run(*args, cwd=ROOT, capture=False):
    return subprocess.run(args, cwd=cwd, check=True, stdout=subprocess.PIPE if capture else None).stdout


def git(*args):
    return run('/usr/bin/git', *args, capture=True)


def check(condition, message):
    if not condition:
        raise SystemExit(message)


def export(archive, directory, commit):
    git('archive', '--format=zip', '--prefix='+NAME+'/', '--output='+str(archive), commit)
    source = directory/NAME
    tracked = {}
    for entry in git('ls-tree', '-rz', commit).rstrip(b'\0').split(b'\0'):
        meta, name = entry.split(b'\t', 1)
        mode, kind, oid = meta.split()
        check(kind == b'blob' and mode in (b'100644', b'100755'), 'Unhandled source entry.')
        path = name.decode()
        check(not Path(path).is_absolute() and '..' not in Path(path).parts, 'Invalid source path.')
        tracked[path] = (mode, oid)
    with ZipFile(archive) as z:
        files = [item.filename for item in z.infolist() if not item.is_dir()]
        check(sorted(files) == sorted(NAME+'/'+path for path in tracked), 'Unexpected ZIP members.')
        for path, (mode, oid) in tracked.items():
            data = z.read(NAME+'/'+path)
            check(data == git('cat-file', 'blob', oid), 'ZIP and Git contents differ.')
            target = source/path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            target.chmod(int(mode, 8) & 0o777)
    print(f'Checked {len(tracked)} source files at {commit}.', flush=True)
    return source


def check_downloads(source, version):
    """Reject mixed release tags and stale installation commands before packaging."""
    base = 'https://github.com/HanWangyang/rog-linux-control-center/releases/'
    deb = f'{NAME}-{version}.deb'
    archive = f'{NAME}-{version}.zip'
    pages = ('README.md', 'docs/README.en.md', 'docs/INSTALL.zh-CN.md', 'docs/INSTALL.md')
    tag = None
    for page in pages:
        text = (source/page).read_text()
        links = re.findall(re.escape(base)+r'([^\s)"<>]+)', text)
        if tag is None:
            tag = next((path[4:] for path in links if path.startswith('tag/')), '')
            check(re.fullmatch('v'+re.escape(version)+r'(?:-[a-zA-Z0-9.-]+)?', tag),
                  'Release tag does not match the package version.')
        prefix = f'download/{tag}/'
        required = {'tag/'+tag, prefix+deb, prefix+archive}
        if 'INSTALL' in page:
            required.add(prefix+'SHA256SUMS')
            check('--branch '+tag+' ' in text, 'Source checkout version mismatch in '+page)
        check(required <= set(links) <= required | {prefix+'SHA256SUMS'},
              'Missing or stale release link in '+page)
        commands = re.findall(r'^sudo apt install \./(\S+\.deb)$', text, re.M)
        check(commands == [deb], 'Installation command mismatch in '+page)
    check(version in (source/'docs/badges/release.svg').read_text(), 'Stale version badge.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='new local directory outside the repository')
    parser.add_argument('-j', '--jobs', type=int, default=1)
    parser.add_argument('--previous', type=Path, help='optional original 1.18.0 DEB for the rename test')
    parser.add_argument('--upgrade-from', type=Path, help='earlier DEB with the current package name')
    args=parser.parse_args()
    check(os.getuid()==os.geteuid()!=0 and not sys.flags.optimize, 'Use a regular user without -O.')
    check(args.jobs>0, 'Jobs must be positive.')
    check(not args.output.is_symlink(), 'Output cannot be a link.')
    target=args.output.resolve()
    check(not target.is_relative_to(ROOT) and target.parent.is_dir() and not target.exists(),
          'Choose a new directory outside the repository under an existing parent.')
    check(git('rev-parse','--show-toplevel').decode().strip()==str(ROOT), 'Run from a Git checkout.')
    check(not git('status','--porcelain','--untracked-files=normal'), 'Commit or set aside pending changes first.')
    commit=git('rev-parse','HEAD').decode().strip()
    py=('/usr/bin/python3','-IBu')
    run(*py,'tools/check_public.py')
    with tempfile.TemporaryDirectory(dir=target.parent, prefix='.rogcc-') as work:
        folder=Path(work)
        result=folder/'artifacts'
        result.mkdir(mode=0o700)
        archive=result/(NAME+'.zip')
        source=export(archive,folder,commit)
        def verify(*args):
            run(*py,*args,cwd=source)
        verify('tools/check_public.py','--tree','.')
        verify('packaging/licenses.py')
        verify('tools/test.py','-j',str(args.jobs))
        package=result/(NAME+'.deb')
        verify('packaging/build.py',package)
        verify('packaging/check.py',package,folder)
        upgrade = ['--upgrade-from', args.upgrade_from.resolve(strict=True)] if args.upgrade_from else []
        verify('packaging/check_lifecycle.py',package,*upgrade)
        version=run('dpkg-deb','-f',package,'Version',capture=True).decode().strip()
        check(re.fullmatch(r'\d+\.\d+\.\d+',version), 'Unexpected version.')
        for file in ('README.md','docs/README.en.md','docs/GUIDE.md','docs/INSTALL.md',
                     'docs/INSTALL.zh-CN.md','src/index.html','src/locale.js','CHANGELOG.md','packaging/README.md'):
            check(version in (source/file).read_text(), 'Version mismatch in '+file)
        check_downloads(source,version)
        verify('packaging/check_reproducible.py','--compare',package)
        if args.previous:
            verify('packaging/check_rename.py',args.previous.resolve(strict=True),package)
        artifacts=[]
        for src in (archive,package):
            path=src.rename(result/(NAME+'-'+version+src.suffix))
            artifacts.append(hashlib.sha256(path.read_bytes()).hexdigest()+'  '+path.name+'\n')
        (result/'SHA256SUMS').write_text(''.join(artifacts))
        run('sha256sum','--strict','-c','SHA256SUMS',cwd=result)
        check(commit==git('rev-parse','HEAD').decode().strip(), 'HEAD changed, run again.')
        check(not target.exists() and not target.is_symlink(), 'Output path appeared during the build.')
        result.rename(target)
    print('LOCAL ONLY. Review the distribution terms and hardware checklist in docs/RELEASE.md before sharing.')


if __name__=='__main__':
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode or 1)
