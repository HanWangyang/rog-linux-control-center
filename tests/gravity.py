"""No device access. Check vertical paths against the G835LW's wire geometry."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import unittest

BASE = Path(__file__).resolve().parents[1] / 'src'
spec = importlib.util.spec_from_file_location('lighting_gravity', BASE/'gravity.py')
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
spec = importlib.util.spec_from_file_location('lighting_signs', BASE/'signage.py')
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)
GRID = tuple((y-d, d, y-2*d, y) for y in range(68)
             for d in reversed(range(min(15, 1+y//2))))
STRIP = tuple((u,d,u,d) for u,d,_,_ in GRID)
EFFECTS = ('rise', 'sand')
ORDERS = ('sweep', 'rows', 'height')
CODING = dict(mode='text',text='Coding',face='pixel',size='large',layout='diagonal',
              lines=1,motion='sand',rate=100)


def mask(predicate):
    return bytes(255 if predicate(x, y) else 0 for _, _, x, y in GRID)


def spot(x, y):
    return mask(lambda col, row: (col, row) == (x, y))


class Gravity(unittest.TestCase):
    def test_motion_keeps_physical_x(self):
        # Sample every LED, including single-emitter and truncated columns.
        for index, (_, _, x, y) in enumerate(GRID):
            data = bytearray(810)
            data[index] = 255
            for effect in EFFECTS:
                for phase in (.10, .25, .40):
                    frame = g.render(data, effect, phase, GRID)
                    for i, light in enumerate(frame):
                        if light:
                            self.assertEqual(GRID[i][2], x)
                            if effect == 'rise':
                                self.assertGreaterEqual(GRID[i][3], y)
                            else:
                                self.assertLessEqual(GRID[i][3], y)

    def test_isolated_particle_direction_and_distance(self):
        for effect, direction in (('rise', -1), ('sand', 1)):
            data = spot(25, 39)
            trajectory = []
            for i in range(50):
                frame = g.render(data, effect, i/54, GRID)
                if not any(frame):
                    continue
                self.assertLessEqual(sum(v > 0 for v in frame), 2)
                trajectory.append(sum(pt[3]*v for pt,v in zip(GRID,frame))/sum(frame))
            self.assertEqual(trajectory[-1], 39)
            self.assertGreater(direction*(trajectory[-1]-trajectory[0]), 12)
            self.assertTrue(all(direction*(b-a)>=-.01
                                for a,b in zip(trajectory,trajectory[1:])))

    def test_rising_rows_synchronize_across_columns(self):
        data = mask(lambda x,y: y in (20,40) and 15<=x<=20)
        middle = g.render(data,'rise',.36,GRID)
        self.assertTrue(all(middle[i] == (255 if y==40 else 0)
                            for i,(_,_,_,y) in enumerate(GRID) if data[i]))

    def test_settle_hold_and_fade(self):
        data = bytes((i*137+3)%256 for i in range(810))
        for effect in EFFECTS:
            for p in (.75, .80, .90):
                self.assertEqual(g.render(data,effect,p,GRID),data)
            self.assertEqual(g.render(data,effect,1,GRID),bytes(810))
            self.assertTrue(all(abs(2*v-u)<=1 for v,u in
                                zip(g.render(data,effect,.95,GRID),data)))
            self.assertEqual(g.render(bytes(810),effect,.5,GRID),bytes(810))
            moving = {g.render(data,effect,t/54,GRID) for t in range(36)}
            self.assertGreater(len(moving),25)

    def test_staggered_pour_sweeps_left_to_right(self):
        for grid in (GRID, STRIP):
            # A solid rectangle, independent of the panel's tapered edges.
            data=bytes(255 if 16<=x<=34 else 0 for _,_,x,y in grid)
            left=[i for i,(_,_,x,y) in enumerate(grid) if 16<=x<=18]
            right=[i for i,(_,_,x,y) in enumerate(grid) if 32<=x<=34]
            early=g.render(data,'sand',.12,grid)
            self.assertGreater(sum(early),0)
            self.assertLess(sum(bool(v) for v in early),sum(bool(v) for v in data)/6)
            mid=g.render(data,'sand',.37,grid)
            self.assertTrue(all(mid[i]==255 for i in left))
            self.assertTrue(all(mid[i]==0 for i in right))
            self.assertEqual(g.render(data,'sand',.75,grid),data)

    def test_each_column_settles_bottom_first(self):
        for grid in (GRID, STRIP):
            target=bytes(255 if x==20 else 0 for _,_,x,_ in grid)
            column=sorted((y,i) for i,(_,_,x,y) in enumerate(grid) if x==20)
            arrivals=[]
            frames=[g.render(target,'sand',tick/240,grid) for tick in range(180)]
            for y,i in reversed(column):
                # Interpolated highlights in transit do not count as settled.
                arrivals.append(1+max(k for k,frame in enumerate(frames) if frame[i]!=255))
            self.assertEqual(arrivals,sorted(arrivals))
            self.assertGreater(len(set(arrivals)),9)
            self.assertGreater(arrivals[-1]-arrivals[0],24)

    def test_inverse_background_accumulates_instead_of_flashing(self):
        target=bytes(0 if 24<=u<=32 and 4<=d<=10 else 255 for u,d,_,_ in GRID)
        for effect in EFFECTS:
            for grid in (GRID, STRIP):
                self.assertEqual(g.render(target,effect,0,grid),bytes(810))
                early=g.render(target,effect,.10,grid)
                self.assertLess(sum(early),sum(target)*.25)
                mid=g.render(target,effect,.42,grid)
                self.assertGreater(sum(mid),sum(target)*.20)
                self.assertLess(sum(mid),sum(target)*.85)
                self.assertEqual(g.render(target,effect,.8,grid),target)
                self.assertEqual(g.render(target,effect,1,grid),bytes(810))

    def test_layer_order_does_not_follow_path_axis(self):
        # The same three LED groups lie in one unfolded row, but have
        # substantially different physical heights on the diagonal lid.
        data=bytes(255 if u in (16,28,40) and d in (4,7,10) else 0 for u,d,_,_ in GRID)
        lit=[i for i,v in enumerate(data) if v]
        for path in (GRID,STRIP):
            for order,coordinate in (('rows',1),('height',3)):
                layers=sorted({GRID[i][coordinate] for i in lit},reverse=True)
                frames=[g.render(data,'sand',k/300,path,order) for k in range(226)]
                arrivals={i:1+max(k for k,f in enumerate(frames) if f[i]!=255)
                          for i in lit}
                for n,layer in enumerate(layers):
                    times=[arrivals[i] for i in lit if GRID[i][coordinate]==layer]
                    self.assertLessEqual(max(times)-min(times),1)
                    if n:
                        self.assertGreater(min(times),last)
                    last=max(times)
                self.assertEqual(frames[-1],data)

    def test_order_switches_keep_the_correct_trajectories(self):
        idx=GRID.index((32,12,20,44))
        data=spot(20,44)
        for order in ORDERS:
            for path in (GRID,STRIP):
                points=[]
                for k in range(91):
                    frame=g.render(data,'sand',k/120,path,order)
                    for i,value in enumerate(frame):
                        if value:
                            self.assertEqual(path[i][2],path[idx][2])
                            self.assertLessEqual(path[i][3],path[idx][3])
                            points.append(i)
                self.assertEqual(points[-1],idx)
                self.assertGreater(len(set(points)),4)

    def test_coding_and_inverted_background(self):
        for axis in ('strip','physical'):
            cfg=dict(CODING,axis=axis)
            self.assertEqual(s.render(cfg,.84),s.render(dict(cfg,sandOrder='sweep'),.84))
            frames=[s.render(dict(cfg,sandOrder=order),1) for order in ORDERS]
            self.assertEqual(len(set(frames)),3)
            still=s.render(dict(cfg,rate=0),0)
            baseline=[i for i,(u,d,_,_) in enumerate(GRID) if d==9 and still[i]]
            self.assertGreater(len(baseline),12)
            self.assertTrue(all(frames[1][i]==still[i] for i in baseline))
            self.assertTrue(all(frames[2][i]==0 for i in baseline if GRID[i][0]<24))
            self.assertTrue(all(frames[2][i]==still[i] for i in baseline if GRID[i][0]>44))
            for order in ORDERS:
                cfg=dict(CODING,axis=axis,sandOrder=order,invert=True)
                final=bytes(255-v for v in still)
                self.assertEqual(s.render(cfg,0),bytes(810))
                self.assertLess(sum(s.render(cfg,.3)),sum(final)*.25)
                self.assertLess(sum(s.render(cfg,1.2)),sum(final)*.85)
                self.assertGreater(sum(s.render(cfg,1.2)),sum(final)*.2)
                self.assertEqual(s.render(cfg,2.25),final)
                self.assertEqual(s.render(cfg,3),bytes(810))

    def test_rows_begin_at_each_letters_actual_bottom(self):
        # At 12 px "Coding", g has a two-row descender. Its tail and the
        # other five letters' baselines must all settle on the first beat.
        still=s.render(dict(CODING,rate=0),0)
        groups=[[i for i,(u,d,x,y) in enumerate(GRID) if start<=u<start+6 and still[i]]
                for start in range(16,52,6)]
        bottoms=[max(GRID[i][1] for i in group) for group in groups]
        self.assertEqual(bottoms,[9,9,9,9,9,11])
        for axis in ('strip','physical'):
            group_cfg=dict(CODING,axis=axis,sandOrder='rows')
            first=s.render(group_cfg,.48)
            for indices,bottom in zip(groups,bottoms):
                for i in indices:
                    self.assertEqual(first[i]==255,GRID[i][1]==bottom)
            self.assertEqual(s.render(group_cfg,2.3),still)

    def test_cache_isolates_depth_maps_for_identical_images(self):
        data=bytes(255 if u in (17,25) and d in (5,9) else 0 for u,d,_,_ in GRID)
        depths=bytes(0 if u==17 else 4 for u,d,_,_ in GRID)
        first=g.render(data,'sand',.25,STRIP,'rows',depths)
        default=g.render(data,'sand',.25,STRIP,'rows')
        self.assertNotEqual(first,default)
        self.assertEqual(first,g.render(data,'sand',.25,STRIP,'rows',depths))
        if shutil.which('node'):
            code="""global.window=global;
            require('./art.js');require('./gravity.js');
            const [data,depths]=JSON.parse(require('fs').readFileSync(0,'utf8'));
            const strip=animeGrid.map(({index,u,v})=>({index,u,v,x:u,y:14-v}));
            const frames=[depths,null,depths].map(map=>Buffer.from(
               Gravity.render(data,'sand',.25,strip,'rows',map)).toString('hex'));
            process.stdout.write(JSON.stringify(frames));"""
            frames=json.loads(subprocess.check_output(['node','-e',code],cwd=BASE,
                                input=json.dumps([list(data),list(depths)]).encode()))
            self.assertEqual(frames,[first.hex(),default.hex(),first.hex()])

    @unittest.skipUnless(shutil.which('node'), 'Node.js not installed')
    def test_sign_renderer_and_cache_switches(self):
        signs=[CODING,dict(CODING,layout='horizontal',text='开会'),
               dict(CODING,layout='vertical',text='试灯',lines=2),
               dict(mode='icon',icon='heart',motion='sand',rate=145)]
        cases=[(dict(sign,axis=axis,sandOrder=order,invert=inverted),t)
               for sign in signs for inverted in (False,True)
               for t in (0,.16,.38,.48,.61,.94,1.27,1.68,2.04,2.33,2.89)
               for axis in ('physical','strip') for order in (*ORDERS,'sweep')]
        code="""global.window=global;
        for(const name of ['art','gravity','pixel-font','signage'])require('./'+name+'.js');
        const cases=JSON.parse(require('fs').readFileSync(0,'utf8'));
        process.stdout.write(JSON.stringify(cases.map(([c,t])=>
          Buffer.from(Signage.render(c,t)).toString('hex'))));"""
        frames=json.loads(subprocess.check_output(['node','-e',code],cwd=BASE,
                                                 input=json.dumps(cases).encode()))
        for (cfg,t),frame in zip(cases,frames,strict=True):
            self.assertTrue(s.render(cfg,t).hex()==frame,(cfg,t))

    @unittest.skipUnless(shutil.which('node'), 'Node.js not installed')
    def test_preview_matches_hardware(self):
        samples = [bytes((i*137+3)%256 for i in range(810)),
                   mask(lambda x,y: 4<=y-x<=20 and (x+y)%8==0),
                   spot(25,39), bytes(810), bytes(255-v for v in spot(25,39))]
        phases = [i/54 for i in range(55)]+[.68,.90,.95]
        cases = [(n,effect,p,k,order) for k in range(2) for n in range(len(samples))
                 for effect in EFFECTS for order in (ORDERS if effect=='sand' else ('sweep',))
                 for p in phases]
        code = """global.window=global;
        require('./art.js');require('./gravity.js');
        const [data,cases]=JSON.parse(require('fs').readFileSync(0,'utf8'));
        const strip=animeGrid.map(({index,u,v})=>({index,x:u,y:14-v}));
        const frames=cases.map(([n,fx,p,k,order])=>{
          const input=Buffer.from(data[n],'hex');
          const out=Gravity.render(input,fx,p,k?strip:animeGrid,order);
          if(!(out instanceof Uint8Array)||out.length!==810||input.toString('hex')!==data[n])
            throw Error('bad frame');
          return Buffer.from(out).toString('hex');
        });
        process.stdout.write(JSON.stringify(frames));"""
        result = subprocess.check_output(['node','-e',code],cwd=BASE,
            input=json.dumps([[x.hex() for x in samples],cases]).encode())
        frames = json.loads(result)
        self.assertEqual(len(frames),len(cases))
        for (n,effect,p,k,order), actual in zip(cases,frames):
            self.assertTrue(g.render(samples[n],effect,p,(GRID,STRIP)[k],order).hex()==actual,
                            (n,effect,p,k,order))


if __name__=='__main__':
    unittest.main(verbosity=2)
