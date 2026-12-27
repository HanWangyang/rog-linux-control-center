"""Exercise Desktop and Power on a private bus, without a real login session."""
import queue, os, runpy, importlib.util, tempfile, time
from pathlib import Path
import threading
import dbus, dbus.service, dbus.mainloop.glib
from gi.repository import Gio, GLib
from types import SimpleNamespace
from unittest.mock import Mock
root=Path(__file__).resolve().parents[1]/'src'
# The harness never uses the user's login session or gsettings database.
import sys, subprocess
if len(sys.argv)==1:
    with tempfile.TemporaryDirectory(prefix='rog-private-',dir='/tmp') as tmp:
        config=Path(tmp)/'bus.conf'
        config.write_text(f"""<busconfig><type>session</type><listen>unix:path={tmp}/bus</listen>
            <auth>EXTERNAL</auth><policy context="default"><allow send_destination="*"/>
            <allow receive_sender="*"/><allow own="*"/></policy></busconfig>""")
        env=dict(PATH='/usr/bin:/bin',HOME=tmp,XDG_RUNTIME_DIR=tmp,XDG_CURRENT_DESKTOP='GNOME',
            GSETTINGS_BACKEND='memory',LANG='C.UTF-8')
        subprocess.run(['dbus-run-session','--config-file='+str(config),'--','/usr/bin/python3',
            '-IB',str(Path(__file__).resolve()),'mock-bus'],env=env,timeout=20,check=True)
    sys.exit()
os.environ['DBUS_SYSTEM_BUS_ADDRESS']=os.environ['DBUS_SESSION_BUS_ADDRESS']
assert os.environ['DBUS_SYSTEM_BUS_ADDRESS']==os.environ['DBUS_SESSION_BUS_ADDRESS']
assert os.environ['GSETTINGS_BACKEND']=='memory'
assert os.environ['DBUS_SYSTEM_BUS_ADDRESS'].startswith('unix:path=/tmp/rog-private-')
def load(k):
    spec=importlib.util.spec_from_file_location(k,root/(k+'.py'))
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
power=load('power')
engine=load('engine')
dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
bus=dbus.SessionBus()
names=[dbus.service.BusName(name, bus, do_not_queue=True) for name in
        (power.LOGIN,power.UPOWER,power.GNOME,'org.gnome.Shell')]
session=power.ROOT+'/session/test'
lid='handle-lid-switch'
events=queue.Queue()
state={'LidClosed':False, 'PreparingForSleep':False, 'LockedHint':False, 'ActiveSession':dbus.Struct(('test',dbus.ObjectPath(session)),signature='so'),
       'Active':True,'User':dbus.Struct((dbus.UInt32(os.getuid()),dbus.ObjectPath('/test')),signature='uo'),
       'Remote':False,'Type':'x11','WarningLevel':dbus.UInt32(1),'OnBattery':False,'HandleLidSwitch':'suspend','HandleLidSwitchExternalPower':''}
calls=[]
class Props(dbus.service.Object):
    @dbus.service.method(power.PROPS,in_signature='ss',out_signature='v')
    def Get(self,iface,key):
        return state[key]
    @dbus.service.signal(power.PROPS,signature='sa{sv}as')
    def PropertiesChanged(self,interface,fields,invalidated):pass
    def set(self,iface,k,v):
        state[k]=v
        self.PropertiesChanged(iface,{k:v},[])
class Mgr(Props):
    @dbus.service.method(power.MANAGER,in_signature='',out_signature='s')
    def CanSuspend(self):return 'yes'
    @dbus.service.method(power.MANAGER,in_signature='b',out_signature='')
    def Suspend(self,interactive):
        assert not interactive
        calls.append('suspend')
        if state.get('deny'):
            raise dbus.exceptions.DBusException('denied',name='org.freedesktop.DBus.Error.AccessDenied')
        self.PrepareForSleep(True)
    @dbus.service.method(power.MANAGER,in_signature='ssss',out_signature='h')
    def Inhibit(self,what,who,why,mode):
        calls.append((str(what),str(mode)))
        with open('/dev/null','rb') as f:return dbus.types.UnixFd(f.fileno())
    @dbus.service.signal(power.MANAGER,signature='b')
    def PrepareForSleep(self,flag):pass
class Fake(Props):
    @dbus.service.method(power.SESSION,in_signature='',out_signature='')
    def Lock(self):calls.append('lock')
class Gnome(dbus.service.Object):
    cookie=False
    @dbus.service.method(power.GNOME,in_signature='susu',out_signature='u')
    def Inhibit(self,app,xid,reason,flags):
        assert app=='local.rog.Lighting' and not xid and flags==4 and not self.cookie
        assert state['LidClosed'] and state['LockedHint'] and state['OnBattery']
        self.cookie=True
        calls.append('guard')
        return 249
    @dbus.service.method(power.GNOME,in_signature='u',out_signature='b')
    def IsInhibited(self,flags):
        return self.cookie and flags==4
    @dbus.service.method(power.GNOME,in_signature='u')
    def Uninhibit(self,cookie):
        assert cookie==249 and self.cookie
        self.cookie=False
        calls.append('released')
