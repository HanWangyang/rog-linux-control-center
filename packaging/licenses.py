# SPDX-License-Identifier: GPL-3.0-only
"""Check bundled notices and the source distribution's file-level license map."""
from fnmatch import fnmatchcase
from hashlib import sha256
from pathlib import Path
import tomllib
from xml.etree import ElementTree

TEXTS = {
    'LICENSE': '3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986',
    'MPL-2.0.txt': '1f256ecad192880510e84ad60474eab7589218784b9a50bc7ceee34c2b91f1d5',
    'PIXEL-FONTS-OFL.txt': '54577ea3e90abe34e1149e1defd277461e6dacd56169933e55e2021a4d353230',
}
THIRD_PARTY = {'lid-logo.svg': 'MPL-2.0', 'pixel-font.js': 'OFL-1.1',
               'PIXEL-FONTS-OFL.txt': 'OFL-1.1'}
NOTICES = (*TEXTS, 'COPYRIGHT.md', 'THIRD_PARTY.md', 'REUSE.toml')
ARTWORK = ('rog.svg', 'lid-logo.svg')
# Keep the physical lid emblem out of application icons even if the filename,
# XML metadata or path spacing changes. This checks one specific drawing.
LID_PATH = '4eb07f1e80068a3bcb0210c352e9ec4fe3a1f83f91670a4060df3958a84a78d5'


def source_path(root, name):
    """Map a flat package filename to its location in a source checkout."""
    if name in ('LICENSE', 'REUSE.toml'):
        return root/name
    return root/('docs' if name.endswith('.md') else 'src')/name


def check_artwork(name, data):
    try:
        svg = ElementTree.fromstring(data)
    except ElementTree.ParseError as exc:
        raise ValueError(f'Invalid XML in {name}') from exc
    if svg.tag != '{http://www.w3.org/2000/svg}svg':
        raise ValueError(f'Expected SVG artwork: {name}')
    for path in svg.findall('.//{*}path'):
        coords = ''.join(path.get('d', '').split()).encode()
        if sha256(coords).hexdigest() == LID_PATH:
            if name != 'lid-logo.svg':
                raise ValueError(f'Device emblem outside the lid asset in {name}')
            required = (b'asusctl 6.5.0', b'data/icons/scalable/rog-logo.svg',
                        b'SPDX-License-Identifier: MPL-2.0', b'MPL-2.0.txt')
            if not all(part in data for part in required):
                raise ValueError('Missing lid emblem attribution')


def validate(source):
    """Inspect the same bytes the builder will put into the package."""
    for name, digest in TEXTS.items():
        if sha256(source[name]).hexdigest() != digest:
            raise ValueError(f'Unexpected license text: {name}')
    copyright = source['COPYRIGHT.md'].decode()
    if 'SPDX-License-Identifier: GPL-3.0-only' not in copyright.splitlines():
        raise ValueError('Check the main license in COPYRIGHT.md')
    credits = source['THIRD_PARTY.md'].decode()
    for name, license_id in THIRD_PARTY.items():
        if name not in copyright or license_id not in copyright or name not in credits:
            raise ValueError(f'Missing third-party attribution: {name}')
    for name in ARTWORK:
        if name not in copyright or name not in credits:
            raise ValueError(f'Missing artwork credit: {name}')
    for name, data in source.items():
        if name.endswith('.svg'):
            check_artwork(name, data)
    return tomllib.loads(source['REUSE.toml'].decode())


def check_tree(root):
    files = {}
    for p in root.rglob('*'):
        name = p.relative_to(root).as_posix()
        if name.startswith('.git/'):
            continue
        if p.is_symlink():
            raise ValueError(f'Unexpected symlink: {name}')
        if p.is_file():
            files[name] = p
    inputs = {name: source_path(root, name) for name in (*NOTICES, *ARTWORK)}
    for name, path in files.items():
        if name.endswith('.svg') and path not in inputs.values():
            check_artwork(name, path.read_bytes())
    if not all(p.is_file() for p in inputs.values()):
        raise ValueError('Missing required source asset or notice')
    table = validate({name: path.read_bytes() for name, path in inputs.items()})
    third_party = {source_path(root, name).relative_to(root).as_posix(): license_id
                   for name, license_id in THIRD_PARTY.items()}
    if table['version'] != 1:
        raise ValueError('Unsupported license map format')
    for name in (files.keys() | third_party.keys()) - {'LICENSE', 'src/MPL-2.0.txt', 'REUSE.toml'}:
        # This project's annotations use only single-directory globs.
        matches = [row for row in table['annotations'] if any(
            name.count('/') == pat.count('/') and fnmatchcase(name, pat) for pat in row['path'])]
        expected = third_party.get(name, 'GPL-3.0-only')
        if (name not in files or len(matches) != 1 or not matches[0].get('SPDX-FileCopyrightText')
                or matches[0]['SPDX-License-Identifier'] != expected):
            raise ValueError(f'Check file and license for {name}, expected {expected}')
    return len(files)


if __name__ == '__main__':
    print(f'PASS: license coverage and bundled notices, {check_tree(Path(__file__).resolve().parents[1])} files.')
