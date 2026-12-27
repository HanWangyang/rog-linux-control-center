#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in, same-user AniMe LED input. UTF-8 JSON, one line per AF_UNIX connection."""
import argparse
import fcntl
from functools import cache
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import socket
import stat
import struct
import sys
import threading
import time
import unicodedata

ICONS = ('heart', 'coffee', 'game', 'smile', 'bolt', 'music', 'car', 'moon')
LAYOUTS = ('diagonal', 'horizontal', 'vertical')
MOTIONS = ('still','scroll','type','rise','sand','bounce','pulse')
AXES = ('strip','physical')
SAND_ORDERS = ('sweep','rows','height')
FACES = ('clean','digital','bold')
SIZES = ('small','large')
TEXT_FACES = ('classic','pixel','light')
TEXT_SIZES = ('small','medium','large')
BAND_DEFAULT = dict(direction='right', angle=0, width=8, gap=0, floor=0, peak=225, rate=40)
LIMIT = 16384
INTERVAL = 0.05
INACTIVE = '实时接口未开启，请先在控制中心选择背盖点阵的实时接口并应用。'


def _now():
    # A meeting can end while the laptop is suspended.
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def _number(n, low, high):
    if type(n) is not int or not low <= n <= high:
        raise ValueError(f'数值应为 {low} 至 {high} 的整数。')
    return n


def _unique(pairs):
    if len(pairs) != len(dict(pairs)):
        raise ValueError('不能重复指定字段。')
    return dict(pairs)


