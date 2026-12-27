# SPDX-License-Identifier: GPL-3.0-only
"""Build only the narrow G835LW lighting permission package. The browser stays unprivileged."""
from pathlib import Path
import importlib.util
import json
import os
import pwd
import re
import runpy
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
BASE=HERE.parent/'src'
spec=importlib.util.spec_from_file_location('access',BASE/'access.py')
a=importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)

def build(out):
    uid=os.getuid()
    account=pwd.getpwuid(uid).pw_name
    if not uid or os.geteuid()!=uid or not re.fullmatch('[a-zA-Z_][a-zA-Z_0-9.-]*',account):
        raise ValueError('请用本机桌面账户构建。')
    if out.suffix!='.deb' or out.is_symlink():raise ValueError('请指定 .deb 输出路径。')
    if subprocess.check_output(['/usr/bin/dpkg','--print-architecture']).strip()!=b'amd64':
        raise ValueError('仅适用于 amd64。')
    os.umask(0o022)
    with tempfile.TemporaryDirectory(prefix='.rog-access-',dir=out.parent) as w:
        pkg=Path(w)/'pkg'
        env=dict(PATH='/usr/bin:/bin',LANG='C.UTF-8',TMPDIR=w)
        def put(path,data,bits=0o644):
            target=pkg/Path(path).relative_to('/')
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(data if isinstance(data,bytes) else data.encode())
            target.chmod(bits)
            return target
        put('/DEBIAN/control',f"""Package: local-rog-lighting-access
Version: 0.9.7
Architecture: amd64
Section: utils
Priority: optional
Maintainer: ROG Linux Control Center local build <local@localhost.invalid>
Depends: libc6, python3, tzdata, pkexec, polkitd, python3-pil, fonts-noto-cjk, fonts-dejavu-core
Description: G835LW lighting access for local active desktop {account} (uid {uid})
 Device helper with fixed, validated lighting commands. No raw device grants.
""")
        pre=put('/DEBIAN/preinst',(HERE/'access-preinst').read_text().replace('@UID@',str(uid)).replace('@ACCOUNT@',account),0o755)
        subprocess.run(['/bin/sh','-n',str(pre)],check=True)
        licenses = runpy.run_path(str(HERE/'licenses.py'))
        files = {}
        for name in dict.fromkeys((*a.PAYLOAD, *licenses['NOTICES'])):
            p=licenses['source_path'](HERE.parent,name)
            if p.is_symlink() or not p.is_file():raise ValueError(name)
            files[name] = p.read_bytes()
        licenses['validate'](files)
        for name, data in files.items():
            put(a.ROOT/name, data)
        put(a.POLICY,(HERE/'hardware.policy').read_bytes())
        put(a.RULE,(HERE/'hardware.rules').read_text().replace('@ACCOUNT@',json.dumps(account)))
        folder=pkg/a.ROOT.relative_to('/')
        info=dict(abi=1,uid=uid,digest=a.digest(folder))
        put(a.ROOT/'installed.json',json.dumps(info)+'\n')
        launcher=folder/'open-lights'
        subprocess.run(['/usr/bin/gcc','-std=gnu17','-O2','-fPIE','-pie','-fstack-protector-strong',
                        '-D_FORTIFY_SOURCE=3','-Wl,-z,relro,-z,now','-Wall','-Wextra','-Werror',
                        f'-DDESKTOP_UID="{uid}"','-x','c','-','-o',str(launcher)],
                       check=True,input=(HERE/'open-lights.c').read_bytes(),env=env)
        launcher.chmod(0o755)
        deb=Path(w)/'access.deb'
        subprocess.run(['/usr/bin/dpkg-deb','--root-owner-group','--build',str(pkg),str(deb)],env=env,check=True)
        os.replace(deb,out)
if __name__=='__main__':
    if len(sys.argv)!=2:sys.exit('请指定灯控授权包的 .deb 输出路径。')
    build(Path(sys.argv[1]).absolute())
