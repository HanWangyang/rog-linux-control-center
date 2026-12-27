#!/usr/bin/python3
"""Offline preflight for a public source release.

By default inspect commits reachable from HEAD, local branches and tags, including
deleted files and commit/tag messages. Use --tree for an exported source folder.
Uncommitted files, reflogs, remotes and unreachable Git objects are out of scope
in history mode. These heuristics cannot certify that all private data is absent.
Exit 0 for a clean scan, 1 for findings and 2 for an incomplete scan.
"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import sys


MAX_BYTES = 8 * 1024 * 1024
# Review each screenshot and its metadata before recording the exact path and
# SHA-256. Keep earlier digests for the same path to verify published history.
SCREENSHOTS = {
    'docs/images/aurora.gif': {'5686aad5dc9d85b4fc1c3146cf05a1facc2e3f07ccec20c9f8ad8ce01a902547'},
    'docs/images/breath.gif': {'d01e8eb276d7b69dfd17e6762ebcbb6ec14a75d5e2a5cbc9cb3c71ae9303d9ff'},
    'docs/images/comet.gif': {'acabf51335cf41bfa835384ae3bb8568dabb557dcff4341295562444f51af3cd'},
    'docs/images/cycle.gif': {'738fa95f2723638c3b2933cce0ac00a208333b5b7ea41ce41cfe21c631a89894'},
    'docs/images/lighting.gif': {'d8fdb1350b7056cb0ba0674c332620a711628339699ac6f4bf418d57de891808'},
    'docs/images/matrix-sand.gif': {'dfad7607da60ba4eef3e74e557168804c8eeb8061fa170dccd4cffff9ae60cc5'},
    'docs/images/presets.gif': {'bbdb8516104915cde2145daf0dd945b5f1e168312929306ecb06fd3917cffd70'},
    'docs/images/ripple.gif': {'14caad4bc5b81a2ca0ee0a48863226186d860b21487482c347bdf364589bd846'},
    'docs/images/stars.gif': {
        '237e2bdc6d759ab0c98579f3529925595365c803506bba053fc82dbc37fee283',
        '55215012adb30c779566546f36c671cd21f8856a0b2720594d03b91a91880dbb',
    },
    'docs/images/sweep.gif': {'27073dfb9f740126f82afe490e9221289913be3394186a16a27a7449ebfadf72'},
    'docs/images/vortex.gif': {
        '1be0dfbf28c2f34c99a806b279a8358eaca516d3bdedb6b95e7f92f20a9c5730',
        'db58ae8275934d821a96dca17f1121512f7fdea6cb8899152c15420b69af6c18',
    },
    'docs/images/wings.gif': {
        '6bd79b375cc102dc24336ee2b77eedf3e113aa87bdcd30104acfd0fd7a210134',
        '793f952ff20bb991daca7bc3a487818b6b9d8e8942ad587bdd7c3e7f1d8ab2ff',
    },
    'docs/images/matrix-en.png': {'14d46856ad9a74d1c725f5c563bff51603f18c1426e5bb1fe8c761e66e18500b'},
    'docs/images/matrix-zh.png': {'1eddf6a62e2d21121144ac1d3434f4d3bced89229f30e7a28179f32895f1cb75'},
    'docs/images/power-en.png': {'84ca001889c8f4df330127a90e54758de0ce300139ada4e9b62e6c5765419adb'},
    'docs/images/power-zh.png': {'e936c86275bc78fcf81e81b2c0d598ba1daf0b5b784af567a8971ab685c2f584'},
    'docs/images/preset-en.png': {'9c5bce9b94849dfca803ea7e604f59f2cff2e323412ea54c23a1fd4729d9243c'},
    'docs/images/preset-zh.png': {'83a12a20359b55b9048d86bba6f80d48474c17032e66d8462216a9120edbae6a'},
    'docs/images/rgb-en.png': {'d4afe8d32dce32480aa0240ae7a36509d9122c24226dd2eb48605b93ff443db1'},
    'docs/images/rgb-zh.png': {'4ff1c59b0b89a9725764ef839048b44c694cc3a5b39938241442913ad79aa3c5'},
}
# These exact upstream copyright notices include their authors' email addresses.
OFL = {
    '54577ea3e90abe34e1149e1defd277461e6dacd56169933e55e2021a4d353230',  # PIXEL-FONTS-OFL.txt
    '9920c7867adb0e30164f5825b2081f1ad77457b75cce416ff58081429bcae6cf',  # pixel-font.js
}
PRIVATE_FILE = re.compile(
    r'(?:^|/)(?:\.env(?:\..*)?|\.ssh|\.gnupg|\.config|\.netrc|\.npmrc|\.aws|\.bash_history|backups?|logs?|damaged-[^/]+|'
    r'id_(?:ed25519|rsa|dsa|ecdsa)(?:\.pub)?|49-local\.rog\.lighting\.account-\d+\.rules|'
    r'(?:power|presets|startup|previous-settings|installed|credentials|secrets?|rog-(?:lighting|linux-control-center)-[^/]+)\.json)(?:/|$)|'
    r'\.(?:deb|rpm|zip|gz|xz|tar|7z|rar|zst|log(?:\.\d+)?|jsonl|ndjson|dump|core|crash|pcapng?|'
    r'rom|bin|cap|nvm|fw|efi|iso|img|qcow2?|vmdk|pem|key|pfx|p12|ppk|sqlite3?|db|bak)$|'
    r'(?:^|/)G835[A-Z]+(?:AS)?\.\d{3}$', re.I)
EMAIL = re.compile(r'(?<![\w.+-])[\w.+-]{1,64}@([A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,24})\b')
PUBLIC_DOMAINS = {'example.com', 'example.org', 'example.net', 'users.noreply.github.com'}
RULES = {
    'home-path': re.compile(r'(?i)(?:/(?:home|Users)/|[a-z]:[\\/]+Users[\\/]+)[\w.-]+'),
    'private-key': re.compile(r'-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|PuTTY-User-Key-File-\d+:'),
    'token': re.compile(r'(?:gh[pousr]_|github_pat_|glpat-|sk-|xox[baprs]-|AIza|npm_)[a-zA-Z0-9_-]{20,}|'
                        r'(?:AKIA|ASIA)[A-Z0-9]{16}\b'),
    'credential': re.compile(r'(?i)\b(?:api[_-]?key|client[_-]?secret|password|passwd|access[_-]?token|token)'
                             r"""['"]?\s*[:=]\s*['"][a-z0-9._+/@=-]{8,}['"]|"""
                             r'(?m:^[ \t]*(?:export\s+)?(?:api[_-]?key|client[_-]?secret|password|access[_-]?token)'
                             r'[ \t]*=[ \t]*[a-z0-9._+/@=-]{8,}[ \t]*$)|'
                             r'\bBearer\s+[a-z0-9._~+/-]{12,}|https?://[^/\s:@]+:[^/\s@]+@'),
    'settings': re.compile(r'(?m)^[ \t]*(?:\{[ \t]*)?"format"\s*:\s*"rog-lighting\.settings"'),
    'account-rule': re.compile(r'(?m)^// rog-lighting-v1 [0-9]+ \S+'),
    'recovery-key': re.compile(r'(?<!\d)(?:\d{6}-){7}\d{6}(?!\d)'),
    'hardware-address': re.compile(r'(?i)(?<![\w:])(?:[\da-f]{2}:){5}[\da-f]{2}(?![\w:])'),
    'private-network': re.compile(r'\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))(?:\.\d{1,3}){2}\b'),
}


def matches(text, notices=False):
    for category, pattern in RULES.items():
        if match := pattern.search(text):
            yield category, 1 + text.count('\n', 0, match.start())
    if not notices and '@' in text:
        for match in EMAIL.finditer(text):
            domain = match[1].lower()
            if domain not in PUBLIC_DOMAINS and not domain.endswith(('.invalid', '.example', '.test')):
                yield 'email', 1 + text.count('\n', 0, match.start())
                break


def content(data, name=''):
    if len(data) > MAX_BYTES:
        return [('oversize', 0)]
    if name.lower().endswith(('.png', '.gif')):
        magic = b'GIF89a' if name.endswith('.gif') else b'\x89PNG\r\n\x1a\n'
        if (re.fullmatch(r'docs/images/[^/]+\.(png|gif)', name)
                and data.startswith(magic)
                and hashlib.sha256(data).hexdigest() in SCREENSHOTS.get(name, set())):
            return []
        return [('binary', 0)]
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        return [('binary', 0)]
    if '\x00' in text:
        return [('binary', 0)]
    return list(matches(text, hashlib.sha256(data).hexdigest() in OFL))


def git(*args):
    # Disable prompts, remote transports, user config and replacement objects.
    env = dict(PATH='/usr/bin:/bin', LC_ALL='C', GIT_CONFIG_NOSYSTEM='1',
               GIT_CONFIG_GLOBAL='/dev/null', GIT_NO_REPLACE_OBJECTS='1',
               GIT_NO_LAZY_FETCH='1', GIT_ALLOW_PROTOCOL='', GIT_TERMINAL_PROMPT='0',
               GIT_CEILING_DIRECTORIES=str(Path.cwd().parent))
    return subprocess.check_output(['/usr/bin/git', *args], env=env, stderr=subprocess.DEVNULL)


class Scan:
    def __init__(self):
        self.findings = set()
        self.count = 0

    def report(self, name, findings, revision='tree'):
        if not name.isprintable() or any(matches('/' + name)):
            name = '<redacted-path>'
        for category, line in findings:
            self.findings.add((category, name, revision[:12], line))

    def accept(self, name, regular, size, revision='tree'):
        self.count += 1
        if not regular:
            reason = 'non-regular'
        elif PRIVATE_FILE.search(name):
            reason = 'private-file'
        elif not name.isprintable() or any(matches('/' + name)):
            reason = 'private-path'
        elif size > MAX_BYTES:
            reason = 'oversize'
        else:
            return True
        self.report(name, [(reason, 0)], revision)
        return False

    def tree(self, folder):
        if folder.is_symlink() or not folder.is_dir():
            raise ValueError

        def walk(path):
            for child in path.iterdir():
                if child.name == '.git':
                    continue
                info = child.lstat()
                name = child.relative_to(folder).as_posix()
                if stat.S_ISDIR(info.st_mode):
                    walk(child)
                elif self.accept(name, stat.S_ISREG(info.st_mode), info.st_size):
                    self.report(name, content(child.read_bytes(), name))
        walk(folder)

    def history(self):
        if git('rev-parse', '--show-prefix').strip() or git('rev-parse', '--is-shallow-repository').strip() != b'false':
            raise ValueError
        refs = git('for-each-ref', '--format=%(objectname) %(objecttype) %(refname)', 'refs/heads', 'refs/tags')
        for row in refs.decode().splitlines():
            oid, kind, ref = row.split(' ', 2)
            self.report('<ref>', matches(ref), oid)
            # Also inspect annotated tags that target other annotated tags.
            while kind == 'tag':
                data = git('cat-file', 'tag', oid)
                self.report('<tag>', content(data), oid)
                oid = data.splitlines()[0].removeprefix(b'object ').decode()
                if not re.fullmatch('[0-9a-f]{40,64}', oid):
                    raise ValueError
                kind = git('cat-file', '-t', oid).decode().strip()
            if kind != 'commit':
                self.report('<ref>', [('non-commit-target', 0)], oid)

        seen = set()
        for oid in git('rev-list', 'HEAD', '--branches', '--tags').decode().splitlines():
            self.report('<commit>', content(git('cat-file', 'commit', oid)), oid)
            for row in git('ls-tree', '-r', '-l', '-z', oid).split(b'\0'):
                if not row:
                    continue
                meta, path = row.split(b'\t', 1)
                mode, _, blob, size = meta.split()
                if (path, blob, mode) in seen:
                    continue
                seen.add((path, blob, mode))
                name = path.decode()
                if self.accept(name, mode in (b'100644', b'100755'), int(size) if size.isdigit() else 0, oid):
                    self.report(name, content(git('cat-file', 'blob', blob), name), oid)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tree', type=Path, metavar='DIR', help='inspect only this exported source tree')
    args = parser.parse_args()
    scan = Scan()
    try:
        if args.tree is None:
            scan.history()
        else:
            scan.tree(args.tree)
        if not scan.count:
            raise ValueError
    except (OSError, ValueError, RecursionError, subprocess.CalledProcessError):
        print('INCOMPLETE: check the source directory or use a complete repository at its root.', file=sys.stderr)
        return 2
    for category, name, revision, line in sorted(scan.findings):
        print(f'{category} {revision} {name}' + (f':{line}' if line else ''))
    if scan.findings:
        return 1
    print(f'PASS: no public-source warnings in {scan.count} file revisions.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