def _decode(data):
    if not data or len(data) > LIMIT:
        raise ValueError('消息大小不正确。')
    try:
        obj = json.loads(data.decode('utf-8'), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise ValueError('请发送有效的 UTF-8 JSON 对象。') from None
    if type(obj) is not dict:
        raise ValueError('消息必须为 JSON 对象。')
    return obj


def _pack(msg):
    return json.dumps(msg, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode() + b'\n'


def _text_rate(text):
    width = max(sum(2 if unicodedata.east_asian_width(ch) in ('W', 'F') else 1 for ch in line)
                for line in text.split('\n'))
    return 50 if width > 6 else 0


@cache
def _dials():
    path = Path(__file__).resolve().with_name('dials.py')
    spec = importlib.util.spec_from_file_location('lighting_dials', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def capabilities():
    """Machine-readable contract. Contains no user content or device handles."""
    effects=dict(rate=[0,200],invert='boolean',motion=list(MOTIONS),axis=list(AXES),
                 axisWhen=['sand','rise'],sandOrder=list(SAND_ORDERS),sandOrderWhen=['sand'])
    timing=dict(intermittent='boolean',interval=[10,30,60],duration='integer 1..interval-1 seconds')
    bands=dict(defaults=BAND_DEFAULT,direction=['left','right'],angle=[0,180],width=[1,24],
               gap=[0,48],gapAuto=0,floor=[0,254],peak=[1,255],constraint='floor < peak',rate=[25,200])
    return dict(ok=True,version=3,limit=LIMIT,minIntervalMs=50,target='matrix',
                optional=dict(brightness=[1,3],ttl=[0,86400]),
                modes=dict(
                  text=dict(effects,text='1..60 characters',layout=list(LAYOUTS),lines=[1,2],
                            face=list(TEXT_FACES),size=list(TEXT_SIZES),timing=timing),
                  icon=dict(effects,icon=list(ICONS),motion=list(MOTIONS)+['arrows']),
                  clock=dict(seconds='boolean',layout=list(LAYOUTS[:2]),face=list(FACES),
                             size=list(SIZES),timeZone='UTC+08:00',timing=timing,
                             timezone=dict(default='Asia/Shanghai',format='local or IANA time zone name',
                                           examples=['local','UTC','America/New_York'])),
                  custom=dict(pixels='810 integers 0..255 or 1620 hex characters',
                              points='alternative [[led 1..810, gray 0..255], ...], unlisted LEDs off'),
                  levels=dict(levels='16 integers 0..255'),
                  scroll=bands,alternate=bands))


def coordinates():
    rows=[]
    for y in range(68):
        for d in reversed(range(min(15,1+y//2))):
            rows.append(dict(id=len(rows)+1,x=y-2*d,y=y,u=y-d,d=d))
    return dict(ok=True,leds=rows)


def _pixels(options):
    if 'points' in options:
        points=options.pop('points')
        if type(points)!=list or len(points)>810 or 'pixels' in options:
            raise ValueError('points 只接受一组灯号、灰度对，不能同时提供 pixels。')
        frame=bytearray(810)
        seen=set()
        for pair in points:
            if type(pair)!=list or len(pair)!=2:
                raise ValueError('每个点用 [灯号, 灰度] 表示。')
            index=_number(pair[0],1,810)
            if index in seen:raise ValueError('同一帧内不能重复指定灯号。')
            seen.add(index)
            frame[index-1]=_number(pair[1],0,255)
        return frame.hex()
    pixels=options.pop('pixels',None)
    if type(pixels)==list and len(pixels)==810:
        return bytes(_number(n,0,255) for n in pixels).hex()
    if type(pixels)==str and re.fullmatch('[0-9a-fA-F]{1620}',pixels):
        return pixels
    raise ValueError('请提供 810 个灰度值、1620 位十六进制串或 points 列表。')


def validate(msg):
    """Return (matrix configuration, lifetime). No paths, commands or device settings."""
    if type(msg) is not dict:
        raise ValueError('消息格式错误。')
    options = msg.copy()
    mode = options.pop('mode', None)
    ttl = _number(options.pop('ttl', 0), 0, 86400)
    if options.pop('target', 'matrix') != 'matrix':
        raise ValueError('仅支持点阵。')
    cfg = dict(target='matrix', mode=mode)
    if mode in ('text','clock') and 'timing' in options:
        t=options.pop('timing')
        if (type(t) is not dict or set(t) != {'intermittent','interval','duration'}
                or type(t['intermittent']) is not bool
                or type(t['interval']) is not int or t['interval'] not in (10,30,60)
                or type(t['duration']) is not int or not 1 <= t['duration'] < t['interval']):
            raise ValueError('请检查点阵显示方式、显示周期和每次亮灯时长。')
        cfg['timing']=t
    if 'brightness' in options:
        cfg['brightness']=_number(options.pop('brightness'),1,3)
    if mode in ('text','icon'):
        if 'motion' in options:
            allowed = MOTIONS + (('arrows',) if mode == 'icon' else ())
            cfg['motion'] = options.pop('motion')
            if cfg['motion'] not in allowed:
                raise ValueError('此模式不支持这个动效。')
            options.setdefault('rate', 0 if cfg['motion']=='still' else 100)
        if 'axis' in options:
            cfg['axis'] = options.pop('axis')
            if cfg.get('motion') not in ('rise','sand') or cfg['axis'] not in AXES:
                raise ValueError('仅向上堆叠和流沙落下可选择沿斜带或物理竖直。')
        if 'sandOrder' in options:
            cfg['sandOrder']=options.pop('sandOrder')
            if cfg.get('motion')!='sand' or cfg['sandOrder'] not in SAND_ORDERS:
                raise ValueError('sandOrder 仅用于 sand，可选 sweep、rows、height。')
        if 'invert' in options:
            cfg['invert'] = options.pop('invert')
            if type(cfg['invert']) is not bool:
                raise ValueError('反色开关无效。')
    if mode == 'text':
        for field,values in [('face',TEXT_FACES),('size',TEXT_SIZES)]:
            if field in options:
                cfg[field]=options.pop(field)
                if cfg[field] not in values:raise ValueError('文字字体或字号无效。')
        text = options.pop('text', None)
        if (type(text) is not str or not text.strip() or len(text) > 60 or text.count('\n') > 1 or
                any(c != '\n' and unicodedata.category(c) in ('Cc','Cf','Cs','Zl','Zp') for c in text)):
            raise ValueError('文字应为 1 至 60 个字符，最多换行一次，不能含其他控制符。')
        layout = options.pop('layout', 'diagonal')
        lines = _number(options.pop('lines', 2 if '\n' in text else 1), 1, 2)
        if layout not in LAYOUTS or ('\n' in text and lines != 2):
            raise ValueError('布局无效，含换行的文字请选择双行。')
        cfg.update(text=text, layout=layout, lines=lines,
                   rate=_number(options.pop('rate', _text_rate(text)), 0, 200))
    elif mode == 'clock':
        layout, seconds = options.pop('layout', 'diagonal'), options.pop('seconds', False)
        if layout not in LAYOUTS[:2] or type(seconds) is not bool:
            raise ValueError('时间只支持斜向或横向布局，秒钟开关须为布尔值。')
        cfg.update(layout=layout, seconds=seconds)
        if 'timezone' in options:
            cfg['timezone'] = options.pop('timezone')
            _dials().clock_zone(cfg['timezone'])
        for field,values in [('face',FACES),('size',SIZES)]:
            if field in options:
                cfg[field]=options.pop(field)
                if cfg[field] not in values:
                    raise ValueError('时间字体或字号无效。')
    elif mode == 'icon':
        icon = options.pop('icon', None)
        if icon not in ICONS:
            raise ValueError('未知图标。')
        cfg.update(icon=icon, rate=_number(options.pop('rate', 60), 0, 200))
    elif mode == 'levels':
        levels = options.pop('levels', None)
        if type(levels) is not list or len(levels) != 16:
            raise ValueError('音柱需要 16 个 0 至 255 的整数。')
        cfg['levels'] = [_number(v, 0, 255) for v in levels]
    elif mode in ('scroll','alternate'):
        cfg['direction']=options.pop('direction','right')
        if cfg['direction'] not in ('left','right'):raise ValueError('条纹方向无效。')
        for field,lo,hi in [('rate',25,200),('angle',0,180),('width',1,24),('gap',0,48),('floor',0,254),('peak',1,255)]:
            cfg[field]=_number(options.pop(field,BAND_DEFAULT[field]),lo,hi)
        if cfg['floor']>=cfg['peak']:raise ValueError('暗部灰度须小于亮部。')
    elif mode == 'custom':
        cfg['pixels']=_pixels(options)
    else:
        raise ValueError('未知模式。')
    if options:
        raise ValueError('此模式包含不支持的字段。')
    return cfg, ttl


def _endpoint():
    root = Path(os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}')
    return root / 'rog-lighting' / 'live.sock'


def _check(path, create=False):
    if os.getuid() != os.geteuid() or os.getuid() == 0:
        raise ValueError('请用当前桌面普通用户运行。')
    if not path.is_absolute() or len(os.fsencode(path)) > 107:
        raise ValueError('用户运行目录路径无效或过长。')
    for folder in (path.parent.parent, path.parent):
        if create and folder == path.parent:
            folder.mkdir(mode=0o700, exist_ok=True)
        info = folder.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError('用户运行目录必须为本人所有的私有目录。')


def _peer(conn):
    cred = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize('3i'))
    if struct.unpack('3i', cred)[1] != os.getuid():
        raise ValueError('只接受同一用户的连接。')


def _read(conn, timeout):
    _peer(conn)
    deadline = _now() + timeout
    data = bytearray()
    while len(data) <= LIMIT:
        wait = deadline - _now()
        if wait <= 0:
            raise TimeoutError
        conn.settimeout(wait)
        chunk = conn.recv(LIMIT + 1 - len(data))
        if not chunk:
            break
        data += chunk
        if b'\n' in chunk:
            if data.endswith(b'\n') and data.count(b'\n') == 1:
                return _decode(data[:-1])
            break
    raise ValueError('每个连接只接收一行 JSON，最多 16384 字节。')


def _reply(conn, msg):
    with conn:
        try:
            conn.settimeout(.15)
            conn.sendall(_pack(msg))
        except (OSError, ValueError):
            pass


def send(msg):
    """Submit one update from a local Python application, without a network listener."""
    if msg not in ({'op':'status'},{'op':'schema'}):
        validate(msg)
    data = _pack(msg)
    if len(data) > LIMIT+1:
        raise ValueError('消息过长。')
    endpoint = _endpoint()
    _check(endpoint)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(1)
        conn.connect(str(endpoint))
        _peer(conn)
        conn.sendall(data)
        return _read(conn, 8)


class Server:
    """One instance per live display. No queuing or callback while holding a lock."""
    def __init__(self, on_update):
        self._publish = on_update
        self._path = _endpoint()
        self._lock = threading.RLock()
        self._listener = self._directory = self._identity = None
        self._active = self._busy = False
        self._last = self._latest = self._expires = None
        self._updates = self._next = 0
        self._error = None

    def start(self):
        with self._lock:
            if self._active:
                return self
            if self._busy:
                raise RuntimeError('上一次点阵更新尚未完成。')
            _check(self._path, True)
            try:
                self._directory = os.open(self._path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                fcntl.flock(self._directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
                try:
                    info = self._path.lstat()
                except FileNotFoundError:
                    pass
                else:
                    if info.st_uid != os.getuid() or not stat.S_ISSOCK(info.st_mode):
                        raise RuntimeError('接口路径被其他文件占用。')
                    # Remove only a stale socket left by a crashed instance.
                    with socket.socket(socket.AF_UNIX) as probe:
                        probe.settimeout(.1)
                        try:
                            probe.connect(str(self._path))
                        except ConnectionRefusedError:
                            self._path.unlink()
                        else:
                            raise RuntimeError('实时接口已被占用。')
                listener = self._listener = socket.socket(socket.AF_UNIX)
                listener.bind(str(self._path))
                self._identity = self._path.lstat()
                self._path.chmod(0o600)
                listener.listen(4)
                listener.settimeout(.1)
                self._active = True
                self._updates = self._next = 0
                self._last = self._latest = self._expires = self._error = None
                threading.Thread(target=self._serve, args=(listener,), daemon=True).start()
            except Exception as e:
                self.close()
                if isinstance(e, OSError):
                    raise RuntimeError('无法启动点阵接口，请检查是否已有其他实例。') from e
                raise
        return self

    def close(self):
        with self._lock:
            self._active = False
            self._expires = None
            if self._listener is not None:
                self._listener.close()
                self._listener = None
            try:
                if self._identity and os.path.samestat(self._identity, self._path.lstat()):
                    self._path.unlink()
            except FileNotFoundError:
                pass
            finally:
                self._identity = None
                if self._directory is not None:
                    os.close(self._directory)
                    self._directory = None

    def status(self):
        with self._lock:
            now = _now()
            return dict(active=self._active, path=str(self._path), busy=self._busy, updates=self._updates,
                        latest=self._latest, error=self._error,
                        secondsAgo=int(now-self._last) if self._last is not None else None,
                        expiresIn=max(0,math.ceil(self._expires-now)) if self._expires is not None else None)

    def _serve(self, listener):
        while self._listener is listener:
            with self._lock:
                if self._listener is not listener:
                    break
                if self._expires is not None and _now() >= self._expires and not self._busy:
                    self._begin(listener, None, *validate({'mode':'clock','seconds':True}))
            try:
                conn, _ = listener.accept()
            except TimeoutError:
                continue
            except OSError:
                with self._lock:
                    if self._listener is listener:
                        self.close()
                break
            try:
                msg = _read(conn,.2)
                if msg == {'op':'status'}:
                    _reply(conn, dict(ok=True, **self.status()))
                elif msg == {'op':'schema'}:
                    _reply(conn, capabilities())
                else:
                    self._begin(listener, conn, *validate(msg))
            except (ValueError,OSError) as e:
                _reply(conn, dict(ok=False, error=str(e) if isinstance(e, ValueError) else '连接超时。'))

    def _begin(self, listener, conn, cfg, ttl):
        with self._lock:
            if not self._active or listener is not self._listener:
                error = INACTIVE
            elif self._busy or (conn and _now() < self._next):
                error = '更新过快，请稍后发送最新内容。'
            else:
                self._busy = True
                self._next = _now()+INTERVAL
                if conn is None:
                    self._expires = None
                threading.Thread(target=self._update, args=(listener, conn, cfg, ttl), daemon=True).start()
                return
        if conn:
            _reply(conn, dict(ok=False, error=error, retryMs=50))

    def _update(self, listener, conn, cfg, ttl):
        try:
            with self._lock:
                if self._listener is not listener:
                    raise RuntimeError
            result = self._publish(cfg)
            success = result.get('ok') is True
            error = None if success else str(result.get('error') or '本次更新未生效。')[:128]
        except Exception:
            success, error = False, '更新失败，请检查点阵接口是否开启。'
        with self._lock:
            self._busy = False
            if listener is self._listener:
                self._error = error
                if success:
                    self._last = _now()
                    self._updates += 1
                    self._latest = cfg['mode']
                    self._expires = self._last+ttl if ttl else None
            else:
                success, error = False, INACTIVE
        if conn:
            _reply(conn, dict(ok=True, mode=cfg['mode']) if success else dict(ok=False,error=error))


def main():
    parser=argparse.ArgumentParser(description='ROG 背盖点阵实时接口，先在控制中心应用实时接口模式。',
                                   epilog='示例  python3 live.py text "开会中" --ttl 1800')
    commands=parser.add_subparsers(dest='command',required=True,metavar='命令')
    commands.add_parser('status',help='查询接口状态')
    commands.add_parser('schema',help='离线列出模式、字段与取值范围')
    commands.add_parser('map',help='离线列出 810 颗灯的编号、背盖和展开图坐标')
    commands.add_parser('check',help='离线校验标准输入的一条 JSON，不发送')
    commands.add_parser('send',help='从标准输入读取一条 UTF-8 JSON 消息')
    text=commands.add_parser('text',help='显示状态、文字或颜文字')
    text.add_argument('--face',choices=TEXT_FACES)
    text.add_argument('--size',choices=TEXT_SIZES)
    text.add_argument('text',help='最多 60 个字符，可以换行一次')
    text.add_argument('--layout',choices=LAYOUTS,help='斜向、横向或竖向')
    text.add_argument('--lines',choices=(1,2),type=int,help='单行或双行')
    clock=commands.add_parser('clock',help='显示时钟，默认北京时间')
    clock.add_argument('--timezone',metavar='ZONE',help='local 跟随电脑时区，也可填 UTC、Asia/Tokyo 等 IANA 时区名')
    clock.add_argument('--face',choices=FACES)
    clock.add_argument('--size',choices=SIZES)
    clock.add_argument('--layout',choices=LAYOUTS[:2],help='斜向或横向')
    clock.add_argument('--seconds',action='store_true',help='显示秒')
    icon=commands.add_parser('icon',help='显示图标')
    icon.add_argument('icon',choices=ICONS)
    levels=commands.add_parser('levels',help='显示 16 个 0 至 255 的音柱高度')
    levels.add_argument('levels',type=int,nargs=16,metavar='值')
    bitmap=commands.add_parser('pixels',help='显示 810 个灰度值的十六进制串')
    bitmap.add_argument('pixels',nargs='?',help='1620 个十六进制字符，省略时从标准输入读取')
    for cmd in (text,icon):
        cmd.add_argument('--motion',choices=MOTIONS + (('arrows',) if cmd is icon else ()))
        cmd.add_argument('--axis', choices=AXES, help='rise 或 sand 的方向，strip 沿斜带，physical 物理竖直')
        cmd.add_argument('--sand-order',dest='sandOrder',choices=SAND_ORDERS,
                         help='仅 sand。sweep 从左到右，rows 文字各字同步、图标逐行同步、反色整行逐层，height 按背盖高度')
        cmd.add_argument('--invert',action='store_true',default=None,help='亮底暗字')
        cmd.add_argument('--rate',type=int,help='0 为静止，1 至 200 为动画速率')
    scroll=commands.add_parser('scroll',help='流动条纹')
    alternate=commands.add_parser('alternate',help='对向光带')
    for cmd in (scroll,alternate):
        cmd.add_argument('--direction',choices=('left','right'))
        cmd.add_argument('--gap',type=int,help='亮条之间的间隔，1 至 48 列，0 自动')
        for field in ('angle','width','floor','peak','rate'):
            cmd.add_argument('--'+field,type=int)
    for cmd in (text,clock,icon,levels,bitmap,scroll,alternate):
        cmd.add_argument('--brightness',type=int,help='本次点阵亮度 1 至 3，默认沿用界面档位')
        cmd.add_argument('--ttl',type=int,help='1 至 86400 秒后显示时钟，默认持续至下次更新')
    fields=vars(parser.parse_args())
    name=fields.pop('command')
    try:
        if name in ('schema','map'):
            print(json.dumps(capabilities() if name=='schema' else coordinates(),ensure_ascii=False))
            return 0
        if name=='status':
            msg={'op':'status'}
        elif name in ('send','check'):
            msg=_decode(sys.stdin.buffer.readline(LIMIT+1))
            if name=='check':
                cfg,ttl=validate(msg)
                print(json.dumps(dict(ok=True,config=cfg,ttl=ttl),ensure_ascii=False))
                return 0
        else:
            if name=='pixels' and fields['pixels'] is None:
                fields['pixels']=sys.stdin.buffer.readline(1622).decode('ascii').strip()
            msg={k:v for k,v in fields.items() if v is not None}
            msg['mode']='custom' if name=='pixels' else name
        result=send(msg)
    except TimeoutError:
        result=dict(ok=False,error='连接超时，请确认控制中心当前状态。')
    except OSError:
        result=dict(ok=False,active=False,error=INACTIVE)
    except ValueError as e:
        result=dict(ok=False,error=str(e))
    print(json.dumps(result,ensure_ascii=False))
    return 0 if result.get('ok') else 1


if __name__=='__main__':
    sys.exit(main())