gsm=Gnome(bus,power.GNOME_PATH)
display=Props(bus,power.DISPLAY_DEVICE)
mgr=Mgr(bus,power.ROOT)
lock=Fake(bus,session)
other=[Props(bus,power.SEAT),Props(bus,power.POWER_PATH)]
loop=GLib.MainLoop()
t=threading.Thread(target=loop.run,daemon=True)
t.start()
engine.STATE=Path(os.environ['HOME'])/'presets.json'
ctrl=power.Power(SimpleNamespace(lock=threading.RLock()),engine,events.put)
ctrl.play=Mock()
ctrl.play.underlay=None  # No temporary blackout in this suspend scenario.
ctrl.play.keys=set()
ctrl.play.missing.return_value=False
ctrl.play.available.return_value=True
settings=Gio.Settings.new('org.gnome.settings-daemon.plugins.power')
settings.set_string('sleep-inactive-battery-type','suspend')
settings.set_int('sleep-inactive-battery-timeout',900)
settings.set_string('sleep-inactive-ac-type','nothing')
cfg=power.defaults()
cfg['ac'].update(action='auto',sleepMatrix='off')
cfg['battery'].update(action='auto',sleepMatrix='off')
def until(test):
    end=time.monotonic()+3
    while not test() and time.monotonic()<end:
        try: key=events.get(timeout=.1)
        except queue.Empty:continue
        ctrl.event(key)
    assert test(),(calls,ctrl.fds,ctrl.warning)
try:
    result=ctrl.handle(dict(op='set_power',config=cfg))
    assert result['ok'] and result['autoLock'] and result['armed'],(result.get('code'),result.get('warning'))
    assert (lid,'block') in calls and ('sleep','delay') in calls and 'lock' not in calls,calls
    mgr.set(power.MANAGER,'LidClosed',True)
    until(lambda:bool(ctrl.locking))
    assert calls.count('lock')==1 and not ctrl.play.start.called
    lock.set(power.SESSION,'LockedHint',True)
    until(lambda:ctrl.active=='ac')
    assert ctrl.play.start.call_count==1
    assert ctrl.idle_guard and ('idle','block') in calls and not gsm.cookie
    other[1].set(power.UPOWER,'OnBattery',True)
    until(lambda:ctrl.active=='battery')
    assert gsm.cookie and calls.count('guard')==1,calls
    display.set(power.UPOWER+'.Device','WarningLevel',dbus.UInt32(3))
    until(lambda:not gsm.cookie)
    assert not ctrl.idle_guard and ctrl.idle_warning==power.LOW_BATTERY
    display.set(power.UPOWER+'.Device','WarningLevel',dbus.UInt32(1))
    until(lambda:gsm.cookie)
    assert ctrl.idle_guard
    assert settings.get_int('sleep-inactive-battery-timeout')==900
    mgr.set(power.MANAGER,'LidClosed',False)
    until(lambda:not ctrl.active)
    assert not gsm.cookie and calls.count('guard')==calls.count('released')==2,calls
    assert not ctrl.idle_guard and ('sleep','block') not in calls
    other[1].set(power.UPOWER,'OnBattery',False)
    until(lambda:ctrl.source=='ac')
    print('PASS lock -> idle hold -> battery 900s GNOME guard -> low release -> reopen cleanup')
    mgr.PrepareForSleep(True)
    until(lambda:ctrl.sleeping)
    assert not ctrl.fds and ctrl.play.start.call_args.kwargs=={'sleep':True}
    mgr.PrepareForSleep(False)
    until(lambda:not ctrl.sleeping and not ctrl.restore_pending)
    assert calls.count('lock')==1 and lid in ctrl.fds
    print('PASS Private D-Bus logind session Lock / LockedHint, open, manual sleep, wake. Lock requests:',calls.count('lock'))
    cfg['ac'].update(action='sleep')
    state['HandleLidSwitch']='ignore'
    result=ctrl.handle(dict(op='set_power',config=cfg))
    assert result['ok'] and result['armed'] and 'suspend' not in calls
    mgr.set(power.MANAGER,'LidClosed',True)
    mgr.set(power.MANAGER,'LidClosed',True)
    until(lambda:ctrl.sleeping)
    assert calls.count('suspend')==1 and not ctrl.fds
    mgr.PrepareForSleep(False)
    until(lambda:not ctrl.sleeping and not ctrl.restore_pending)
    assert not ctrl.active and lid not in ctrl.fds and calls.count('suspend')==1
    mgr.set(power.MANAGER,'LidClosed',False)
    until(lambda:ctrl.sleep_on_close)
    state['deny']=True
    mgr.set(power.MANAGER,'LidClosed',True)
    until(lambda:ctrl.warning==power.SLEEP_FAILED)
    assert calls.count('suspend')==2 and lid not in ctrl.fds
    print('PASS Private D-Bus explicit sleep, duplicate edges, closed wake, async request denied, no retry')
finally:
    ctrl.stop()
    loop.quit()
    t.join(2)
