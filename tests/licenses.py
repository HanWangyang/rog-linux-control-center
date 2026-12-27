# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the local release checks without touching the working tree."""
from pathlib import Path
import runpy
import tempfile
from xml.etree import ElementTree

base = Path(__file__).resolve().parents[1]
check = runpy.run_path(str(base/'packaging/licenses.py'))
validate = check['validate']
check_tree = check['check_tree']
original = {name: (base/name).read_bytes() for name in check['NOTICES']}
validate(original)


def reject(fn, arg):
    try:
        fn(arg)
    except (KeyError, ValueError):
        return
    raise AssertionError('License check unexpectedly passed')


for name in original:
    reject(validate, {k: v for k, v in original.items() if k != name})
for name in check['TEXTS']:
    reject(validate, {**original, name: original[name][:-1]})
reject(validate, {**original, 'COPYRIGHT.md': original['COPYRIGHT.md'].replace(b'-only', b'-or-later')})
reject(validate, {**original, 'THIRD_PARTY.md': b''})
reject(validate, {**original, 'COPYRIGHT.md': original['COPYRIGHT.md'].replace(b'lid-logo.svg', b'')})
reject(validate, {**original, 'THIRD_PARTY.md': original['THIRD_PARTY.md'].replace(b'rog.svg', b'')})
reject(validate, {**original, 'rog.svg': b'<svg'})
reject(validate, {**original, 'lid-logo.svg': b'<html/>'})

with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    for name, data in original.items():
        (root/name).write_bytes(data)
    art = b'<svg xmlns="http://www.w3.org/2000/svg"><path d="M1 2 L3 4"/></svg>'
    for name in check['ARTWORK']:
        (root/name).write_bytes(art)
    for name in ('pixel-font.js', 'session.py', 'ui.js'):
        (root/name).touch()
    check_tree(root)
    lid = (base/'lid-logo.svg').read_bytes()
    (root/'lid-logo.svg').write_bytes(lid)
    check_tree(root)
    # Re-serialization strips the attribution comment. Relabeling the path
    # or changing whitespace must not turn it into an application icon.
    reject(validate, {**original, 'lid-logo.svg': lid.replace(b'SPDX-License-Identifier: MPL-2.0', b'')})
    shape = ElementTree.fromstring(lid)
    plain = ElementTree.tostring(shape)
    reject(validate, {**original, 'lid-logo.svg': plain})
    for path in shape.findall('.//{*}path'):
        path.set('d', path.get('d').replace(' ', '  '))
    reject(validate, {**original, 'renamed.svg': ElementTree.tostring(shape)})
    (root/'rog.svg').write_bytes(lid)
    reject(check_tree, root)
    (root/'rog.svg').write_bytes(art)
    (root/'lid-logo.svg').unlink()
    reject(check_tree, root)
    (root/'lid-logo.svg').write_bytes(art)
    metadata = root/'REUSE.toml'
    for bad_map in (original['REUSE.toml'].replace(b'OFL-1.1', b'GPL-3.0-only'),
                    original['REUSE.toml'].replace(b'MPL-2.0', b'GPL-3.0-only'),
                    original['REUSE.toml'].replace(b'"lid-logo.svg"', b'"missing.svg"'),
                    original['REUSE.toml'].replace(b'"ui.js"', b'"*.js"')):
        metadata.write_bytes(bad_map)
        reject(check_tree, root)
    metadata.write_bytes(original['REUSE.toml'])
    (root/'new-artwork.svg').write_bytes(art)
    reject(check_tree, root)
    (root/'new-artwork.svg').unlink()
    (root/'LICENSE').unlink()
    (root/'LICENSE').symlink_to(base/'LICENSE')
    reject(check_tree, root)
