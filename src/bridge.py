#!/usr/bin/python3 -I
"""Single-operation lighting helper for the G835LW desktop app.

Read-only: python3 -I -S bridge.py --check
Validate:  python3 -I -S bridge.py validate BASE64URL_JSON
Write:     pkexec /usr/bin/python3 -I -S /absolute/path/bridge.py apply BASE64URL_JSON

No input contains device paths, file names, raw commands or user IDs. Only
the two verified local light interfaces and their keyboard LED are supported.
"""
import base64
import binascii
from functools import cache
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import pwd
import re
import signal
import stat
import sys
import time
from types import ModuleType

DRIVER = Path(__file__).resolve().with_name("rog-lights.py")
DRIVER_SHA256 = "92676ef45092248dffc24476e808862952f879b9cd73087536b1379520edbe2e"
LED = Path("/sys/class/leds/asus::kbd_backlight")
WMI = Path("/sys/devices/platform/asus-nb-wmi")
WMI_DRIVER = Path("/sys/bus/platform/drivers/asus-nb-wmi")
MODES = {"wave": 3, "cycle": 2, "breathe": 1, "comet": 11, "static": 0}
DIRECTIONS = {"right": 0, "left": 1, "up": 2, "down": 3}
SPEEDS = {1: 0xe1, 2: 0xeb, 3: 0xf5}
FIELDS = {
    "aura": {"target", "mode", "speed", "direction", "brightness", "color"},
    "logo": {"target", "color", "keyboard", "bar"},
    "matrix": {"target", "mode", "brightness"},
}


def _driver():
    # Load exactly the reviewed bytes, never a cached .pyc or another search path.
    source = DRIVER.read_bytes()
    if hashlib.sha256(source).hexdigest() != DRIVER_SHA256:
        raise RuntimeError("灯光驱动和面板版本不匹配，请使用同一份安装包中的文件。")
    return _verified_driver(source)


@cache
def _verified_driver(source):
    # Only the one digest-pinned source reaches here. Cache code, never
    # hardware identity, handles, permissions or the result of a probe.
    module = ModuleType("rog_lights")
    exec(compile(source, str(DRIVER), "exec"), module.__dict__)
    return module


SCENE_MODES = ("wave","cycle","static","breathe","comet","off","curtain","ripple","vortex","aurora","stars","sweep")
SCENE_FIELDS = {"mode","palette","color","rate","x","y","drift","direction"}
SIGN_FIELDS = {"text":{"text","layout","lines","rate"}, "clock":{"seconds","layout"},
               "icon":{"icon","rate"}, "levels":{"levels"}, "live":set()}

def _between(value, low, high):
    return type(value) is int and low <= value <= high

