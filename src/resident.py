"""One tray-owned controller. No Gtk, WebKit, browser, HTTP or polling loop."""
import importlib.util
import json
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

from gi.repository import GLib

spec = importlib.util.spec_from_file_location("engine", Path(__file__).with_name("engine.py"))
engine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(engine)
spec = importlib.util.spec_from_file_location("power", Path(__file__).with_name("power.py"))
power = importlib.util.module_from_spec(spec)
spec.loader.exec_module(power)


class Controller:
    def __init__(self, login=False):
        self.session = engine.DeviceSession()
        self.session.connect_settings()
        self.warning = ''
        self.inbox = queue.Queue()
        self.retry = None
        self.login_cancelled = False
        self.stopping = threading.Event()
        self.power = power.Power(self.session, engine, self.post)
        self.on_change = self.preferred = None
        self.menu_state = {}
        self.revision = 0
        self.reset_pause()
        self.worker = threading.Thread(target=self.run, args=(login,), daemon=True)
        self.worker.start()

    def restore(self, probe=0, attempt=0):
        """One login step. Enqueue retries so lock and battery signals can run."""
        prefs = self.session.prefs
        if self.stopping.is_set() or self.session.ready() or not prefs.registered():
            return
        state = prefs.read()
        if state['mode'] != 'login':
            return
        if not self.session.automatic:
            self.warning = '请在控制中心应用灯效时认证。'
            return
        def later(seconds, probe, attempt):
            self.retry = threading.Timer(seconds, self.post, args=(('login',probe,attempt),))
            self.retry.daemon = True
            self.retry.start()
        # A temporary lid scene and sleep recovery own the hardware until wake.
        if self.power.active or self.power.locking or self.power.sleeping or (
                'suspend' in self.power.timers or self.power.restore_pending):
            self.resume_login = True
            return
        effects = state['effects']
        if probe < 24:
            devices = engine.bridge.status()
            targets = all(devices.get(k) for k in effects)
            needs_level = 'aura' in effects and effects['aura']['mode'] != 'off'
            if not targets or (needs_level and devices.get('brightness') is None):
                return later(.5, probe+1, attempt)
        reply = self.session.request('unlock', background=True)
        if reply.get('ok'):
            self.warning = reply.get('warning', '')
        elif attempt < 2:
            later((2,5)[attempt],24,attempt+1)
        else:
            self.warning = reply.get('error', '暂未恢复，请打开控制中心检查设备。')
            print(self.warning, file=sys.stderr, flush=True)

    def login_step(self, *step):
        if getattr(self, 'login_cancelled', False):
            return
        self.resume_login = False
        try:
            self.restore(*step)
        except (OSError, ValueError, RuntimeError):
            self.warning = '登录恢复失败，请检查启动设置。'
            print(self.warning, file=sys.stderr, flush=True)
        self.power.event('refresh')

    def sleep_rgb(self, msg):
        # This explicit action is never part of a profile or a login/resume restore.
        zones = msg.get('zones')
        if (set(msg) != {'op', 'confirmed', 'zones'} or msg.get('confirmed') is not True
                or type(zones) is not dict or set(zones) != {'keyboard', 'bar', 'eye'}
                or any(type(value) is not bool for value in zones.values())):
            return power.failure('invalid', '请确认三个睡眠灯区的开关。')
        device = self.session
        with device.lock:
            if not device.ready() or device.last.get('aura') is not True or not engine.bridge.status()['aura']:
                return power.failure('not_ready', '请先连接并解锁 RGB 控制器。')
            try:
                result = device._send(dict(op='sleep_rgb', zones=zones))
            except (OSError, RuntimeError, TypeError, ValueError, subprocess.TimeoutExpired):
                # A delayed reply must not be mistaken for the next request's result.
                device._close()
                self.power.event('refresh')
                return power.failure('not_ready', '灯控连接已中断，请重新解锁。')
            if result.get('ok') is not True:
                return power.failure('write', '睡眠灯区设置未写入，请检查设备及灯控助手版本。')
            # This is a receipt, not a hardware query. Do not persist it across sessions.
            record = dict(zones=zones.copy(), time=int(time.time()))
            self.power.last_sleep_rgb = record
            return dict(ok=True, **record)

    def busy(self):
        p = self.power
        return bool(p.active or p.locking or 'suspend' in p.timers or p.restore_pending or p.sleeping)

    def can_dark(self):
        d = self.session
        if self.busy() or not d.ready():
            return False
        if self.pause.keys:
            return True
        # Do not blank a controller we have never driven. There is no readback
        # for that lamp, and inventing a fallback would destroy its prior state.
        keys = [k for k in ('aura','matrix') if d.last.get(k)]
        return bool(keys) and all(self.pause.available(k) for k in keys)

    def snapshot(self):
        """Publish immutable references, never wait for a helper on the menu thread."""
        d = self.session
        with d.lock:
            connected = self.check_connection()
            effects = dict(d.good) if connected else {}
            if d.server and not d.playlist:
                effects.pop('matrix', None)  # A live standby clock is not a preset.
            for key in d.last.get('errors', {}):
                effects.pop(key, None)
            state = dict(dark=bool(self.pause.keys), canDark=self.can_dark(),
                         enabled=not self.busy() and (connected or d.automatic),
                         effects=effects, preferred=self.preferred)
        if state != self.menu_state:
            self.menu_state = state
            if self.on_change is not None and not self.stopping.is_set():
                GLib.idle_add(self.on_change)

    def tray_state(self):
        state = self.menu_state
        try:
            pins = [p for p in engine.read_presets() if p.get('pinned')]
        except (ValueError,OSError):
            pins = []
        effects = state.get('effects', {})
        aura = engine.as_scene(effects['aura']) if effects.get('aura') else None
        def matches(cfg):
            if cfg['target']=='parts':
                return (aura is not None and all(aura[k]==v for k,v in cfg['zones'].items())
                        and ('matrix' not in cfg or effects.get('matrix')==cfg['matrix']))
            if cfg['target']=='combo':
                return all(effects.get(k)==cfg[k] for k in ('aura','matrix'))
            return effects.get(cfg['target'])==cfg
        matching = [p for p in pins if matches(p['config'])]
        matching.sort(key=lambda p:(p['id']!=state.get('preferred'), p['config']['target']!='combo'))
        return dict(pinned=pins, active=matching[0]['id'] if matching else None,
                    **{k:state.get(k,False) for k in ('dark','canDark','enabled')})

    def shortcut(self, key, callback):
        if self.stopping.is_set() or self.inbox.qsize()>=12:
            GLib.idle_add(callback, power.failure('busy','请稍后再试。'))
            return
        self.inbox.put_nowait(((key,), callback))

    def perform_shortcut(self, key):
        if key=='toggle_dark':
            return self.handle('{"op":"toggle_dark"}')
        row = next((p for p in self.tray_state()['pinned'] if p['id']==key), None)
        if not row:
            return power.failure('unavailable', '预设已移出托盘。')
        cfg = engine.validate_preset(row['config'])
        if cfg['target'] not in ('aura','matrix','combo','parts') or engine.contains_live(cfg):
            return power.failure('unavailable','请在控制中心手动应用。')
        if self.busy():
            return power.failure('busy', '请在开盖恢复后再应用。')
        if not self.check_connection():
            # A menu shortcut must never raise an unexpected password prompt.
            if not self.session.automatic or not self.session.request('connect', background=True).get('ok'):
                return power.failure('not_ready','请先在控制中心连接设备。')
        op = {'combo':'apply_combo','parts':'apply_parts'}.get(cfg['target'],'apply')
        result = self.handle(json.dumps(dict(op=op, config=cfg)))
        if result.get('ok'):
            self.preferred = key
            result['preferredPreset'] = key
        return result

    def toggle_dark(self):
        d, pause = self.session, self.pause
        if not self.can_dark():
            return power.failure('not_ready','请先应用日常灯效，再临时熄灯。')
        if not pause.keys:
            try:
                for key in ('aura','matrix'):
                    if not d.last.get(key):
                        continue
                    if key=='matrix':
                        pause.capture_matrix()
                    else:
                        pause.keys.add(key)
                    pause.black_frame(key)
                return dict(ok=True)
            except power.DEVICE_ERRORS:
                # A failed second write must not leave the first area dark.
                if pause.restore(retry=True):
                    return power.failure('dark_failed','临时熄灯失败，已恢复灯光。')
        elif pause.restore(retry=True):
            return dict(ok=True)
        return power.failure('restore_failed',power.RESTORE_FAILED)

    def commit_effects(self, effects):
        d = self.session
        for cfg in effects:
            d.good[cfg['target']] = d.live_frame if cfg['mode']=='live' else cfg
        try:
            d.prefs.remember_many(effects)
        except (ValueError,OSError):
            return dict(ok=True,code='startup_warning',warning='灯效已发送，但未能更新下次启动的设置。')
        return dict(ok=True)

    def apply_from_dark(self, effects):
        """Replace requested areas directly, never replay the old scene in between."""
        d, pause = self.session, self.pause
        keys = {cfg['target'] for cfg in effects}
        if (not d.ready() or any(key not in ('aura','matrix') or not d.last.get(key)
                                  or not d.good.get(key) for key in keys)
                or any(cfg['mode']=='levels' for cfg in effects)):
            return power.failure('not_ready','请先连接设备。')
        baseline = dict(d.good)
        # A previous failed manual resume may have left only one area paused.
        # Capture any other running slide before attempting to replace it.
        if 'matrix' in baseline:
            pause.capture_matrix()
        if 'aura' in baseline:
            pause.keys.add('aura')
        try:
            for cfg in effects:
                reply = d._apply(cfg)
                if not reply.get('ok') or any(reply.get('errors',{}).get(k) for k in keys):
                    break
            else:
                # A single-page preset keeps the untouched area, including its
                # current slide and remaining time. Never restore the replaced one.
                if pause.restore(retry=True, skip=keys):
                    if not any(d.last.get('errors',{}).get(k) for k in keys):
                        self.reset_pause()
                        return self.commit_effects(effects)
                    # Restoring the other lamp can report a late worker failure.
                    # Capture any resumed player before rolling both areas back.
                    if 'matrix' in baseline:
                        pause.capture_matrix()
                    if 'aura' in baseline:
                        pause.keys.add('aura')
        except power.DEVICE_ERRORS:
            # A transport exception can leave an outstanding reply in the pipe.
            d._close()
        if not d.ready():
            return power.failure('disconnected','灯控连接已中断，请重新解锁。')
        # Cancel newly started input/timers before sending black frames. The old
        # paused player and live intent remain parked until an explicit resume.
        d._stop_playlist()
        d._end_live()
        d.good.update(baseline)
        failed = False
        for key in ('aura','matrix'):
            if key not in pause.keys:
                continue
            try:
                pause.black_frame(key)
            except power.DEVICE_ERRORS:
                if not d.ready():
                    return power.failure('disconnected','灯控连接已中断，请重新解锁。')
                failed = True
        if failed:
            return power.failure('dark_switch_partial','部分灯区未能熄灭，请检查设备。')
        return power.failure('dark_switch_failed','切换失败，已保持熄灯。')

    def apply_parts(self, config):
        """Merge under the session lock at click time, never against a saved preview."""
        d = self.session
        cfg = engine.validate_preset(config)
        if cfg['target'] != 'parts':
            raise ValueError('请检查预设中的 RGB 灯区。')
        if not d.ready() or not d.last.get('aura') or not d.last.get('brightness'):
            return power.failure('not_ready','RGB 控制器未就绪，未更改灯效。')
        if not d.good.get('aura') or d.last.get('errors',{}).get('aura'):
            return power.failure('no_baseline','请先应用一次完整 RGB 灯效，再切换部分灯区。')
        # d.good describes the daily look, not an overlay such as temporary
        # blackout. Keep its brightness and every zone omitted by the preset.
        aura = engine.as_scene(d.good['aura'])
        aura.update(cfg['zones'])
        if 'matrix' in cfg:
            return self.apply_combo(dict(target='combo', aura=aura, matrix=cfg['matrix']))
        if self.pause.keys:
            return self.apply_from_dark((engine.validate_config(aura),))
        return d.request('apply', aura)

    def apply_combo(self, config):
        """Validate both before touching either. Publish one login snapshot on success."""
        d = self.session
        cfg = engine.validate_preset(config)
        if cfg['target'] != 'combo' or engine.contains_live(cfg):
            raise ValueError('请选择整机预设。')
        if not d.ready():
            return power.failure('not_ready','请先连接设备。')
        aura, matrix = cfg['aura'], cfg['matrix']
        if not d.last.get('aura') or (aura['mode']!='off' and not d.last.get('brightness')):
            return power.failure('not_ready','RGB 控制器未就绪，未更改灯效。')
        if not d.last.get('matrix'):
            return power.failure('not_ready','点阵控制器未就绪，未更改灯效。')
        previous = power.Playback(d)
        baseline = dict(d.good)
        # Classic hardware modes issue the controller's save command. Send
        # them last, so a failed matrix write cannot persist a new RGB mode.
        order = ('matrix','aura') if aura['mode'] in engine.bridge.MODES else ('aura','matrix')
        if self.pause.keys:
            return self.apply_from_dark(tuple(cfg[key] for key in order))
        first = order[0]
        try:
            for key in order:
                if key in baseline:
                    if key=='matrix':
                        previous.capture_matrix()  # freezes order, current slide and time left
                    else:
                        previous.keys.add(key)
                reply = d._apply(cfg[key])
                errors = reply.get('errors', {})
                late_failure = key!=first and bool(errors.get(first))
                if reply.get('ok') and not (errors.get(key) or late_failure):
                    continue
                if key=='matrix' or 'matrix' in previous.keys:
                    d._stop_playlist()
                    if 'matrix' in baseline:
                        d.good['matrix'] = baseline['matrix']
                # A controller with no baseline cannot be rolled back. Keep only
                # the confirmed part and never publish the failed pair at login.
                partial = key!=first and first not in baseline
                if partial:
                    d.good[first] = cfg[first]
                if not previous.restore(retry=True):
                    for missing in previous.keys:
                        d.good.pop(missing,None)
                    failed = '点阵' if key=='matrix' else 'RGB'
                    return power.failure('restore_failed',failed+'应用失败，'+power.RESTORE_FAILED)
                if late_failure:
                    failed = '点阵' if first=='matrix' else 'RGB'
                    return power.failure('write',failed+'动画已停止，整机灯效未完整应用。')
                if key==first:
                    if key=='matrix':
                        return power.failure('matrix_failed','点阵应用失败，RGB 未更改。')
                    return power.failure('rgb_failed','RGB 应用失败，点阵未更改。')
                if key=='matrix':
                    if partial:
                        return power.failure('matrix_partial','点阵应用失败，RGB 已更改。')
                    return power.failure('matrix_rollback','点阵应用失败，已恢复 RGB。')
                if partial:
                    return power.failure('rgb_partial','RGB 应用失败，点阵已更改。')
                return power.failure('rgb_rollback','RGB 应用失败，已恢复点阵。')
        except power.DEVICE_ERRORS:
            # Never consume a delayed reply as a successful rollback.
            d._close()
            return power.failure('disconnected','灯控连接已中断，请重新解锁。')
        return self.commit_effects((aura,matrix))

    def reset_pause(self):
        self.pause = power.Playback(self.session)
        self.power.play.underlay = self.pause

    def check_connection(self):
        if self.session.ready():
            return True
        if self.pause.keys:
            self.reset_pause()
        self.session.good.clear()
        return False

    def decorate(self, result, effects=True):
        d = self.session
        self.check_connection()
        if effects:
            result['activeEffects'] = dict(d.good)
            result['preferredPreset'] = getattr(self,'preferred',None)
        result.update(dark=bool(self.pause.keys), canDark=self.can_dark(), revision=self.revision)
        return result

    def handle(self, raw):
        msg = json.loads(raw, object_pairs_hook=engine.bridge._unique)
        if not isinstance(msg, dict):
            raise ValueError('无效的灯效请求。')
        op = msg.get('op')
        device = self.session
        if op in ('power', 'set_power'):
            return self.power.handle(msg)
        if op in ('apply','apply_combo','apply_parts','toggle_dark','forget','set_startup','connect','remember','unlock','sleep_rgb') and self.busy():
            return power.failure('busy','请在开盖恢复后再应用。')
        if op == 'sleep_rgb':
            return self.sleep_rgb(msg)
        if op == 'status':
            with device.lock:
                state = device.status()
                return self.decorate(dict(ok=True, preview=False, resident=True,
                            device=engine.device_state(device), warning=self.warning, **state))
        if op in ('startup', 'set_startup'):
            return device.settings(op, msg)
        if op not in ('apply','apply_combo','apply_parts','toggle_dark','unlock','connect','remember','forget','stream_status'):
            raise ValueError('不支持的操作。')
        if op in ('apply','apply_combo','apply_parts','toggle_dark'):
            if set(msg)!=({'op'} if op=='toggle_dark' else {'op','config'}):
                raise ValueError('无效的灯效请求。')
        cfg = engine.validate_config(msg['config']) if op == 'apply' else None
        # An interactive credential dialog can occupy this worker for minutes.
        # Let the desktop handle any physical close during that dialog.
        prompting = op == 'forget' or (op in ('unlock','connect','remember') and
                    not device.ready() and not device.automatic)
        if prompting:
            self.power.release('handle-lid-switch')
            self.power.release('sleep')
        try:
            if op in ('apply_combo','apply_parts','toggle_dark') or (op=='apply' and self.pause.keys):
                with device.lock:
                    if op=='toggle_dark':
                        result = self.toggle_dark()
                    elif op=='apply_parts':
                        result = self.apply_parts(msg['config'])
                    elif op=='apply_combo':
                        result = self.apply_combo(msg['config'])
                    else:
                        result = self.apply_from_dark((cfg,))
                    result.update(device=engine.device_state(device), **device.status())
            else:
                result = device.request(op, cfg)
        finally:
            if prompting:
                self.power.event('refresh')
        if op != 'stream_status' or not device.ready():
            self.revision += 1
            if op in ('apply','apply_combo','apply_parts','forget') and (result.get('ok') or not self.pause.keys):
                self.preferred = None
            if op in ('apply','apply_combo','apply_parts') and result.get('ok'):
                self.power.light_warning = ''
            self.power.event('refresh')
            if result.get('ok'):
                self.warning = result.get('warning', '')
        with device.lock:
            return self.decorate(result, effects=op!='stream_status')

    def post(self, key):
        # Do not let the UI request limit drop sleep or lid-open messages.
        if not self.stopping.is_set():
            self.inbox.put_nowait((key,None))

    def submit(self, raw, request):
        if len(raw) > engine.startup.MAX_CONFIG_BYTES or self.stopping.is_set() or self.inbox.qsize()>=12:
            raise ValueError()
        try:
            self.inbox.put_nowait((raw, request))
        except queue.Full as exc:
            raise ValueError() from exc

    def submit_restore(self, payload, revision, request):
        # A full library can be much larger than a single command. Keep it
        # off the hardware channel and retain its normal per-command limit.
        if (len(payload.encode()) > 4 * 1024 * 1024 or len(revision) != 64
                or self.stopping.is_set() or self.inbox.qsize() >= 12):
            raise ValueError()
        self.inbox.put_nowait((dict(payload=payload, revision=revision), request))

    def restore_settings(self, message):
        spec = importlib.util.spec_from_file_location("backup", Path(__file__).with_name("backup.py"))
        backup = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(backup)
        reply = backup.Settings(engine, power).restore(self, **message)
        if reply.get('ok') and not reply.get('unchanged'):
            # An old timer or a login step already in the queue must not
            # treat the newly imported scene as a request to change lights.
            self.login_cancelled = True
            self.resume_login = False
            if getattr(self, 'retry', None):
                self.retry.cancel()
                self.retry = None
        return reply

    def run(self, login):
        try:
            self.resume_login = False
            if login:
                self.login_step()
            else:
                self.power.event('refresh')
            self.snapshot()
            while not self.stopping.is_set():
                item = self.inbox.get()
                if item is None:
                    return
                raw, request = item
                if request is None:
                    if type(raw) is tuple and raw[0]=='login':
                        self.login_step(*raw[1:])
                    else:
                        self.power.event(raw)
                        if self.resume_login and not self.power.active and not self.power.locking:
                            self.login_step()
                    self.snapshot()
                    continue
                try:
                    if type(raw) is dict:
                        reply = self.restore_settings(raw)
                    else:
                        reply = self.perform_shortcut(raw[0]) if type(raw) is tuple else self.handle(raw)
                except (ValueError, RuntimeError) as exc:
                    reply = dict(ok=False, error=str(exc))
                except Exception:
                    reply = dict(ok=False, error='无法完成请求，请检查设备和设置。')
                self.snapshot()
                if type(raw) is tuple:
                    GLib.idle_add(request,reply)
                else:
                    request.return_value(GLib.Variant('(s)', (json.dumps(reply),)))
        finally:
            if self.retry:
                self.retry.cancel()
            try:
                self.power.stop()
                with self.session.lock:
                    self.pause.restore()
            finally:
                self.session.close()

    def close(self):
        self.stopping.set()
        try:
            self.inbox.put_nowait(None)
        except queue.Full:
            pass
        self.worker.join(5)
