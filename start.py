# SPDX-License-Identifier: GPL-3.0-only
"""Start the installed desktop application, with no browser fallback."""
from pathlib import Path
import os
import sys

if os.geteuid()==0 or os.getuid()!=os.geteuid() or sys.argv[1:] not in ([],['--preview']):
    sys.exit('请使用普通用户启动，可选参数 --preview。')
binary=Path('/usr/bin/rogcc')
if (binary.is_file() and os.access(binary,os.X_OK) and not binary.is_symlink()
        and binary.stat().st_uid==0 and not (binary.stat().st_mode & 0o022)):
    os.execv(str(binary),[str(binary),*sys.argv[1:]])
sys.exit('请先安装独立桌面包 rog-linux-control-center.deb。安装方法见 packaging/README.md。')