@cache
def _dials():
    spec = importlib.util.spec_from_file_location('lighting_dials', DRIVER.with_name('dials.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def _zone(z):
    if not (type(z) is dict and set(z)==SCENE_FIELDS and z['mode'] in SCENE_MODES
            and z['direction'] in ('left','right','up','down','ne','nw','se','sw')
            and z['palette'] in ('rainbow','ocean','sunset','forest','neon','mono')
            and type(z['color']) is str and re.fullmatch(r'#[0-9a-fA-F]{6}',z['color'])
            and _between(z['rate'],10,200) and _between(z['drift'],-100,100)
            and _between(z['x'],0,100) and _between(z['y'],0,100)):
        raise ValueError('灯区颜色、模式或速度无效。')

def _sign(c):
    mode=c['mode']
    # Older presets do not have any of the optional styling fields.
    required=FIELDS['matrix']|SIGN_FIELDS[mode]
    extra={'text':{'motion','invert','axis','sandOrder','face','size'},'icon':{'motion','invert','axis','sandOrder'},'clock':{'face','size','timezone'}}.get(mode,set())
    if mode in ('text','clock') and 'timing' in c:
        t = c['timing']
        if (type(t) is not dict or set(t) != {'intermittent','interval','duration'}
                or type(t['intermittent']) is not bool
                or type(t['interval']) is not int or t['interval'] not in (10,30,60)
                or not _between(t['duration'],1,t['interval']-1)):
            raise ValueError('请检查点阵显示方式、显示周期和每次亮灯时长。')
        extra.add('timing')
    if not required<=set(c)<=required|extra or not _between(c['brightness'],1,3):
        raise ValueError('点阵参数或亮度无效。')
    motions=('still','scroll','type','rise','sand','bounce','pulse')
    if mode=='icon': motions+=('arrows',)
    if 'motion' in c and c['motion'] not in motions:
        raise ValueError('请选择可用的点阵动效。')
    if 'axis' in c and (c.get('motion') not in ('rise','sand') or c['axis'] not in ('strip','physical')):
        raise ValueError('仅向上堆叠和流沙落下可选择沿斜带或物理竖直。')
    if 'sandOrder' in c and (c.get('motion')!='sand' or c['sandOrder'] not in ('sweep','rows','height')):
        raise ValueError('只有流沙落下支持从左到右、整行逐层或按背盖高度。')
    if 'invert' in c and type(c['invert']) is not bool:
        raise ValueError('反色开关无效。')
    if mode=='clock' and (c.get('face','clean') not in ('clean','digital','bold') or
                          c.get('size','large') not in ('small','large')):
        raise ValueError('时间字体或字号无效。')
    if 'rate' in c and not _between(c['rate'],0,200):
        raise ValueError('播放速度无效。')
    if mode=='text':
        if c.get('face','classic') not in ('classic','pixel','light') or c.get('size','large') not in ('small','medium','large'):
            raise ValueError('请选择可用的文字字体与字号。')
        text=c['text']
        if (not _between(c['lines'],1,2) or c['layout'] not in ('diagonal','horizontal','vertical')
                or type(text) is not str or not 1<=len(text)<=60 or not text.strip()
                or text.count('\n')>1 or re.search(r'[\x00-\x09\x0b-\x1f\x7f-\x9f\ud800-\udfff]', text)):
            raise ValueError('请输入 1 到 60 个字符，最多可换行一次。')
    if mode=='clock' and (type(c['seconds']) is not bool or c['layout'] not in ('horizontal','diagonal')):
        raise ValueError('时钟格式无效。')
    if mode=='clock' and 'timezone' in c:
        _dials().clock_zone(c['timezone'])
    if mode=='icon' and c['icon'] not in ('heart','coffee','game','smile','bolt','music','car','moon'):
        raise ValueError('请选择有效的图标。')
    if mode=='levels' and (type(c['levels']) is not list or len(c['levels'])!=16 or
                           any(not _between(v,0,255) for v in c['levels'])):
        raise ValueError('需要 16 个 0 到 255 的柱高。')
    return c


def validate(payload):
    """Strictly validate an already-decoded setting before starting authentication."""
    if type(payload) is not dict or type(payload.get("target")) is not str:
        raise ValueError("请选择灯光区域。")
    target = payload["target"]
    if target not in FIELDS:
        raise ValueError("请选择支持的灯区。")
    fields = FIELDS[target]
    mode = payload.get("mode")
    if target == 'aura' and mode=='scene':
        if set(payload)!={'target','mode','brightness','keyboard','bar','eye'} or not _between(payload['brightness'],1,3):
            raise ValueError('RGB 分区或亮度无效。')
        for k in ('keyboard','bar','eye'):
            _zone(payload[k])
        return payload
    if target=='matrix' and type(mode) is str and mode in SIGN_FIELDS:
        return _sign(payload)
    if target == "aura" and mode == "turbo":
        fields = fields | {"rate"}
    elif target == "matrix":
        if mode == "custom":
            fields = fields | {"pixels"}
        elif mode in ("alternate","scroll"):
            extra={'direction','angle','width','gap','floor','peak'}
            fields = fields | (set(payload)&extra)
            if mode=='alternate' or 'rate' in payload:
                fields=fields|{'rate'}
            if (payload.get('direction','right') not in ('left','right')
                    or not _between(payload.get('angle',0),0,180)
                    or not _between(payload.get('width',8),1,24)
                    or not _between(payload.get('gap',0),0,48)
                    or not _between(payload.get('floor',0),0,254)
                    or not _between(payload.get('peak',225),1,255)
                    or payload.get('floor',0)>=payload.get('peak',225)):
                raise ValueError('请检查光带方向、角度、宽度与间隔，暗部须低于亮部。')
    if set(payload) != fields:
        raise ValueError("灯光区域或参数不正确。")
    if "rate" in fields and (type(payload["rate"]) is not int or not 25 <= payload["rate"] <= 200):
        raise ValueError("速度范围为每秒 0.25 至 2 个周期。")
    if "pixels" in fields and (type(payload["pixels"]) is not str or
                               not re.fullmatch(r"[0-9A-Fa-f]{1620}", payload["pixels"])):
        raise ValueError("点阵必须包含 810 个灰度值。")
    for key in ("speed", "brightness"):
        if key in payload and (type(payload[key]) is not int or payload[key] not in (1, 2, 3)):
            raise ValueError("亮度和速度只能选择低、中、高三档。")
    for key in ("color", "keyboard", "bar"):
        if key in payload and (type(payload[key]) is not str or
                               not re.fullmatch(r"#[0-9A-Fa-f]{6}", payload[key])):
            raise ValueError("请输入六位十六进制颜色，如 #00B0FF。")
    if target == "aura":
        if type(payload["mode"]) is not str or payload["mode"] not in (*MODES, "turbo", "off"):
            raise ValueError("请选择可用的 Aura 灯效。")
        if type(payload["direction"]) is not str or payload["direction"] not in DIRECTIONS:
            raise ValueError("灯效方向无效。")
    elif target == "matrix" and (type(payload["mode"]) is not str or
                                 payload["mode"] not in ("builtin", "scroll", "alternate", "custom", "off")):
        raise ValueError("请选择可用的点阵模式。")
    return payload


def _unique(items):
    if len(dict(items)) != len(items):
        raise ValueError("灯光参数重复。")
    return dict(items)


def decode(token):
    if not 1 <= len(token) <= 3000 or not re.fullmatch(r"[A-Za-z0-9_-]+={0,2}", token):
        raise ValueError("灯光参数编码无效。")
    try:
        data = base64.b64decode(token + "=" * (-len(token) % 4), altchars=b"-_", validate=True)
        canonical = base64.urlsafe_b64encode(data).decode("ascii")
        if token not in (canonical, canonical.rstrip("=")):
            raise ValueError
        payload = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
    except (ValueError, binascii.Error, RecursionError):
        raise ValueError("无法解析灯光参数。") from None
    return validate(payload)


def _brightness_path(node):
    """Accept only the verified 19b6 or this board's ASUS platform LED."""
    path = LED / "brightness"
    # identify("19b6") has already checked the board, interface and report
    # descriptor. Linux can expose its keyboard LED on the WMI parent instead.
    # Check exact sysfs identities, never just a matching LED or driver name.
    parent = LED / "device"
    if not parent.samefile(node / "device") and not (
            parent.resolve(strict=True) == WMI and
            LED.resolve(strict=True) == WMI / "leds" / "asus::kbd_backlight" and
            (parent / "driver").resolve(strict=True) == WMI_DRIVER and
            (WMI_DRIVER / "asus-nb-wmi").samefile(parent)):
        raise RuntimeError("键盘背光设备不匹配，已停止。")
    if (LED / "max_brightness").read_text().strip() != "3":
        raise RuntimeError("键盘背光设备不匹配，已停止。")
    if not stat.S_ISREG(path.lstat().st_mode):
        raise RuntimeError("键盘背光接口异常。")
    return path


def status():
    """Return HID recognition and the kernel's brightness cache, never guessed effects."""
    state = {"aura": False, "matrix": False, "brightness": None}
    driver = _driver()
    for name, pid in (("aura", "19b6"), ("matrix", "193b")):
        try:
            node = driver.identify(pid)
            state[name] = True
            if name == "aura":
                level = _brightness_path(node).read_text().strip()
                if level in ("0", "1", "2", "3"):
                    state["brightness"] = int(level)
        except (OSError, RuntimeError, ValueError):
            pass
    return state


def _identity():
    if os.geteuid() != 0:
        return None
    text = os.environ.get("PKEXEC_UID", os.environ.get("SUDO_UID", ""))
    if not re.fullmatch("[1-9][0-9]{0,9}", text) or int(text) >= 2**32 - 1:
        raise RuntimeError("请从普通用户桌面发起授权。")
    uid = int(text)
    try:
        gid = pwd.getpwuid(uid).pw_gid
    except (KeyError, OverflowError):
        raise RuntimeError("找不到发起授权的用户。") from None
    if gid <= 0:
        raise RuntimeError("请使用普通用户账户。")
    return uid, gid


def _drop(identity):
    if identity is None:
        return
    uid, gid = identity
    os.setgroups([])
    os.setresgid(gid, gid, gid)
    os.setresuid(uid, uid, uid)
    if os.getresuid() != (uid,) * 3 or os.getresgid() != (gid,) * 3 or os.getgroups():
        raise RuntimeError("未能放弃管理员权限，已停止。")


def _open_brightness(driver, level=None):
    path = _brightness_path(driver.identify("19b6"))
    current_level = path.read_text().strip()
    if current_level not in ("0", "1", "2", "3"):
        raise RuntimeError("无法确认键盘背光亮度，已停止。")
    if level is not None and current_level == str(level):
        return None
    fd = os.open(path, os.O_WRONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        current = _brightness_path(driver.identify("19b6"))
        if not os.path.samestat(current.lstat(), os.fstat(fd)):
            raise RuntimeError("键盘背光设备已变化，已停止。")
        return fd
    except BaseException:
        os.close(fd)
        raise


def _rgb(value):
    return bytes.fromhex(value[1:])


def _direct(lights, keyboard, bar, logo):
    # G835 direct mode, matching rog-lights.py / G-Helper app/USB/Aura.cs.
    lights.aura(bytes.fromhex("5d bc 00"), True)
    time.sleep(.05)
    for offset in range(0, 167, 16):
        count = min(16, 167 - offset)
        header = bytes([0x5d, 0xbc, 0, 1, 1, 1, offset, count, 0])
        lights.aura(header + keyboard * count, True)
    lights.aura(bytes.fromhex("5d bc 02 01 00 00 00 00 00") + bar * 12, True)
    zones = logo + bytes(3) + bar * 6 + bytes(3) + bar * 2
    lights.aura(bytes.fromhex("5d bc 00 01 04 00 00 00 00") + zones, True)


def _aura(lights, config, save=True):
    mode = config["mode"]
    if mode == "off":
        _direct(lights, bytes(3), bytes(3), bytes(3))
        return
    # asusctl 6.5.0 rog-aura/src/builtin_modes.rs. For the two rainbow modes
    # preserve the original tested packet's unused first color.
    color = bytes.fromhex("a6 00 00") if mode in ("wave", "cycle") else _rgb(config["color"])
    direction = DIRECTIONS[config["direction"]] if mode == "wave" else 0
    packet = (bytes([0x5d, 0xb3, 0, MODES[mode]]) + color +
              bytes([SPEEDS[config["speed"]], direction]))
    for feature in (False, True):
        try:
            for message in (packet, b"\x5d\xb5") + ((b"\x5d\xb4",) if save else ()):
                lights.aura(message, feature)
            return
        except OSError:
            if feature:
                raise


def _matrix(lights, config):
    lights.init_panel()
    if config["mode"] == "off":
        lights.panel("off")
        return

    def enable(custom):
        animation = bytes([0xc4, 1, 0x80 if custom else 0])
        lights.matrix(animation)
        lights.matrix(b"\xc3\x01\x00")
        lights.matrix(bytes([0xc0, 4, config["brightness"]]))
        lights.matrix(animation)

    if config["mode"] == "scroll":
        try:
            enable(True)
            lights.scroll(12)
        finally:
            enable(False)
    else:
        enable(False)


def apply(payload):
    validate(payload)
    target = payload["target"]
    if payload.get("mode") in ("turbo", "custom", "alternate","scene",*SIGN_FIELDS) or "rate" in payload:
        raise ValueError("该灯效需要在灯光中心的会话中应用。")
    pid = "193b" if target == "matrix" else "19b6"
    identity = _identity()
    driver = _driver()
    led = None
    hid = driver.open_device(pid)
    try:
        if target == "aura" and payload["mode"] != "off":
            led = _open_brightness(driver)
        _drop(identity)
        lights = driver.Lights({pid: hid})
        if led is not None:
            data = f'{payload["brightness"]}\n'.encode("ascii")
            if os.write(led, data) != len(data):
                raise OSError("键盘亮度未完整写入。")
            time.sleep(.05)
        if target == "matrix":
            _matrix(lights, payload)
        elif target == "logo":
            _direct(lights, _rgb(payload["keyboard"]), _rgb(payload["bar"]), _rgb(payload["color"]))
        else:
            _aura(lights, payload)
    finally:
        os.close(hid)
        if led is not None:
            os.close(led)


def _interrupt(*_):
    raise KeyboardInterrupt


def main(argv):
    if argv == ["--check"]:
        return status()
    if len(argv) != 2 or argv[0] not in ("apply", "validate"):
        raise ValueError("请选择有效的灯光命令。")
    payload = decode(argv[1])
    if argv[0] == "apply":
        for sig in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, _interrupt)
        apply(payload)
    return {"ok": True}


if __name__ == "__main__":
    try:
        result = main(sys.argv[1:])
    except (ValueError, RuntimeError) as error:
        result = {"ok": False, "error": str(error)}
    except PermissionError:
        result = {"ok": False, "error": "无法访问灯光设备，请检查系统授权。"}
    except FileNotFoundError:
        result = {"ok": False, "error": "找不到灯光设备或驱动文件，请重新检测。"}
    except OSError:
        result = {"ok": False, "error": "设备读写未完成，部分灯光可能已切换，请重新应用。"}
    except KeyboardInterrupt:
        result = {"ok": False, "error": "灯光操作已中断。"}
    except Exception:
        result = {"ok": False, "error": "灯光操作出现异常，请检查驱动版本。"}
    print(json.dumps(result, separators=(",", ":")))
    sys.exit(1 if result.get("ok") is False else 0)
