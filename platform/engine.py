import base64
import hashlib
import json
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
import game_registry
from workflow import BRIEF, VERSION, production, validate_scope

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('AUTO_BP_DATA', ROOT)).resolve()
FILES = DATA / 'runs'
LIMIT = 2
def encode(value):
    return json.dumps(value, ensure_ascii=False)

@contextmanager
def connection(write=False):
    DATA.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DATA/'progress.sqlite3', timeout=20)
    db.row_factory = sqlite3.Row
    try:
        if write: db.execute('BEGIN IMMEDIATE')
        yield db
        db.commit()
    finally:
        db.close()

def init():
    with connection() as db:
        db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,run TEXT,stage TEXT,status TEXT,note TEXT,artifact TEXT,at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')));
        CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,title TEXT NOT NULL,source TEXT NOT NULL,workflow INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS jobs(run TEXT,stage TEXT,spec TEXT,rev INTEGER,status TEXT,note TEXT,failures INTEGER DEFAULT 0,started REAL,elapsed REAL, PRIMARY KEY(run,stage));
        CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY,run TEXT,stage TEXT,rev INTEGER,name TEXT,path TEXT,sha TEXT,size INTEGER);
        CREATE TABLE IF NOT EXISTS decisions(run TEXT,stage TEXT,rev INTEGER,action TEXT,comment TEXT,record TEXT,at REAL,PRIMARY KEY(run,stage,rev,action));
        CREATE TABLE IF NOT EXISTS calls(id TEXT PRIMARY KEY,response TEXT);
        CREATE TABLE IF NOT EXISTS attempts(run TEXT,stage TEXT,rev INTEGER,inputs TEXT,started REAL,ended REAL,outcome TEXT,PRIMARY KEY(run,stage,rev));
        """)
        game_registry.setup(db)
        db.execute("UPDATE attempts SET ended=?,outcome='interrupted' WHERE ended IS NULL",(time.time(),))
        for j in db.execute("SELECT * FROM jobs WHERE status='active'").fetchall():
            change(db,j,'blocked','Исполнитель был прерван. Можно повторить с сохранёнными входами.')

def event(db,run,key,status,note,artifact=''):
    db.execute('INSERT INTO events(run,stage,status,note,artifact) VALUES(?,?,?,?,?)',(run,key,status,note,artifact))

def change(db,j,status,note,artifact=''):
    db.execute('UPDATE jobs SET status=?,note=? WHERE run=? AND stage=?',(status,note,j['run'],j['stage']))
    event(db,j['run'],j['stage'],status,note,artifact)

def job(db,run,key):
    j=db.execute('SELECT * FROM jobs WHERE run=? AND stage=?',(run,key)).fetchone()
    if not j: raise ValueError('Задача отсутствует.')
    return j

def add_job(db,run,spec,rev=1):
    db.execute('INSERT INTO jobs(run,stage,spec,rev,status,note) VALUES(?,?,?,?,?,?)',
               (run,spec['id'],encode(spec),rev,'pending','Ожидает зависимостей'))

def graph(db,run):
    return {j['stage']:dict(j) for j in db.execute('SELECT * FROM jobs WHERE run=?',(run,))}

def parents(j):
    return json.loads(j['spec'])['deps']

def ancestors(jobs,key):
    result=set()
    def visit(k):
        for p in parents(jobs[k]):
            if p not in result:
                result.add(p);visit(p)
    visit(key)
    return result

def refresh(db,run):
    jobs=graph(db,run)
    for k,j in jobs.items():
        if j['status']!='pending' or not all(jobs[p]['status']=='done' for p in parents(j)): continue
        change(db,j,'ready','Зависимости готовы · ожидает исполнителя')

def register(db,run,stage,rev,name,path):
    path=path.resolve()
    if not path.is_relative_to(FILES/run):raise ValueError('Файл за пределами запуска')
    with path.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
    cur=db.execute('INSERT INTO files(run,stage,rev,name,path,sha,size) VALUES(?,?,?,?,?,?,?)',(run,stage,rev,name,str(path),digest,path.stat().st_size))
    return cur.lastrowid

def attachments(db,run,stage,rev,uploads):
    result=[]
    if not isinstance(uploads,list) or len(uploads)>20:raise ValueError('До 20 файлов за один запрос')
    for item in uploads:
        name=Path(item['name']).name
        if not name or Path(name).is_reserved() or any(c in name for c in '<>:"/\\|?*') or name in ('.','..'):raise ValueError('Недопустимое имя файла')
        path=FILES/run/'uploads'/uuid.uuid4().hex/name
        raw=base64.b64decode(item['data'],validate=True)
        path.parent.mkdir(parents=True);path.write_bytes(raw)
        result.append(register(db,run,stage,rev,name,path))
    return result

def invalidate(db,run,target,note):
    jobs=graph(db,run)
    for k,j in jobs.items():
        if k!=target and target not in ancestors(jobs,k):continue
        db.execute("UPDATE attempts SET ended=?,outcome='superseded' WHERE run=? AND stage=? AND rev=? AND ended IS NULL",(time.time(),run,k,j['rev']))
        db.execute("UPDATE jobs SET rev=rev+1,status='pending',note=?,failures=0,started=NULL,elapsed=NULL WHERE run=? AND stage=?",(note,run,k))
        event(db,run,k,'rework',f"Версия {j['rev']} заменена. {note}")
    refresh(db,run)

def reconcile(db,run,specs):
    existing=graph(db,run)
    keys={s['id'] for s in specs}|{'brief'}
    # Removed tasks retain their evidence. They no longer schedule work.
    for k in existing.keys()-keys:
        db.execute("UPDATE jobs SET status='retired' WHERE run=? AND stage=?",(run,k))
    for s in specs:
        if s['id'] not in existing:add_job(db,run,s)
        else:
            db.execute("UPDATE jobs SET spec=?,status='pending' WHERE run=? AND stage=?",(encode(s),run,s['id']))

def command(data):
    token=str(uuid.UUID(data['request_id']))
    action=data['action']; note=str(data.get('comment','')).strip()
    if len(note)>30000:raise ValueError('Слишком длинный комментарий')
    with connection(True) as db:
        previous=db.execute('SELECT response FROM calls WHERE id=?',(token,)).fetchone()
        if previous:return json.loads(previous[0])
        if action=='create':
            idea=str(data.get('idea','')).strip()
            if not idea:raise ValueError('Опиши идею игры.')
            if data.get('workflow',VERSION) != VERSION:raise ValueError('Для новых игр используется маршрут с проверкой прототипа в Unity и финальной сборкой iOS.')
            run=uuid.uuid4().hex
            source={'idea':idea,'references':str(data.get('references',''))}
            db.execute('INSERT INTO runs VALUES(?,?,?,?)',(run,str(data.get('title','')).strip() or idea[:65],encode(source),int(data.get('workflow',VERSION))))
            alias=data.get('game_alias')
            if alias:
                if not db.execute('SELECT 1 FROM games WHERE alias=?',(alias,)).fetchone():raise ValueError('Неизвестная игра.')
            else:
                alias=game_registry.reserve(db,str(data.get('title','')).strip() or idea[:65])
            db.execute('INSERT INTO game_runs VALUES(?,?)',(run,alias))
            attachments(db,run,'source',1,data.get('uploads',[]))
            path=FILES/run/'idea.json';path.parent.mkdir(parents=True,exist_ok=True);path.write_text(encode(source),encoding='utf-8')
            register(db,run,'source',1,'idea.json',path)
            add_job(db,run,BRIEF);event(db,run,'brief','pending','Получены идея и исходные материалы.');refresh(db,run)
        else:
            run=data['run']
            release=db.execute('SELECT workflow FROM runs WHERE id=?',(run,)).fetchone()
            if not release:raise ValueError('Не найден запуск.')
            if release[0]<VERSION:
                raise ValueError('Архивная версия доступна для чтения.')
            key=data['stage'];j=job(db,run,key);rev=data['rev']
            if j['rev']!=rev:raise ValueError('Версия изменилась. Обнови карточку.')
            spec=json.loads(j['spec']);status=j['status'];target=data.get('target') or key
            if action=='owner_accept':
                if spec['executor'] not in ('qa','runtime_check','visual_check') or status in ('done','retired'):
                    raise ValueError('Эта версия недоступна для ручной приёмки.')
                if spec['executor']=='visual_check' and status!='review':
                    # Consumers read the accepted asset package from this gate.
                    src=job(db,run,spec['deps'][0])
                    package=db.execute("SELECT * FROM files WHERE run=? AND stage=? AND rev=?",(run,src['stage'],src['rev'])).fetchall()
                    if not any(f['name']=='SourceAssets.zip' for f in package):raise ValueError('Ожидается пакет графики.')
                    for f in package:
                        if not db.execute('SELECT 1 FROM files WHERE run=? AND stage=? AND rev=? AND name=? AND sha=?',(run,key,rev,f['name'],f['sha'])).fetchone():
                            register(db,run,key,rev,f['name'],Path(f['path']))
                attachments(db,run,key,rev,data.get('uploads',[]))
                change(db,j,'done',f'Владелец принял этап v{rev} вручную. Предыдущий статус: {status}. '+note)
            elif action=='accept_unity':
                ios=key=='iostest' and spec['executor']=='iphone' and status=='review'
                android=key=='androidtest' and spec['executor']=='android_device' and status in ('review','blocked')
                if not (ios or android):
                    raise ValueError('Приёмка по Unity недоступна для этого этапа.')
                qa=job(db,run,'qa')
                if qa['status']!='done' or not db.execute("SELECT id FROM files WHERE run=? AND stage='qa' AND rev=? AND name='qa.md'",(run,qa['rev'])).fetchone():
                    raise ValueError('Ожидается отчёт проверки полной игры в Unity.')
                device_name='iPhone' if ios else 'Android-телефоне'
                note=f"Принято по проверке полной игры в Unity v{qa['rev']}. Проверка на {device_name} не подтверждена."
                data={**data,'device':'','build_id':''}
                change(db,j,'done',note)
            elif action=='approve':
                if status!='review':raise ValueError('Эта версия не ожидает решения.')
                if spec['gate']=='device':
                    if spec['executor']!='iphone' and not str(data.get('build_id','')).strip():
                        raise ValueError('Укажи ID установленной сборки.')
                    if not note or not data.get('uploads') or not str(data.get('device','')).strip():
                        raise ValueError('Укажи устройство и результат проверки, приложи подтверждение.')
                    if spec['executor']=='iphone' and 'iphone 13 pro' not in data['device'].lower():raise ValueError('Для этой проверки нужен iPhone 13 Pro.')
                    if key=='iostest':
                        import io, zipfile
                        signed=False
                        for item in data.get('uploads',[]):
                            if not item['name'].lower().endswith(('.ipa','.zip')):continue
                            try:
                                with zipfile.ZipFile(io.BytesIO(base64.b64decode(item['data'],validate=True))) as z:
                                    names=z.namelist()
                                    signed=any(n.endswith('.app/Info.plist') and n[:-10]+'_CodeSignature/CodeResources' in names for n in names)
                            except zipfile.BadZipFile:pass
                            if signed:break
                        if not signed:raise ValueError('Приложи IPA или ZIP установленного .app с Info.plist и данными подписи Personal Team.')
                if key=='brief':
                    scopefile=db.execute("SELECT path FROM files WHERE run=? AND stage=? AND rev=? AND name='scope.json'",(run,key,rev)).fetchone()
                    if not scopefile:raise ValueError('Нет scope.json')
                    reconcile(db,run,production(json.loads(Path(scopefile[0]).read_text(encoding='utf-8-sig')),release[0]))
                attachments(db,run,key,rev,data.get('uploads',[]))
                change(db,j,'done',f'Владелец принял версию {rev}. '+note)
            elif action in ('return','answer','retry','revise'):
                expected={'return':('review','defect'),'answer':('question',),'retry':('blocked',),'revise':('done','review','defect')}[action]
                if status not in expected:raise ValueError('Действие больше недоступно.')
                if action!='retry' and not note:raise ValueError('Добавь ответ или замечание.')
                if action=='return' and target==key and spec['executor'] in ('runtime_check','visual_check','iphone','android_device'):
                    if spec['executor']=='visual_check':target=spec['deps'][0]
                    elif spec['executor']=='runtime_check':target=spec['deps'][1]
                    else:target=json.loads(job(db,run,spec['deps'][0])['spec'])['deps'][0]
                    data={**data,'target':target}
                owner_revision=action=='revise' and target==key and spec['executor']=='editor_owner'
                if (action=='return' or owner_revision) and target==key and spec['executor']=='editor_owner':
                    preview=json.loads(job(db,run,spec['deps'][0])['spec'])
                    target=preview['deps'][0];data={**data,'target':target}
                if target!=key and ((action!='return' and not owner_revision) or target not in ancestors(graph(db,run),key)):raise ValueError('Выбери связанную задачу.')
                # Keep owner evidence in the question/decision record, even on a routed return.
                attachments(db,run,key,rev,data.get('uploads',[]))
                reason=f'{key} v{rev}: '+(note or 'Повтор разрешён владельцем')
                invalidate(db,run,target,reason)
            else:raise ValueError('Неизвестное действие')
            record={k:data[k] for k in ('target','build_id','device') if k in data}
            db.execute('INSERT INTO decisions VALUES(?,?,?,?,?,?,?)',(run,key,rev,action,note,encode(record),time.time()))
            refresh(db,run)
        response={'run':run}
        db.execute('INSERT INTO calls VALUES(?,?)',(token,encode(response)))
        return response

def claim():
    with connection(True) as db:
        j=db.execute("SELECT * FROM jobs WHERE status='ready' AND run IN (SELECT id FROM runs WHERE workflow=?) ORDER BY rowid LIMIT 1",(VERSION,)).fetchone()
        if not j:return None
        run,key,rev=j['run'],j['stage'],j['rev']
        jobs=graph(db,run); lineage=ancestors(jobs,key)
        refs={'source':1,**{p:jobs[p]['rev'] for p in lineage}}
        inputs=[dict(f) for f in db.execute('SELECT * FROM files WHERE run=? ORDER BY id',(run,)) if refs.get(f['stage'])==f['rev']]
        previous=[dict(f) for f in db.execute('SELECT * FROM files WHERE run=? AND stage=? AND rev<? ORDER BY rev DESC,id',(run,key,rev))]
        # Prior versions are supplied separately so an old result cannot satisfy a new gate.
        decisions=[dict(d) for d in db.execute('SELECT * FROM decisions WHERE run=? ORDER BY at',(run,)) if d['stage'] in lineage|{key} or json.loads(d['record']).get('target')==key]
        handoff=next((d for d in reversed(decisions) if d['action']=='qa_return' and json.loads(d['record']).get('target')==key),None)
        if handoff:
            inputs.extend(dict(f) for f in db.execute('SELECT * FROM files WHERE run=? AND stage=? AND rev=?',
                                (run,handoff['stage'],handoff['rev'])))
        started=time.time()
        db.execute('INSERT INTO attempts VALUES(?,?,?,?,?,NULL,NULL)',(run,key,rev,encode(refs),started))
        db.execute('UPDATE jobs SET started=? WHERE run=? AND stage=?',(started,run,key))
        change(db,j,'active',f'Исполняется версия {rev}')
        return dict(run=run,stage=key,rev=rev,spec=json.loads(j['spec']),inputs=inputs,previous=previous,
                    decisions=decisions,started=started)

def route_qa_defect(db,j):
    spec=json.loads(j['spec'])
    if j['status']!='defect' or spec['executor'] not in ('qa','visual_check','runtime_check'):return
    if not spec['deps']:return
    run,key,rev=j['run'],j['stage'],j['rev']
    source=job(db,run,spec['deps'][-1] if spec['executor']=='runtime_check' else spec['deps'][0])
    attempt=db.execute('SELECT inputs FROM attempts WHERE run=? AND stage=? AND rev=?',(run,key,rev)).fetchone()
    if not attempt or source['status']!='done' or json.loads(attempt[0]).get(source['stage'])!=source['rev']:return
    # Bound consecutive unattended revisions; an explicit owner decision starts a fresh cycle.
    recent=db.execute('SELECT rev,action FROM decisions WHERE run=? AND stage=? AND rev<? ORDER BY rev DESC LIMIT 3',(run,key,rev)).fetchall()
    if len(recent)==3 and all(row['action']=='qa_return' and row['rev']==rev-i-1 for i,row in enumerate(recent)):
        change(db,j,'defect','После трёх автоматических доработок проверка снова выявила дефект. '+j['note'])
        return
    note=f"QA · {spec['title']} v{rev}, проверена версия v{source['rev']}. "+j['note']
    db.execute('INSERT INTO decisions VALUES(?,?,?,?,?,?,?)',(run,key,rev,'qa_return',note,encode({'target':source['stage'],'source_rev':source['rev']}),time.time()))
    invalidate(db,run,source['stage'],note)

def finish(work,status,note,files=(),retryable=False,agent_answer=None):
    run,key,rev=work['run'],work['stage'],work['rev']
    with connection(True) as db:
        j=job(db,run,key)
        if j['rev']!=rev:return
        if j['status']=='done' and db.execute("SELECT 1 FROM decisions WHERE run=? AND stage=? AND rev=? AND action='owner_accept'",(run,key,rev)).fetchone():
            a=db.execute('SELECT ended FROM attempts WHERE run=? AND stage=? AND rev=?',(run,key,rev)).fetchone()
            if a and a['ended'] is None:
                for name,path in files:register(db,run,key,rev,name,path)
                db.execute('UPDATE attempts SET ended=?,outcome=? WHERE run=? AND stage=? AND rev=?',(time.time(),status,run,key,rev))
                event(db,run,key,status,'Результат QA после ручной приёмки: '+note)
            return
        if j['status']!='active':return
        for name,path in files:register(db,run,key,rev,name,path)
        t=time.time();db.execute('UPDATE attempts SET ended=?,outcome=? WHERE run=? AND stage=? AND rev=?',(t,status,run,key,rev))
        db.execute('UPDATE jobs SET elapsed=? WHERE run=? AND stage=?',(t-work['started'],run,key))
        change(db,j,status,note)
        if status=='question' and agent_answer:
            db.execute('INSERT INTO decisions VALUES(?,?,?,?,?,?,?)',(run,key,rev,'agent_answer',agent_answer,'{}',time.time()))
            invalidate(db,run,key,'Оркестратор передал ответ исполнителю: '+agent_answer)
        if status=='defect':route_qa_defect(db,job(db,run,key))
        if retryable and j['failures']+1<LIMIT:
            db.execute("UPDATE jobs SET rev=rev+1,status='ready',failures=failures+1 WHERE run=? AND stage=?",(run,key))
            event(db,run,key,'ready','Один автоматический повтор после технического сбоя.')
        refresh(db,run)

def state():
    with connection() as db:
        result={}
        for r in db.execute('SELECT * FROM runs ORDER BY rowid DESC'):
            run=r['id'];jobs=graph(db,run)
            tasks=[]
            for j in jobs.values():
                if j['status']=='retired':continue
                spec=json.loads(j['spec'])
                tasks.append({**spec,**{k:j[k] for k in ('rev','status','note','started','elapsed')},
                              'waiting':[p for p in parents(j) if jobs[p]['status']!='done'],
                              'upstream':sorted(ancestors(jobs,j['stage']))})
            files=[dict(f) for f in db.execute('SELECT id,stage,rev,name,sha,size FROM files WHERE run=? ORDER BY id',(run,))]
            if len(tasks)==1 and tasks[0]['id']=='brief' and tasks[0]['status']=='review':
                scope=db.execute("SELECT path FROM files WHERE run=? AND stage='brief' AND rev=? AND name='scope.json'",(run,tasks[0]['rev'])).fetchone()
                if scope:
                    for spec in production(json.loads(Path(scope[0]).read_text(encoding='utf-8-sig')),r['workflow']):
                        tasks.append({**spec,'status':'planned','rev':0,'note':'Маршрут по проекту брифа. Ожидает утверждения.', 'waiting':['brief'],'upstream':[]})
            result[run]=dict(game_alias=db.execute('SELECT alias FROM game_runs WHERE run=?',(run,)).fetchone()[0],workflow=r['workflow'],archived=r['workflow']<VERSION,title=r['title'],source=json.loads(r['source']),tasks=tasks,files=files,
                             attempts=[dict(a) for a in db.execute('SELECT stage,rev,inputs,started,ended,outcome FROM attempts WHERE run=?',(run,))])
            result[run]['qa_returns']=[{'check':d['stage'],'rev':d['rev'],'target':json.loads(d['record'])['target']} for d in
                db.execute("SELECT stage,rev,record FROM decisions WHERE run=? AND action='qa_return' ORDER BY at",(run,))]
        return {'runs':result,'events':[dict(e) for e in db.execute('SELECT * FROM events ORDER BY id')]}

