"""Lifecycle checks use a disposable database, never the live production run."""
import json
from pathlib import Path
import tempfile
import unittest
import uuid
import engine
from workflow import node

class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.before=(engine.DATA,engine.FILES)
        engine.DATA=Path(self.temp.name);engine.FILES=engine.DATA/'runs';engine.init()
        self.r=engine.command(dict(action='create',request_id=str(uuid.uuid4()),idea='fixture'))['run']
        self.scope={x:'fixture' for x in ('genre','actions','win','visual','music','menu','settings')}
        self.scope.update({x:[x] for x in ('mechanics','levels','animations','key_objects','secondary_sets')})
    def tearDown(self):
        engine.DATA,engine.FILES=self.before;self.temp.cleanup()
    def act(self,key,rev,action,**kw):
        return engine.command(dict(run=self.r,stage=key,rev=rev,action=action,request_id=str(uuid.uuid4()),**kw))
    def ready_brief(self):
        w=engine.claim();p=engine.FILES/self.r/'scope.json';p.write_text(json.dumps(self.scope))
        engine.finish(w,'review','review',[('scope.json',p)])
    def tasks(self):
        return {t['id']:t for t in engine.state()['runs'][self.r]['tasks']}
    def test_return_and_restart(self):
        self.ready_brief();self.act('brief',1,'return',comment='уточнить')
        with self.assertRaises(ValueError):self.act('brief',1,'approve')
        self.ready_brief();engine.init()
        request=dict(action='approve',run=self.r,stage='brief',rev=2,request_id=str(uuid.uuid4()))
        self.assertEqual(engine.command(request),engine.command(request))
        plan=engine.claim();self.assertEqual(plan['stage'],'plan')
        engine.finish(plan,'done','prepared')
        a=engine.claim();b=engine.claim()
        self.assertEqual((a['stage'],b['stage']),('mechanic','style_asset'))
        engine.finish(b,'done','rendered')
        check=engine.claim()
        while check['stage']!='style':
            engine.finish(check,'done','fixture');check=engine.claim()
        engine.finish(check,'review','style')
        self.act('style',1,'return',comment='новый цвет')
        self.assertEqual(self.tasks()['mechanic']['status'],'active')
        self.assertEqual(self.tasks()['style']['rev'],2)
        engine.init();self.assertEqual(self.tasks()['mechanic']['status'],'blocked')
        engine.finish(a,'done','late');self.assertEqual(self.tasks()['mechanic']['status'],'blocked')
    def test_revise_completed_stage_in_place(self):
        self.ready_brief();self.act('brief',1,'approve')
        engine.finish(engine.claim(),'done','plan')
        mechanic=engine.claim()
        engine.finish(mechanic,'done','prototype')
        before=self.tasks()
        self.act('mechanic',1,'revise',comment='Плавное перетаскивание')
        after=self.tasks()
        self.assertEqual(after['mechanic']['rev'],2)
        self.assertEqual(after['mechanicqa']['rev'],2)
        self.assertEqual(after['style_asset']['rev'],before['style_asset']['rev'])
        work=engine.claim()
        self.assertEqual(work['stage'],'mechanic')
        self.assertEqual(work['decisions'][-1]['comment'],'Плавное перетаскивание')

    def test_qa_returns_to_producer_and_checks_new_revision(self):
        self.ready_brief();self.act('brief',1,'approve')
        while True:
            w=engine.claim()
            if w['stage']=='mechanicqa':break
            engine.finish(w,'done','prepared')
        engine.finish(w,'defect','Скачок при повороте')
        engine.finish(w,'defect','duplicate')
        self.assertEqual(self.tasks()['mechanic']['rev'],2)
        self.assertEqual(self.tasks()['mechanicqa']['status'],'pending')
        while True:
            w=engine.claim()
            if w['stage']=='mechanic':break
            engine.finish(w,'done','prepared')
        self.assertIn('Скачок',w['decisions'][-1]['comment'])
        engine.finish(w,'done','Исправлено')
        while True:
            w=engine.claim()
            if w['stage']=='mechanicqa':break
            engine.finish(w,'done','prepared')
        self.assertEqual(w['rev'],2)
        engine.finish(w,'done','Проверено')
        self.assertEqual(self.tasks()['mechanicpreview']['status'],'ready')

    def test_owner_accept_during_qa_preserves_later_failure(self):
        self.ready_brief();self.act('brief',1,'approve')
        while True:
            w=engine.claim()
            if w['stage']=='mechanicqa':break
            engine.finish(w,'done','prepared')
        self.act('mechanicqa',1,'owner_accept')
        engine.finish(w,'defect','Проверка не прошла')
        self.assertEqual(self.tasks()['mechanicqa']['status'],'done')
        self.assertEqual(self.tasks()['mechanicpreview']['status'],'ready')
        with engine.connection() as db:
            outcome=db.execute("select outcome from attempts where run=? and stage='mechanicqa' and rev=1",(self.r,)).fetchone()[0]
        self.assertEqual(outcome,'defect')

    def test_coordinator_answer_is_delivered(self):
        w=engine.claim()
        engine.finish(w,'question','Какой цвет?',agent_answer='Синий из брифа')
        again=engine.claim()
        self.assertEqual(again['decisions'][-1]['comment'],'Синий из брифа')
        self.assertEqual(again['rev'],2)

    def test_qa_repairs_own_static_class_on_same_project(self):
        from unittest.mock import patch
        from creative import check_in_unity
        base=Path(self.temp.name);out=base/'out';project=out/'UnityProject'
        calls=[]
        def unity(cmd,cwd,log,timeout):
            self.assertEqual(cmd[cmd.index('-projectPath')+1],project)
            script=(project/'Assets/Editor/AutoBPGameChecks.cs').read_text(encoding='utf-8')
            logfile=cmd[-1];calls.append(logfile)
            if len(calls)==1:
                logfile.write_text('Assets/Editor/AutoBPGameChecks.cs(1,1): error CS0708: instance member',encoding='utf-8')
                raise RuntimeError('Unity exit 1')
            self.assertIn('public sealed class AutoBPGameChecks',script)
            self.assertIn('new AutoBPGameChecks().Check()',script)
            logfile.write_text('Unity exit 0',encoding='utf-8')
        with patch('workers.invoke',unity):
            check_in_unity({'unity':'Unity'},base,out,project,'public static class AutoBPGameChecks { public static void Run(){new AutoBPGameChecks().Check();} void Check(){} }')
        self.assertEqual(len(set(calls)),2)
        self.assertIn('CS0708',(out/'compiler-1.log').read_text())

    def test_retry_limit_and_owner_gate(self):
        w=engine.claim();engine.finish(w,'blocked','technical',retryable=True)
        w=engine.claim();self.assertEqual(w['rev'],2);engine.finish(w,'blocked','technical',retryable=True)
        self.assertIsNone(engine.claim())
        with self.assertRaises(ValueError):self.act('brief',2,'approve')
    def test_owner_gates_require_independent_qa(self):
        from workflow import production
        nodes={n['id']:n for n in production(self.scope)}
        for task in nodes.values():
            if task['gate']=='device':
                checks=[nodes[k] for k in task['deps'] if nodes[k]['executor']=='runtime_check']
                self.assertEqual(len(checks),1)
                self.assertIn(checks[0]['deps'][0],task['deps'])
            if task['executor']=='artist':
                self.assertFalse(task['gate'])
                self.assertTrue(any(n['executor']=='visual_check' and task['id'] in n['deps'] for n in nodes.values()))
    def test_ios_export_only_after_full_game_qa(self):
        self.ready_brief()
        self.act('brief',1,'approve')
        tasks=self.tasks()
        self.assertEqual([key for key,t in tasks.items() if t['executor']=='unity_ios'],['ios'])
        self.assertEqual(set(tasks['ios']['deps']),{'game','qa'})
        self.assertIn('mechanicqa',tasks['mechanicpreview']['deps'])
        self.assertIn('sliceqa',tasks['slicepreview']['deps'])
        with self.assertRaises(ValueError):
            engine.command(dict(action='create',workflow=2,idea='fixture',request_id=str(uuid.uuid4())))

    def test_archive_cannot_resume(self):
        with engine.connection(True) as db:db.execute('update runs set workflow=1 where id=?',(self.r,))
        self.assertIsNone(engine.claim())
        with self.assertRaises(ValueError):self.act('brief',1,'retry')

    def test_device_evidence(self):
        with engine.connection(True) as db:
            engine.add_job(db,self.r,node('mechtest','m','iphone',[],'проба','device'))
            engine.change(db,engine.job(db,self.r,'mechtest'),'review','.')
        with self.assertRaises(ValueError):self.act('mechtest',1,'approve',comment='ok')
        self.assertEqual(self.tasks()['mechtest']['status'],'review')

if __name__=='__main__':unittest.main()

