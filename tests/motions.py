"""Offline text and pictogram animation checks, run with python3 -I -B -S."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import unittest

BASE=Path(__file__).resolve().parents[1]/'src'
spec=importlib.util.spec_from_file_location('signage_motion',BASE/'signage.py')
s=importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)

MOTIONS=('still','type','sand','rise','pulse','bounce','scroll')
TIMES=(0,.23,.51,.65,1.32,1.95,2.43,2.76,3.34)


def text(value='Coding',**options):
    return dict(dict(mode='text',text=value,layout='diagonal',lines=1,rate=100),**options)


def icon(name='heart',**options):
    return dict(mode='icon',icon=name,rate=100,**options)


class Motions(unittest.TestCase):
    def test_legacy_presets(self):
        for t in (0,.73):
            self.assertEqual(s.render(text(),t),s._text(text(),t))
            self.assertEqual(s.render(icon(),t),s._icon(icon(),t))
            self.assertEqual(s.render(icon(motion='arrows'),t),s._icon(icon(),t))
        for value in ('a'*61,'a\nb\nc','\ud800'):
            with self.assertRaises(ValueError):
                s.render(text(value,motion='sand'),0)

    def test_animation_and_inverse(self):
        for cfg in [icon(name) for name in s.ICONS]+[text(),text('开会中')]:
            still=s.render(dict(cfg,motion='still'),0)
            for motion in MOTIONS:
                with self.subTest(cfg=cfg,motion=motion):
                    scene=dict(cfg,motion=motion)
                    self.assertEqual(s.render(dict(scene,rate=0),3.12),still)
                    frames={s.render(scene,t) for t in TIMES}
                    if motion=='still':
                        self.assertEqual(len(frames),1)
                    else:
                        self.assertGreater(len(frames),2)
                    normal=s.render(scene,.45)
                    inverse=s.render(dict(scene,invert=True),.45)
                    self.assertEqual(len(normal),810)
                    if motion in ('sand','rise','type'):
                        self.assertLess(sum(inverse),sum(bytes(255-level for level in normal)))
                        self.assertEqual(s.render(dict(scene,invert=True),0),bytes(810))
                        self.assertEqual(s.render(dict(scene,invert=True),2.43),bytes(255-x for x in still))
                    elif motion=='pulse':
                        self.assertEqual(s.render(dict(scene,invert=True),0),bytes(255-x for x in still))
                    else:
                        self.assertEqual(inverse,bytes(255-level for level in normal))
                    if motion in ('type','sand','rise'):
                        self.assertEqual(s.render(scene,2.43),still)

    def test_type_letters(self):
        cfg=text(motion='type')
        counts=[sum(s.render(cfg,(i+.1)*.63*3/6)) for i in range(6)]
        self.assertEqual(counts,sorted(set(counts)))
        self.assertEqual(counts[-1],sum(s.render(text(motion='still'),0)))

    def test_inverse_type_whole_letters(self):
        cfg=text('开会中',motion='type',invert=True,face='pixel',size='large')
        final=s.render(dict(cfg,motion='still'),0)
        left,top,w,h,_,edges=s._layer('开会中','diagonal',0,1,'pixel','large')
        groups=[[i for i,(u,d,_,_) in enumerate(s._GRID)
                 if a<=u-left<b and top<=d<top+h and final[i]]
                for a,b in zip([0]+edges,edges)]
        self.assertTrue(all(groups))
        seen=[]
        for t in range(101):
            frame=s.render(cfg,t*.0189)
            for group in groups:
                self.assertEqual(len({bool(frame[i]) for i in group}),1)
            seen.append(sum(bool(frame[group[0]]) for group in groups))
        self.assertEqual(sorted(set(seen)),[0,1,2,3])
        self.assertEqual(seen,sorted(seen))

    def test_drop_and_stack(self):
        cfg=icon(motion='rise')
        # The lower portion appears before the upper half of the pictogram.
        self.assertTrue(all(d>6 for (_,d,_,_),a in zip(s._GRID,s.render(cfg,.45)) if a))
        self.assertTrue(any(d<6 for (_,d,_,_),a in zip(s._GRID,s.render(cfg,2)) if a))
        # At least some grains occupy space above their final resting place.
        still=s.render(icon(motion='still'),0)
        falling=s.render(icon(motion='sand'),.41)
        self.assertTrue(any(x and not y for x,y in zip(falling,still)))

    def test_both_walls_and_rate(self):
        cfg=icon(motion='bounce')
        def extent(t):
            columns={u for (u,_,_,_),a in zip(s._GRID,s.render(cfg,t)) if a}
            return min(columns),max(columns),len(columns)
        center,right,left=map(extent,(0,.65,1.95))
        self.assertEqual(center,(27,40,14))
        self.assertEqual(right[1],53)
        self.assertEqual(left[0],14)
        self.assertLess(max(right[2],left[2]),center[2])
        self.assertEqual(s.render(dict(cfg,rate=200),.325),s.render(cfg,.65))
        self.assertEqual(s.render(cfg,2.6),s.render(cfg,0))

    def test_entire_phrase_persists(self):
        cfg=text('开会中请稍候',motion='type')
        for t in (2.4,5.4,8.4):
            frame=s.render(cfg,t)
            self.assertEqual(frame,s.render(dict(cfg,motion='still'),0))
            self.assertTrue(all(14<=u<=53 for (u,_,_,_),a in zip(s._GRID,frame) if a))
        for layout in ('horizontal','vertical','diagonal'):
            for lines in (1,2):
                for motion in MOTIONS:
                    scene=dict(cfg,layout=layout,lines=lines,motion=motion)
                    with self.subTest(scene=scene):
                        self.assertGreater(max(s.render(scene,2.43)),0)

    @unittest.skipUnless(shutil.which('node'),'Node.js not installed')
    def test_preview_matches_hardware_frames(self):
        # No canvas is needed for the hand-drawn Latin and icon bitmaps.
        inputs=[icon(name) for name in s.ICONS]+[text('ABC123'),text('Hi'),text(),
                                                 text('HELP\nME',lines=2)]
        cases=[(dict(cfg,motion=motion,invert=i%2==1),t) for cfg in inputs
               for motion in MOTIONS for i,t in enumerate(TIMES)]
        code="""global.window=global;
        require('./art.js');require('./gravity.js');require('./signage.js');
        const rows=JSON.parse(require('fs').readFileSync(0,'utf8'));
        const out=rows.map(([cfg,t])=>Buffer.from(Signage.render(cfg,t)).toString('hex'));
        process.stdout.write(JSON.stringify(out));"""
        reply=subprocess.check_output(['node','-e',code],input=json.dumps(cases).encode(),cwd=BASE)
        frames=json.loads(reply)
        self.assertEqual(len(frames),len(cases))
        for (cfg,t),frame in zip(cases,frames):
            actual=s.render(cfg,t)
            self.assertTrue(actual.hex()==frame,(cfg,t))


if __name__=='__main__':
    unittest.main(verbosity=2)
