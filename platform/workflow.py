"""Versioned production specification. The expanded graph is frozen in each run."""
import re

VERSION = 3

VISIBLE_MOVE_QA = (
    'До показа владельцу осмотри отрисованную игровую сцену глазами игрока. '
    'По видимым подсказкам определи, какие ходы выглядят доступными, и заранее опиши ожидаемый результат. '
    'Выполни их через игровое управление и сравни фактическое состояние с ожидаемым. '
    'Проверь каждое визуально допустимое положение и направление у границы, включая оба края '
    'непрерывного прохода, если он есть. После появления графики повтори проверку по новому виду сцены. '
    'Если вид обещает ход, который игра отклоняет, зафиксируй расхождение как дефект. '
    'Непроверенный сценарий оставь открытым.'
)

def node(key, title, executor, deps, criteria, gate='', col=0, row=0):
    return dict(id=key, title=title, executor=executor, deps=deps, criteria=criteria,
                gate=gate, col=col, row=row)

BRIEF = node('brief', 'Идея и бриф', 'analyst', [],
    'Прочитай дословную идею и оригиналы референсов. Сохрани brief.md по-русски и scope.json с полями '
    'mechanics, key_objects, secondary_sets, animations, levels (массивы непустых уникальных строк), '
    'genre, actions, win, visual, music, menu, settings (непустые строки). Укажи игровой референс, '
    'условие победы и полный состав игры. Если неизвестны предпочтения или есть разные варианты '
    'поведения, задай короткий вопрос. Непросмотренные внешние материалы обозначь и запроси файлы. '
    'Общие настройки студии: Unity, портретный экран, iOS и Android, законченная игра. Начни концепцию с действий игрока. Не повторяй настройки студии в концепции. Используй исследование видеореференса.', 'owner')

def validate_scope(scope):
    if not isinstance(scope, dict):
        raise ValueError('Нужен объект scope.json')
    for key in ('mechanics','key_objects','secondary_sets','animations','levels'):
        items = scope.get(key)
        if not isinstance(items,list) or not 1 <= len(items) <= 64 or not all(isinstance(s,str) and s.strip() for s in items) or len(set(items)) != len(items):
            raise ValueError('Проверь список ' + key)
    for key in ('genre','actions','win','visual','music','menu','settings'):
        if not isinstance(scope.get(key),str) or not scope[key].strip():
            raise ValueError('Не заполнено поле ' + key)

