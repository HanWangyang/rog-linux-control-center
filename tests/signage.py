"""Offline AniMe signage tests. Uses no HID or desktop session."""
from datetime import datetime
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

BASE=Path(__file__).resolve().parents[1]/'src'
spec=importlib.util.spec_from_file_location('signage_render', BASE/'signage.py')
s=importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


def text(value,layout='diagonal',lines=1,rate=0):
    return dict(mode='text',text=value,layout=layout,lines=lines,rate=rate)


class Signage(unittest.TestCase):
    def test_geometry(self):
        self.assertEqual(len(s._GRID),810)
        self.assertEqual(len({(x,y) for _,_,x,y in s._GRID}),810)
        self.assertEqual(len({(u,d) for u,d,_,_ in s._GRID}),810)
        self.assertTrue(all(y-x in range(0,29,2) for _,_,x,y in s._GRID))
        self.assertEqual(s._GRID[0],(0,0,0,0))
        self.assertEqual(s._GRID[-1],(67,0,67,67))

    def test_outer_lid_orientation(self):
        # A field photo of the old F2 arrow had F's long stroke at the
        # bottom and the 2 resembled a 5. Pin each segment to actual
        # addresses rather than only comparing two copies of the math.
        def led(u,d):
            row=u+d
            length=min(15,1+row//2)
            return sum(min(15,1+n//2) for n in range(row))+length-1-d
        for i,(u,d,x,y) in enumerate(s._GRID):
            self.assertEqual((i,x,y),(led(u,d),u-d,u+d))
        values=s.dials.frame('200000','diagonal','clean','large',s._GRID)
        self.assertEqual(values[led(18,5)],255)
        self.assertEqual(values[led(14,5)],0)
        self.assertEqual(values[led(18,11)],0)
        self.assertEqual(values[led(15,11)],255)

    def test_cjk_and_kaomoji(self):
        path=list(sys.path)
        self.assertNotEqual(s.render(text('开车中'),0),s.render(text('开会中'),0))
        for value in ('忙','ᕕ( ᐛ )ᕗ','ᕦ(ò_ó)ᕤ','(♥‿♥)','CODING','工作中\nBUSY','灯'*60):
            data=s.render(text(value,lines=2 if '\n' in value else 1),0)
            self.assertEqual(len(data),810)
            self.assertGreater(max(data),75)
            self.assertNotEqual(min(data),max(data))
        self.assertEqual(path,sys.path)
        with self.assertRaises(ValueError):s.render(text('X'*61),0)
        with self.assertRaises(ValueError):s.render(text('foo\nbar\ntest'),0)

    def test_static_and_scrolling(self):
        forms=set()
        for layout in ('diagonal','horizontal','vertical'):
            for n in (1,2):
                cfg=text('开会中',layout,n)
                first=s.render(cfg,0)
                forms.add(first)
                self.assertEqual(first,s.render(cfg,12))
                self.assertNotEqual(max(first),0)
                cfg['rate']=75
                self.assertNotEqual(s.render(cfg,0),s.render(cfg,1))
                self.assertEqual(s.render(cfg,2),s.render(dict(cfg,rate=150),1))
        self.assertEqual(len(forms),6)

    def test_scroll_uses_full_height_columns_only(self):
        for message in ('开会中', '正在开会，稍后回复', 'F 2 →', 'Hello'):
            cfg=text(message,rate=80)
            locations=[i for i,(u,_,_,_) in enumerate(s._GRID) if not 14<=u<=53]
            self.assertEqual(len(locations),210)
            for tick in range(120):
                frame=s.render(cfg,tick/9.6)
                self.assertTrue(all(not frame[i] for i in locations))

    def test_beijing_clock(self):
        for layout in ('diagonal','horizontal'):
            for seconds in (False,True):
                cfg=dict(mode='clock',seconds=seconds,layout=layout)
                with patch.object(s.dials,'datetime') as local:
                    local.now.return_value=datetime(2026,12,25,18,59,58)
                    a=s.render(cfg,0)
                    self.assertEqual(s.render(cfg,99999),a)
                    local.now.return_value=datetime(2026,12,25,18,59,59)
                    self.assertEqual(s.render(cfg,0)!=a,seconds)
                    local.now.return_value=datetime(2026,12,25,19,0,0)
                    self.assertNotEqual(s.render(cfg,0),a)
                    self.assertGreater(sum(1 for b in a if b>0),70)
                    self.assertEqual(len(a),810)

    def test_icons_and_bands(self):
        icons=set()
        for name in s.ICONS:
            cfg=dict(mode='icon',icon=name,rate=0)
            a=s.render(cfg,0)
            icons.add(a)
            self.assertEqual(s.render(cfg,.25),a)
            self.assertNotEqual(s.render(dict(cfg,rate=100),.25),a)
        self.assertEqual(len(icons),8)
        off=s.render(dict(mode='levels',levels=[0]*16),0)
        self.assertEqual(off,bytes(810))
        masks=[]
        for i in range(16):
            values=[0]*16
            values[i]=255
            pixels=s.render(dict(mode='levels',levels=values),0)
            mask={j for j,p in enumerate(pixels) if p}
            self.assertEqual(len(mask),30)
            self.assertTrue(all(not mask.intersection(old) for old in masks))
            masks.append(mask)

    @unittest.skipUnless(shutil.which('node'),'Node.js not installed')
    def test_preview_pixel_parity(self):
        # No DOM is needed for the pixel clock, hand-drawn icons or meters.
        cases=[dict(mode='clock',seconds=seconds,layout=layout)
               for seconds in (False,True) for layout in ('diagonal','horizontal')]
        cases += [dict(mode='icon',icon=name,rate=rate) for name in s.ICONS for rate in (0,85)]
        cases += [dict(mode='levels',levels=[n*17 for n in range(16)])]
        code="""global.window=global;
        require('./art.js');require('./dials.js');require('./gravity.js');require('./signage.js');
        Date.now=()=>Date.UTC(2026,11,25,13,34,56);
        const out=JSON.parse(process.argv[1]).map(c=>Buffer.from(Signage.render(c,.261)).toString('hex'));
        process.stdout.write(JSON.stringify(out))"""
        raw=subprocess.check_output(['node','-e',code,json.dumps(cases)],cwd=BASE)
        with patch.object(s.dials,'datetime') as local:
            local.now.return_value=datetime(2026,12,25,21,34,56)
            expected=[s.render(c,.261).hex() for c in cases]
        self.assertEqual(json.loads(raw),expected)


if __name__=='__main__':
    unittest.main(verbosity=2)
