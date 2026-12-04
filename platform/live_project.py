"""Refresh an open editor workspace from completed stages of the same run."""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

import engine
from production_tools import safe


def refresh(run, project):
    index = project / 'Library/live-project.json'
    state = json.loads(index.read_text()) if index.exists() else {'files': {}, 'seen': []}
    with engine.connection() as db:
        rows = db.execute("""SELECT f.* FROM files f JOIN jobs j
            ON f.run=j.run AND f.stage=j.stage AND f.rev=j.rev
            WHERE f.run=? AND j.status='done' AND
            (f.name IN ('UnityProject.zip','SourceAssets.zip') OR f.name LIKE '%.wav')
            ORDER BY f.id""", (run,)).fetchall()
    def publish(name, content):
        path = safe(project, name)
        digest = hashlib.sha256(content).hexdigest()
        if path.exists():
            old = hashlib.sha256(path.read_bytes()).hexdigest()
            if old != digest and old != state['files'].get(name):
                print('Keeping local edit:', name)
                return
        if not path.exists() or old != digest:
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_suffix(path.suffix + '.tmp')
            temp.write_bytes(content)
            temp.replace(path)
        state['files'][name] = digest
    for row in rows:
        stage, name = row['stage'], row['name']
        if row['id'] in state['seen'] or stage.endswith('_asset'):
            continue
        folder = 'Assets/Resources/Production/' + stage + '/'
        if name.endswith('.zip'):
            with zipfile.ZipFile(row['path']) as archive:
                for entry in archive.infolist():
                    n = entry.filename
                    if entry.is_dir():
                        continue
                    if name == 'UnityProject.zip':
                        if not n.startswith(('Assets/', 'Packages/', 'ProjectSettings/')):
                            continue
                        publish(n, archive.read(entry))
                    elif Path(n).suffix.lower() in ('.png','.fbx','.glb','.wav','.ogg','.mat','.anim','.controller','.prefab'):
                        publish(folder + n, archive.read(entry))
        else:
            publish(folder + name, Path(row['path']).read_bytes())
        state['seen'].append(row['id'])
        temp = index.with_suffix('.tmp')
        temp.write_text(json.dumps(state), encoding='utf-8')
        temp.replace(index)


if __name__ == '__main__':
    refresh(sys.argv[1], Path(sys.argv[2]).resolve())
