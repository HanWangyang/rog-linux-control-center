#!/usr/bin/python3 -I
# SPDX-License-Identifier: GPL-3.0-only
"""Device control, schedules and saved effects. No graphical toolkit required."""
import select
import time
import importlib.util
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import threading
import uuid

if os.geteuid()==0:
    sys.exit("请以普通用户启动界面，不要使用 sudo。")

from gi.repository import GLib, Gio

BASE = Path(__file__).resolve().parent
URI = (BASE/"index.html").as_uri()
STATE = Path(GLib.get_user_config_dir())/"rog-lighting"/"presets.json"
spec = importlib.util.spec_from_file_location("lighting_io", BASE/"bridge.py")
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)
ss=importlib.util.spec_from_file_location("lighting_startup",BASE/"startup.py")
startup=importlib.util.module_from_spec(ss)
ss.loader.exec_module(startup)
ac=importlib.util.spec_from_file_location("lighting_access",BASE/"access.py")
access=importlib.util.module_from_spec(ac)
ac.loader.exec_module(access)

def licenses():
    """Read the bundled notices only on demand, without opening a device."""
    def read(name):
        # The installer puts all notices beside the executable.
        folder = BASE
        if BASE.name == 'src':
            if name == 'LICENSE':
                folder = BASE.parent
            elif name.endswith('.md'):
                folder = BASE.parent / 'docs'
        return (folder / name).read_text(encoding='utf-8')
    return dict(ok=True, gpl=read('LICENSE'), mpl=read('MPL-2.0.txt'),
                notices=read('COPYRIGHT.md')+'\n'+read('THIRD_PARTY.md'),
                ofl=read('PIXEL-FONTS-OFL.txt'))


def validate_config(cfg):
    return startup.validate_config(bridge,cfg)


