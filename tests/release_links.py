"""Check candidate download paths offline, without changing the source tree."""
from pathlib import Path
import re
import runpy
import tempfile


root = Path(__file__).resolve().parents[1]
check = runpy.run_path(str(root/'tools/candidate.py'))['check_downloads']
version = re.search(r'^## (\d+\.\d+\.\d+)\b', (root/'CHANGELOG.md').read_text(), re.M)[1]
check(root, version)
with tempfile.TemporaryDirectory() as temp:
    copy = Path(temp)
    for page in ('README.md', 'docs/README.en.md', 'docs/INSTALL.zh-CN.md',
                 'docs/INSTALL.md', 'docs/badges/release.svg'):
        path = copy/page
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((root/page).read_bytes())
    for page, marker in (('README.md', '/releases/tag/'), ('docs/README.en.md', '/releases/download/'),
                         ('docs/INSTALL.zh-CN.md', 'sudo apt install ./'), ('docs/INSTALL.md', '--branch '),
                         ('docs/badges/release.svg', version)):
        path = copy/page
        original = path.read_text()
        path.write_text(original.replace(marker, marker+'old-' if marker != version else '0.0.0'))
        try:
            check(copy, version)
        except SystemExit:
            pass
        else:
            raise AssertionError('Accepted an outdated download in '+page)
        path.write_text(original)
