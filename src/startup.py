# SPDX-License-Identifier: GPL-3.0-only
"""User-scoped login launcher and last successfully applied lighting, never run as root."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

BASE=Path(__file__).resolve().parent
INSTALLED=Path('/opt/rog-lighting')
# The original three values keep their meaning. Starting the tray and
# recording/restoring effects are independent choices.
MODES=('off','open','login','tray')
AUTOSTART_MODES=('login','tray')
RESTORE_MODES=('login','open')
CLOCK=dict(target='matrix',mode='clock',layout='diagonal',seconds=True,brightness=2)
PLAYLIST_MODES=('text','icon','clock','scroll','alternate','custom','live','builtin')
MAX_SLIDES=24
# A 24-frame drawing list takes about 42 KiB, plus the RGB scene and wrapper.
# This is the desktop envelope only. Each device command still holds one item.
MAX_CONFIG_BYTES=64*1024


def host_issue():
    """Gate desktop and login before acquiring any control or lid inhibitors.

    The hardware helper independently checks each HID interface. Never send
    the actual DMI value to the WebView or logs.
    """
    if os.uname().machine != 'x86_64':
        return 'unsupported'
    try:
        board = Path('/sys/class/dmi/id/board_name').read_text('ascii').strip()
    except (OSError, UnicodeError):
        return 'unknown'
    if not board:
        return 'unknown'
    return '' if board == 'G835LW' else 'unsupported'


def _valid_seconds(value):
    return type(value) is int and 2<=value<=3600


def validate_config(bridge,cfg):
    """Playlists are desktop settings. Each item still passes the HID schema."""
    if type(cfg) is not dict or cfg.get('mode')!='playlist':
        return bridge.validate(cfg)
    if (set(cfg)-{'syncIcon','durations'}!={'target','mode','brightness','items','order','interval'}
            or cfg['target']!='matrix' or cfg['order'] not in ('loop','random')
            or type(cfg['brightness']) is not int or not 1<=cfg['brightness']<=3):
        raise ValueError('请检查点阵轮播方式和亮度。')
    if not _valid_seconds(cfg['interval']):
        raise ValueError('轮播间隔须为 2 至 3600 秒的整数。')
    items=cfg['items']
    # Old lists linked one draft per mode, sometimes with its own blink cycle.
    # New lists keep independent slides, with the duration as their only timer.
    independent='durations' in cfg
    limit=MAX_SLIDES if independent else len(PLAYLIST_MODES)
    if type(items) is not list or not 1<=len(items)<=limit:
        raise ValueError(f'请选择 1 至 {limit} 项点阵内容。')
    if independent:
        durations=cfg['durations']
        if (type(durations) is not list or len(durations)!=len(items)
                or not all(_valid_seconds(value) for value in durations)):
            raise ValueError('每项轮播时长须为 2 至 3600 秒的整数。')
        if 'syncIcon' in cfg:
            raise ValueError('独立轮播项不能关联其他项的动效。')
    seen={}
    for item in items:
        if (type(item) is not dict or item.get('target')!='matrix'
                or item.get('mode') not in PLAYLIST_MODES or (not independent and item['mode'] in seen)
                or item.get('brightness')!=cfg['brightness']):
            raise ValueError('请检查轮播内容、重复项和点阵亮度。')
        bridge.validate(item)
        if independent and item.get('timing',{}).get('intermittent'):
            raise ValueError('轮播项由播放时长控制，请关闭间歇显示。')
        seen[item['mode']]=item
    if 'syncIcon' in cfg:
        # A desktop editing preference only. Both concrete slides must
        # already be valid and agree before restoring the link.
        keys=('motion','axis','sandOrder','rate','invert')
        if (cfg['syncIcon'] is not True or not {'icon','text'}<=seen.keys()
                or 'motion' not in seen['text']
                or any(seen['text'].get(k)!=seen['icon'].get(k) for k in keys)):
            raise ValueError('请检查图标跟随的文字动效。')
    return cfg


def _restorable(bridge,cfg):
    """None clears this slot. A push socket and its standby clock are transient."""
    validate_config(bridge,cfg)
    if cfg['mode'] in ('live','levels'):
        return None
    if cfg.get('mode')!='playlist':
        return cfg
    keep=[i for i,item in enumerate(cfg['items']) if item['mode']!='live']
    if not keep:
        return None
    result=dict(cfg,items=[cfg['items'][i] for i in keep])
    if 'durations' in cfg:
        result['durations']=[cfg['durations'][i] for i in keep]
    return result


def defaults(level=3):
    # Sample scene for tests only. Never fill an unknown restore slot.
    rgb=dict(mode='curtain',palette='neon',rate=65,direction='right',
             x=50,y=50,drift=90,color='#FF3855')
    bar=dict(rgb,palette='sunset',drift=0,direction='left',color='#FF3767')
    eye=dict(rgb,mode='static',drift=0,color='#FF3767',palette='mono',rate=17)
    return {'aura':dict(target='aura',mode='scene',brightness=level if level in (1,2,3) else 3,
                        keyboard=rgb,bar=bar,eye=eye),'matrix':CLOCK.copy()}


def _write(path,data,mode=0o600):
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            os.fchmod(f.fileno(),mode)
            os.replace(f.name,path)
        finally:
            Path(f.name).unlink(missing_ok=True)


class Preferences:
    def __init__(self,folder,bridge):
        self.path=folder/'startup.json'
        self.entry=folder.parent/'autostart'/'local.rog.Lighting.desktop'
        self.bridge=bridge
        # With recovery off, keep newly applied content in this session only.
        # A previously saved record remains intact until the user opts back in.
        self.pending={}

    def desktop(self, base=None, legacy=False, *, mode='login', old_brand=False, before_tryexec=False):
        base=base or BASE
        script=base/'startup.py'
        if any(c in str(script) for c in '\r\n\t"\\$%`'):
            raise ValueError('请将控制中心放在不含特殊符号的路径中。')
        # Preserve historical templates byte for byte for ownership checks.
        names='Name=ROG 灯光中心' if legacy or old_brand else '''Name=ROG 控制中心
Name[en]=ROG Linux Control Center
Name[ja]=ROG コントロールセンター
Name[zh_TW]=ROG 控制中心'''
        comment='登录后打开灯光中心，认证后恢复 RGB 和点阵' if legacy else '登录后在后台启动托盘，自动恢复 RGB 和点阵'
        if mode=='tray':
            comment='登录后在后台启动托盘和合盖管理，不恢复灯效'
        # Skip installed autostart entries after the package has been removed.
        # Source checkouts have no compiled launcher.
        guard=''
        if base==INSTALLED and not (legacy or old_brand or before_tryexec):
            guard=f'TryExec={base}/roglighting\n'
        return f'''[Desktop Entry]
Type=Application
Version=1.0
{names}
Comment={comment}
{guard}Exec=/usr/bin/python3 -I -B "{script}" --login
Icon={base}/rog.svg
Terminal=false
X-GNOME-Autostart-enabled=true
'''.encode()

    def known_desktop(self, raw, base=None):
        return (any(raw in (self.desktop(base,mode=mode),
                            self.desktop(base,mode=mode,before_tryexec=True),
                            self.desktop(base,mode=mode,old_brand=True))
                    for mode in AUTOSTART_MODES)
                or raw==self.desktop(base,legacy=True))

    def registered(self):
        return (self.entry.is_file() and not self.entry.is_symlink()
                and self.known_desktop(self.entry.read_bytes()))

    def migrate(self, installed, *, on_login=False):
        """Switch only our exact login entry. Never rewrite startup or presets."""
        mode=self.read()['mode']
        if mode not in AUTOSTART_MODES:
            return
        target=self.desktop(installed,mode=mode)
        if self.entry.is_symlink():
            raise ValueError('登录入口为符号链接，已保留。')
        if not self.entry.exists():
            return
        if not self.entry.is_file():
            raise ValueError('同名登录入口已被占用。')
        current=self.entry.read_bytes()
        if current==target:
            return
        # Upgrade the existing brand's launch guard only on an explicit save
        # or --migrate. A normal login should leave that entry untouched.
        if on_login and current==self.desktop(installed,mode=mode,before_tryexec=True):
            return
        # An explicit migration from a checkout also recognizes its pre-src layout.
        old_checkout = (not on_login and BASE.name == 'src'
                        and self.known_desktop(current, BASE.parent))
        if not (old_checkout or self.known_desktop(current) or self.known_desktop(current,installed)):
            raise ValueError('登录入口已被更改，已保留原文件。')
        _write(self.entry,target,0o644)

    def checked(self,data):
        if (type(data) is not dict or set(data)!= {'mode','effects'} or data['mode'] not in MODES
                or type(data['effects']) is not dict or set(data['effects'])-{'aura','matrix'}):
            raise ValueError('启动设置无效。')
        for slot,cfg in data['effects'].items():
            if (_restorable(self.bridge,cfg)!=cfg or cfg['target']!=slot
                    or cfg['mode'] in ('live','levels')):
                raise ValueError('启动灯效不匹配。')
        return data

    def _check_file(self):
        try:
            st=self.path.lstat()
        except FileNotFoundError:
            return False
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_size>MAX_CONFIG_BYTES:
            raise ValueError('启动设置文件不匹配，已跳过恢复。')
        return True

    def read(self):
        if not self._check_file():
            return dict(mode='off',effects={})
        try:
            return self.checked(json.loads(self.path.read_bytes()))
        except (TypeError,KeyError,ValueError,RecursionError) as e:
            raise ValueError('启动设置损坏，未恢复。请关闭「恢复上次灯效」并勾选清除恢复记录。') from e

    def save(self,data):
        raw=json.dumps(self.checked(data),ensure_ascii=False,indent=2).encode()
        if len(raw)>MAX_CONFIG_BYTES:
            raise ValueError('启动设置过大，原文件已保留。')
        _write(self.path,raw)

    def planned(self,effects,applied=None):
        """Show and save the same explicit choices, independently per controller."""
        changes=self.pending.copy()
        for slot,cfg in (applied or {}).items():
            safe=_restorable(self.bridge,cfg)
            if slot!=cfg['target']:
                raise ValueError('启动灯效不匹配。')
            changes[slot]=safe
        result=effects.copy()
        for slot,cfg in changes.items():
            if cfg is None:
                result.pop(slot,None)
            else:
                result[slot]=copy.deepcopy(cfg)
        return result

    def configure(self,mode,applied=None,*,clear=False):
        if mode not in MODES or type(clear) is not bool or (clear and mode in RESTORE_MODES):
            raise ValueError('请选择一种启动方式。')
        if self.entry.is_symlink() or (self.entry.exists() and not self.registered()):
            raise ValueError('其他程序占用了同名登录入口，已保留原文件。')
        if clear:
            self._check_file()
        effects={} if clear else self.read()['effects']
        if mode in RESTORE_MODES:
            effects=self.planned(effects,applied)
        new=dict(mode=mode,effects=effects)
        if mode in AUTOSTART_MODES:
            previous=self.entry.read_bytes() if self.registered() else None
            target=self.desktop(mode=mode)
            if previous is None:
                self.entry.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
                with self.entry.open('xb') as f:
                    f.write(target)
            elif previous!=target:
                _write(self.entry,target,0o644)
            try:
                self.save(new)
            except Exception:
                if previous!=target and self.registered() and self.entry.read_bytes()==target:
                    if previous is None:
                        self.entry.unlink()
                    else:
                        _write(self.entry,previous,0o644)
                raise
        else:
            self.save(new)
            if self.registered():
                self.entry.unlink()
        if mode in RESTORE_MODES or clear:
            self.pending.clear()
        return new

    def remember(self,cfg):
        self.remember_many([cfg])

    def remember_many(self,configs):
        # One validated snapshot, one atomic replace, even for a whole-machine preset.
        changes={cfg['target']:copy.deepcopy(_restorable(self.bridge,cfg)) for cfg in configs}
        self.pending.update(changes)
        data=self.read()
        if data['mode'] not in RESTORE_MODES:
            return
        effects=self.planned(data['effects'])
        if effects!=data['effects']:
            self.save(dict(data,effects=effects))
        self.pending.clear()


def main():
    if os.getuid()==0 or os.geteuid()!=os.getuid():
        return 2
    spec=importlib.util.spec_from_file_location('lighting_bridge',BASE/'bridge.py')
    bridge=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bridge)
    root=Path(os.getenv('XDG_CONFIG_HOME') or Path.home()/'.config')
    if not root.is_absolute():
        return 2
    prefs=Preferences(root/'rog-lighting',bridge)
    if sys.argv[1:]==['--login']:
        if host_issue():
            return 0
        if not prefs.registered() or prefs.read()['mode'] not in AUTOSTART_MODES:
            return 0
        try:
            prefs.migrate(BASE,on_login=True)
        except (OSError,ValueError):
            # A read-only autostart folder must not prevent a valid login.
            pass
        os.execv('/usr/bin/python3',['/usr/bin/python3','-I','-B',str(BASE/'tray.py'),'--login'])
    elif sys.argv[1:]==['--migrate']:
        installed=INSTALLED
        if (installed/'startup.py').read_bytes()!=Path(__file__).read_bytes():
            sys.exit('请先安装匹配的桌面包。')
        prefs.migrate(installed)
    elif len(sys.argv)==3 and sys.argv[1]=='--configure':
        print(prefs.configure(sys.argv[2])['mode'])
    elif sys.argv[1:]==['--status']:
        data=prefs.read()
        print(json.dumps(dict(mode=data['mode'],login=prefs.registered(),
                              effects={k:v['mode'] for k,v in data['effects'].items()})))
    else:
        sys.exit('startup.py --configure {login,tray,open,off} | --status | --login | --migrate')
    return 0


if __name__=='__main__':
    sys.exit(main())
