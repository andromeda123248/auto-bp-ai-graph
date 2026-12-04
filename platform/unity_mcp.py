"""Install the editor-side bridge in a specific project and configure its development worker."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import tomllib

ROOT = Path(__file__).resolve().parent
PACKAGE = 'com.coplaydev.unity-mcp'
VERSION = '10.3.0'


def resume_project(work, project):
    """Keep saved editor work on a retry with the same upstream revisions."""
    from engine import connection
    revision = work['rev']
    if revision < 2:
        return
    with connection() as db:
        attempts = db.execute(
            'SELECT inputs,outcome FROM attempts WHERE run=? AND stage=? AND rev IN (?,?) ORDER BY rev',
            (work['run'], work['stage'], revision-1, revision)).fetchall()
    if len(attempts) != 2 or attempts[0]['outcome'] not in ('blocked', 'defect', 'done', 'review'):
        return
    if json.loads(attempts[0]['inputs']) != json.loads(attempts[1]['inputs']):
        return
    for item in work['previous']:
        if item['rev'] != revision-1 or item['name'] != 'executor.log':
            continue
        previous = Path(item['path']).parent/'out/UnityProject'
        if any((previous/'Assets').rglob('*.unity')):
            for folder in ('Assets', 'Packages', 'ProjectSettings'):
                shutil.copytree(previous/folder, project/folder, dirs_exist_ok=True)
            return


def prepare(project):
    from device_profiles import prepare as prepare_devices
    prepare_devices(project)
    manifest = project / 'Packages/manifest.json'
    data = json.loads(manifest.read_text(encoding='utf-8-sig'))
    # Editor package from the MCPForUnity subtree of the upstream v10.3.0 release.
    archive = 'unity-mcp-'+VERSION+'.tgz'
    shutil.copyfile(ROOT/archive, manifest.parent/archive)
    data['dependencies'][PACKAGE] = 'file:'+archive
    manifest.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    scripts = project / 'Assets/Editor'
    scripts.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT/'AutoBPDeveloperBridge.cs', scripts/'AutoBPDeveloperBridge.cs')


def worker_config():
    with (ROOT.parent/'.codex/config.toml').open('rb') as stream:
        config = tomllib.load(stream)['mcp_servers']['unityMCP']
    options = dict(config)
    options.update({'env.'+key:value for key,value in options.pop('env', {}).items()})
    args = [arg for key, value in options.items()
            for arg in ('-c', 'mcp_servers.unityMCP.'+key+'='+json.dumps(value))]
    for tool in ('set_active_instance', 'manage_scene', 'manage_script', 'create_script',
                 'apply_text_edits', 'script_apply_edits', 'validate_script', 'refresh_unity',
                 'manage_asset', 'manage_gameobject', 'manage_components', 'manage_editor',
                 'find_gameobjects', 'read_console', 'manage_material', 'manage_prefabs', 'manage_build',
                 'execute_menu_item'):
        args.extend(('-c', f'mcp_servers.unityMCP.tools.{tool}.approval_mode="approve"'))
    return args


def launch(project, unity):
    port = project/'Library/AutoBPDeveloperPort'
    process = subprocess.Popen([unity, '-batchmode', '-projectPath', str(project),
                                '-logFile', str(project.parent/'unity-developer.log')],
                               env={**os.environ, 'UNITY_MCP_ALLOW_BATCH': '1'})
    deadline = time.monotonic()+240
    while time.monotonic()<deadline:
        if port.exists() and port.read_text().strip().isdigit():
            return port.read_text().strip(), process
        if process.poll() is not None:
            break
        time.sleep(1)
    stop(project, process)
    raise RuntimeError('Unity MCP не подтвердил подключение проекта '+str(project)+'. См. unity-developer.log.')


def stop(project, process):
    if process.poll() is not None:
        return
    (project/'Library').mkdir(exist_ok=True)
    (project/'Library/AutoBPDeveloperFinished').touch()
    try:
        process.wait(timeout=20)
    except subprocess.TimeoutExpired:
        process.terminate()
        process.wait()
