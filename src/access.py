"""Select the fixed system lights-only service when its payload matches this app."""
import hashlib
import json
import os
import pwd
from pathlib import Path
import stat

BASE=Path(__file__).resolve().parent
ROOT=Path('/usr/lib/rog-lighting-access')
ACTION='local.rog.lighting.hardware'
POLICY=Path('/usr/share/polkit-1/actions')/(ACTION+'.policy')
RULE=Path('/usr/share/polkit-1/rules.d')/('48-'+ACTION+'.rules')
PAYLOAD=('session.py','bridge.py','rog-lights.py','effects.py','scenes.py','signage.py',
         'dials.py','gravity.py','pixel-font.js','PIXEL-FONTS-OFL.txt')
AUTH=['/usr/bin/pkexec','--disable-internal-agent']

def digest(root):
    h=hashlib.sha256()
    for name in PAYLOAD:
        # Hash even the full font pack on every check without staging it
        # in either the tray or the desktop process.
        with (root/name).open('rb') as stream:
            h.update(name.encode()+b'\0'+hashlib.file_digest(stream,'sha256').digest())
    return h.hexdigest()

def _trusted(path,folder=False):
    info=path.lstat()
    return (info.st_uid==0 and not info.st_mode & 0o022 and
            (stat.S_ISDIR if folder else stat.S_ISREG)(info.st_mode))

ACCOUNT_POLICY=POLICY.with_name('local.rog.lighting.account.policy')
ACCOUNT_RULE=RULE.with_name(f'49-local.rog.lighting.account-{os.getuid()}.rules')

def account_supported():
    """Only the installed application can offer persistent grants."""
    if BASE!=Path('/opt/rog-lighting') or os.getuid()==0:return False
    try:
        return (all(_trusted(p,True) for p in (BASE,*BASE.parents,*ACCOUNT_POLICY.parents,*ACCOUNT_RULE.parents))
                and _trusted(ACCOUNT_POLICY)
                and all(_trusted(BASE/name) and os.access(BASE/name,os.X_OK)
                        for name in ('account-lights','automatic-lights','forget-lights'))
                and all(_trusted(BASE/name) for name in PAYLOAD))
    except OSError:
        return False

def remembered():
    # UI hint only. Polkit and the dedicated launcher verify the actual grant.
    try:
        if not account_supported() or not _trusted(ACCOUNT_RULE):return False
        uid=os.getuid()
        expected=f'// rog-lighting-v1 {uid} {pwd.getpwuid(uid).pw_name}\n'
        with ACCOUNT_RULE.open(encoding='ascii') as f:
            return f.readline(256)==expected
    except (KeyError,OSError,UnicodeError):
        return False

def available():
    return remembered() or legacy_available()

def legacy_available():
    try:
        meta=ROOT/'installed.json'
        launch=ROOT/'open-lights'
        if not all(_trusted(d,True) for d in (ROOT,*ROOT.parents)):return False
        if not all(_trusted(p) for p in (launch,meta,POLICY,RULE)):return False
        if not os.access(launch,os.X_OK):return False
        record=json.loads(meta.read_text('ascii'))
        if record.get('uid')!=os.getuid() or record.get('abi')!=1:return False
        if not all(_trusted(ROOT/n) for n in PAYLOAD):return False
        local,installed=digest(BASE),digest(ROOT)
        # Previous helpers cannot validate or render a clock with a zone.
        return record['digest']==installed==local
    except (OSError,KeyError,TypeError,AttributeError,ValueError):
        return False

def command(installed):
    if installed:
        if remembered():
            return [*AUTH,str(BASE/'automatic-lights')]
        if not legacy_available():
            raise RuntimeError('免密授权已失效，请重新选择授权方式。')
        return [*AUTH,str(ROOT/'open-lights')]
    return [*AUTH,'/usr/bin/python3','-I','-B','-S',str(BASE/'session.py')]

def grant_command(revoke=False):
    if not account_supported():
        raise RuntimeError('请从已安装的桌面版管理免密授权。')
    return [*AUTH,str(BASE/('forget-lights' if revoke else 'account-lights'))]
