import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from test_import_xlsx import SCRIPTS
from lore import Library
from export_pack import export_pack


class ExportTests(unittest.TestCase):
    def test_export_is_portable_and_excludes_other_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = Library(Path(tmp) / 'data/library.sqlite')
            try:
                lib.init()
                lib.set_source({'id': 'other', 'name': '其他项目', 'kind': 'manual', 'enabled': True})
                root = lib.path.parent / 'images'
                root.mkdir()
                data = b'\x89PNG\r\n\x1a\nfixture'
                (root / 'ref.png').write_bytes(data)
                lib.save('ref', {'id': 'REF-one', 'title': '=inert-csv', 'text': '属性', 'source_id': 'manual',
                                 'images': [{'local_path': 'images/ref.png', 'sha256': hashlib.sha256(data).hexdigest()}]})
                lib.save('ref', {'id': 'REF-other', 'title': '不应混入', 'text': '', 'source_id': 'other'})
                output = Path(tmp) / 'pack.zip'
                manifest = export_pack(lib, output, ['manual'])
                self.assertEqual(manifest['status'], 'complete-for-selected-records')
                self.assertEqual(manifest['records'], 1)
                with zipfile.ZipFile(output) as z:
                    refs = json.loads(z.read('references.json'))
                    self.assertNotIn('local_path', refs[0]['images'][0])
                    self.assertEqual(z.read(refs[0]['images'][0]['package_path']), data)
                    self.assertIn("'=inert-csv", z.read('references.csv').decode())
                self.assertIn('local_path', lib.get('ref', 'REF-one')['images'][0])
                with self.assertRaises(ValueError):
                    export_pack(lib, output, ['manual'])
            finally:
                lib.db.close()

    def test_missing_images_are_reported_as_partial(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = Library(Path(tmp) / 'library.sqlite')
            try:
                lib.init()
                lib.save('ref', {'id': 'REF-missing', 'title': 'Missing', 'text': '', 'source_id': 'manual',
                                 'images': [{'url': 'https://example.org/not-downloaded.png'}]})
                result = export_pack(lib, Path(tmp) / 'partial.zip', ['manual'])
                self.assertEqual(result['status'], 'partial')
                self.assertEqual(len(result['missing_or_invalid_images']), 1)
            finally:
                lib.db.close()
