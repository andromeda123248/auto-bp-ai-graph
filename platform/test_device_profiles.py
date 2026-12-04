import json
from pathlib import Path
import tempfile
import unittest

from device_profiles import prepare, ROOT, PACKAGE


class DeviceProfiles(unittest.TestCase):
    def test_install_is_repeatable_and_preserves_project(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            manifest = project/'Packages/manifest.json'
            manifest.parent.mkdir()
            manifest.write_text(json.dumps({'dependencies': {'com.example.test': '2.0.0'},
                                           'scopedRegistries': [{'name': 'example'}]}))
            names = prepare(project)
            before = {p.relative_to(project): p.read_bytes() for p in project.rglob('*') if p.is_file()}
            prepare(project)
            self.assertEqual(before, {p.relative_to(project): p.read_bytes() for p in project.rglob('*') if p.is_file()})
            data = json.loads(manifest.read_text())
            self.assertEqual(data['dependencies']['com.example.test'], '2.0.0')
            self.assertEqual(data['scopedRegistries'], [{'name': 'example'}])
            self.assertIn('iPhone 18 Pro Max', names)
            self.assertEqual(len(list(project.rglob('*.device'))), len(names))
            data['dependencies'][PACKAGE] = '2.0.0'
            manifest.write_text(json.dumps(data))
            prepare(project)
            self.assertEqual(json.loads(manifest.read_text())['dependencies'][PACKAGE], '2.0.0')
            for path in project.rglob('*.device'):
                screen = json.loads(path.read_text())['screens'][0]
                self.assertEqual(len(screen['orientations']), 4)
                for orientation in screen['orientations']:
                    w, h = screen['width'], screen['height']
                    if orientation['orientation'] in (3, 4): w, h = h, w
                    r = orientation['safeArea']
                    self.assertTrue(0 <= r['x'] < r['x']+r['width'] <= w)
                    self.assertTrue(0 <= r['y'] < r['y']+r['height'] <= h)


if __name__ == '__main__':
    unittest.main()
