"""Install the pinned Unity device library and sourced current iPhone layout profiles."""
import hashlib
import json
from pathlib import Path
import uuid

ROOT = Path(__file__).resolve().parent / 'device_profiles'
ARCHIVE = 'device-simulator-devices-1.0.1.tgz'
SHA256 = '0c67bc0c4ea3ed2a72e7e046112262c9695d578d98757a10e0f8f55ef3723af8'
PACKAGE = 'com.unity.device-simulator.devices'


def write_changed(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_bytes() != content:
        path.write_bytes(content)


def profile(device):
    w, h = device['width'], device['height']
    # Deliberately conservative layout margins, not claims about measured iOS insets.
    top, bottom, landscape_bottom = 192, 102, 63
    rects = [(0, bottom, w, h-top-bottom), (0, top, w, h-top-bottom),
             (top, landscape_bottom, h-2*top, w-landscape_bottom),
             (top, landscape_bottom, h-2*top, w-landscape_bottom)]
    return {'friendlyName': 'Apple '+device['name']+' (Auto BP layout; estimated safe area)',
            'version': 1,
            'screens': [{'width': w, 'height': h, 'dpi': device['dpi'],
                         'orientations': [dict(orientation=i, safeArea=dict(zip(
                             ('x', 'y', 'width', 'height'), rect)), cutouts=[])
                             for i, rect in enumerate(rects, 1)],
                         'presentation': {'name': device['name'], 'cornerRadius': 0}}],
            'systemInfo': {'operatingSystem': 'iOS', 'deviceType': 1}}


def prepare(project):
    project = Path(project)
    archive = (ROOT / ARCHIVE).read_bytes()
    if hashlib.sha256(archive).hexdigest() != SHA256:
        raise ValueError('Device Simulator package checksum mismatch')
    manifest = project / 'Packages/manifest.json'
    data = json.loads(manifest.read_text(encoding='utf-8-sig'))
    dependencies = data.setdefault('dependencies', {})
    # Preserve a deliberately selected newer/external package version.
    if PACKAGE not in dependencies or dependencies[PACKAGE] == 'file:'+ARCHIVE:
        write_changed(manifest.parent / ARCHIVE, archive)
        dependencies[PACKAGE] = 'file:'+ARCHIVE
        write_changed(manifest, json.dumps(data, ensure_ascii=False, indent=2).encode('utf-8'))
    target = project / 'Assets/Editor/AutoBPDeviceProfiles'
    catalog = json.loads((ROOT / 'catalog.json').read_text(encoding='utf-8'))
    for device in catalog['devices']:
        name = device['name']+'.device'
        write_changed(target / name, json.dumps(profile(device), indent=2).encode('utf-8'))
        meta = target / (name+'.meta')
        if not meta.exists():
            guid = uuid.uuid5(uuid.NAMESPACE_URL, 'auto-bp/device-profiles/'+name).hex
            write_changed(meta, ('fileFormatVersion: 2\nguid: '+guid+'\n').encode())
    write_changed(target / 'catalog.json', (ROOT / 'catalog.json').read_bytes())
    write_changed(target / 'README.md', (ROOT / 'README.md').read_bytes())
    # Stable GUIDs also for documentation/folder shared by independently built levels.
    for path in (target, target/'catalog.json', target/'README.md'):
        meta = Path(str(path)+'.meta')
        if not meta.exists():
            guid = uuid.uuid5(uuid.NAMESPACE_URL, 'auto-bp/device-profiles/'+path.name).hex
            extra = 'folderAsset: yes\n' if path == target else ''
            write_changed(meta, ('fileFormatVersion: 2\nguid: '+guid+'\n'+extra).encode())
    return [device['name'] for device in catalog['devices']]


if __name__ == '__main__':
    import sys
    print(json.dumps(prepare(Path(sys.argv[1])), ensure_ascii=False))
