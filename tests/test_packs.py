import base64
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from test_import_xlsx import SCRIPTS
from lore import Library
from packs import Packs

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/l9sAAAAASUVORK5CYII=')


def dataset(prefix='', image_path='images/a.png', sha=None):
    s = io.BytesIO()
    with zipfile.ZipFile(s, 'w') as z:
        z.writestr(prefix + 'manifest.json', json.dumps({'format_version': 1}))
        z.writestr(prefix + 'references.json', json.dumps([{'id': 'REF-a', 'title': '角色A',
                     'source_id': 'my-source', 'text': '不统一作品字段', 'raw_fields': {'岗位': '杀手'},
                     'images': [{'package_path': image_path, 'sha256': sha or hashlib.sha256(PNG).hexdigest()}]}]))
        z.writestr(prefix + 'images/a.png', PNG)
    return s.getvalue()


class PackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = Library(Path(self.tmp.name) / 'library.sqlite')
        self.packs = Packs(self.lib)

    def tearDown(self):
        self.lib.db.close()
        self.tmp.cleanup()

    def test_zip_nested_index_and_images_preserve_custom_fields(self):
        result = self.packs.import_zip(dataset('我的作品/'), '参考包.zip')
        self.assertEqual(result['status'], 'indexed')
        self.assertEqual(result['record_count'], 1)
        self.assertEqual(result['references'][0]['raw_fields']['岗位'], '杀手')
        self.assertEqual(self.packs.image(result['id'], 'REF-a', 0)[0], PNG)
        self.assertEqual(self.lib.records('ref'), [])  # no silent overwrite/merge

    def test_duplicate_preserves_tags_and_export_reimports_tags(self):
        data = dataset()
        result = self.packs.import_zip(data, '原包')
        self.packs.update(result['id'], '自定义名称', ['JOJO', '角色', 'JOJO'])
        duplicate = self.packs.import_zip(data, '另一个文件名')
        self.assertTrue(duplicate['duplicate'])
        self.assertEqual(duplicate['name'], '自定义名称')
        self.assertEqual(duplicate['tags'], ['JOJO', '角色'])
        copied = self.packs.import_zip(self.packs.export(result['id']), '导出.zip')
        self.assertEqual(copied['name'], '自定义名称')
        self.assertEqual(copied['tags'], ['JOJO', '角色'])

    def test_folder_import_works_with_unknown_legacy_layout_and_deduplicates(self):
        files = [{'path': '旧作品/角色.png', 'data': base64.b64encode(PNG).decode()},
                 {'path': '旧作品/说明.txt', 'data': base64.b64encode(b'notes').decode()}]
        result = self.packs.import_folder(files, '旧资料')
        self.assertEqual(result['status'], 'raw')
        self.assertEqual(result['image_count'], 1)
        again = self.packs.import_folder(list(reversed(files)), '旧资料')
        self.assertTrue(again['duplicate'])
        original = self.packs.original(result['id'])
        self.packs.remove(result['id'])
        self.assertTrue(original.exists())
        self.assertEqual(self.packs.list(), [])

    def test_bad_paths_and_image_hashes_are_rejected(self):
        bad = io.BytesIO()
        with zipfile.ZipFile(bad, 'w') as z:
            z.writestr('../outside', b'invalid')
        with self.assertRaises(ValueError):
            self.packs.import_zip(bad.getvalue(), 'invalid')
        with self.assertRaisesRegex(ValueError, '哈希'):
            self.packs.import_zip(dataset(sha='wrong'), 'invalid-hash')
        with self.assertRaises(ValueError):
            self.packs.import_zip(dataset(image_path='../outside.png'), 'invalid-index')
        self.assertEqual(self.packs.list(), [])
