"""Run the source preflight on synthetic repositories, even from a source ZIP."""
from contextlib import chdir
from hashlib import sha256
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1]/'tools/check_public.py'
# Assemble inert fixtures so scanning this test does not trigger its own checks.
MARKER = 'fixtureNeverPrinted'
TOKEN = 'gh' + 'p_' + MARKER * 2
EMAIL = MARKER + '@' + 'mail.local'
HOME = '/' + 'home' + '/' + MARKER
KEY = '-' * 5 + 'BEGIN OPENSSH PRIVATE KEY' + '-' * 5


class PublicFiles(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.env = dict(PATH='/usr/bin:/bin', HOME=str(self.root), LANG='C.UTF-8',
                        GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1',
                        GIT_AUTHOR_NAME='Tester', GIT_COMMITTER_NAME='Tester',
                        GIT_AUTHOR_EMAIL='test@example.invalid', GIT_COMMITTER_EMAIL='test@example.invalid')

    def run_command(self, *args, expected=0, **env):
        result = subprocess.run(args, cwd=self.root, env=self.env | env,
                                capture_output=True, text=True, timeout=15)
        if result.returncode != expected:
            self.fail(f'Expected exit {expected}, got {result.returncode}.')
        return result.stdout + result.stderr

    def git(self, *args, **env):
        return self.run_command('/usr/bin/git', *args, **env).strip()

    def scan(self, *args, expected=0):
        report = self.run_command('/usr/bin/python3', '-IB', SCRIPT, *args, expected=expected)
        if any(secret in report for secret in (MARKER, KEY, str(self.root))):
            self.fail('Preflight disclosed a fixture value or an absolute path.')
        return report

    def init(self):
        self.git('init', '-q', '-b', 'main')
        (self.root/'note.md').write_text('fixture@example.org\nunit@users.noreply.github.com\n')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'first')

    def test_support_bundle(self):
        for name in ('guest.qcow2','.netrc','.npmrc','.bash_history'):
            (self.root/name).write_text('fixture')
        recovery='-'.join(['012345']*8)
        mac=':'.join(['ab']*6)
        (self.root/'diagnostic.md').write_text(recovery+'\n'+mac)
        report=self.scan('--tree','.',expected=1)
        for name in ('guest.qcow2','.netrc','.npmrc','.bash_history'):
            self.assertIn('private-file tree '+name,report)
        self.assertIn('recovery-key tree diagnostic.md:1',report)
        self.assertIn('hardware-address tree diagnostic.md:2',report)
        self.assertNotIn(recovery,report)
        self.assertNotIn(mac,report)

    def test_export(self):
        (self.root/'readme.md').write_text('simple documentation')
        self.scan(expected=2)
        self.scan('--tree', '.')
        for name in ('presets.json', 'startup.json', 'power.json', 'rog-lighting-access.deb',
                     'G835LW.341', 'trace.log', 'bios.cap', 'trace.log.1', '.env.local'):
            (self.root/name).write_text(MARKER)
        (self.root/'text.md').write_text('heading\n' + HOME + '\n' + TOKEN + '\n' + KEY + '\n' + EMAIL)
        (self.root/'config').write_text('{"format":"rog-lighting.' + 'settings"}')
        (self.root/'notes').write_text('API_KEY=' + MARKER)
        (self.root/'binary').write_bytes(b'\x00')
        (self.root/'key-link').symlink_to('missing')
        (self.root/TOKEN).write_text('contents')
        report = self.scan('--tree', '.', expected=1)
        for finding in ('private-file tree presets.json', 'private-file tree rog-lighting-access.deb',
                        'private-file tree G835LW.341', 'private-file tree trace.log',
                        'home-path tree text.md:2', 'token tree text.md:3', 'private-key tree text.md:4',
                        'email tree text.md:5', 'private-path tree <redacted-path>',
                        'binary tree binary', 'non-regular tree key-link', 'settings tree config',
                        'credential tree notes:1'):
            self.assertIn(finding, report)

    def test_history_and_metadata(self):
        self.init()
        self.scan()
        # HEAD is clean. One finding is reachable only through a tag, others
        # only through a side branch whose latest file contents are also clean.
        self.git('switch', '-q', '-c', 'side')
        (self.root/'note.md').write_text(TOKEN)
        self.git('commit', '-q', '-am', HOME, GIT_AUTHOR_EMAIL=EMAIL)
        bad = self.git('rev-parse', 'HEAD')[:12]
        self.git('restore', '--source=main', 'note.md')
        self.git('commit', '-q', '-am', 'remove fixture')
        self.git('switch', '-q', 'main')
        self.git('switch', '-q', '--detach')
        # Same blob as a safe path. Only its filename identifies it as private.
        self.git('mv', 'note.md', 'power.json')
        self.git('commit', '-q', '-m', 'renamed')
        self.git('tag', '-a', 'saved', '-m', TOKEN)
        self.git('switch', '-q', 'main')
        before = self.git('show-ref')
        report = self.scan(expected=1)
        for finding in (f'token {bad} note.md:1', f'email {bad} <commit>',
                        f'home-path {bad} <commit>', ' <tag>:', ' power.json'):
            self.assertIn(finding, report)
        self.assertEqual(before, self.git('show-ref'))
        self.scan('--tree', '.')

    def test_reviewed_screenshots(self):
        self.init()
        check = runpy.run_path(str(SCRIPT))
        name = 'docs/images/fixture.png'
        path = self.root/name
        path.parent.mkdir(parents=True)
        # Synthetic binary blobs stand in for two reviewed versions.
        images = [b'\x89PNG\r\n\x1a\n' + version for version in (b'first', b'second')]
        check['SCREENSHOTS'][name] = {sha256(data).hexdigest() for data in images}

        def verify(expected):
            for mode in ('tree', 'history'):
                scan = check['Scan']()
                with chdir(self.root):
                    if mode == 'tree':
                        scan.tree(self.root)
                    else:
                        scan.history()
                self.assertEqual({(kind, file) for kind, file, _, _ in scan.findings},
                                 {('binary', file) for file in expected}, mode)

        for data in images:
            path.write_bytes(data)
            self.git('add', name)
            self.git('commit', '-qm', 'reviewed image')
            verify(set())

        invalid = {name: images[1] + b'extra',
                   'docs/images/renamed.png': images[0],
                   'elsewhere.png': images[1],
                   'docs/images/unknown.png': b'not a screenshot'}
        for file, data in invalid.items():
            (self.root/file).write_bytes(data)
        self.git('add', '.')
        self.git('commit', '-qm', 'unreviewed files')
        verify(set(invalid))


if __name__ == '__main__':
    unittest.main()
