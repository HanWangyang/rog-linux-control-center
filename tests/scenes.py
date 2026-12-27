"""Offline checks for the G835L scene sampler, JS preview and HID byte layout."""
import copy
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import unittest
from unittest.mock import patch

APP=Path(__file__).resolve().parents[1]/'src'
spec=importlib.util.spec_from_file_location("rgb_scenes",APP/"scenes.py")
scenes=importlib.util.module_from_spec(spec)
spec.loader.exec_module(scenes)

MODES=('wave','cycle','static','breathe','comet','off','curtain','ripple','vortex','aurora','stars','sweep')
DIRECTIONS=('right','left','up','down','se','sw','ne','nw')
PALETTES=('rainbow','neon','ocean','forest','sunset','mono')
ZONE=dict(mode="wave",palette="rainbow",color="#EE728B",direction="se",drift=0,rate=100,x=50,y=50)
STRIP=(176,174,173,172,171,170,169,177)
BENDS=(176,176,174,173,173,172,171,171,170,169,169,177)
BLACK=bytes(3)


def cfg(zone):
    return dict(target="aura",mode="scene",brightness=3,keyboard=zone,bar=zone,eye=zone)


class Scenes(unittest.TestCase):
    def test_volatile_reports_and_split_colors(self):
        z=dict(ZONE,mode='static')
        setup=cfg(z)
        setup['eye']=dict(z,color='#8AeF00')
        setup['bar']=dict(z,color='#0000ff')
        data=[]
        class Device:
            def send(self,pid,packet,feature):
                self.check=(pid,feature)
                if self.check!=('19b6',True):
                    raise AssertionError(self.check)
                data.append(packet)
        with patch.object(scenes.time,'sleep',lambda _:None):
            scenes.start(Device(),setup)
            scenes.frame(Device(),setup,0)
        self.assertEqual(len(data),14)
        self.assertEqual(data.pop(0),bytes.fromhex('5d bc 00'))
        for i,packet in enumerate(data[:11]):
            n=min(16,167-i*16)
            self.assertEqual(packet[:9],bytes([93,188,0,1,1,1,16*i,n,0]))
            self.assertEqual(len(packet),9+n*3)
        self.assertEqual(data[11][:9],bytes.fromhex('5d bc 02 01 00 00 00 00 00'))
        self.assertEqual(data[12][:9],bytes.fromhex('5d bc 00 01 04 00 00 00 00'))
        raw=b''.join(p[9:] for p in data[:11])+data[12][9:]
        self.assertEqual(len(raw),3*178)
        colors=[raw[i:i+3] for i in range(0,len(raw),3)]
        self.assertEqual(colors,scenes.pixels(setup,0))
        self.assertEqual(colors[21],bytes.fromhex('ee728b'))
        self.assertEqual(colors[167],bytes.fromhex('8aef00'))
        for wire in STRIP:
            self.assertEqual(colors[wire],bytes.fromhex('0000ff'))
        self.assertEqual(data[11][9:],b''.join(colors[i] for i in BENDS))
        self.assertEqual(colors[168],BLACK)
        self.assertEqual(colors[175],BLACK)

    def test_each_zone_can_animate_independently(self):
        off=dict(ZONE,mode='off')
        cfg0=cfg(off)
        self.assertEqual(set(scenes.pixels(cfg0,0)),{BLACK})
        for mode in MODES:
            for palette in ('mono','rainbow'):
                for zone,idx in [('keyboard',21),('bar',176),('eye',167)]:
                    cfg1=dict(cfg0)
                    cfg1[zone]=dict(ZONE,mode=mode,palette=palette)
                    seen=set()
                    for q in range(17):
                        pixels=scenes.pixels(cfg1,q/17)
                        seen.add(pixels[idx])
                        if zone!='eye':self.assertEqual(pixels[167],BLACK)
                        if zone!='bar':self.assertEqual(pixels[176],BLACK)
                        if zone!='keyboard':self.assertEqual(pixels[21],BLACK)
                    self.assertEqual(len(seen)>1,mode not in ('off','static'),(mode,palette,zone))

    def test_stars_keep_the_strip_lit_without_group_flashes(self):
        # Decode the two outbound strip reports to include the repeated bends.
        packets=[]
        class Device:
            def send(self,pid,packet,feature):
                packets.append(packet)
        device=Device()
        setup=cfg(dict(ZONE,mode='off'))
        self.enterContext(patch.object(scenes.time,'sleep',lambda _:None))
        for palette in PALETTES:
            setup['bar']=dict(ZONE,mode='stars',rate=55,palette=palette,color='#FFFFFF')
            totals,bent=[],[]
            for frame in range(160):
                packets.clear()
                scenes.frame(device,setup,frame/160/.55)
                external=packets[-1][9:]
                colors={i:external[3*(i-167):3*(i-166)] for i in STRIP}
                self.assertEqual(packets[-2][9:],b''.join(colors[i] for i in BENDS))
                bright=[j for j,i in enumerate(STRIP) if max(colors[i])>=128]
                self.assertIn(len(bright),(1,2),(palette,frame))
                if len(bright)==2:
                    self.assertGreater(bright[1]-bright[0],1)
                totals.append(sum(max(colors[i]) for i in STRIP))
                bent.append(sum(max(colors[i]) for i in BENDS))
            self.assertLess(max(totals)/min(totals),1.25)
            self.assertLess(max(bent)/min(bent),1.35)

    def test_stars_match_the_selected_period_at_each_lamp(self):
        setup=cfg(dict(ZONE,mode='off'))
        for rate in (10,17,25,55,100,200):
            setup['bar']=dict(ZONE,mode='stars',rate=rate,palette='mono',color='#FFFFFF')
            def strip(t):
                rgb=scenes.pixels(setup,t)
                return [rgb[i][0] for i in STRIP]
            period=100/rate
            peaks=[]
            for step in range(8):
                t=step*period/8
                values=strip(t)
                self.assertEqual(values,strip(t+period))
                self.assertEqual(values.count(255),1)
                peak=values.index(255)
                self.assertLess(strip(t+period*.5)[peak],20)
                peaks.append(peak)
            self.assertEqual(sorted(peaks),list(range(8)))
            for a,b in zip(peaks,peaks[1:]+peaks[:1]):
                self.assertGreaterEqual(min(abs(a-b),8-abs(a-b)),2)

    def test_diagonal_drift_seam_and_origin(self):
        # A wave moving southeast reaches equal-phase points on a diagonal.
        def at(x,y,t=0,/,**params):
            return scenes.color(dict(ZONE,**params),x,y,t)
        self.assertEqual(at(0,0),at(.5,.5,.43))
        self.assertEqual(at(.1,.9),at(.9,.1))
        for d1,d2 in (('left','right'),('up','down'),('ne','sw'),('se','nw')):
            self.assertEqual(at(.2,.7,direction=d1),at(.8,.3,direction=d2))
        self.assertEqual(at(.3,0,.5,drift=100),at(.3,0,.2))
        self.assertEqual(at(.3,1,.5,drift=100),at(.3,1,.8))
        self.assertEqual(at(.3,1,.5,drift=-100),at(.3,1,.2))
        for t in (0,.16,.33,.56,.81):
            self.assertEqual(at(.25,.4,t,mode='curtain'),at(.75,.4,t,mode='curtain'))
        for mode in ('curtain','vortex','ripple'):
            for axis in ('x','y'):
                self.assertNotEqual(at(.21,.36,.4,mode=mode),at(.21,.36,.4,mode=mode,**{axis:0}))
        for mode in MODES:
            self.assertEqual(at(.25,.7,.2,mode=mode,rate=200),at(.25,.7,4,mode=mode,rate=10))

    def test_curtain_shared_endpoints_and_perpetual_phase_lock(self):
        # Compare *all* physically mapped RGB slots after four hours.
        for drift in (-100,0,78,100):
            setup=cfg(dict(ZONE,mode='curtain',rate=65,drift=drift,palette='neon'))
            for phase in (0,.125,.25,.42,.5,.64,.75,.94):
                at=phase/.65
                self.assertEqual(scenes.pixels(setup,at),scenes.pixels(setup,at+14400))
            for phase in (0,.5,1):
                def keys(speed):
                    return scenes.pixels(cfg(dict(ZONE,mode='curtain',drift=speed)),phase)
                self.assertEqual(keys(drift),keys(0))

    def test_curtain_symmetric_beams_and_periodic_row_lead(self):
        z=dict(ZONE,mode='curtain',palette='mono',color='#FFFFFF',drift=78,y=40)
        def peak(y,t,drift):
            f=scenes._field(dict(z,drift=drift),'keyboard',t)
            row=[f(i/100,y)[0] for i in range(101)]
            self.assertEqual(row,row[::-1])
            return row.index(max(row))
        for phase in (0,.125,.25,.375,.5,.625,.75,.875):
            self.assertLessEqual(abs(peak(.16,phase,0)-peak(.93,phase,0)),1)
        for drift in (-78,78):
            for y in (.16,.46,.93):
                positions=[peak(y,i/16,drift) for i in range(17)]
                self.assertLessEqual(positions[0],3)
                self.assertEqual(positions[8],50)
                self.assertEqual(positions[:9],sorted(positions[:9]))
                self.assertEqual(positions[8:],sorted(positions[8:],reverse=True))
            for t in (.25,.75):
                lead=peak(.93,t,drift)-peak(.16,t,drift)
                self.assertGreaterEqual(lead*(1 if t==.25 else -1)*(1 if drift>0 else -1),15)
        f=scenes._field(dict(z,x=30,y=20),'keyboard',.5)
        self.assertGreater(f(.3,.2)[0],f(.3,.8)[0])
        self.assertGreater(f(.3,.2)[0],12*f(.5,.2)[0])
        f=scenes._field(z,'keyboard',0)
        self.assertGreater(f(.025,.5)[0],35*f(.5,.5)[0])
        for phase,lit in ((0,0),(.25,2),(.5,3),(.75,2),(1,0)):
            f=scenes._field(z,'bar',phase)
            strip=[f(i/7,1)[0] for i in range(8)]
            self.assertEqual(strip,strip[::-1])
            self.assertEqual(strip.index(max(strip)),lit)

    @unittest.skipUnless(shutil.which('node'),"optional JavaScript parity test needs Node")
    def test_js_python_frame_parity(self):
        # Same elapsed time + settings -> same 178 physical slots. Allow one
        # PWM step for differences in trig rounding across JS and Python.
        code=r"""
globalThis.window=globalThis;
require('./scenes.js');
const [points,indices,cases]=JSON.parse(require('fs').readFileSync(0,'utf8'));
const result=cases.map(([config,t,times])=>{
  const rgb=new Array(178).fill('#000000');
  let deckStrip,mirrored;
  const logo=Scenes.draw({renderField(key,strip,glow){
    if(strip.length!==8||glow!==1)throw Error('render signature');
    deckStrip=strip;
    points.forEach((point,i)=>{if(point)rgb[i]=key(...point)});
    indices.forEach((i,j)=>rgb[i]=strip[j]);
  }},config,t,(badge,strip,gain)=>{
    if(strip!==deckStrip||gain!==1)throw Error('mirrored strip');
    mirrored=badge;
  },times);
  const eyeTime=times?.eye??t;
  const lid=Scenes.lid(config,t,times);
  if(lid.badge!==logo||lid.strip.join()!==deckStrip.join()||lid.gain!==1)throw Error('matrix lid');
  if(logo!==mirrored||logo!==Scenes.eye(config,eyeTime)||logo!==Scenes.color(config.eye,.8,0,eyeTime,'eye'))throw Error('eye');
  rgb[167]=logo;
  return rgb.map(s=>s.slice(1)).join('');
});
process.stdout.write(JSON.stringify(result));
"""
        cases=[]
        for i,mode in enumerate(MODES):
            for j,palette in enumerate(PALETTES):
                for k,t in enumerate((0,.282,100.007)):
                    spec=dict(ZONE,mode=mode,palette=palette,direction=DIRECTIONS[(i+j+k)%8],
                              x=(i*13)%101,y=(j*17)%101,drift=(-100,0,78)[k],rate=(115,10,200)[k])
                    case=copy.deepcopy(cfg(spec))
                    case['bar']=dict(spec,mode=MODES[(i+3)%len(MODES)])
                    case['eye']=dict(spec,mode=MODES[(i+5)%len(MODES)])
                    cases.append((case,t,{}))
        for rate in (10,17,25,55,100,200):
            stars=cfg(dict(ZONE,mode='stars',rate=rate,palette='neon'))
            for overrides in ({'bar':0},{'keyboard':0,'bar':.4,'eye':2.8},{'eye':0}):
                cases.append((stars,.75,overrides))
        data=json.dumps([scenes._LAYOUT._KEYS,STRIP,cases])
        proc=subprocess.run(['node','-e',code],input=data,text=True,cwd=APP,timeout=20,
                            capture_output=True,check=True)
        results=json.loads(proc.stdout)
        self.assertEqual(len(results),len(cases))
        for (config,t,times),encoded in zip(cases,results):
            rgb=scenes.pixels(config,times.get('keyboard',t))
            if times:
                rgb[167]=scenes.pixels(config,times.get('eye',t))[167]
                bar=scenes.pixels(config,times.get('bar',t))
                for i in STRIP:
                    rgb[i]=bar[i]
            expected=b''.join(rgb)
            actual=bytes.fromhex(encoded)
            self.assertEqual(len(actual),len(expected))
            self.assertLessEqual(max(abs(x-y) for x,y in zip(actual,expected)),1,(config,t))


if __name__=='__main__':
    unittest.main(verbosity=2)
