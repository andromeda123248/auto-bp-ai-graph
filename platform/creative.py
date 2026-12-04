import json
import shutil
import zipfile
from pathlib import Path
from production_tools import install_sources,game_sources,render_music

def visible_move_evidence(project):
    report=project/'visible-moves.json'
    if not report.is_file():raise ValueError('Нет результатов проверки визуально доступных ходов.')
    cases=json.loads(report.read_text(encoding='utf-8-sig'))
    if not isinstance(cases,list) or not cases:raise ValueError('Нет проверенных ходов.')
    for case in cases:
        fields=('cue','move','expected','observed')
        if not isinstance(case,dict) or not all(isinstance(case.get(k),str) and case[k].strip() for k in fields):
            raise ValueError('Для каждого хода нужны видимая подсказка, действие, ожидание и наблюдение.')
        if case.get('passed') is not True:raise ValueError('Ход не подтверждён: '+case['move'])
    return report

def qa_errors(log):
    if not log.is_file():return []
    return list(dict.fromkeys(line.strip() for line in log.read_text(encoding='utf-8-sig',errors='replace').splitlines()
        if 'error CS' in line and 'AutoBPGameChecks.cs(' in line))


def previous_qa(work):
    from engine import connection
    old=next((f for f in work['previous'] if f['rev']==work['rev']-1 and f['name']=='checks.log'),None)
    if not old:return None
    with connection() as db:
        refs=[json.loads(r[0]) for r in db.execute('SELECT inputs FROM attempts WHERE run=? AND stage=? AND rev IN (?,?)',
            (work['run'],work['stage'],work['rev']-1,work['rev']))]
    log=Path(old['path']);script=log.parent/'AutoBPGameChecks.cs'
    if len(refs)==2 and refs[0]==refs[1] and script.is_file() and qa_errors(log):
        return script.read_text(encoding='utf-8-sig')


def check_in_unity(env,base,out,project,code):
    from workers import invoke
    script=project/'Assets/Editor/AutoBPGameChecks.cs';script.parent.mkdir(parents=True,exist_ok=True)
    for attempt in range(4):
        log=base/f'unity-check-{attempt+1}.log'
        script.write_text(code,encoding='utf-8');shutil.copyfile(script,out/script.name)
        (project/'visible-moves.json').unlink(missing_ok=True)
        try:
            invoke([env['unity'],'-batchmode','-quit','-projectPath',project,'-executeMethod','AutoBPGameChecks.Run','-logFile',log],base,base/'unity-process.log',1800)
            shutil.copyfile(log,out/'checks.log')
            return
        except RuntimeError:
            if log.is_file():shutil.copyfile(log,out/'checks.log')
            errors=qa_errors(log)
            if not errors or attempt==3:raise
        shutil.copyfile(log,out/f'compiler-{attempt+1}.log')
        # Instance-based suites still expose Unity's public static Run entry point.
        if (all('CS0708' in e or 'CS0710' in e for e in errors) and 'new AutoBPGameChecks(' in code
                and 'public static class AutoBPGameChecks' in code):
            code=code.replace('public static class AutoBPGameChecks','public sealed class AutoBPGameChecks',1)
            continue
        reply=base/f'qa-repair-{attempt+1}.json'
        prompt='Исправь ошибки компиляции только в QA-тесте. Сохрани все сценарии, ожидания и public static void Run(). Верни JSON с полем test.\n'+'\n'.join(errors)+'\n'+code
        invoke([env['codex'],'exec','--ephemeral','--ignore-user-config','--skip-git-repo-check','-s','read-only','-C',str(project),'-o',str(reply),'-'],base,base/f'qa-repair-{attempt+1}.log',600,prompt)
        code=json.loads(reply.read_text(encoding='utf-8-sig'))['test']


