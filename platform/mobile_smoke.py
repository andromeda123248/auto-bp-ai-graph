"""Run a mobile smoke test on ADB or an SSH-connected Mac and assess the actual frames."""
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from PIL import Image
from workers import Dependency, invoke, write_json
from engine import ROOT


def mobile(work,base,env,request):
    ios=request['platform']=='IOS'
    target=os.getenv('AUTO_BP_MAC') if ios else None
    if ios and not target:raise Dependency('Подключи Mac через AUTO_BP_MAC (SSH host) для сборки и запуска в iOS Simulator.')
    if target and not re.fullmatch(r'[\w.@-]+',target) or target and target.startswith('-'):raise Dependency('Недопустимый SSH host.')
    def cmd(args,timeout=60):
        proc=subprocess.run([str(x) for x in args],capture_output=True,timeout=timeout)
        with (base/'runner.log').open('ab') as log:log.write(proc.stderr)
        if proc.returncode:raise RuntimeError('Сбой '+str(args[0])+': '+proc.stderr.decode(errors='replace')[-1000:])
        return proc.stdout
    def vision(question,frames):
        answer=base/'vision.json'
        args=[env['codex'],'exec','--ephemeral','--ignore-user-config','--skip-git-repo-check','-s','read-only','-C',str(base),'-o',answer]
        for frame in frames:args+=['-i',base/frame]
        invoke(args+['-'],base,base/'vision.log',600,question+' Ответь только JSON.')
        return json.loads(answer.read_text(encoding='utf-8-sig'))
    if ios:
        directory='/tmp/autobp-'+base.name
        ssh=['ssh','-o','BatchMode=yes','-o','ConnectTimeout=10',target]
        scp=['scp','-o','BatchMode=yes','-o','ConnectTimeout=10']
        remote=target+':'+directory+'/'
        cmd(ssh+['mkdir',directory]);cmd(scp+[request['project'],remote+'project.zip'],600)
        cmd(scp+[ROOT/'simulator.sh',remote+'simulator.sh'])
        cmd(scp+[ROOT/'AutoBPProductionBuild.cs',remote+'AutoBPProductionBuild.cs'])
        def mac(*args,timeout=60):return cmd(ssh+['bash',directory+'/simulator.sh',*args],timeout)
        serial=mac('start',timeout=4800).decode().strip().splitlines()[-1]
        def frame(name):
            mac('frame',name);cmd(scp+[remote+name,base/name])
        def gesture(points):mac('swipe',*[str(x) for x in points])
        def logs():
            mac('logs');cmd(scp+[remote+'player.log',base/'player.log'])
    else:
        adb=env['adb'] or shutil.which('adb') or 'D:/Android/Sdk/platform-tools/adb.exe'
        devices=cmd([adb,'devices']).decode()
        serial=next((x.split()[0] for x in devices.splitlines() if x.startswith('emulator-') and x.endswith('device')),None)
        if not serial:
            sdk=Path(os.getenv('ANDROID_HOME','D:/Android/Sdk'))
            emulator=sdk/'emulator/emulator.exe'
            if not emulator.is_file():raise Dependency('Не найден Android Emulator в Android SDK.')
            avd_env=os.environ.copy()
            if 'ANDROID_AVD_HOME' not in avd_env and Path('D:/Android/AVD').is_dir():avd_env['ANDROID_AVD_HOME']='D:/Android/AVD'
            avds=subprocess.check_output([emulator,'-list-avds'],env=avd_env,text=True).splitlines()
            if not avds:raise Dependency('Нет настроенного Android AVD.')
            subprocess.Popen([emulator,'-avd',avds[0],'-no-window','-no-audio'],env=avd_env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            deadline=time.monotonic()+240
            while time.monotonic()<deadline:
                devices=cmd([adb,'devices']).decode()
                serial=next((x.split()[0] for x in devices.splitlines() if x.startswith('emulator-') and x.endswith('device')),None)
                if serial and cmd([adb,'-s',serial,'shell','getprop','sys.boot_completed']).strip()==b'1':break
                time.sleep(3)
            else:raise Dependency('Android Emulator не завершил загрузку.')
        def shell(*args):return cmd([adb,'-s',serial,*args])
        shell('install','-r',request['package'])
        aapt=next(iter(sorted(Path(adb).parent.parent.glob('build-tools/*/aapt.exe'),reverse=True)),None)
        if not aapt:raise Dependency('Для чтения package ID нужен Android SDK build-tools.')
        bundle=re.search(rb"package: name='([^']+)'",cmd([aapt,'dump','badging',request['package']])).group(1).decode()
        shell('logcat','-c');shell('shell','am','force-stop',bundle);shell('shell','monkey','-p',bundle,'1')
        def frame(name):(base/name).write_bytes(shell('exec-out','screencap','-p'))
        def gesture(points):shell('shell','input','swipe',*map(str,points),'550')
        def logs():
            pid=shell('shell','pidof',bundle).decode().strip().split()[0]
            (base/'player.log').write_bytes(shell('logcat','-d','--pid='+pid))
    time.sleep(6);frame('before.png')
    plan=vision('QA игрового билда. На экране найди поле и игровые фигуры. Предложи один допустимый свайп фигуры. Верни board_visible, pieces_visible (boolean), swipe [x1,y1,x2,y2] доли ширины и высоты от 0 до 1. Если открыто меню, верни start [x,y] для входа в уровень.', ['before.png'])
    def coords(values):
        with Image.open(base/'before.png') as im:w,h=im.size
        return [round(max(0,min(1,float(v)))*(w-1 if i%2==0 else h-1)) for i,v in enumerate(values)]
    if plan.get('start'):
        point=coords(plan['start'])
        if ios:mac('tap',*map(str,point))
        else:shell('shell','input','tap',*map(str,point))
        time.sleep(2);frame('before.png')
        plan=vision('Выбери допустимый ход. Верни swipe [x1,y1,x2,y2] в долях ширины и высоты. При пустом экране верни {}.',['before.png'])
    if len(plan.get('swipe',[]))==4:gesture(coords(plan['swipe']))
    time.sleep(1);frame('after.png');logs()
    outcome=vision('Сравни кадры до и после. Верни boolean board_visible, pieces_visible, gesture_moved_piece; true для последнего только при видимом перемещении игровой фигуры. Обоснуй поле reason.', ['before.png','after.png'])
    write_json(base/'result.json',{**outcome,'source_sha':request['source_sha'],'package_sha':request['package_sha'],'platform':request['platform'],'device':serial})
