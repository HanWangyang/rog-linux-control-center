"""Clock calibration, time zones, day boundaries and cross-language LED parity."""
from datetime import datetime
from importlib import util
from itertools import product
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]/'src'
spec=util.spec_from_file_location('dial_module',ROOT/'dials.py')
dial=util.module_from_spec(spec)
spec.loader.exec_module(dial)
grid=tuple((r-d,d,r-2*d,r) for r in range(68)
           for d in reversed(range(min(15,1+r//2))))
cases=[dict(layout=layout,seconds=sec,face=face,size=size)
       for layout,sec,face,size in product(('diagonal','horizontal'),(True,False),
                                          ('clean','digital','bold'),('small','large'))]
moments=[
    ('2026-12-25T15:59:59+00:00','23:59:59'),
    ('2026-12-25T16:00:00+00:00','00:00:00'),
    ('2026-12-25T04:00:00+00:00','12:00:00'),
    ('2026-12-31T17:23:45+00:00','01:23:45'),
    ('2027-01-01T12:36:58+00:00','20:36:58'),
]


class Dials(unittest.TestCase):
    def test_beijing_day_rollover(self):
        for moment,expected in moments:
            instant=datetime.fromisoformat(moment)
            with patch.object(dial,'datetime') as clock:
                clock.now.side_effect=lambda zone: instant.astimezone(zone)
                self.assertEqual(dial.time(),expected)
                self.assertEqual(dial.render({},grid),
                                 dial.frame(expected.replace(':',''),'diagonal','clean','large',grid))

    def test_zoned_leds(self):
        for zone, instant, expected in (
                ('UTC', '2026-01-01T00:00:00+00:00', '00:00:00'),
                ('America/Puerto_Rico', '2026-01-01T00:00:00+00:00', '20:00:00'),
                ('America/New_York', '2026-03-08T06:59:59+00:00', '01:59:59'),
                ('America/New_York', '2026-03-08T07:00:00+00:00', '03:00:00'),
                ('America/New_York', '2026-11-01T06:00:00+00:00', '01:00:00'),
                ('Asia/Kolkata', '2026-12-31T20:01:02+00:00', '01:31:02'),
                ('Asia/Kathmandu', '2026-12-31T20:01:02+00:00', '01:46:02'),
                ('Asia/Katmandu', '2026-12-31T20:01:02+00:00', '01:46:02')):
            with self.subTest(zone=zone, instant=instant), patch.object(dial, 'datetime') as clock:
                clock.now.side_effect = datetime.fromisoformat(instant).astimezone
                self.assertEqual(dial.time(zone), expected)
                for seconds in (False, True):
                    cfg = dict(timezone=zone, seconds=seconds)
                    digits = expected.replace(':', '')[:6 if seconds else 4]
                    self.assertEqual(dial.render(cfg, grid),
                                     dial.frame(digits, 'diagonal', 'clean', 'large', grid))

    def test_local_reloads_only_when_system_zone_changes(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(dial, 'datetime') as clock:
            clock.now.side_effect = datetime.fromisoformat('2026-12-31T20:01:02+00:00').astimezone
            local = Path(tmp)/'localtime'
            with patch.object(dial, '_LOCALTIME', local):
                self.assertEqual(dial.time('local'), '20:01:02')  # No configured zone.
                local.symlink_to('/usr/share/zoneinfo/America/Puerto_Rico')
                self.assertEqual(dial.time('local'), '16:01:02')
                cached = dial.clock_zone('local')
                self.assertIs(dial.clock_zone('local'), cached)
                local.unlink()
                local.symlink_to('/usr/share/zoneinfo/Asia/Tokyo')
                self.assertEqual(dial.time('local'), '05:01:02')
                self.assertEqual(dial.time(), '04:01:02')  # Old presets stay in Beijing.

    def test_digits_keep_contrast(self):
        for h,w in ((5,3),(6,4),(7,4),(9,5),(11,5),(13,7)):
            for face in ('clean','digital','bold'):
                masks=set()
                for n in range(10):
                    rows=dial._glyph(face,w,h,n)
                    self.assertEqual(len(rows),h)
                    self.assertTrue(all(len(row)==w and max(row)>0 for row in rows))
                    mask=bytes(int(value>=170) for row in rows for value in row)
                    masks.add(mask)
                self.assertEqual(len(masks),10,(h,face))

    def test_footprints_and_alignment(self):
        self.assertEqual(len(grid),810)
        for label in ('123456','000000','888888','235959'):
            masks=set()
            for cfg in cases:
                n=6 if cfg['seconds'] else 4
                pixels=dial.frame(label[:n],cfg['layout'],cfg['face'],cfg['size'],grid)
                self.assertEqual(len(pixels),810)
                self.assertEqual(max(pixels),255)
                masks.add(pixels)
                if cfg['layout']=='diagonal':
                    self.assertTrue(all(14<=u<=53 for (u,*_),value in zip(grid,pixels) if value))
            self.assertEqual(len(masks),len(cases))
        # Upright groups use exactly two emitters for every lit logical dot.
        for cfg in (c for c in cases if c['layout']=='horizontal'):
            w,h=(4,6) if cfg['size']=='large' else (3,5)
            for digit in range(10):
                text=str(digit)*(6 if cfg['seconds'] else 4)
                pixels=dial.frame(text,cfg['layout'],cfg['face'],cfg['size'],grid)
                glyph=dial._glyph(cfg['face'],w,h,digit)
                self.assertEqual(sum(pixels),2*len(text)*sum(map(sum,glyph)))

    def test_photo_calibration(self):
        frame=dial.frame('200000','diagonal','clean','large',grid)
        points={(u,d):value for (u,d,_,_),value in zip(grid,frame)}
        self.assertEqual([points[p] for p in ((18,5),(14,5),(18,11),(15,11))],
                         [255,0,0,255])

    @unittest.skipUnless(shutil.which('node'),'Requires Node for browser pixel comparison')
    def test_preview_matches_wire(self):
        code="""global.window=global;
            require('./art.js');require('./dials.js');
            const [cases,epochs,zones]=JSON.parse(process.argv[1]);
            const out=epochs.map(stamp=>{
              Date.now=()=>stamp;
              return [Dials.time(),cases.map(p=>Buffer.from(Dials.render(p,animeGrid)).toString('hex')),
                zones.map(z=>[Dials.time(z),Dials.offset(z),Buffer.from(Dials.render({timezone:z},animeGrid)).toString('hex')])];
            });
            process.stdout.write(JSON.stringify(out));"""
        zones=['America/New_York','Asia/Kathmandu','America/Puerto_Rico','UTC','Pacific/Kiritimati']
        instants=moments+[('2026-03-08T06:59:59+00:00','14:59:59'),('2026-03-08T07:00:00+00:00','15:00:00')]
        stamps=[int(datetime.fromisoformat(moment).timestamp()*1000) for moment,_ in instants]
        expected=[]
        for when,label in instants:
            outputs=[]
            for zone in zones:
                instant=datetime.fromisoformat(when).astimezone(dial.clock_zone(zone))
                hours,minutes=divmod(abs(int(instant.utcoffset().total_seconds()//60)),60)
                offset='UTC'+('-' if instant.utcoffset().total_seconds()<0 else '+')+str(hours)
                if minutes:offset+=f':{minutes:02}'
                outputs.append([instant.strftime('%H:%M:%S'),offset,
                                dial.frame(instant.strftime('%H%M%S'),'diagonal','clean','large',grid).hex()])
            with patch.object(dial,'time',return_value=label):
                expected.append([label,[dial.render(cfg,grid).hex() for cfg in cases],outputs])
        for tz in ('UTC','America/Puerto_Rico','Asia/Shanghai','Pacific/Auckland'):
            child=dict(os.environ,TZ=tz)
            data=subprocess.check_output(['node','-e',code,json.dumps([cases,stamps,zones])],
                                         cwd=ROOT,env=child)
            self.assertEqual(json.loads(data),expected,tz)


if __name__=='__main__':
    unittest.main(verbosity=2)
