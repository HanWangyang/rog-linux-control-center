# SPDX-License-Identifier: GPL-3.0-only
"""Account consent survives a disconnected controller. No real grants or USB."""
import importlib.util
from pathlib import Path
from unittest.mock import patch
import subprocess

base = Path(__file__).resolve().parents[1] / 'src'
spec = importlib.util.spec_from_file_location('engine', base/'engine.py')
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
app.bridge.status = lambda: dict(matrix=False, aura=False, brightness=None)
app.access.account_supported = lambda: True
app.access.available = app.access.remembered = lambda: saved
app.access.grant_command = lambda revoke=False: ['forget' if revoke else 'remember']


def revoke(args, **kwargs):
    global saved
    assert args == ['forget']
    saved = False
    return subprocess.CompletedProcess(args, 0)


for authorized in (True, False):
    saved = False
    session = app.DeviceSession()

    def no_device(timeout):
        global saved
        saved = authorized
        return dict(ok=False, error='Device disconnected')

    with patch.object(session, '_read', no_device), patch.object(subprocess, 'Popen') as start:
        reply = session.request('remember')
        assert start.call_args.args[0] == ['remember']
        assert not reply['ok'] and not reply['unlocked'] and reply['error']=='Device disconnected'
        assert reply['device']['remembered'] is authorized and session.remembered is authorized
        assert reply['device']['autoAccess'] is authorized and session.automatic is authorized
        assert not session.ready() and session.proc is None

    with patch.object(subprocess, 'run', side_effect=revoke) as run:
        result = session.request('forget')
        assert result['ok'] is authorized and run.call_count == int(authorized)
        assert not saved and not session.remembered and not session.automatic

for folder, expected in ((base/'private checkout', ''), (Path('/opt/rog-lighting'), '/opt/rog-lighting')):
    with patch.object(app, 'BASE', folder):
        assert app.device_state(session)['liveDirectory'] == expected
