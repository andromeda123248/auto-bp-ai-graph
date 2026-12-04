"""Open a registered Unity project artifact in an interactive, revision-specific workspace."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

import engine
from production_tools import safe
from workers import editor


def register():
    import winreg
    base = r'Software\Classes\auto-bp-unity'
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base) as key:
        winreg.SetValueEx(key, '', 0, winreg.REG_SZ, 'URL:Auto BP Unity')
        winreg.SetValueEx(key, 'URL Protocol', 0, winreg.REG_SZ, '')
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r'\shell\open\command') as key:
        python = Path(sys.executable).with_name('pythonw.exe')
        winreg.SetValueEx(key, '', 0, winreg.REG_SZ, f'"{python}" "{Path(__file__).resolve()}" "%1"')


def open_project(uri):
    match = re.fullmatch(r'auto-bp-unity://project/([0-9a-f]{32})/([0-9]+)', uri)
    if not match:
        raise ValueError('Некорректная ссылка на проект Unity.')
    run, artifact = match.groups()
    with engine.connection() as db:
        row = db.execute("SELECT * FROM files WHERE run=? AND id=? AND name='UnityProject.zip'",
                         (run, artifact)).fetchone()
    if not row:
        raise ValueError('Версия проекта отсутствует в реестре.')
    archive = Path(row['path']).resolve()
    if not archive.is_relative_to(engine.FILES / run):
        raise ValueError('Некорректный путь к архиву.')
    parent = engine.ROOT.parent / 'UnityLive' / run
    parent.mkdir(parents=True, exist_ok=True)
    project = parent / f"{row['stage']}-v{row['rev']}-{artifact}"
    if not project.exists():
        with tempfile.TemporaryDirectory(dir=parent) as tmp:
            staging = Path(tmp) / 'project'
            with archive.open('rb') as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != row['sha']:
                    raise ValueError('Контрольная сумма проекта изменилась.')
                with zipfile.ZipFile(stream) as package:
                    for entry in package.infolist():
                        if entry.is_dir() or not entry.filename.startswith(('Assets/', 'ProjectSettings/', 'Packages/')):
                            continue
                        path = safe(staging, entry.filename)
                        path.parent.mkdir(parents=True, exist_ok=True)
                        with package.open(entry) as src, path.open('wb') as dest:
                            shutil.copyfileobj(src, dest)
            manifest = staging / 'Packages/manifest.json'
            if manifest.exists():
                packages = json.loads(manifest.read_text(encoding='utf-8-sig'))
                if packages.get('dependencies', {}).pop('com.unity.modules.inputlegacy', None):
                    manifest.write_text(json.dumps(packages, indent=2), encoding='utf-8')
            from unity_mcp import prepare
            prepare(staging)
            scripts = staging / 'Assets/Editor'
            scripts.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(engine.ROOT / 'AutoBPPrototypePreview.cs', scripts / 'AutoBPPrototypePreview.cs')
            try:
                staging.rename(project)
            except FileExistsError:
                pass
    version = re.search(r'^m_EditorVersion:\s*(\S+)', (project/'ProjectSettings/ProjectVersion.txt').read_text(), re.M)[1]
    from device_profiles import prepare as prepare_devices
    prepare_devices(project)
    installed = editor()
    if not installed:
        raise ValueError('Редактор Unity не найден.')
    executable = installed.parents[2] / version / 'Editor/Unity.exe'
    if not executable.is_file():
        raise ValueError(f'Требуется Unity {version}.')
    instance = project/'Library/EditorInstance.json'
    if instance.exists():
        pid = int(json.loads(instance.read_text(encoding='utf-8-sig'))['process_id'])
        import ctypes.wintypes as wt
        windows = []
        @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        def collect(hwnd, unused):
            owner = wt.DWORD()
            ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value == pid and ctypes.windll.user32.IsWindowVisible(hwnd):
                windows.append(hwnd)
            return True
        ctypes.windll.user32.EnumWindows(collect, 0)
        if windows:
            (project/'Library/auto-bp-play-request').touch()
            ctypes.windll.user32.ShowWindow(windows[0], 9)
            ctypes.windll.user32.SetForegroundWindow(windows[0])
            return
    (project/'Library').mkdir(exist_ok=True)
    (project/'Library/auto-bp-play-request').touch()
    subprocess.Popen([str(executable), '-projectPath', str(project)])


if __name__ == '__main__':
    if sys.argv[1:] == ['--register']:
        register()
    else:
        try:
            open_project(sys.argv[1])
        except Exception as exc:
            if Path(sys.executable).stem.lower() != 'pythonw':
                raise
            ctypes.windll.user32.MessageBoxW(None, str(exc), 'Auto BP · Unity', 16)
