#!/usr/bin/python3 -I
"""ASUS ROG Strix SCAR 18 G835LW / Linux x86_64 only. Python 3 stdlib.
sudo -k /usr/bin/python3 -I -S /path/to/rog-lights.py test
No persistent service, changes to input permissions, or Aura power-mask writes.
References: OpenGamingCollective/asusctl 6.5.0 (rog-aura, rog-anime, asusd),
seerge/g-helper app/USB/Aura.cs G835 direct-lighting layout.
"""
import fcntl
import hashlib
import math
import os
from pathlib import Path
import select
import signal
import stat
import struct
import sys
import time

# Hash only the HID report descriptor. Recheck before supporting a new firmware.
DEVICES = {
    '19b6': ('bdcf63294f0793588d96a966c08b1e28062b36b5fdf5d54e714b0102bf1e1094', 64),
    '193b': ('5a7bc6cb198f7a61ff825b756a9beb16ef226dc890fa72cdc37f5bc8ce0eff07', 640)
}
ROOT = Path('/sys/class/hidraw')
def identify(pid):
    if Path('/sys/class/dmi/id/board_name').read_text().strip() != 'G835LW' or os.uname().machine != 'x86_64':
        raise RuntimeError('仅适配本次验证的 G835LW / x86_64。')
    matches = []
    for node in ROOT.glob('hidraw[0-9]*'):
        dev = node / 'device'
        if f'HID_ID=0003:00000B05:0000{pid.upper()}' not in (dev/'uevent').read_text().splitlines():
            continue
        if (dev/'../bInterfaceNumber').read_text().strip() != '00':
            continue
        if hashlib.sha256((dev/'report_descriptor').read_bytes()).hexdigest() != DEVICES[pid][0]:
            continue
        matches.append(node)
    if len(matches) != 1:
        raise RuntimeError(f'0b05:{pid} 接口数量或描述符不符，已停止。')
    return matches[0]

