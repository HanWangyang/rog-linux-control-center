"""Retire only a matching legacy per-user launcher after native installation."""
import os
import sys
from pathlib import Path

if os.geteuid() == 0 or os.getuid()!=os.geteuid():
    sys.exit('请从普通用户账户运行。')
if len(sys.argv) != 2 or sys.argv[1] not in ('add','remove'):
    sys.exit('用法：/usr/bin/python3 -I -B menu.py add 或 remove')
base = Path(__file__).resolve().parent
data = Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')
if not data.is_absolute() or any(c in str(base) for c in '\r\n\t"\\$%`'):
    sys.exit('请使用常规的绝对路径，路径中可以有空格和中文。')
entry = data/'applications'/'local.rog.Lighting.desktop'
# Byte-for-byte legacy template. Never delete a foreign menu entry.
link = f"""[Desktop Entry]
Version=1.0
Type=Application
Name=ROG 灯光中心
Comment=预览和设置键盘、底部灯带、背盖徽标及 AniMe 点阵
Exec=/usr/bin/python3 -I -B "{base}/app.py"
Icon={base}/rog.svg
Categories=Settings;HardwareSettings;
Keywords=ROG;Aura;AniMe;Lighting;灯光;键盘;枪神;
Terminal=false
StartupNotify=true
Actions=Preview;

[Desktop Action Preview]
Name=仅预览灯效
Exec=/usr/bin/python3 -I -B "{base}/app.py" --preview
"""
prior=link.replace('/app.py"', '/start.py"')
known = {template.replace(str(base),str(folder)).encode()
         for template in (link,prior) for folder in (base,base.parent)}
if entry.is_symlink() or (entry.exists() and (not entry.is_file() or
        entry.read_bytes() not in known)):
    sys.exit('已存在来自其他位置的同名入口，未做改动。')
installed=Path('/usr/share/applications')/entry.name
if sys.argv[1]=='add':
    binary=Path('/usr/bin/rogcc')
    if (not installed.is_file() or installed.is_symlink() or installed.stat().st_uid!=0 or
            installed.read_bytes()!=(base.parent/'packaging'/entry.name).read_bytes() or
            not binary.is_file() or binary.is_symlink() or binary.stat().st_uid!=0 or
            not os.access(binary,os.X_OK)):
        sys.exit('请先安装对应的桌面包 rog-linux-control-center.deb。原有菜单未改动。')
    # XDG gives the local entry precedence. Removing it uncovers the packaged
    # desktop file, which also disappears cleanly when dpkg removes the app.
    entry.unlink(missing_ok=True)
    print('应用菜单已使用安装包提供的独立窗口。')
else:
    entry.unlink(missing_ok=True)
    print('已清理旧版个人菜单入口。桌面包提供的系统菜单随软件卸载。')
