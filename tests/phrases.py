"""Run with -I -B -S. Compare illuminated positions, not just non-empty frames."""
from pathlib import Path
from importlib import util
import unittest
import subprocess
import json
import shutil

BASE=Path(__file__).resolve().parents[1]/'src'
spec=util.spec_from_file_location('full_signs', BASE/'signage.py')
s=util.module_from_spec(spec)
spec.loader.exec_module(s)
CASES=('开会中','请勿打扰','Coding','OFFLINE','BUSY\nCODING','开会中请稍候',
       'ABC123','开车中','嗨\nHELLO','(♥‿♥)','A1中','正在开会，稍后回复')

def cfg(word,layout='diagonal',motion='still'):
    return dict(mode='text',text=word,layout=layout,lines=2 if '\n' in word else 1,
                rate=100,motion=motion)

def position(frame):
    lit=[(u,d,value) for (u,d,x,y),value in zip(s._GRID,frame,strict=True) if value]
    offset=min(u for u,d,value in lit)
    # Compare the entire shape modulo a single translation, retaining gray values.
    return offset,[(u-offset,d,value) for u,d,value in lit]

class FullText(unittest.TestCase):
    def test_no_lost_letters_between_walls(self):
        for word in CASES:
            for layout in ('diagonal','horizontal','vertical'):
                c=cfg(word,layout)
                with self.subTest(word=word,layout=layout):
                    start,ref=position(s.render(c,0))
                    steps=[]
                    for i in range(49):
                        frame=s.render(dict(c,motion='bounce'),i*2.6/48)
                        offset,shape=position(frame)
                        self.assertTrue(shape==ref,(word,layout,i))
                        steps.append(offset)
                    self.assertGreater(steps[12],start)
                    self.assertLess(steps[36],start)
                    self.assertEqual(steps[0],steps[-1])

    def test_complete_holds_every_loop(self):
        for word in CASES:
            c=cfg(word)
            ref=s.render(c,0)
            for mode in ('type','sand','rise'):
                for axis in ('strip','physical') if mode!='type' else ('strip',):
                    for t in (2.4,5.4,8.4):
                        with self.subTest(word=word,mode=mode,axis=axis,t=t):
                            frame=s.render(dict(c,motion=mode,axis=axis),t)
                            self.assertTrue(frame==ref)
                            self.assertTrue(s.render(dict(c,motion=mode,axis=axis,invert=True),t)==bytes(255-v for v in ref))

    def test_typing_adds_each_letter_without_shifting(self):
        for word in ('开会中','开会中请稍候','Coding','请勿打扰','OFFLINE','A1中'):
            with self.subTest(word=word):
                c=cfg(word,motion='type')
                masks=[]
                for i in range(len(word)):
                    data=s.render(c,(i+.1)*3*.63/len(word))
                    masks.append({(i,n) for i,n in enumerate(data) if n})
                self.assertTrue(all(a < b for a,b in zip(masks,masks[1:])))
                self.assertEqual(data,s.render(dict(c,motion='still'),0))

    def test_text_or_icon_direction(self):
        for c in [cfg('Coding'),cfg('开会中','horizontal'),cfg('开会中','vertical'),dict(mode='icon',icon='heart',rate=100,motion='still')]:
            for effect in ('rise','sand'):
                f=dict(c,motion=effect)
                self.assertEqual(s.render(f,.94),s.render(dict(f,axis='strip'),.94))
                self.assertNotEqual(s.render(f,.94),s.render(dict(f,axis='physical'),.94))
                self.assertEqual(s.render(dict(f,axis='physical'),2.2),s.render(c,0))

    @unittest.skipUnless(shutil.which('node'),'Node.js unavailable')
    def test_full_loop_preview(self):
        cases=[(dict(c,motion=motion,axis='physical',invert=i%2==0),i*.17)
               for c in (cfg('Coding'),cfg('BUSY\nCODING'),cfg('OFFLINE'),dict(mode='icon',icon='car',rate=145))
               for motion in ('bounce','rise','type','sand') for i in range(32)]
        code="""global.window=global;require('./art.js');require('./gravity.js');require('./signage.js');
        const rows=JSON.parse(require('fs').readFileSync(0,'utf8'));
        process.stdout.write(JSON.stringify(rows.map(([cfg,t])=>Buffer.from(Signage.render(cfg,t)).toString('hex'))))"""
        results=json.loads(subprocess.check_output(['node','-e',code],input=json.dumps(cases).encode(),cwd=BASE))
        for (c,t),result in zip(cases,results,strict=True):
            self.assertTrue(s.render(c,t).hex()==result,(c,t))

if __name__=='__main__':unittest.main(verbosity=2)
