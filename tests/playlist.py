"""Desktop-only matrix playlist tests. No GUI, real profile, or hardware."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


BASE=Path(__file__).resolve().parents[1]/'src'
spec=importlib.util.spec_from_file_location('app',BASE/'app.py')
app=importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)


def item(mode,**fields):
    return dict(target='matrix',mode=mode,brightness=3,**fields)


def full():
    band=dict(rate=190,direction='right',angle=130,width=20,gap=47,floor=123,peak=245)
    sand=dict(motion='sand',invert=True,axis='physical',sandOrder='height')
    return item('playlist',order='random',interval=3600,items=[
        item('text',layout='horizontal',lines=1,text='🌟'*60,face='classic',size='medium',rate=135,**sand),
        item('icon',icon='coffee',rate=200,**sand),
        item('clock',layout='diagonal',face='digital',size='large',seconds=True,timezone='America/New_York'),
        item('scroll',**band),item('alternate',**band),item('custom',pixels='ef'*810),
        item('live'),item('builtin')])


class Playlist(unittest.TestCase):
    def setUp(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(app.engine,'STATE',root/'rog-lighting'/'presets.json'))
        self.enterContext(patch.object(app.bridge,'status',return_value={'brightness':2}))
        self.prefs=app.startup.Preferences(app.engine.STATE.parent,app.bridge)

    def test_only_desktop_accepts_composite(self):
        for cfg in (full(),dict(full(),order='loop',interval=2,items=[item('builtin')])):
            self.assertEqual(app.validate_config(cfg),cfg)
            with self.assertRaises(ValueError):
                app.bridge.validate(cfg)
            for entry in cfg['items']:
                self.assertEqual(app.validate_config(entry),entry)

    def test_independent_slides_validate_timing_and_count(self):
        a=full()['items'][0]
        b=dict(a,text='开会中',face='light',size='small')
        cfg=dict(full(),items=[a,b],durations=[2,3600])
        self.assertEqual(app.validate_config(cfg),cfg)
        with self.assertRaises(ValueError):
            app.bridge.validate(cfg)
        for wrong in (None,True,[],[2],[2,3,4],[2,True],[2,'5'],[2,3.0],[1,2],[2,3601],{}):
            with self.subTest(durations=wrong),self.assertRaises(ValueError):
                app.validate_config(dict(cfg,durations=wrong))
        flash=dict(a,timing=dict(intermittent=True,interval=10,duration=3))
        for wrong in [dict(cfg,items=[flash,b]),dict(cfg,items=[a]*25,durations=[2]*25),
                      dict(cfg,items=[a,dict(b,brightness=2)]),dict(cfg,items=[a,cfg]),
                      dict(cfg,items=[a,item('off')]),dict(cfg,syncIcon=True)]:
            with self.assertRaises(ValueError):
                app.validate_config(wrong)
        # Older playlists keep their explicit intermittent settings.
        old=dict(full(),items=[flash])
        self.assertEqual(app.validate_config(old),old)

    def test_duration_alignment_after_filtering_live_input(self):
        a=full()['items'][0]
        b=dict(a,text='请稍候')
        cfg=dict(full(),items=[item('live'),a,item('live'),b,item('live')],durations=[3,4,5,6,7])
        original=copy.deepcopy(cfg)
        self.prefs.configure('login',{'matrix':cfg})
        self.assertEqual(self.prefs.read()['effects']['matrix'],dict(cfg,items=[a,b],durations=[4,6]))
        self.assertEqual(original,cfg)
        self.prefs.remember(dict(cfg,items=[item('live')]*2,durations=[10,11]))
        self.assertNotIn('matrix',self.prefs.read()['effects'])
        with self.assertRaises(ValueError):
            app.change_presets('save',dict(name='不能固定',config=cfg,pinned=True))

    def test_full_drawing_list_round_trip(self):
        items=[item('custom',pixels=f'{n:02x}'*810) for n in range(24)]
        cfg=dict(full(),items=items,durations=list(range(2,26)))
        combo=dict(target='combo',aura=app.startup.defaults()['aura'],matrix=cfg)
        expected=dict(aura=combo['aura'],matrix=cfg)
        self.prefs.configure('open',expected)
        self.assertGreater(self.prefs.path.stat().st_size,16384)
        self.assertEqual(self.prefs.read()['effects'],expected)
        records=app.change_presets('save',dict(name='手绘集',config=combo,pinned=True))
        self.assertEqual(records,app.read_presets())
        self.assertEqual(records[0]['config'],combo)
        raw=json.dumps(dict(id=1,op='apply',config=cfg))
        shell=SimpleNamespace(manager=object(),tray=None,web=SimpleNamespace(get_uri=lambda:app.URI),busy=False,
                              preview=False,submit=Mock(),respond=Mock())
        app.Lighting.receive(shell,shell.manager,SimpleNamespace(is_string=lambda:True,to_string=lambda:raw))
        shell.submit.assert_called_once_with(1,'apply',cfg)
        self.assertLess(len(json.dumps(records,indent=2).encode()),app.engine.MAX_PRESET_FILE//48)

    def test_strict_wrapper_and_per_mode_fields(self):
        cfg=full()
        invalid=[dict(cfg,extra=True),*({k:v for k,v in cfg.items() if k!=key} for key in cfg)]
        for name,values in {
                'target':['aura','logo',None], 'order':['shuffle',True,{}],
                'interval':[True,2.0,'2',1,3601,None], 'brightness':[True,3.0,0,2,4],
                'items':[None,{},[],cfg['items']+[item('builtin')],[cfg],[None],
                         [item('live'),item('live')],[item('live',path='/tmp/fake')],
                         [item('off')],[item('levels',levels=[0]*16)],
                         [item('custom',pixels='f0')],[item('clock',layout='diagonal',seconds=1)],
                         [dict(item('builtin'),brightness=2)],[dict(item('builtin'),target='aura')],
                         [app.startup.defaults()['aura']],[item([])]]}.items():
            invalid.extend(dict(cfg,**{name:value}) for value in values)
        for i,record in enumerate(invalid):
            with self.subTest(index=i),self.assertRaises(ValueError):
                app.validate_config(record)

    def test_capacity_and_native_dispatch(self):
        cfg=full()
        msg=dict(op='apply',id=1,config=cfg)
        raw=json.dumps(msg,indent=2)
        self.assertGreater(len(raw),4096)
        self.assertLessEqual(len(raw),8192)
        shell=SimpleNamespace(manager=object(),tray=None,web=SimpleNamespace(get_uri=lambda:app.URI),busy=False,preview=False,
                              submit=Mock(),respond=Mock())
        value=SimpleNamespace(is_string=lambda:True,to_string=lambda:raw)
        # A late message from the discarded renderer must never apply lighting.
        app.Lighting.receive(shell,object(),value)
        shell.submit.assert_not_called()
        app.Lighting.receive(shell,shell.manager,value)
        shell.submit.assert_called_once_with(1,'apply',cfg)
        raw=json.dumps(dict(msg,config=dict(cfg,interval=0)))
        app.Lighting.receive(shell,shell.manager,value)
        self.assertFalse(shell.respond.call_args.args[1]['ok'])
        self.assertEqual(shell.submit.call_count,1)

        # All 48 slots support a full custom frame plus the seven other items.
        for i in range(48):
            records=app.change_presets('save',dict(name=f'{i:02}'+'🌟'*22,config=cfg))
        self.assertEqual(app.read_presets(),records)
        self.assertEqual(len(records),48)
        self.assertTrue(all(r['config']==cfg for r in records))
        with self.assertRaises(ValueError):
            app.change_presets('save',dict(name='额外',config=cfg))
        self.assertEqual(app.read_presets(),records)

    def test_linked_icon_only_with_matching_text(self):
        cfg=dict(full(),syncIcon=True)
        text,icon=cfg['items'][:2]
        icon['rate']=text['rate']
        self.assertEqual(app.validate_config(cfg),cfg)
        self.prefs.configure('open')
        self.prefs.remember(cfg)
        state=self.prefs.read()['effects']['matrix']
        self.assertTrue(state['syncIcon'])
        self.assertEqual(state['items'][:2],[text,icon])
        for wrong in [dict(cfg,syncIcon=x) for x in (1,False,'yes')]+[
                dict(cfg,items=[icon]),dict(cfg,items=[text]),
                dict(cfg,items=[text,dict(icon,rate=120)]),
                dict(cfg,items=[text,dict(icon,axis='strip')]),
                dict(cfg,items=[text,dict(icon,sandOrder='rows')]),
                dict(cfg,items=[text,dict(icon,invert=False)])]:
            with self.assertRaises(ValueError):
                app.validate_config(wrong)

    def test_live_only_in_explicit_presets(self):
        cfg=full()
        original=copy.deepcopy(cfg)
        app.change_presets('save',dict(name='轮播',config=cfg))
        safe=dict(cfg,items=[i for i in cfg['items'] if i['mode']!='live'])
        state=self.prefs.configure('login',{'matrix':cfg})
        self.assertEqual(state['effects']['matrix'],safe)
        self.assertEqual(self.prefs.read(),state)
        self.prefs.remember(dict(cfg,items=[item('live')]))
        self.assertNotIn('matrix',self.prefs.read()['effects'])
        self.prefs.remember(cfg)
        self.assertEqual(self.prefs.read(),state)
        self.assertEqual(cfg,original)
        self.assertEqual(app.read_presets()[0]['config'],original)
        # Even a hand-edited startup file cannot reopen a live listener.
        state['effects']['matrix']=cfg
        self.prefs.path.write_text(json.dumps(state))
        with self.assertRaises(ValueError):
            self.prefs.read()

    def test_invalid_item_keeps_previous_files(self):
        cfg=full()
        app.change_presets('save',dict(name='循环',config=cfg))
        self.prefs.configure('open',{'matrix':cfg})
        before=(app.engine.STATE.read_bytes(),self.prefs.path.read_bytes())
        cfg['items'][-2]['extra']=True
        with self.assertRaises(ValueError):
            self.prefs.remember(cfg)
        with self.assertRaises(ValueError):
            app.change_presets('save',dict(name='无效',config=cfg))
        self.assertEqual(before,(app.engine.STATE.read_bytes(),self.prefs.path.read_bytes()))


if __name__=='__main__':
    unittest.main(verbosity=2)
