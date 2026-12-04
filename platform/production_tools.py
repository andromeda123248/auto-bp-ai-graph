"""Materialize creative specifications and verify the resulting local assets."""
from pathlib import Path, PurePosixPath
import json
import math
import shutil
import struct
import wave
import zipfile

def install_sources(work,project,unpack):
    """Overlay only direct project dependencies, with the level base first."""
    relevant=[f for f in work['inputs'] if f['stage'] in work['spec']['deps']]
    projects=[f for f in relevant if f['name']=='UnityProject.zip']
    projects.sort(key=lambda f:work['spec']['deps'].index(f['stage']))
    integrator=work['spec']['executor']=='integrator'
    # Level/menu projects may descend from the same first slice. Overlay unique
    # changes and flag divergent edits instead of silently choosing a winner.
    baseline={}
    seen={}
    for i,f in enumerate(projects):
        with zipfile.ZipFile(f['path']) as z:
            for entry in z.infolist():
                n=entry.filename
                if entry.is_dir():continue
                dst=safe(project,n)
                if i and entry.CRC==baseline.get(n):continue
                if integrator:
                    variant=safe(project/'IntegrationInputs',f['stage']+'/'+n)
                    variant.parent.mkdir(parents=True,exist_ok=True)
                    with z.open(entry) as src,variant.open('wb') as out:shutil.copyfileobj(src,out)
                if i==0:baseline[n]=entry.CRC
                elif n in seen:
                    if entry.CRC==seen[n]:continue
                    if seen[n]!=baseline.get(n):
                        if integrator:continue
                        raise ValueError('Конфликт интеграции: '+n)
                dst.parent.mkdir(parents=True,exist_ok=True)
                with z.open(entry) as src,dst.open('wb') as out:shutil.copyfileobj(src,out)
                seen[n]=entry.CRC
    if not projects:
        for folder in ('Assets','Packages','ProjectSettings'):(project/folder).mkdir(parents=True,exist_ok=True)
        (project/'Packages/manifest.json').write_text('{"dependencies":{"com.unity.modules.audio":"1.0.0","com.unity.modules.physics":"1.0.0","com.unity.modules.ui":"1.0.0","com.unity.modules.uielements":"1.0.0","com.unity.modules.imgui":"1.0.0","com.unity.modules.imageconversion":"1.0.0"}}',encoding='utf-8')
    for f in relevant:
        dest=project/'Assets/Resources/Production'/f['stage']
        if f['name']=='SourceAssets.zip':
            # Authoring originals remain in the archive with the paired FBX/PNG/WAV for Unity.
            dest.mkdir(parents=True,exist_ok=True)
            with zipfile.ZipFile(f['path']) as z:
                for e in z.infolist():
                    if Path(e.filename).suffix.lower() not in ('.png','.fbx','.glb','.wav','.ogg','.mat','.anim','.controller','.prefab'):continue
                    path=safe(dest,e.filename);path.parent.mkdir(parents=True,exist_ok=True)
                    with z.open(e) as src,path.open('wb') as out:shutil.copyfileobj(src,out)
        elif Path(f['name']).suffix.lower() in ('.wav','.ogg'):
            dest.mkdir(parents=True,exist_ok=True);shutil.copyfile(f['path'],dest/f['name'])
    from device_profiles import prepare as prepare_devices
    prepare_devices(project)
    return project

def safe(root,name):
    parts=PurePosixPath(name.replace('\\','/')).parts
    if not parts or any(x in ('.','..','/') or ':' in x or x.startswith('.') or Path(x).is_reserved() for x in parts):
        raise ValueError('Недопустимый путь результата')
    p=root.joinpath(*parts).resolve()
    if not p.is_relative_to(root.resolve()):raise ValueError('Путь вне проекта')
    return p

def game_sources(project,files):
    if not isinstance(files,dict) or not files:raise ValueError('Нет изменённых файлов проекта')
    allowed={'.cs','.unity','.meta','.asset','.json','.mat','.anim','.controller','.prefab','.shader','.uss','.uxml','.txt','.asmdef'}
    for name,value in files.items():
        p=safe(project,name)
        if p.suffix.lower() not in allowed or p.relative_to(project.resolve()).parts[0] not in ('Assets','Packages','ProjectSettings') or not isinstance(value,str):
            raise ValueError('Неподдерживаемый тип исходника: '+name)
        p.parent.mkdir(parents=True,exist_ok=True);p.write_text(value,encoding='utf-8')

def render_music(score,dest):
    """Render a seamless repeating score from notes with short attack/release."""
    bpm=float(score['bpm']);beats=float(score['beats']);notes=score['notes']
    if not 35<=bpm<=220 or not .02<=beats<=128 or not isinstance(notes,list) or not 1<=len(notes)<=1000:raise ValueError('Некорректная партитура')
    from array import array
    rate=22050;beat=60/bpm;n=int(beats*beat*rate);samples=array('f',[0])*n
    for note in notes:
        start,duration,pitch,gain=map(float,note)
        if not (0<=start<beats and .02<=duration<=beats and 24<=pitch<=100 and 0<gain<=1):raise ValueError('Нота вне диапазона')
        count=int(duration*beat*rate);offset=int(start*beat*rate);omega=2*math.pi*440*(2**((pitch-69)/12))/rate
        for i in range(count):
            env=min(1,i/(.018*rate),(count-1-i)/(.08*rate))*math.exp(-2*i/max(1,count))
            samples[(offset+i)%n]+=gain*env*(math.sin(omega*i)+.20*math.sin(2*omega*i))
    factor=28500/max(1,max(abs(x) for x in samples))
    pcm=array('h',(round(x*factor) for x in samples))
    with wave.open(str(dest),'wb') as w:w.setparams((1,2,rate,0,'NONE',''));w.writeframes(pcm.tobytes())

