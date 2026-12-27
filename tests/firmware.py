"""Exercise illustrative firmware animations without a browser or a device."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'src'
PRELUDE = """
const assert = require('node:assert/strict');
global.window=global;
require('./art.js');
require('./firmware.js');
const {render,stages}=Firmware;
const options=Object.values(stages).flat();
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js required')
class Firmware(unittest.TestCase):
    def check(self, code):
        subprocess.run(['node','-e',PRELUDE+code], cwd=ROOT, check=True, timeout=12)

    def test_stage_ids_in_default_first_order(self):
        self.check("""
        assert.deepEqual(Object.keys(stages),['awake','boot','sleep','shutdown']);
        assert.deepEqual(Object.values(stages).map(pair=>pair.map(o=>o.id)),[
            ['BinaryBannerScroll','RogLogoGlitch'], ['GlitchConstruction','StaticEmergence'],
            ['BannerSwipe','Starfield'], ['GlitchOut','SeeYa']]);
        assert.deepEqual(options.map(o=>o.label),[
            '二进制滚屏','徽标故障','故障拼合','渐显','横幅掠过','星空','故障消散','再见']);
        assert.ok(options.every(o=>Object.isFrozen(o)));
        assert.ok(!render('invalid',.75).some(Boolean));
        """)

    def test_independent_replay_and_motion(self):
        self.check("""
        const starts=new Set();
        for(const {id} of options){
            const first=render(id);
            assert.ok(first instanceof Uint8Array && first.length===810,id);
            assert.ok(first.some(Boolean),id);
            starts.add(Buffer.from(first).toString('base64'));
            const shapes=new Set();
            let sum=first.reduce((a,b)=>a+b,0);
            for(let i=1;i<=150;i++){
                const data=render(id,i/25);
                const next=data.reduce((a,b)=>a+b,0);
                // No sudden all-panel flash at a phase boundary.
                assert.ok(Math.abs(sum-next)<810*8,id);
                sum=next;
                shapes.add(Buffer.from(data).toString('base64'));
            }
            assert.ok(shapes.size>50,id);
            assert.deepEqual(first,render(id,0));
            first.fill(0);
            assert.ok(render(id,0).some(Boolean));
        }
        assert.equal(starts.size,8);
        """)

    def test_binary_banner_scrolls_left_in_calibrated_grid(self):
        self.check("""
        const a=render('BinaryBannerScroll',0),b=render('BinaryBannerScroll',7/9);
        const row=(data,d)=>animeGrid.filter(p=>14-p.v===d).map(p=>data[p.index]);
        // Bits 4 and 5 of the tape: 1, then 0 at column 28 after one digit.
        const cols=data=>row(data,7).slice(28-7,33-7).map(n=>Number(n>0));
        assert.deepEqual(cols(a),[0,0,1,0,0]);
        assert.deepEqual(cols(b),[1,0,0,0,1]);
        assert.deepEqual(a,render('BinaryBannerScroll',16*7/9));
        """)


if __name__=='__main__':
    unittest.main(verbosity=2)