def clock_offset(zone,minute):
    """Resolve the display offset locally. No tray, device or permissions needed."""
    from datetime import datetime
    if type(minute) is not int or not 0<=minute<68374080:  # 1970 through 2099
        raise ValueError('无效的时间。')
    tz=bridge._dials().clock_zone(zone)
    delta=datetime.fromtimestamp(minute*60,tz).utcoffset()
    result=dict(ok=True,minutes=int(delta.total_seconds()//60))
    if zone=='local':
        source=Path('/etc/localtime').resolve()
        if source.is_relative_to('/usr/share/zoneinfo'):
            result['name']=str(source.relative_to('/usr/share/zoneinfo'))
    return result


def start_indicator():
    """Offer the GNOME shortcut independently of the open device session."""
    try:
        module=importlib.util.spec_from_file_location("lighting_indicator",BASE/"tray.py")
        tray=importlib.util.module_from_spec(module)
        module.loader.exec_module(tray)
        tray.ensure()
    except (ImportError, OSError, GLib.Error):
        pass


def safe_name(value):
    if (not isinstance(value,str) or not 1 <= len(value.strip()) <= 24 or
            any(ord(c)<32 or ord(c)==127 or 0xd800<=ord(c)<=0xdfff for c in value)):
        raise ValueError("请使用 1 至 24 个字符为预设命名。")
    return value.strip()

RGB_KEYS = ('keyboard', 'bar', 'eye')
MAX_PRESETS = 48
MAX_PRESET_FILE = MAX_PRESETS * startup.MAX_CONFIG_BYTES
PRESET_ICONS = ('home', 'code', 'work', 'meeting', 'book', 'game', 'video', 'focus', 'moon', 'coffee')


def preset_icon(value):
    # The public key is metadata. Never forward a file path, SVG or icon name
    # from a saved profile directly to either the desktop menu or the helper.
    if type(value) is not str or value not in PRESET_ICONS:
        raise ValueError('请选择预设图标。')
    return value


def contains_live(cfg):
    """Check a validated preset, including every slide of a saved rotation."""
    if cfg.get('target') in ('combo', 'parts') and 'matrix' in cfg:
        cfg = cfg['matrix']
    return (cfg.get('mode') in ('live', 'levels') or
            any(item.get('mode') in ('live', 'levels') for item in cfg.get('items', ())))


def validate_preset(cfg):
    """Desktop envelopes are never sent to the helper or written at login."""
    if type(cfg) is dict and cfg.get('target') == 'parts':
        zones = cfg.get('zones')
        if (set(cfg) - {'matrix'} != {'target', 'zones'} or type(zones) is not dict
                or not 1 <= len(zones) <= 2 or not set(zones) <= set(RGB_KEYS)):
            raise ValueError('请检查预设中的 RGB 灯区。')
        for zone in zones.values():
            bridge._zone(zone)
        if 'matrix' in cfg:
            if validate_config(cfg['matrix'])['target'] != 'matrix':
                raise ValueError('请检查预设中的点阵灯效。')
            if contains_live(cfg):
                raise ValueError('整机预设不能包含实时接口。')
        return cfg
    if type(cfg) is not dict or cfg.get('target') != 'combo':
        return validate_config(cfg)
    if set(cfg) != {'target', 'aura', 'matrix'}:
        raise ValueError('整机预设只包含 RGB 和点阵灯效。')
    for target in ('aura', 'matrix'):
        if validate_config(cfg[target])['target'] != target:
            raise ValueError('请检查整机预设中的 RGB 和点阵灯效。')
    if contains_live(cfg):
        raise ValueError('整机预设不能包含实时接口。')
    return cfg


def as_scene(aura):
    """Expand an applied firmware effect using the same rules as ui.js asScene.

    A device-wide hardware mode must become a per-zone scene when even
    one of its three RGB zones changes. Never substitute sample settings.
    """
    if aura['mode'] == 'scene':
        return aura.copy()
    mode = 'wave' if aura['mode']=='turbo' else aura['mode']
    zone = dict(mode=mode, color=aura['color'], direction=aura['direction'],
                palette='mono' if mode in ('static','breathe','comet') else 'rainbow',
                rate=aura.get('rate', (0,10,17,25)[aura['speed']]), x=50, y=50, drift=0)
    return dict(target='aura',mode='scene',brightness=aura['brightness'],
                **{key:zone.copy() for key in RGB_KEYS})


def _check_pin(config, pinned):
    if type(pinned) is not bool:
        raise ValueError('请选择是否固定到托盘。')
    if pinned and contains_live(config):
        raise ValueError('含实时接口的预设不能固定到托盘。')
    if pinned and config['target'] == 'logo':
        raise ValueError('请将旧版徽标预设另存为 RGB 灯效后再固定。')


def checked_presets(records):
    """Validate and normalize preset records from local storage or a backup."""
    try:
        if not isinstance(records, list) or len(records) > MAX_PRESETS:
            raise ValueError()
        result = []
        seen = set()
        for row in records:
            key = uuid.UUID(hex=row['id']).hex
            if key in seen:
                raise ValueError()
            seen.add(key)
            config = validate_preset(row['config'])
            pinned = row.get('pinned', False)
            _check_pin(config, pinned)
            record = dict(id=key, name=safe_name(row['name']), config=config, pinned=pinned)
            if 'icon' in row:
                record['icon'] = preset_icon(row['icon'])
            result.append(record)
        return result
    except (AttributeError, TypeError, KeyError, RecursionError) as exc:
        raise ValueError("请检查预设格式。") from exc


def read_presets():
    if not STATE.is_file():
        return []
    try:
        if STATE.stat().st_size > MAX_PRESET_FILE:
            raise ValueError()
        return checked_presets(json.loads(STATE.read_text(encoding="utf-8"), object_pairs_hook=bridge._unique))
    except (ValueError, OSError, RecursionError) as exc:
        raise ValueError("预设文件读取失败，原文件已保留。") from exc


def save_presets(records):
    raw = json.dumps(records, ensure_ascii=False, indent=2).encode('utf-8')
    if len(raw) > MAX_PRESET_FILE:
        raise ValueError('预设文件过大，原文件已保留。')
    startup._write(STATE, raw)


def change_presets(op, data):
    presets = read_presets()
    if op == 'list':
        return presets
    current = None
    if op != 'save' or 'key' in data:
        current = next((row for row in presets if row['id'] == data.get('key')), None)
        if current is None:
            raise ValueError('预设已不存在，请重新选择。')
    if op == 'save':
        name = safe_name(data['name'])
        config = validate_preset(data['config'])
        if any(row is not current and row['name'].casefold() == name.casefold() for row in presets):
            raise ValueError('已有同名预设，请换个名称。')
        if current is None:
            if len(presets) >= MAX_PRESETS:
                raise ValueError('已保存 48 个预设，请先删除一个。')
            current = dict(id=uuid.uuid4().hex, pinned=False)
            presets.insert(0, current)
        current.update(name=name, config=config, pinned=data.get('pinned', current['pinned']))
        if 'icon' in data:
            current['icon'] = preset_icon(data['icon'])
    elif op == 'pin':
        current['pinned'] = data['pinned']
    elif op == 'remove':
        presets.remove(current)
    else:
        raise ValueError('不支持的操作。')
    if op != 'remove':
        _check_pin(current['config'], current['pinned'])
    save_presets(presets)
    return presets


def device_state(session):
    device=bridge.status()
    # Only the fixed desktop path is public. A checkout path can identify
    # the current account when the guide is copied into an external tool.
    device['liveDirectory']=str(BASE) if BASE == Path('/opt/rog-lighting') else ''
    device['autoAccess']=bool(getattr(session,'automatic',False))
    device['remembered']=bool(getattr(session,'remembered',False))
    device['canRemember']=bool(getattr(session,'can_remember',False))
    if session.ready():
        last=session.last
        device['legacyStrip']=device['autoAccess'] and 'auraStarted' not in last
        for key in ('aura','matrix'):
            if key in last:
                device[key]=device[key] and bool(last[key])
        if 'brightness' in last:
            device['brightnessWritable']=bool(last['brightness'])
    return device


def _item_order(count, shuffle):
    """One of each item per pass, with no repeat at a shuffle boundary."""
    order=list(range(count))
    previous=None
    while True:
        if shuffle and count>1:
            random.shuffle(order)
            if order[0]==previous:
                i=random.randrange(1,count)
                order[0],order[i]=order[i],order[0]
        yield from order
        previous=order[-1]


class _Playlist:
    def __init__(self,cfg):
        self.generation=uuid.uuid4().hex
        self.items=cfg['items']
        self.durations=cfg.get('durations') or [cfg['interval']]*len(self.items)
        self.stop=threading.Event()
        self.order=_item_order(len(self.items),cfg['order']=='random')
        self.next=next(self.order)

    def commit(self):
        # A slide gets its entire interval after the first frame succeeds.
        self.index,self.next=self.next,next(self.order)
        self.interval=self.durations[self.index]
        self.started=time.monotonic()

    def status(self):
        return dict(generation=self.generation,index=self.index,next=self.next,mode=self.items[self.index]['mode'],
                    interval=self.interval,elapsed=max(0,time.monotonic()-self.started))


class DeviceSession:
    """One unprivileged device session for the lifetime of the tray."""
    def __init__(self):
        self.proc=None
        self.last={}
        self.lock=threading.RLock()
        self.automatic=access.available()
        self.can_remember=access.account_supported()
        self.remembered=access.remembered()
        self.server=None
        self.live_frame=None
        self.playlist=None
        self.playlist_error=''

        self.prefs=None
        self.good={}

    def connect_settings(self):
        # Only the controlling session may restore. Standalone clients
        # and all preview windows stay independent of the user's startup file.
        self.prefs=startup.Preferences(STATE.parent,bridge)

    def settings(self,op,msg):
        if not getattr(self,'prefs',None):
            raise ValueError('此窗口无法写入启动设置。')
        with self.lock:
            if op=='set_startup':
                # Disabling login or removing a stored message must stay possible
                # after access was revoked or a controller disappeared.
                if msg.get('mode') in startup.RESTORE_MODES and not self.ready():
                    raise ValueError('首次应用灯效后可修改启动设置。')
                state=self.prefs.configure(msg.get('mode'),clear=msg.get('clear',False))
            else:
                state=self.prefs.read()
            return dict(ok=True,mode=state['mode'],effects=state['effects'],
                        planned=self.prefs.planned(state['effects']),
                        registered=self.prefs.registered())

    def _recover(self):
        if not self.prefs:
            return {}
        try:
            state=self.prefs.read()
        except (ValueError,OSError):
            return dict(warning='无法读取启动设置，本次未恢复。')
        if state['mode'] not in startup.RESTORE_MODES:
            return {}
        restored={}
        failures=[]
        for key,label in [('aura','RGB'),('matrix','点阵')]:
            cfg=state['effects'].get(key)
            if cfg is None:
                continue
            if not self.last.get(key):
                failures.append(label+' 控制器未就绪')
                continue
            if key=='aura' and cfg.get('mode')!='off' and not self.last.get('brightness'):
                failures.append('RGB 背光接口不可写')
                continue
            # Startup settings never grant permission to open a push socket.
            if cfg['mode']=='live' or any(i['mode']=='live' for i in cfg.get('items',())):
                failures.append(label+' 实时接口需手动开启')
                continue
            result=self._apply(cfg)
            if result.get('ok'):
                restored[key]=self.good[key]=cfg
            else:
                failures.append(label+' 恢复失败')
        print("Lighting restore",sorted(restored),"failed",len(failures),flush=True)
        warning='、'.join(failures)
        return dict(restored=restored,warning=warning)

    def ready(self):
        proc=self.proc
        return bool(proc and proc.poll() is None and self.last.get('ready'))

    def status(self):
        # A window can request a snapshot while a timed transition is
        # changing both live ownership and the device's displayed item.
        lock=getattr(self,'lock',None)
        if lock and self.ready():
            with lock:
                return self._status()
        return self._status()

    def _status(self):
        enabled=self.ready()
        server=getattr(self,'server',None)
        live=server.status() if server and enabled else {'active':False}
        if live.get('active'):
            live['frame']=self.live_frame
        # Both processes share Linux's monotonic clock. Convert at response
        # time so a reopened window picks up both independently running phases.
        now=time.monotonic()
        def elapsed(key):
            started=self.last.get(key) if enabled else None
            return max(0,now-started) if started is not None else None
        running=self.last.get('running',{}).copy() if enabled else {}
        errors=self.last.get('errors',{}).copy() if enabled else {}
        player=getattr(self,'playlist',None) if enabled else None
        if player:
            # Static drawings and firmware have no worker in the helper.
            # The desktop scheduler is still running for those slides.
            running['matrix']='playlist'
        if enabled and getattr(self,'playlist_error',''):
            errors['matrix']=self.playlist_error
        return dict(live=live,unlocked=enabled,auraElapsed=elapsed('auraStarted'),
                    matrixElapsed=elapsed('matrixStarted'),running=running,
                    errors=errors,playlist=player.status() if player else None)

    def _read(self,timeout):
        fd=self.proc.stdout.fileno()
        end=time.monotonic()+timeout
        buf=bytearray()
        while len(buf)<4096:
            if not select.select([fd],[],[],max(0,end-time.monotonic()))[0]:
                raise TimeoutError
            chunk=os.read(fd,4096-len(buf))
            if not chunk:
                code=self.proc.wait(timeout=2)
                if self.automatic and code==127:
                    raise RuntimeError('灯控授权未生效。请在本机活动桌面重试，或检查授权包。')
                if code==126:
                    raise RuntimeError('已取消认证。可以继续预览，稍后再应用。')
                if code in (64,65,66,67,68,69):
                    raise RuntimeError('灯控授权校验未通过。请检查当前账户或重新安装桌面版。')
                raise RuntimeError('设备会话未就绪，请从应用菜单启动并完成系统认证。')
            buf.extend(chunk)
            if buf.endswith(b'\n'):
                data=json.loads(buf)
                if not isinstance(data,dict):
                    raise ValueError
                # The separately installed, digest-checked helper predates the rename.
                if isinstance(data.get("error"),str):
                    data["error"]=data["error"].replace("灯光中心","控制中心")
                if data.get("ok") and data.get("ready"):
                    self.last=data
                return data
        raise ValueError

    def _end_live(self):
        old,self.server=self.server,None
        self.live_frame=None
        if old:
            old.close()

    def _send(self,data):
        message=(json.dumps(data,separators=(',',':'))+'\n').encode()
        if len(message)>4096:
            raise ValueError('灯光消息过长。')
        if self.proc.stdin.write(message)!=len(message):
            raise OSError
        return self._read(7)

    def _begin_live(self,brightness):
        spec=importlib.util.spec_from_file_location('lighting_updates',BASE/'live.py')
        mod=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        def on_update(cfg):
            with self.lock:
                if self.server is not server or not self.ready():
                    return dict(ok=False,error='实时接口未开启。')
                if (not isinstance(cfg,dict) or cfg.get('target')!='matrix' or
                        cfg.get('mode') not in ('text','icon','custom','clock','levels','scroll','alternate')):
                    return dict(ok=False,error='仅接收点阵内容。')
                try:
                    frame=bridge.validate(dict(cfg,brightness=cfg.get('brightness',brightness)))
                except (ValueError,TypeError):
                    return dict(ok=False,error='点阵消息格式无效。')
                try:
                    result=self._send(dict(op='push',config=frame))
                except (OSError,RuntimeError,ValueError,subprocess.TimeoutExpired):
                    self._close()
                    return dict(ok=False,error='设备断开，请重新打开。')
                if result.get('ok'):
                    self.live_frame=frame
                    return {'ok':True}
                return dict(ok=False,error='点阵写入失败。')
        server=mod.Server(on_update)
        server.start()
        self.server=server

    def _show_matrix(self,cfg,temporary=False):
        """Only individual settings cross the existing device protocol."""
        self._end_live()
        if cfg['mode']!='live':
            # Timed slides must not overwrite the fallback image on exit.
            # Releasing control to firmware is a regular apply, never a push.
            op='push' if temporary and cfg['mode']!='builtin' else 'apply'
            return self._send(dict(op=op,config=cfg))
        try:
            self._begin_live(cfg['brightness'])
        except (ValueError,RuntimeError,OSError):
            return dict(ok=False,error='实时接口无法启动，请检查是否已打开其他控制中心。')
        clock=dict(startup.CLOCK,brightness=cfg['brightness'])
        result=self._send(dict(op='push',config=clock))
        if result.get('ok'):
            self.live_frame=clock
        else:
            self._end_live()
        return result

    def _stop_playlist(self,error=''):
        if self.playlist:
            self.playlist.stop.set()
            self.playlist=None
            self.good.pop('matrix',None)
        self.playlist_error=error

    def _advance(self,player):
        # This daemon remains independent of browser timers. Never join it
        # under the device lock; the identity check also rejects a stale tick.
        while not player.stop.wait(max(0,player.started+player.interval-time.monotonic())):
            with self.lock:
                if self.playlist is not player:
                    return
                if not self.ready():
                    self._close()
                    return
                try:
                    result=self._show_matrix(player.items[player.next],temporary=True)
                    if not result.get('ok'):
                        self._stop_playlist('点阵轮播已停止。'+result.get('error','请重新应用。'))
                        return
                    player.commit()
                except (OSError,RuntimeError,ValueError,TypeError,subprocess.TimeoutExpired):
                    # After a pipe failure no delayed reply may be reused.
                    self._close()
                    return

    def _apply(self,cfg):
        if cfg['target']!='matrix':
            return self._send(dict(op='apply',config=cfg))
        # A validated matrix replacement ends the previous schedule. Even a
        # failed replacement must not allow its old timer to reopen live input.
        self._stop_playlist()
        if cfg['mode']!='playlist':
            return self._show_matrix(cfg)
        player=_Playlist(cfg)
        result=self._show_matrix(player.items[player.next],temporary=True)
        if result.get('ok'):
            player.commit()
            self.playlist=player
            if len(player.items)>1:
                threading.Thread(target=self._advance,args=(player,),daemon=True).start()
        return result

    def _close(self):
        self._stop_playlist()
        self._end_live()
        proc,self.proc=self.proc,None
        self.last={}
        if not proc:
            return
        try:
            proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            try:
                proc.terminate()
                proc.wait(timeout=1)
            except (OSError,subprocess.TimeoutExpired):
                try:
                    proc.kill()
                    proc.wait(timeout=1)
                except (OSError,subprocess.TimeoutExpired):
                    pass
        finally:
            proc.stdout.close()

    def close(self):
        with self.lock:
            self._close()

    def request(self, op, cfg=None, *, background=False):
        with self.lock:
            try:
                extra={}
                if op=='forget':
                    if not access.remembered():
                        return dict(ok=False,error='此账户没有可撤销的应用内授权。')
                    try:
                        result=subprocess.run(access.grant_command(revoke=True),cwd='/',
                            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=145)
                    except (OSError,subprocess.TimeoutExpired):
                        return dict(ok=False,error='撤销授权未完成，请重试。')
                    if result.returncode or access.remembered():
                        return dict(ok=False,error='已取消认证。' if result.returncode==126 else '撤销授权未完成，请重试。')
                    self._close()
                    self.good.clear()
                    if self.prefs:
                        self.prefs.pending.clear()
                    self.remembered=False
                    self.automatic=access.available()
                elif op in ('unlock','connect','remember'):
                    if not self.ready():
                        self._close()
                        automatic_before=self.automatic
                        self.automatic=access.available()
                        self.remembered=access.remembered()
                        if (background or (op=='unlock' and automatic_before)) and not self.automatic:
                            return dict(ok=False,device=device_state(self),unlocked=False,error='请在应用灯效时认证。')
                        granting=op=='remember' and not self.automatic
                        cmd=access.grant_command() if granting else access.command(self.automatic)
                        self.proc=subprocess.Popen(cmd,
                            stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL,cwd="/",bufsize=0)
                        response=self._read(10 if self.automatic else 145)
                        if not response.get("ok"):
                            if granting:
                                # The launcher stores the grant before opening USB.
                                # Use the same refresh path as a broken pipe.
                                raise RuntimeError(response.get('error') or '设备未连接。')
                            self._close()
                            return response
                        if granting:
                            self.remembered=access.remembered()
                            self.automatic=self.remembered
                            if not self.remembered:
                                extra['warning']='未能保存免密授权。'
                        # On first Apply the user approved only the current draft.
                        # Never restore a previous preset to either device here.
                        if op=='unlock':
                            extra=self._recover()
                elif not self.ready():
                    self._close()
                    return dict(ok=False,error="会话已结束，请重新应用灯效。",**self.status())
                else:
                    if op=="apply":
                        cfg=validate_config(cfg)
                        response=self._apply(cfg)
                    else:
                        response=self._send(dict(op='status'))
                    if not response.get('ok'):
                        return dict(response,device=device_state(self),**self.status())
                    if op=="apply" and cfg['target'] in ('aura','matrix') and cfg['mode']!='levels':
                        # Remember a playlist as a whole, never a timed slide
                        # or incoming live content. Preferences skips live items.
                        self.good[cfg['target']]=self.live_frame if cfg['mode']=='live' else cfg
                        if self.prefs:
                            try:
                                self.prefs.remember(cfg)
                            except (OSError,ValueError):
                                extra['warning']='灯效已发送，但未能更新下次启动的设置。'
                # Fast live-frame reads need the playhead, not another HID
                # enumeration. Keep hardware refreshes for health checks
                # and always reprobe on explicit requests and errors.
                if op=='stream_status' and time.monotonic()<getattr(self,'_next_probe',0):
                    return dict(ok=True,**self.status())
                result=dict(ok=True,device=device_state(self),**extra,**self.status())
                self._next_probe=time.monotonic()+4
                return result
            except (TimeoutError,subprocess.TimeoutExpired):
                reason='认证或灯控响应超时，请重新解锁。'
            except RuntimeError as e:
                reason=str(e)
            except (ValueError,OSError,TypeError):
                reason='灯控连接已中断，请重新解锁。'
            self._close()
            if op=='remember':
                # Permission may have been saved before the hardware disconnected.
                self.remembered=access.remembered()
                self.automatic=access.available()
                return dict(ok=False,error=reason,device=device_state(self),unlocked=False,running={})
            return dict(ok=False,error=reason,unlocked=False,running={})


