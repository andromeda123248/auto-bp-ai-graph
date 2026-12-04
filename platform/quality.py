import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from PIL import Image, ImageChops, ImageStat
from workers import Dependency, invoke, unpack, write_json
from engine import ROOT


def check(work,base,env):
    deps=work['spec']['deps']
    items=[f for f in work['inputs'] if f['stage'] in deps]
    if work['spec']['executor']=='visual_check':
        src=next(f for f in items if f['name']=='SourceAssets.zip')
        unpack(src['path'],base/'assets')
        blend=next((base/'assets').rglob('*.blend'))
        models=sorted((base/'assets').rglob('*.fbx'))
        if not models:raise ValueError('Нет моделей FBX для импорта в Unity.')
        if not env['blender'] or not env['unity']:raise Dependency('Требуются Blender и Unity.')
        invoke([env['blender'],'-b',blend,'--python-exit-code','1','--python-expr',"import bpy; assert any(o.type=='MESH' for o in bpy.context.scene.objects)"],base,base/'blend-check.log',300)
        project=base/'UnityProject';editor=project/'Assets/Editor';editor.mkdir(parents=True)
        for i,fbx in enumerate(models):shutil.copyfile(fbx,project/f'Assets/model{i}.fbx')
        shutil.copyfile(ROOT/'VisualImportCheck.cs',editor/'VisualImportCheck.cs')
        invoke([env['unity'],'-batchmode','-quit','-projectPath',project,'-executeMethod','VisualImportCheck.Run','-logFile',base/'unity-check.log'],base,base/'editor.log',1200)
        return 'review',f'Blender открыл исходник. Unity импортировал и отрисовал моделей: {len(models)}.',[(f['name'],Path(f['path'])) for f in items if f['stage']==deps[0]]+[('unity-preview.png',project/'preview.png'),('unity-check.log',base/'unity-check.log'),('blend-check.log',base/'blend-check.log')]
    ios=deps[0]!='android'
    package=next(f for f in items if f['name']==('Xcode.zip' if ios else 'Game.apk'))
    project=next(f for f in items if f['name']=='UnityProject.zip')
    platform='IOS' if ios else 'ANDROID'
    runner=os.environ.get('AUTO_BP_'+platform+'_RUNNER')
    request=base/'request.json'
    write_json(request,dict(run=work['run'],stage=work['stage'],platform=platform,project=project['path'],source_sha=project['sha'],package=package['path'],package_sha=package['sha'],criteria=work['spec']['criteria']))
    if runner:
        invoke([runner,request],base,base/'runner.log',5400)
    else:
        from mobile_smoke import mobile
        mobile(work,base,env,json.loads(request.read_text(encoding='utf-8')))
    report=json.loads((base/'result.json').read_text(encoding='utf-8-sig'))
    if report.get('source_sha')!=project['sha'] or report.get('package_sha')!=package['sha'] or report.get('platform')!=platform or not report.get('device'):
        raise ValueError('Отчёт другой сборки или устройства.')
    log=(base/'player.log').read_text(encoding='utf-8',errors='replace')
    proof=[('result.json',base/'result.json'),('player.log',base/'player.log')]
    images=[]
    for name in ('before.png','after.png'):
        with Image.open(base/name) as image:images.append(image.convert('RGB'))
        proof.append((name,base/name))
    if (not log.strip() or re.search(r'ArgumentNullException|Unhandled Exception|NullReferenceException|FATAL EXCEPTION|Shader .*not supported',log,re.I)
        or not all(report.get(k) is True for k in ('board_visible','pieces_visible','gesture_moved_piece'))
        or any(max(ImageStat.Stat(img).stddev)<3 for img in images)
        or images[0].size!=images[1].size or not ImageChops.difference(*images).getbbox()):
        return 'defect','Проверка запуска или первого жеста провалена. См. кадры и журнал.',proof
    return 'done','Подтверждены запуск и движение фигуры в '+str(report['device']),proof
