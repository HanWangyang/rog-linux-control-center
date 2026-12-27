"""One window, one authorization. No sockets, no input before permanent privilege drop."""
from contextlib import nullcontext
import importlib.util
import json
import os
from pathlib import Path
import signal
import sys
import threading
import time

ROOT = Path(__file__).resolve().parent


def local_module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


b = local_module("bridge")
DEFAULT_WAVE = dict(target="aura", mode="wave", color="#FF3855", speed=2,
                    direction="right", brightness=3)


def open_nodes(driver):
    opened = {}
    try:
        for pid in ("19b6", "193b"):
            try:
                opened[pid] = driver.open_device(pid)
            except (OSError, RuntimeError):
                continue
        if "19b6" in opened:
            try:
                fd = b._open_brightness(driver)
                if fd is not None:
                    opened["led"] = fd
            except (OSError,RuntimeError):
                pass
        return opened
    except BaseException:
        for fd in opened.values():
            os.close(fd)
        raise


class Controller:
    def __init__(self, driver, fds, fx):
        self.fds = fds
        self.fx = fx
        self.sign = self.rgb = None
        self.panel_level = None
        self.live = False
        self.aura_level = None
        self.lid_active = False
        self.lid_restore_level = None
        self.lights = driver.Lights(fds)
        self._aura_lock = threading.Lock()
        self.jobs = {}
        self.errors = {}
        self.last_aura = DEFAULT_WAVE.copy()
        self.last_matrix = dict(target="matrix", mode="builtin", brightness=2)

    def report(self):
        aura=self.jobs.get('aura')
        matrix=self.jobs.get('matrix')
        return dict(ok=True, ready=True, aura="19b6" in self.fds, matrix="193b" in self.fds,
                    brightness="led" in self.fds,
                    auraStarted=aura[3] if aura and aura[0].is_alive() else None,
                    matrixStarted=matrix[3] if matrix and matrix[0].is_alive() else None,
                    running={k: job[2]["mode"] for k,job in self.jobs.items() if job[0].is_alive()},
                    errors=self.errors.copy())

    def _level(self, value):
        # The kernel can cache a nonzero level while the LEDs are dark.
        # Reassert the requested level once per apply, never on unlock or frames.
        if "led" not in self.fds:
            raise RuntimeError("未取得键盘亮度接口，请重新授权。")
        fd = self.fds["led"]
        os.lseek(fd, 0, os.SEEK_SET)
        data = (str(value)+"\n").encode("ascii")
        if os.write(fd, data) != len(data):
            raise OSError("short brightness write")
        time.sleep(.05)

    def sleep_rgb(self, zones):
        if (type(zones) is not dict or set(zones) != {"keyboard", "bar", "eye"}
                or any(type(value) is not bool for value in zones.values())):
            raise ValueError("请指定三个睡眠灯区的开关。")
        fd = self.fds.get("19b6")
        if type(fd) is not int or fd < 0:
            raise RuntimeError("当前会话未打开 RGB 控制器。")
        # G835LW only. Boot, awake and shutdown are enabled for all three zones.
        key = 0xcf | (zones["keyboard"] << 5) | (zones["eye"] << 4)
        bar = 0x16 | (zones["bar"] << 3)
        packet = bytes((0x5d, 0xbd, 0x01, key, bar, 0, 0))
        # One seven-byte Output report between complete RGB frames. Never pad or save.
        with self._aura_lock:
            if os.write(fd, packet) != len(packet):
                raise OSError("short RGB power write")
        return self.report()

    def _stop(self, zone):
        job = self.jobs.get(zone)
        if job:
            thread, stop, _, _ = job
            stop.set()
            thread.join(2)
            if thread.is_alive():
                raise RuntimeError("设备响应较慢，稍后再试。")
            del self.jobs[zone]
        self.errors.pop(zone, None)
        return job is not None

    def _run(self, zone, cfg, draw, hz=22):
        """At hz=None, draw returns its next deadline in seconds since start."""
        cancel = threading.Event()
        start = time.monotonic()
        frame_lock = self._aura_lock if zone == "aura" else nullcontext()
        # Don't acknowledge a stream until its first device frame succeeds.
        with frame_lock:
            first = draw(self.lights, cfg, 0.0)
        period = 1 / hz if hz is not None else None
        def loop():
            next_frame = start + (period if period is not None else first)
            try:
                while not cancel.wait(max(0, next_frame-time.monotonic())):
                    tick = time.monotonic()
                    with frame_lock:
                        due = draw(self.lights, cfg, tick-start)
                    next_frame = next_frame+period if period is not None else start+due
                    next_frame = max(next_frame, time.monotonic()+.001)
            except Exception:
                self.errors[zone] = "灯光设备停止响应，请检查连接并重新应用。"
        thread = threading.Thread(target=loop, daemon=True)
        self.jobs[zone] = (thread,cancel,cfg,start)
        thread.start()

    def _display(self, cfg):
        mode=cfg['mode']
        if mode=='live':
            raise ValueError("实时接口由桌面会话管理。")
        if mode in ('builtin','off','scroll','alternate'):
            if mode in ('scroll','alternate'):
                if self.panel_level!=cfg['brightness']:
                    self.panel_level=None
                    self.fx.start_matrix(self.lights,cfg)
                    self.panel_level=cfg['brightness']
                self._run('matrix',cfg,self.fx.frame_matrix)
            else:
                self.panel_level=None
                self.fx.start_matrix(self.lights,cfg)
                self.last_matrix=cfg
            return
        if mode!='custom' and self.sign is None:
            self.sign=local_module('signage')
        # Keep direct mode active across API updates: a new frame is sufficient.
        if self.panel_level!=cfg['brightness']:
            self.panel_level=None
            self.fx.direct_panel(self.lights,cfg['brightness'])
            self.panel_level=cfg['brightness']
        cached=None
        def send(lights, pixels):
            nonlocal cached
            if pixels != cached:
                lights.frame(pixels)
                cached=pixels
        def render(lights, setting, elapsed):
            send(lights, bytes.fromhex(setting['pixels']) if mode=='custom'
                 else self.sign.render(setting,elapsed))
        # The controller holds each frame. Sample wall time before rendering
        # so a rollover during a USB write never leaves a stale digit for a
        # whole second. The worker waits on a cancellable monotonic deadline.
        def clock_tick(lights, setting, elapsed):
            step=1 if setting.get('seconds',True) else 60
            delay=step-time.time()%step
            render(lights,setting,elapsed)
            # Also notice a timezone or wall-clock change on minute clocks.
            return elapsed+min(10,delay)
        animated=cfg.get('rate',0)>0 and cfg.get('motion')!='still'
        hz=18
        if cfg.get('timing',{}).get('intermittent'):
            interval=cfg['timing']['interval']
            duration=cfg['timing']['duration']
            last_cycle=None
            def timed(lights, setting, elapsed):
                nonlocal last_cycle
                cycle,phase=divmod(elapsed,interval)
                if phase>=duration:
                    # The controller holds this frame. Sleep until the next
                    # cycle, with cancellation available even during a long gap.
                    send(lights,bytes(810))
                    return (cycle+1)*interval
                # Restart each animation from its first frame. Clock rendering
                # independently samples wall time whenever it becomes visible.
                end=cycle*interval+duration
                if mode=='clock':
                    return min(end,clock_tick(lights,setting,elapsed))
                render(lights,setting,phase if last_cycle==cycle else 0.0)
                last_cycle=cycle
                return min(end,elapsed+1/hz) if animated else end
            self._run('matrix',cfg,timed,hz=None)
        elif mode=='clock':
            self._run('matrix',cfg,clock_tick,hz=None)
        elif animated:
            self._run('matrix',cfg,render,hz)
        else:
            render(self.lights,cfg,0)
            self.last_matrix=cfg

    def _scene(self,cfg, *, remember=True):
        if self.rgb is None:
            self.rgb=local_module('scenes')
        self.rgb.start(self.lights,cfg)
        if all(cfg[k]['mode'] in ('off','static') for k in ('keyboard','bar','eye')):
            self.rgb.frame(self.lights,cfg,0)
            if remember:
                self.last_aura=cfg
        else:
            self._run('aura',cfg,self.rgb.frame)

    def apply(self, cfg, transient=False, *, lid=False, lid_matrix=False):
        if lid_matrix:
            # This flag belongs only to temporary closed-lid signs.
            # Validate every other field through the standard matrix schema.
            if (type(cfg) is not dict or cfg.get('target') != 'matrix'
                    or cfg.get('mode') not in ('text', 'clock', 'icon')
                    or type(cfg.get('rotate180')) is not bool or 'timing' in cfg):
                raise ValueError('请指定合盖文字、时钟或图标的朝向。')
            b.validate({k:v for k,v in cfg.items() if k != 'rotate180'})
            transient = True
        else:
            b.validate(cfg)
        target = cfg['target']
        if lid and (target != 'aura' or cfg.get('mode') not in ('scene', 'off')):
            raise ValueError('合盖临时灯效仅支持 RGB 分区或关闭。')
        if transient and (target!='matrix' or cfg.get('mode') not in ('text','clock','icon','levels','custom','scroll','alternate')):
            raise ValueError('外部更新仅限点阵。')
        zone = "matrix" if target == "matrix" else "aura"
        pid = "193b" if zone == "matrix" else "19b6"
        if pid not in self.fds:
            raise RuntimeError("当前会话未打开此设备，请重新授权。")
        if target == "aura" and cfg["mode"] != "off" and "led" not in self.fds:
            raise RuntimeError("键盘背光接口不可用，请重新授权。")
        if target == "logo" and (b.LED/"brightness").read_text().strip()=="0":
            raise RuntimeError("请先调亮键盘背光。")
        self._stop(zone)
        if zone == "matrix":
            restore = self.last_matrix
            self._display(cfg)
            self.live = transient
            if transient:
                self.last_matrix = restore
        elif target == "logo":
            self._solid(cfg)
            self.last_aura = cfg
        else:
            if lid:
                # A static override has no worker to signal cleanup on pipe loss.
                self.lid_active = True
                if cfg["mode"] == "scene":
                    self.lid_restore_level = self.aura_level
            if cfg["mode"] != "off":
                self._level(cfg["brightness"])
                if not lid:
                    # Animated scenes can use a different level than last_aura.
                    self.aura_level = cfg["brightness"]
            if cfg["mode"] == "scene":
                self._scene(cfg, remember=not lid)
            elif cfg["mode"] == "turbo":
                self.fx.start_aura(self.lights, cfg)
                self._run(zone,cfg,self.fx.frame_aura)
            else:
                b._aura(self.lights, cfg, save=not lid)
                if not lid:
                    self.last_aura = cfg
        if zone == "aura" and not lid:
            self.lid_active = False
            self.lid_restore_level = None
        return self.report()

    def _solid(self,cfg):
        b._direct(self.lights, b._rgb(cfg["keyboard"]), b._rgb(cfg["bar"]), b._rgb(cfg["color"]))

    def close(self):
        # Only restore areas still animated by this process. Never save a
        # temporary fallback over the firmware preset on exit.
        for zone in ("aura","matrix"):
            try:
                if not self._stop(zone) and not (self.live if zone=="matrix" else self.lid_active):
                    continue
                if zone == "matrix":
                    self._display(self.last_matrix)
                    continue
                if self.lid_active:
                    self.lid_active = False
                    level, self.lid_restore_level = self.lid_restore_level, None
                    if level is not None:
                        try:
                            self._level(level)
                        except (OSError, RuntimeError):
                            pass  # The RGB controller may still be available.
                if self.last_aura.get('mode')=='scene':
                    self._scene(self.last_aura)
                elif self.last_aura["target"] == "logo":
                    self._solid(self.last_aura)
                else:
                    b._aura(self.lights,self.last_aura,save=False)
            except (OSError,RuntimeError,ValueError):
                pass


