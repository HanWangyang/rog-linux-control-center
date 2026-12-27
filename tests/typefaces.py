"""Offline regression tests for the fixed LED font, Noto and legacy lettering."""
import importlib.util
import itertools
import json
from pathlib import Path
import shutil
import subprocess
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]/'src'
spec=importlib.util.spec_from_file_location('signage_fonts',ROOT/'signage.py')
s=importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)
FACES=('classic','light','pixel')
SIZES=('small','medium','large')
LAYOUTS=('diagonal','horizontal','vertical')


def cfg(text,face='pixel',size='large',layout='diagonal',motion='still'):
    return dict(mode='text',text=text,face=face,size=size,layout=layout,
                motion=motion,lines=2 if '\n' in text else 1,rate=100)


class Typefaces(unittest.TestCase):
    def test_complete_pack(self):
        # Sorted, fixed-stride records, no duplicate codepoints or JS-only data.
        for n,count in [(8,28411),(10,25383),(12,37928)]:
            stride=3+(n*n+7)//8
            data=s._pixel_table(n)
            self.assertEqual(len(data),count*stride)
            keys=[int.from_bytes(data[i:i+3],'big') for i in range(0,len(data),stride)]
            codes=[key>>4 for key in keys]
            self.assertEqual(codes,sorted(set(codes)))
            self.assertTrue(all(0<key&15<=n for key in keys))
            self.assertIsNone(s._pixel_glyph(n,'\U0010ffff'))
        license_text=(ROOT/'PIXEL-FONTS-OFL.txt').read_text()
        self.assertIn(license_text,(ROOT/'pixel-font.js').read_text())
        self.assertIn('SIL OPEN FONT LICENSE', license_text)

    def test_reference_sample(self):
        # Native 12 px 开, preserving all eleven ink rows in the original BDF.
        w,h,data=s._layer('开','diagonal',0,1,'pixel','large')[2:5]
        self.assertEqual((w,h),(11,11))
        rows=[sum(1<<(10-x) for x in range(w) if data[y*w+x]) for y in range(h)]
        self.assertEqual(rows,[0x3ff,0x84,0x84,0x84,0x84,0x7ff,0x84,0x84,0x104,0x104,0x204])
        for word in ('开会中','Coding'):
            self.assertEqual([s._layer(word,'diagonal',0,1,'pixel',scale)[2]
                              for scale in SIZES],[23,29,35])

    def test_size_and_face_are_independent(self):
        for word in ('开会中','Coding','12:34','A1中'):
            seen=set()
            for face in FACES:
                shapes=[]
                for size in SIZES:
                    frame=s.render(cfg(word,face,size),0)
                    self.assertEqual(len(frame),810)
                    self.assertGreater(max(frame),80)
                    seen.add(frame)
                    shapes.append(s._layer(word,'diagonal',0,1,face,size)[2])
                self.assertTrue(shapes[0]<shapes[1]<shapes[2])
            self.assertEqual(len(seen),9)
            old=cfg(word,'classic','large')
            del old['face'],old['size']
            self.assertEqual(s.render(old,0),s.render(cfg(word,'classic','large'),0))

    def test_fallback_and_motion(self):
        # Non-BDF symbols fall back without losing the rest of the string.
        self.assertEqual(s.render(cfg('ᕕ( ᐛ )ᕗ'),0),s.render(cfg('ᕕ( ᐛ )ᕗ','light'),0))
        for word,face,size,layout in itertools.product(
                ('开会中','Coding','中1\nAB'),FACES,SIZES,LAYOUTS):
            with self.subTest(word=word,face=face,size=size,layout=layout):
                c=cfg(word,face,size,layout)
                still=s.render(c,0)
                self.assertGreater(max(still),0)
                self.assertEqual(s.render(dict(c,motion='type'),2.4),still)
                for t in (.65,1.95):
                    self.assertEqual(sorted(s.render(dict(c,motion='bounce'),t)),sorted(still))
                scrolling=dict(c,motion='scroll')
                self.assertNotEqual(s.render(scrolling,0),s.render(scrolling,.48))

    @unittest.skipUnless(shutil.which('node'),'Node.js unavailable')
    def test_all_pixel_layouts_match_browser(self):
        cases=[]
        # A pixel-only render needs neither Canvas in JS nor system fonts in Python.
        for word,size,layout,motion in itertools.product(
                ('开会中','Coding','工作中\n12:34','Hello 中'),SIZES,LAYOUTS,
                ('still','type','scroll','bounce','pulse','rise','sand')):
            c=cfg(word,'pixel',size,layout,motion)
            for t in (.37,1.8,2.4):
                cases.append((c,t))
        code="""global.window=global;require('./art.js');require('./gravity.js');
        require('./pixel-font.js');require('./signage.js');
        const cases=JSON.parse(require('fs').readFileSync(0,'utf8'));
        for(const [cfg,t] of cases)process.stdout.write(Buffer.from(Signage.render(cfg,t)));"""
        result=subprocess.check_output(['node','-e',code],input=json.dumps(cases).encode(),cwd=ROOT)
        self.assertEqual(len(result),len(cases)*810)
        with patch.object(s,'_fonts',side_effect=AssertionError('unexpected fallback')):
            for i,(c,t) in enumerate(cases):
                self.assertTrue(s.render(c,t)==result[i*810:(i+1)*810],(c,t))


if __name__=='__main__':unittest.main(verbosity=2)