def production(scope, version=VERSION):
    validate_scope(scope)
    nodes = [node('plan','Технический план','planner',['brief'],
        'Создай plan.md: компоненты, сцены, интерфейсы, пути ресурсов, зависимости, тесты. '
        'Определи один Unity-проект UnityProject с общими именами ресурсов для независимых исполнителей.',col=1)]
    def add(key,title,who,deps,criteria,gate='',col=2,row=0):
        nodes.append(node(key,title,who,deps,criteria,gate,col,row))
        return key
    m=add('mechanic','Механика на примитивах','developer',['plan'],'Создай единый запускаемый UnityProject с кор-механиками на примитивах и сценой в Build Settings. Покрой весь перечень: '+', '.join(scope['mechanics']))
    editor_review=version==3
    if editor_review:
        check=add('mechanicqa','QA механики в Unity','qa',[m],'Проверь запуск сцены, поле, фигуры и применение первого хода в Unity.')
        b=add('mechanicpreview','Показ прототипа в Unity','editor_preview',[m,check],'Открыть сцену прототипа в Play Mode и показать её владельцу.')
    else:
        b=add('mechbuild','Прототип iOS','unity_ios',[m],'Экспортировать Xcode-проект прототипа.',col=3)
    mechanics=[]
    for i,name in enumerate(scope['mechanics'],1):
        if editor_review:
            mechanics.append(add(f'mech{i}try','Проба в Unity · '+name,'editor_owner',[b],'Попробуй в Unity Simulator: '+name,'owner',4,i-1))
            continue
        mechanics.append(add(f'mech{i}try','Проба · '+name,'iphone',[b],'Испытать на iPhone 13 Pro: '+name,'device',4,i-1))
    offset=len(mechanics)
    style=add('style','Визуальный стиль','artist',['plan'],'Создай наглядное изображение стиля сцены по референсам и редактируемый исходник.', 'owner',2,offset)
    assets=[]
    for kind,field,label in [('obj','key_objects','Ключевой объект'),('set','secondary_sets','Набор в сцене'),('anim','animations','Анимация действия')]:
        for i,name in enumerate(scope[field],1):
            if kind=='set' and any(s in name.casefold() for s in ('звук','звуч','sound','аудио')):
                assets.append(add(f'sfx{i}',name,'sound',['plan'],'Создай отдельные короткие оригинальные звуки из согласованного перечня, сохрани WAV для каждого действия, партитуры и сведения о происхождении.','owner',3,offset+len(assets)))
                continue
            assets.append(add(f'{kind}{i}',label+' · '+name,'artist',[style],
                'Подготовь реальные импортируемые Unity-ресурсы и редактируемые исходники. Для 3D используй Blender в фоне. '
                'Покажи модель или набор в сцене на PNG. Для анимации приложи сам клип и видео или GIF движения.', 'owner',3,offset+len(assets)))
    music=add('music','Музыка','composer',['plan'],'Создай оригинальную музыку и редактируемый исходник либо подбери разрешённую музыку. Сохрани аудиофайл для Unity и rights.md с авторством, источником и основанием использования.','owner',2,offset+1)
    first=add('level','Первый уровень · '+scope['levels'][0],'levels',[m]+mechanics+assets,
         'Собери первый уровень с согласованным визуалом в запускаемый UnityProject. Проверь победу и рестарт.',col=5)
    add('sliceqa','Проверка первого уровня','qa',[first],'Проверь именно эту версию Unity-проекта, запусти проверки, приложи журналы и отчёт QA. Отделяй непроверенные сценарии.',col=6)
    if editor_review:
        preview=add('slicepreview','Показ первого уровня в Unity','editor_preview',[first,'sliceqa'],'Открыть уровень с согласованным визуалом в Play Mode.')
        slice_ok=add('slice','Приёмка первого уровня в Unity','editor_owner',[preview],'Оцени внешний вид поля, объектов и анимаций, пройди уровень и проверь перезапуск.','owner',8)
    else:
        add('slicebuild','Первый билд iOS','unity_ios',[first,'sliceqa'],'Собери Xcode-проект первого уровня.',col=7)
        slice_ok=add('slice','Приёмка первого уровня','iphone',['slicebuild'],'На iPhone 13 Pro установи сборку, пройди первый уровень, оцени графику, проверь победу и перезапуск.','device',8)
    rest=[]
    for i,name in enumerate(scope['levels'][1:],2):
        rest.append(add(f'level{i}','Уровень · '+name,'levels',[slice_ok,first],
            'Создай сцену уровня в UnityProject по согласованному брифу и проверь прохождение.',col=9,row=i-2))
    menu=add('menu','Меню и настройки','developer',[slice_ok,first],'Реализуй стартовое меню, настройки, переходы и сохранение настроек в UnityProject.',col=9,row=len(rest))
    game=add('game','Полная игра','integrator',[first,menu,music]+rest+assets,
         'Собери полный UnityProject с меню, настройками, всеми сценами по порядку, импортированными моделями, анимациями, графикой и слышимой музыкой. Включи исходники и права.',col=10)
    qa=add('qa','Проверка полной игры','qa',[game],'Выполни функциональные и регрессионные проверки согласованных сценариев. Сохрани отчёт и журнал реального прогона.',col=11)
    devices=[]
    for i,(key,name) in enumerate([('ios','iOS'),('android','Android')]):
        b=add(key,'Сборка '+name,'unity_'+key,[game,qa],'Собери текущий кандидат для '+name+'.',col=12,row=i)
        devices.append(add(key+'test','Устройство '+name,'iphone' if i==0 else 'android_device',[b],
            'Установка, запуск, меню, настройки, все уровни и переходы, победа, повтор, визуал, анимации, музыка, управление и плавность на устройстве.','device',13,i))
    add('accept','Финальная приёмка','delivery',[game,qa]+devices,'Передай проект, исходники, сборки, инструкции и отчёты обеих платформ.','owner',14)
    expanded=[]
    for task in nodes:
        key=task['id']
        if editor_review and key in ('mechanicqa','sliceqa'):
            task={**task,'criteria':task['criteria']+' '+VISIBLE_MOVE_QA,'visible_move_check':True}
        if task['executor']=='artist':
            # Downstream nodes still consume the original asset through the owner gate.
            asset={**task,'id':key+'_asset','gate':''}
            asset['title']='Дизайн в Blender · '+task['title']
            asset['criteria']+=' Сверь библиотеку игры, примени blender-modeler и asset-optimization, проверь экспорт каждого FBX.'
            expanded.append(asset)
            task={**task,'title':'Проверка в Unity · '+task['title'],'executor':'visual_check','deps':[asset['id']],
                  'criteria':'Проверка Blender-исходника и импорта FBX в сцену Unity перед согласованием.'}
        if key in ('mechbuild','slicebuild','ios','android'):
            expanded.append(task)
            expanded.append(node(key+'_smoke','Запуск в '+('Android Emulator' if key=='android' else 'iOS Simulator'),
                'runtime_check',[key,task['deps'][0]],'Поле, фигуры, первый жест, изменение состояния и чистый журнал.',col=task['col']+1,row=task['row']))
            continue
        if task['gate']=='device':
            task={**task,'deps':task['deps']+[task['deps'][0]+'_smoke']}
        expanded.append(task)
    # Lay out by dependency depth, reserving a distinct row for each sibling.
    columns={}; counts={}
    for task in expanded:
        depth=1+max((columns.get(k,0) for k in task['deps']),default=0)
        task['col']=columns[task['id']]=depth
        task['row']=counts.get(depth,0); counts[depth]=task['row']+1
    return expanded