def run(work,base,env):
    from workers import invoke,unpack,pack,write_json,Dependency
    from engine import ROOT
    group=work['spec']['executor'];out=base/'out';out.mkdir()
    context=[];photos=[];project=None
    for f in work['inputs']+work['previous']:
        p=Path(f['path'])
        if p.suffix.lower() in ('.md','.txt','.json') and p.stat().st_size<130000 and f['name']!='app-store.json':
            context.append({'stage':f['stage'],'name':f['name'],'text':p.read_text(encoding='utf-8-sig',errors='replace')[:15000]})
        if p.suffix.lower() in ('.jpg','.png') and len(photos)<5:photos.append(p)
    live=group in ('developer','levels','integrator')
    if group in ('developer','levels','integrator','qa'):
        project=install_sources(work,out/'UnityProject',unpack)
        if live and group!='integrator':
            import unity_mcp
            unity_mcp.resume_project(work,project)
        if group=='integrator':
            import unity_mcp
            merge_prompt=('Объедини изменения веток в рабочем Unity-проекте. В IntegrationInputs лежат '
                          'базовые исходники ('+work['spec']['deps'][0]+') и изменения каждого этапа. '
                          'Assets и настройки пока содержат только первую версию каждого спорного файла. '
                          'Сверь все варианты, сохрани поведение каждого уровня, меню, ссылки GUID, '
                          'список сцен сборки и переходы между ними. Исправь совместимость скриптов и проверок. '
                          'Вноси изменения прямо в Assets, Packages и ProjectSettings. '
                          'После объединения хост откроет этот проект в Unity для проверки. '
                          'Опиши объединённые изменения и оставшиеся проблемы.')
            if not env['codex']:raise Dependency('Нужен Codex CLI.')
            invoke([env['codex'],'exec','--ephemeral','--ignore-user-config','--skip-git-repo-check',
                    '-s','workspace-write','-c','windows.sandbox="unelevated"','-C',str(project),
                    '-o',str(base/'merge-report.txt'),'-'],project,base/'merge.log',1800,merge_prompt)
        project.mkdir(parents=True,exist_ok=True)
        if not (project/'ProjectSettings/ProjectVersion.txt').exists():
            version=Path(env['unity']).parent.parent.name if env['unity'] else '6000.3.2f1'
            (project/'ProjectSettings/ProjectVersion.txt').write_text('m_EditorVersion: '+version+'\n',encoding='utf-8')
        parts=[];budget=100000
        for p in sorted(project.rglob('*')):
            if 'IntegrationInputs' in p.relative_to(project).parts:continue
            if not p.is_file():continue
            item={'path':p.relative_to(project).as_posix()}
            if p.suffix.lower() in ('.cs','.json','.unity','.txt','.asset') and p.stat().st_size<=min(24000,budget):
                item['text']=p.read_text(encoding='utf-8-sig',errors='replace');budget-=len(item['text'])
            parts.append(item)
        context.append({'project':parts})
    formats={
        'sound':'Создай поле effects — объект с короткими ASCII-именами действий и независимой партитурой для каждого звука. Партитура имеет вид {bpm:120,beats:1,notes:[[начало в долях,длина в долях,MIDI-нота,громкость 0..1],...]}. Разные звуки захвата, упора, выхода и победы. Опиши происхождение синтеза в поле rights.',
        'composer':'Сочини оригинальную зацикленную музыку. Поле score={bpm:35..220,beats:4..128,notes:[[начало в долях,длина в долях,MIDI-нота,громкость 0..1],...]}. Поле rights описывает фактическое происхождение оригинальной партитуры, синтез без внешних семплов. Не утверждай исключительные права.',
        'qa':'Верни поле test с кодом Editor C# класса AutoBPGameChecks с public static void Run(). Реальные проверки должны бросать исключение при ошибке, открывать сцены через EditorSceneManager и проверять оговорённую игровую логику. Выдели проверки, требующие человека на устройстве. Код запускает Unity batchmode.',
    }
    fmt=formats.get(group,'Верни files — объект, где ключ является относительным путём в UnityProject, а значение — полным текстом нового или изменённого файла. Используй минимум файлов и полные компилируемые исходники Unity. Обеспечь сцену Assets/*.unity, .meta с согласованным GUID, ProjectSettings/EditorBuildSettings.asset. Разрешены только Assets, Packages, ProjectSettings. Учитывай имеющиеся сцены и исходники. Для самостоятельных уровней используй разные пути. Импортированные FBX и музыку загружай из известных путей Resources. Игровая логика и управление должны работать на сенсорном экране. Включай используемые материалы и шейдеры в зависимости сцены сборки; не создавай Material с результатом Shader.Find без проверки. Не копируй материалы референса в игру.')
    if work['spec'].get('visible_move_check'):
        if not env['unity']:raise Dependency('Не найден редактор Unity.')
        capture=project/'Assets/Editor/AutoBPQAFrame.cs'
        capture.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/'AutoBPQAFrame.cs',capture)
        invoke([env['unity'],'-batchmode','-projectPath',project,'-executeMethod','AutoBPQAFrame.Run',
                '-logFile',out/'capture.log'],base,base/'capture-process.log',300)
        frame=out/'qa-frame.png'
        if not frame.is_file():raise Dependency('Камера игровой сцены не сохранила кадр. См. capture.log.')
        photos=[frame]
        fmt+=' Приложен кадр камеры текущей версии из Play Mode. Опирайся на видимую раскладку. Хост запускает твой тест после ответа.'
        fmt+=' В коде теста во время реального прогона сохрани в корне UnityProject файл visible-moves.json: массив объектов {cue,move,expected,observed,passed}. Получай observed из состояния игры после ввода, вычисляй passed сравнением с ожиданием. При расхождении сохрани отчёт и заверши проверку ошибкой.'
    instructions='Хост сохранит результат и вызовет инструменты. Не используй shell или инструменты.'
    if live:
        if not env['unity']:raise Dependency('Для этапа разработки нужен Unity Editor.')
        unity_mcp.prepare(project)
        port,editor=unity_mcp.launch(project,env['unity'])
        instructions=(f'Работай через unityMCP. Через mcpforunity://instances найди проект {project} '
                      f'и выбери его через set_active_instance по порту {port}. Сверь путь перед изменениями. '
                      'Если проект недоступен, верни blocked. Создавай и сохраняй сцены и ресурсы прямо в редакторе. '
                      'Можно писать исходники и настройки в этот проект через рабочую папку. Для сцен используй manage_scene, '
                      'для компонентов manage_gameobject/manage_components. При недоступности execute_code используй эти инструменты. '
                      'Проверь сохранённую сцену, иерархию и ошибки компиляции через консоль. В note укажи сцену, изменения и проверки.')
        fmt=('Результат должен находиться в сохранённом проекте Unity, включая игровые сцены в Build Settings. '
             'Учитывай существующие ассеты и настройки проекта. Верни status и note после проверки в редакторе.')
        fmt+=' Профили iPhone установлены в Assets/Editor/AutoBPDeviceProfiles: прочитай README.md и catalog.json. Проверь адаптивную компоновку на iPhone 18 Pro/Pro Max и обоих экранах Duo в поддерживаемых ориентациях. В note укажи профиль, ожидание и наблюдение; если визуальная проверка недоступна, явно укажи это. Safe area этих профилей приблизительная; не выдавай проверку Device Simulator за испытание на iOS.'
        if work['stage']=='mechanic':
            fmt+=' На этом этапе проверь механику на примитивах. Интеграция и проверка принятых моделей выполняются позднее.'
        else:
            fmt+=' Используй переданные принятые модели из Assets/Resources/Production; сверь размер, ориентацию и коллайдеры с механикой.'
    if group=='artist':
        import design_flow
        artist_args,skill_context,instructions=design_flow.artist_setup(work,out)
        context.extend(skill_context)
        fmt='Передай фактический результат и перечень проверок.'
    prompt=('Ты исполнитель реального производства мобильной игры. Используй переданные данные. '+instructions+
            ' Ответ — один JSON. status=result/question/defect/blocked, note содержит результат, вопрос или причину. '+
            fmt+'\n'+json.dumps({'task':work['spec'],'version':work['rev'],'decisions':work['decisions'],'inputs':context},ensure_ascii=False))
    if not env['codex']:raise Dependency('Нужен Codex CLI.')
    cmd=[env['codex'],'exec','--ephemeral','--ignore-user-config','--skip-git-repo-check','-s',('workspace-write' if live or group=='artist' else 'read-only'),'-C',str(project if live else base),'--color','never','-o',str(base/'answer.json')]
    for img in photos:cmd+=['-i',str(img)]
    if live:cmd+=['-c','windows.sandbox="unelevated"',*unity_mcp.worker_config()]
    if group=='artist':cmd+=['-c','windows.sandbox="unelevated"',*artist_args]
    seed=previous_qa(work) if group=='qa' else None
    try:
        from contextlib import nullcontext
        with design_flow.editor_session(base,env['blender'],artist_args) if group=='artist' else nullcontext([]) as routing:
            if seed:
                write_json(base/'answer.json',{'status':'result','test':seed,'note':'Повторный прогон теста предыдущей попытки с исправлением ошибок компилятора.'})
                (base/'executor.log').write_text('QA повторяет исходный тест на тех же входных версиях.',encoding='utf-8')
            else:invoke(cmd+routing+['-'],base,base/'executor.log',1200,prompt)
    finally:
        if live:unity_mcp.stop(project,editor)
    ans=json.loads((base/'answer.json').read_text(encoding='utf-8-sig').strip().removeprefix('```json').removesuffix('```').strip())
    status=ans['status'];note=str(ans['note']).strip()
    if not note or status not in ('result','question','defect','blocked'):raise ValueError('Некорректный ответ исполнителя.')
    files=[('executor.log',base/'executor.log')]
    if status!='result' and not (group=='qa' and status=='defect' and ans.get('test')):return status,note,files
    if group=='sound':
        src=out/'SourceAssets';src.mkdir()
        effects=ans['effects']
        if not isinstance(effects,dict) or not 1<=len(effects)<=20:raise ValueError('Нужны отдельные звуковые реакции.')
        for name,score in effects.items():
            if not name.isascii() or not name.replace('_','').isalnum():raise ValueError('Недопустимое имя звука.')
            render_music(score,src/(name+'.wav'));shutil.copyfile(src/(name+'.wav'),out/(name+'.wav'))
        write_json(src/'scores.json',effects);(out/'rights.md').write_text(ans['rights'],encoding='utf-8')
        pack(src,out/'SourceAssets.zip')
    elif group=='composer':
        src=out/'SourceAssets';src.mkdir();write_json(src/'score.json',ans['score'])
        render_music(ans['score'],out/'theme.wav')
        (out/'rights.md').write_text(ans['rights'],encoding='utf-8');pack(src,out/'SourceAssets.zip')
    elif group=='artist':
        files.extend(design_flow.deliver(out,work['stage'].startswith('anim')))
    elif group=='qa':
        if not env['unity']:raise Dependency('Не найден редактор Unity.')
        try:check_in_unity(env,base,out,project,ans['test'])
        except RuntimeError as err:
            log=out/'checks.log'
            if (project/'visible-moves.json').is_file():files.append(('visible-moves.json',project/'visible-moves.json'))
            if log.exists():files.append(('checks.log',log))
            failed=[]
            if (project/'visible-moves.json').is_file():
                rows=json.loads((project/'visible-moves.json').read_text(encoding='utf-8-sig'))
                failed=[row for row in rows if isinstance(row,dict) and row.get('passed') is False]
            if failed:return 'defect','В Unity обнаружены расхождения: '+json.dumps(failed[:6],ensure_ascii=False),files
            return 'blocked','Прогон Unity завершился ошибкой. Подробности в checks.log. '+str(err),files
        if work['spec'].get('visible_move_check'):
            try:report=visible_move_evidence(project)
            except (ValueError,OSError) as exc:
                files.append(('checks.log',out/'checks.log'))
                if (project/'visible-moves.json').is_file():files.append(('visible-moves.json',project/'visible-moves.json'))
                return 'defect',str(exc),files
            shutil.copyfile(report,out/report.name)
        if status=='defect':return status,note,files+[('checks.log',out/'checks.log')]
        (out/'qa.md').write_text('Unity завершил проверку AutoBPGameChecks.Run.\n\n'+note,encoding='utf-8')
    else:
        if not live:game_sources(project,ans['files'])
        if not any((project/'Assets').rglob('*.unity')) or not (project/'ProjectSettings/EditorBuildSettings.asset').is_file():raise ValueError('Нужны сцены и список сцен сборки.')
        with zipfile.ZipFile(out/'UnityProject.zip','w',zipfile.ZIP_DEFLATED) as archive:
            for folder in ('Assets','Packages','ProjectSettings'):
                for path in (project/folder).rglob('*'):
                    if path.is_file() and not path.is_symlink():
                        archive.write(path,path.relative_to(project))
    files.extend((p.name,p) for p in out.iterdir() if p.is_file())
    return ('review' if work['spec']['gate'] else 'done'),note,files