def open_device(pid):
    node = identify(pid)
    expected = os.makedev(*map(int, (node/'dev').read_text().split(':')))
    fd = os.open('/dev/'+node.name, os.O_WRONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        st = os.fstat(fd)
        info = bytearray(8)
        fcntl.ioctl(fd, 0x80084803, info, True)  # HIDIOCGRAWINFO
        if not stat.S_ISCHR(st.st_mode) or st.st_rdev != expected or struct.unpack('=IHH',info) != (3,0x0b05,int(pid,16)):
            raise RuntimeError('设备编号改变，已停止。')
        if node != identify(pid):
            raise RuntimeError('接口改变，已停止。')
        return fd
    except BaseException:
        os.close(fd)
        raise

def drop_admin():
    if os.geteuid() != 0:
        return
    uid, gid = int(os.getenv('SUDO_UID','65534')), int(os.getenv('SUDO_GID','65534'))
    if min(uid,gid) <= 0:
        raise RuntimeError('请从普通用户的终端运行。')
    os.setgroups([])
    os.setresgid(gid,gid,gid)
    os.setresuid(uid,uid,uid)
    if os.getresuid() != (uid,uid,uid) or os.getresgid() != (gid,gid,gid):
        raise RuntimeError('无法切回普通用户。')

def log(s):
    print(s,flush=True)

def choice(prompt, options, default=None, seconds=420):
    deadline=time.monotonic()+seconds
    log(prompt)
    while True:
        if not select.select([sys.stdin],[],[],max(0,deadline-time.monotonic()))[0]:
            raise KeyboardInterrupt
        line=sys.stdin.readline()
        if not line or line.strip().lower()=='q':
            raise KeyboardInterrupt
        result=line.strip() or default
        if result and result in tuple(options):
            log('已选 → '+result)
            return result
        log('请输入选项数字并回车，或按 q 回车结束。')

class Lights:
    def __init__(self, fds):
        self.fds=fds
        self.via_feature=False
        self.count={p:0 for p in fds}

    def send(self,pid,data,feature):
        size=DEVICES[pid][1]
        if len(data)>size or not data:
            raise ValueError('报文长度错误')
        allowed = ((0x5d,0xb3),(0x5d,0xb4),(0x5d,0xb5),(0x5d,0xbc),(0x5a,0xba)) if pid=='19b6' else (
            (0x5e,0x41),(0x5e,0xc2),(0x5e,0xc3),(0x5e,0xc4),(0x5e,0xc0))
        if tuple(data[:2]) not in allowed:
            raise ValueError('非灯效命令')
        packet=bytearray(data).ljust(size,b'\0')
        fd=self.fds[pid]
        if feature:
            # HIDIOCSFEATURE(size), vendor feature report over endpoint 0.
            wrote=fcntl.ioctl(fd,0xc0004806 | (size<<16), packet, True)
        else:
            wrote=os.write(fd,packet)
        if wrote!=size:
            raise OSError(f'{pid} 报文未完整写入 {wrote}/{size}')
        self.count[pid]+=1

    def aura(self,data,feature=None):
        self.send('19b6',data,self.via_feature if feature is None else feature)
        time.sleep(.004)

    def wave(self,save=False):
        for cmd in ['5d b3 00 03 a6 00 00 eb 00','5d b5']+(['5d b4'] if save else []):
            self.aura(bytes.fromhex(cmd))

    def enable_wave(self,alternative=False):
        if not alternative:
            try:
                self.wave(True)
                return
            except OSError as e:
                log('标准输出通道异常，改试 Feature。'+str(e))
        self.via_feature=True
        level=int(Path('/sys/class/leds/asus::kbd_backlight/brightness').read_text())
        if 1<=level<=3:
            self.aura(bytes([0x5a,0xba,0xc5,0xc4,level]),True)
        self.wave(True)

    def direct(self,logo,init=True):
        # Temporary direct mode. Equal base colors in every frame except the logo.
        if init:
            self.aura(bytes.fromhex('5d bc 00'),True)
            time.sleep(.05)
        cyan=bytes((0,108,144))
        for pos in range(0,167,16):
            n=min(16,167-pos)
            self.aura(bytes([0x5d,0xbc,0,1,1,1,pos,n,0])+cyan*n,True)
        self.aura(bytes.fromhex('5d bc 02 01 00 00 00 00 00')+cyan*12,True)
        external=bytes(logo)+bytes(3)+cyan*6+bytes(3)+cyan*2
        self.aura(bytes.fromhex('5d bc 00 01 04 00 00 00 00')+external,True)

    def matrix(self,data):
        self.send('193b',b'\x5e'+data,True)
        time.sleep(.006)

    def init_panel(self):
        self.matrix(b'ASUS Tech.Inc.')
        self.matrix(b'\xc2')
        time.sleep(.06)

    def panel(self,mode):
        if mode=='off':
            cmds=['c4 01 80','c3 01 80']
        elif mode=='on':
            cmds=['c4 01 00','c3 01 00','c0 04 02','c4 01 00']
        elif mode=='custom':
            cmds=['c4 01 80','c3 01 00','c0 04 02','c4 01 80']
        else:
            raise ValueError(mode)
        for cmd in cmds:
            self.matrix(bytes.fromhex(cmd))

    def frame(self,pixels):
        if len(pixels)!=810:
            raise ValueError('点阵应有 810 个像素')
        for start,n in ((0,490),(490,320)):
            self.matrix(b'\xc0\x02'+struct.pack('<HH',start+1,n)+pixels[start:start+n])
        self.matrix(b'\xc0\x03')

    def scroll(self,duration):
        # Two soft white moving bands on the triangular 810 LED layout.
        begin=time.monotonic()
        while True:
            t=time.monotonic()-begin
            if t>=duration:
                break
            pixels=b''.join(bytes([round(205*(.5+.5*math.cos((row-11*t)*math.pi/16))**3)])*
                            min(15,1+row//2) for row in range(68))
            self.frame(pixels)
            time.sleep(.046)

    def back_test(self):
        self.init_panel()
        try:
            self.panel('off')
            self.direct((240,0,0))
            log('① 红眼睛，点阵熄灭（6 秒）。键盘和灯带暂时固定为青色。')
            time.sleep(6)
            self.panel('custom')
            log('② 红眼睛保持，点阵出现流动的白色条纹（6 秒）。')
            self.scroll(6)
            self.direct((0,0,0),False)
            log('③ 眼睛熄灭，白色条纹继续流动（6 秒）。')
            self.scroll(6)
            self.frame(bytes(810))
            self.panel('off')
            self.direct((0,30,255),False)
            log('④ 蓝眼睛，点阵熄灭（6 秒）。')
            time.sleep(6)
        finally:
            # Try restoring the two controllers independently even on interruption.
            try:
                self.wave(False)
            finally:
                self.panel('on')
        log('已重新发送彩虹波，点阵切回内置动画（中亮度）。')

    def trial(self):
        self.enable_wave()
        log('1 / 2　已发送中速彩虹波。请观察键盘和底部灯带。')
        first='1 两处都在跑　2 仅键盘在跑　3 仅灯带在跑　4 都没跑　请输数字并回车'
        answer=choice(first,'1234')
        if answer!='1' and not self.via_feature:
            self.enable_wave(True)
            log('已用另一种传输方式重发，请再看一次。')
            answer=choice(first,'1234')
        log('正面观察结果 '+answer)
        while True:
            log('2 / 2　保持开盖。按回车后有 8 秒走到背面，观察约 24 秒。')
            log('顺序：红眼 → 红眼和白条纹 → 仅白条纹 → 仅蓝眼。最后恢复彩虹波。')
            choice('准备好请按回车，按 q 回车退出。','1','1')
            time.sleep(8)
            self.back_test()
            outcome=choice('观察到哪些变化？ 1 两处都符合　2 只有眼睛　3 只有点阵　4 都不符合　5 再看一遍','12345')
            if outcome!='5':
                log('背面观察结果 '+outcome)
                break
        if choice('点阵最后留在哪个状态？ 1 开启内置动画（默认）　2 关闭　请按数字回车','12','1')=='2':
            self.panel('off')
            log('点阵关闭。')
        else:
            log('点阵使用中亮度内置动画。')

def main():
    commands=('check','test','back','wave','wave-feature','matrix-on','matrix-off','matrix-demo','logo-red','logo-blue','logo-off')
    args=sys.argv[1:]
    if len(args)!=1 or args[0] not in commands:
        print('用法：sudo -k /usr/bin/python3 -I -S rog-lights.py '+ ' | '.join(commands))
        print('check 只读。test 分步测试。back 倒计时后自动测试背盖。logo-* 临时把键盘和灯带设为青色，wave 恢复跑马灯。')
        return 2
    cmd=args[0]
    if cmd=='check':
        for p in DEVICES:
            print('0b05:'+p,identify(p).name,'描述符已匹配')
        return 0
    pids=list(DEVICES) if cmd in ('test','back') else ['193b' if cmd.startswith('matrix') else '19b6']
    fds={}
    try:
        for p in pids:
            fds[p]=open_device(p)
        drop_admin()
        log('已验证设备，当前为普通用户。只发送灯效，不改电源策略。')
        lamps=Lights(fds)
        def stop(*_):
            raise KeyboardInterrupt()
        for sig in (signal.SIGTERM,signal.SIGHUP):
            signal.signal(sig,stop)
        if cmd=='test':
            lamps.trial()
        elif cmd=='back':
            log('12 秒后自动开始，请走到屏幕后方，保持开盖。')
            log('每段 6 秒：红眼睛 → 红眼睛和白条纹 → 仅白条纹 → 蓝眼睛。')
            time.sleep(12)
            lamps.back_test()
        elif cmd in ('wave','wave-feature'):
            lamps.enable_wave(cmd=='wave-feature')
        elif cmd.startswith('matrix'):
            lamps.init_panel()
            if cmd=='matrix-demo':
                try:
                    lamps.panel('custom')
                    lamps.scroll(12)
                finally:
                    lamps.panel('on')
            else:
                lamps.panel(cmd.split('-')[1])
        else:
            lamps.direct({'logo-red':(240,0,0),'logo-blue':(0,30,255),'logo-off':(0,0,0)}[cmd])
        log('完整发送的灯光报文数 '+str(lamps.count))
        return 0
    finally:
        for fd in fds.values():
            os.close(fd)

if __name__=='__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        log('已停止。')
        sys.exit(130)
    except (OSError,ValueError,RuntimeError) as e:
        log('未完成：'+str(e))
        sys.exit(1)
