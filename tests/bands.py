"""Offline optical geometry. No hardware, privilege or desktop session needed."""
from importlib import util
import json
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'src'
spec = util.spec_from_file_location('bands_fx',ROOT/'effects.py')
fx = util.module_from_spec(spec)
spec.loader.exec_module(fx)

# Form each unfolded row from the known wire addresses, independently of fx.
def address(u,d):
    r=u+d
    return sum(min(15,1+i//2) for i in range(r+1))-1-d

ROWS = [[address(u,d) for u in range(d,68-d)] for d in range(15)]


def band(mode='alternate', **kwargs):
    return dict(dict(target='matrix',mode=mode,rate=100,brightness=2),**kwargs)


class Bands(unittest.TestCase):
    def test_mirrors_all_810_lights(self):
        self.assertEqual(sorted(i for row in ROWS for i in row),list(range(810)))
        for angle in range(181):
            for direction in ('left','right'):
                cfg=band(direction=direction,angle=angle,width=angle%24+1,floor=7,peak=242)
                for t,gap in ((.07,0),(.254,1),(.873,angle%48+1)):
                    frame=fx.band_pixels(dict(cfg,gap=gap),t)
                    self.assertEqual(len(frame),810)
                    self.assertLessEqual(max(frame),242)
                    self.assertGreaterEqual(min(frame),7)
                    for row in ROWS:
                        values=bytes(frame[i] for i in row)
                        self.assertEqual(values,values[::-1],(angle,direction,t))

    def test_orientation_and_motion(self):
        for d in range(15):
            right=fx.band_pixels(band('scroll'),.25)
            left=fx.band_pixels(band('scroll',direction='left'),.25)
            self.assertEqual(right[address(40,d)],225)
            self.assertEqual(left[address(24,d)],225)
            self.assertEqual(left[address(40,d)],0)
            self.assertEqual(right[address(24,d)],0)
        for t in (0,.125,.25,.375,.5):
            inward=fx.band_pixels(band(direction='left'),1-t)
            outward=fx.band_pixels(band(),t)
            self.assertEqual(inward,outward)
            self.assertEqual(outward[address(33-int(32*t),7)],225)
            self.assertEqual(outward[address(34+int(32*t),7)],225)
        for mode in ('scroll','alternate'):
            down=fx.band_pixels(band(mode,angle=90),.25)
            up=fx.band_pixels(band(mode,angle=90,direction='left'),.25)
            self.assertEqual({down[i] for i in ROWS[11]},{225})
            self.assertEqual({up[i] for i in ROWS[3]},{225})

    def test_width_is_full_width_at_half_contrast(self):
        for width in range(1,25):
            frame=fx.band_pixels(band('scroll',width=width,floor=10,peak=210),0)
            row=[frame[address(u,5)] for u in range(16,48)]
            self.assertEqual((min(row),max(row)),(10,210))
            self.assertEqual(row,row[:1]+row[:0:-1])
            self.assertEqual(sum((v>110)+.5*(v==110) for v in row),width)
        for a in (0,18,39,56,83,90,94,121,145,180):
            for mode in ('scroll','alternate'):
                for t in range(41):
                    frame=fx.band_pixels(band(mode,angle=a,width=1),t/41)
                    self.assertGreater(max(frame),0,(a,mode,t))

    def test_multiple_bands_at_fixed_width(self):
        # Compare the same 48 visible LEDs and time, varying only spacing.
        def peaks(mode,gap):
            frame=fx.band_pixels(band(mode,width=4,gap=gap),.5)
            return [u for u in range(10,58) if frame[address(u,10)]==225]
        self.assertEqual(peaks('scroll',0),[16,48])
        self.assertEqual(peaks('scroll',12),[24,40,56])
        self.assertEqual(peaks('scroll',4),[12,20,28,36,44,52])
        self.assertEqual(peaks('alternate',0),[17,50])
        self.assertEqual(peaks('alternate',12),[25,42])
        self.assertEqual(peaks('alternate',4),[13,21,29,38,46,54])
        cfg=band('scroll',width=4,gap=4,peak=200)
        frame=fx.band_pixels(cfg,.5)
        self.assertEqual([frame[i] for i in ROWS[0][:64]],[0,31,100,169,200,169,100,31]*8)

    def test_tight_and_wide_gaps(self):
        for mode in ('scroll','alternate'):
            origin=address(0 if mode=='scroll' else 33,0)
            for width in (1,4,8,13,24):
                for gap in range(1,49):
                    period=width+gap
                    cfg=band(mode,width=width,gap=gap,peak=230,floor=10)
                    # Half-column sampling exercises odd intervals too.
                    cycle=[fx.band_pixels(cfg,t)[origin] for t in
                           (0,width/(2*period),.5,1-width/(2*period),1)]
                    self.assertEqual(cycle,[230,120,10,120,230],(mode,width,gap))
        # A one-column gap still has a dark centre flanked by a gradient.
        cfg=band('scroll',width=8,gap=1,peak=200)
        self.assertEqual([fx.band_pixels(cfg,t/36)[address(5,0)] for t in range(5)],
                         [100,31,0,31,100])

    def test_backwards_compatibility(self):
        for mode in ('alternate','scroll'):
            original=band(mode)
            explicit=band(mode,width=8,peak=225,floor=0,direction='right',angle=0)
            for when in (.073,.123,.9,1.3):
                frame=fx.band_pixels(original,when)
                self.assertEqual(frame,fx.band_pixels(explicit,when))
                self.assertEqual(frame,fx.band_pixels(dict(original,gap=0),when))
                self.assertEqual(frame,fx.band_pixels(dict(original,gap=24),when))
                self.assertEqual(frame,fx.band_pixels(dict(original,angle=180),when))
                self.assertEqual(frame,fx.band_pixels(dict(original,rate=200),when/2))
                self.assertEqual(frame,fx.band_pixels(original,when+1))
            del original['rate']
            self.assertEqual(fx.band_pixels(original,.36),fx.band_pixels(dict(explicit,rate=40),.36))

    def test_invalid_values_rejected_before_any_io(self):
        for name, invalid in {
            'angle':(-1,181,1.5,True),'width':(0,25,True,'1'),
            'gap':(-1,49,3.5,False,True,'4',None),
            'floor':(-1,225,256,False),'peak':(0,256,True,1.5),
            'direction':('up','down','out',False,None),'rate':(201,24,1.5),
        }.items():
            for value in invalid:
                for mode in ('scroll','alternate'):
                    cfg=band(mode,**{name:value})
                    with self.assertRaises(ValueError):fx.start_matrix(None,cfg)
                    with self.assertRaises(ValueError):fx.frame_matrix(None,cfg,0)

    @unittest.skipUnless(shutil.which('node'),'Requires Node.js')
    def test_all_angles_in_preview(self):
        cases=[(band(mode,angle=a,direction=direction,rate=25+(a*19)%176,
                     width=(a*11)%24+1,peak=255-(a*7)%80,floor=(a*7)%40),a*.017+1.123)
               for a in range(181) for mode in ('scroll','alternate')
               for direction in ('right','left')]
        cases.extend([(dict(cfg,gap=(cfg['angle']*9)%49),t) for cfg,t in cases])
        cases.extend(({'mode':m},.77) for m in ('scroll','alternate'))
        js="""global.window=global;require('./art.js');require('./bands.js');
        for(const gap of [-1,49,3.5,false,true,'4',null]){
            require('assert').throws(()=>Bands.render({mode:'scroll',gap},0,animeGrid),RangeError);
            require('assert').throws(()=>Bands.period({mode:'alternate',gap},animeGrid),RangeError);
        }
        const rows=JSON.parse(require('fs').readFileSync(0,'utf8'));
        process.stdout.write(JSON.stringify(rows.map(([cfg,t])=>[
            Bands.period(cfg,animeGrid),Buffer.from(Bands.render(cfg,t,animeGrid)).toString('hex')])));"""
        results=json.loads(subprocess.check_output(['node','-e',js],cwd=ROOT,
            input=json.dumps(cases).encode()))
        for (cfg,t),(period,actual) in zip(cases,results,strict=True):
            width=cfg.get('width',8)
            span=fx._band_positions(cfg['mode'],cfg.get('angle',0))[1]/fx._UNIT
            expected=width+cfg['gap'] if cfg.get('gap') else max(width+8,span)
            self.assertEqual(period,expected,(cfg,t))
            self.assertTrue(fx.band_pixels(cfg,t).hex()==actual,(cfg,t))


if __name__=='__main__':
    unittest.main(verbosity=2)
