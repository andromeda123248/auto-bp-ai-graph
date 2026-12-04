"""Contract between the Blender designer, visual QA and Unity integration."""
from pathlib import Path
import json
import shutil
import subprocess
import time
from contextlib import contextmanager
import tomllib

from engine import ROOT, connection
from workers import Dependency, pack

@contextmanager
def editor_session(base, blender, args):
    if not blender:raise Dependency('Не найден Blender.')
    command=json.loads(next(a.split('=',1)[1] for a in args if a.startswith('mcp_servers.runanddefend_blender.command=')))
    addon=Path(command).resolve().parents[1]/'Lib/site-packages/blender_mcp/bundled/addon.py'
    if not addon.is_file():raise Dependency('Не найден аддон Blender MCP рядом с '+command)
    ready=base/'blender-port.txt'
    startup=subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow=0
    with (base/'blender.log').open('wb') as log:
        proc=subprocess.Popen([blender,'--factory-startup','--disable-autoexec','--python-exit-code','1',
                               '--python',ROOT/'design_editor.py','--',addon,ready],stdout=log,stderr=log,startupinfo=startup)
        try:
            deadline=time.monotonic()+90
            while proc.poll() is None and time.monotonic()<deadline:
                if ready.exists() and ready.read_text().isdigit():break
                time.sleep(.2)
            else:raise Dependency('Не запустился Blender MCP. См. blender.log.')
            yield ['-c','mcp_servers.runanddefend_blender.env.BLENDER_PORT='+json.dumps(ready.read_text()),
                   '-c','mcp_servers.runanddefend_blender.env.BLENDER_HOST="127.0.0.1"']
        finally:
            if proc.poll() is None:proc.terminate()
            proc.wait()



def artist_setup(work, out):
    with (Path.home()/'.codex/config.toml').open('rb') as stream:
        mcp = tomllib.load(stream).get('mcp_servers', {}).get('runanddefend_blender')
    if not mcp:
        raise Dependency('Настрой подключение runanddefend_blender для исполнителя графики.')
    args = []
    for key in ('command','args','startup_timeout_sec','tool_timeout_sec'):
        if key in mcp:
            args.extend(['-c', 'mcp_servers.runanddefend_blender.'+key+'='+json.dumps(mcp[key])])
    for key,value in {'FASTMCP_CHECK_FOR_UPDATES':'off','PYTHONUTF8':'1',**mcp.get('env', {})}.items():
        args.extend(['-c','mcp_servers.runanddefend_blender.env.'+key+'='+json.dumps(value)])
    allowed = ['get_addon_status','get_scene_info','execute_blender_code','look']
    args.extend(['-c','mcp_servers.runanddefend_blender.enabled_tools='+json.dumps(allowed)])
    for tool in allowed:
        args.extend(['-c',f'mcp_servers.runanddefend_blender.tools.{tool}.approval_mode="approve"'])
    context = []
    for name in ('blender-modeler','asset-optimization'):
        path = Path.home()/'.codex/skills'/name/'SKILL.md'
        if not path.is_file():
            raise Dependency('Для этапа графики требуется '+name)
        context.append({'skill':name,'path':str(path),'instructions':path.read_text(encoding='utf-8-sig')})
    with connection() as db:
        game = db.execute('SELECT alias FROM game_runs WHERE run=?',(work['run'],)).fetchone()
    library = json.loads((ROOT/'design_library.json').read_text(encoding='utf-8'))
    for relative in library.get(game[0] if game else '', []):
        path = ROOT.parent/relative
        local=out.parent/'design_library'/path.name
        local.mkdir(parents=True)
        for pattern in ('*.blend','*preview.png','README.md','mesh_report.json','export_checks.json','exports/*','source/License.txt'):
            for source in path.glob(pattern):
                if source.is_file():
                    dest=local/source.relative_to(path)
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copyfile(source,dest)
        context.append({'design_library':str(local),'files':[f.relative_to(local).as_posix() for f in local.rglob('*') if f.is_file()],
                        'readme':(local/'README.md').read_text(encoding='utf-8')})
    folder = out/'SourceAssets'
    folder.mkdir()
    instructions = (
        'Работай дизайнером через runanddefend_blender MCP. Создай отдельную сцену попытки '+out.parent.name+
        '. Экспортируй файлы штатными операторами Blender в рабочий каталог попытки. Сохраняй только свои объекты и источники в '+str(folder)+
        '. Сохрани открытый файл дизайнера и его объекты без изменений. '
        'Инструкции навыков и список файлов уже переданы. Открывай файлы из design_library через Blender MCP. Проверь библиотеку этой игры и утверждённые входные SourceAssets.zip. Используй подходящие формы, '
        'укажи, что взято и что создано; недостающие формы моделируй по заданию. '
        'Примени blender-modeler для блокинга, масштаба, коллекций и редактируемых модификаторов. '
        'До экспорта примени asset-optimization: измерь треугольники, материалы, топологию, проверь UV и LOD по назначению. '
        'Сохрани .blend и FBX каждой поставляемой модели, PNG-превью preview.png, README.md с происхождением и лицензией, '
        'mesh_report.json (массив объектов с name, triangles, material_slots, non_manifold_edges) и export_checks.json '
        '(после повторного импорта каждого FBX: массив с file, objects, tris, dimensions). '
        'Если задача про анимацию, включи клип в FBX и положи animation.gif рядом с preview.png. '
        'Если редактор недоступен, верни blocked с причиной. Ответ JSON с status и note.')
    context.extend({'stage':f['stage'],'input_archive':f['path']} for f in work['inputs'] if f['name']=='SourceAssets.zip')
    return args, context, instructions


def deliver(out, animation=False):
    folder = out/'SourceAssets'
    model_files = list(folder.rglob('*.fbx'))
    if not model_files or not any(folder.rglob('*.blend')):
        raise ValueError('Нужны исходник Blender и экспорт FBX.')
    reports = {}
    for name in ('mesh_report.json','export_checks.json'):
        reports[name] = json.loads((folder/name).read_text(encoding='utf-8-sig'))
    meshes = reports['mesh_report.json']
    if not meshes or not all(row['name'] and row['triangles']>0 and row['material_slots']>=0 and row['non_manifold_edges']>=0 for row in meshes):
        raise ValueError('Не заполнен аудит геометрии.')
    checks = reports['export_checks.json']
    if (sorted(Path(row['file']).name for row in checks)!=sorted(f.name for f in model_files)
        or not all(row['objects']>0 and row['tris']>0 and len(row['dimensions'])==3 for row in checks)):
        raise ValueError('Нужен результат повторного импорта каждого FBX.')
    if not (folder/'README.md').read_text(encoding='utf-8-sig').strip():
        raise ValueError('Не указано происхождение моделей.')
    preview = next(iter(folder.glob('*preview.png')),None)
    if not preview:raise ValueError('Нет PNG-превью дизайна.')
    if animation and not (folder/'animation.gif').is_file():raise ValueError('Нет GIF движения.')
    pack(folder,out/'SourceAssets.zip')
    files=[('preview.png',preview)]+[(name,folder/name) for name in reports]
    if animation:files.append(('animation.gif',folder/'animation.gif'))
    return files