def emit(record):
    print(json.dumps(record,separators=(',',':')),flush=True)


def serve(control):
    emit(control.report())
    while True:
        line=sys.stdin.buffer.readline(4097)
        if not line or len(line)>4096 or not line.endswith(b'\n'):
            return
        try:
            msg=json.loads(line,object_pairs_hook=b._unique)
            if msg == {"op":"status"}:
                result=control.report()
            elif type(msg) is dict and set(msg)=={"op","zones"} and msg["op"]=="sleep_rgb":
                result=control.sleep_rgb(msg["zones"])
            elif type(msg) is dict and set(msg)=={"op","config"} and msg["op"]=="lid_matrix":
                result=control.apply(msg["config"],lid_matrix=True)
            elif type(msg) is dict and set(msg)=={"op","config"} and msg["op"] in ("apply","push","lid_rgb"):
                result=control.apply(msg["config"],transient=msg["op"]=="push",lid=msg["op"]=="lid_rgb")
            else:
                raise ValueError("未知灯光操作。")
        except (ValueError,RuntimeError,RecursionError,KeyError,TypeError):
            result=dict(ok=False,error="参数或设备状态不符，请检查连接及亮度后重试。")
        except (OSError,ImportError):
            result=dict(ok=False,error="设备写入未完成，请检查灯光状态并重新授权。")
        emit(result)


def main():
    if len(sys.argv)!=1:
        return 2
    identity=b._identity()
    if not identity:
        raise RuntimeError("灯控需要系统认证。")
    driver=b._driver()
    fds=open_nodes(driver)
    try:
        b._drop(identity)
        if not fds:
            raise RuntimeError("未能打开匹配的灯控设备。")
        def interrupt(*_):
            raise KeyboardInterrupt
        signal.signal(signal.SIGTERM,interrupt)
        signal.signal(signal.SIGHUP,interrupt)
        control=Controller(driver,fds,local_module("effects"))
        try:
            serve(control)
        finally:
            control.close()
    finally:
        for fd in fds.values():
            os.close(fd)
    return 0


if __name__=="__main__":
    try:
        sys.exit(main())
    except (BrokenPipeError,KeyboardInterrupt):
        sys.exit(0)
    except (OSError,RuntimeError,ValueError):
        emit(dict(ok=False,error="无法取得匹配的灯控接口，请检查设备或重新打开灯光中心。"))
        sys.exit(1)
