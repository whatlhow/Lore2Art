import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/lore2art/scripts/lore.py'
spec = importlib.util.spec_from_file_location('lore', SCRIPT)
lore = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lore)


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = lore.Library(Path(self.tmp.name) / 'db.sqlite')
        self.lib.init()
        self.ref = self.lib.save('ref', {'id': 'REF-demo', 'source_id': 'manual',
                                        'title': '白熊副船长', 'text': '沉稳可靠', 'images': []})

    def tearDown(self):
        self.lib.db.close()
        self.tmp.cleanup()

    def recipe(self, **overrides):
        return dict(id='BATCH-one', references=[{'ref_id': 'REF-demo', 'version': 1}],
                    characters=[{'id': 'CHAR-one', 'brief': '沉稳的副船长'}], **overrides)

    def test_repeat_import_and_history(self):
        self.assertEqual(self.lib.save('ref', self.ref)['version'], 1)
        changed = dict(self.ref, text='新的人工校订')
        self.assertEqual(self.lib.save('ref', changed)['version'], 2)
        self.assertEqual(self.lib.get('ref', 'REF-demo', 1)['text'], '沉稳可靠')
        self.assertEqual(len(self.lib.records('ref')), 1)
        self.assertEqual(len(self.lib.records('ref', '白熊')), 1)

    def test_source_state_survives_init(self):
        self.lib.set_source(dict(self.lib.source('manual'), enabled=False))
        self.lib.init()
        self.assertFalse(self.lib.source('manual', False)['enabled'])
        with self.assertRaises(ValueError):
            self.lib.save('recipe', self.recipe())
        self.assertEqual(self.lib.records('recipe'), [])

    def test_deleted_source_preserves_history_but_blocks_recipe(self):
        self.lib.delete_source('manual')
        self.assertEqual(self.lib.get('ref', 'REF-demo', 1)['title'], '白熊副船长')
        with self.assertRaises(ValueError):
            self.lib.save('recipe', self.recipe())

    def test_pinned_versions_and_weights(self):
        self.lib.save('style', {'id': 'STY-a', 'name': '用户定义风格',
                               'definition': {'palette': '白银'},
                               'members': [{'ref_id': 'REF-demo', 'version': 1}]})
        valid = [{'style_id': 'STY-a', 'version': 1, 'weight': 1.0}]
        self.assertEqual(self.lib.save('recipe', self.recipe(style_mix=valid))['version'], 1)
        for weight in (-0.1, 0.5, float('nan'), float('inf')):
            with self.subTest(weight=weight), self.assertRaises(ValueError):
                self.lib.save('recipe', self.recipe(style_mix=[dict(valid[0], weight=weight)]))
        with self.assertRaises(ValueError):
            self.lib.save('recipe', dict(self.recipe(), references=[{'ref_id': 'REF-demo', 'version': 99}]))

    def test_style_cannot_reintroduce_disabled_source(self):
        self.lib.save('style', {'id': 'STY-old', 'name': '旧风格', 'definition': '测试',
                               'members': [{'ref_id': 'REF-demo', 'version': 1}]})
        self.lib.set_source({'id': 'other', 'name': '其他源', 'kind': 'manual', 'enabled': True})
        self.lib.save('ref', {'id': 'REF-other', 'source_id': 'other', 'title': '测试', 'text': ''})
        self.lib.set_source(dict(self.lib.source('manual'), enabled=False))
        with self.assertRaises(ValueError):
            self.lib.save('recipe', dict(self.recipe(), references=[{'ref_id': 'REF-other', 'version': 1}],
                                        style_mix=[{'style_id': 'STY-old', 'version': 1, 'weight': 1}]))

    def test_mediawiki_keeps_image_page_relationship(self):
        self.lib.set_source(dict(self.lib.source('wikipedia-zh', False), enabled=True))
        pages = {'query': {'pages': [{'pageid': 123, 'title': '示例角色', 'extract': '角色正文',
                                    'fullurl': 'https://example.org/wiki/Character',
                                    'revisions': [{'revid': 456}], 'images': [{'title': 'File:Portrait.png'}]}]}}
        imageinfo = {'query': {'pages': [{'title': 'File:Portrait.png', 'imageinfo': [
            {'url': 'https://example.org/portrait.png', 'descriptionurl': 'https://example.org/wiki/File:Portrait.png',
             'extmetadata': {'LicenseShortName': {'value': 'CC BY-SA'}}}]}]}}
        with patch.object(self.lib, 'api', side_effect=[pages, imageinfo]), patch.object(lore.time, 'sleep'):
            result = self.lib.ingest('wikipedia-zh', '示例角色')
        self.assertEqual(result['revision'], 456)
        self.assertFalse(result['images'][0]['verified'])
        self.assertEqual(result['images'][0]['license'], 'CC BY-SA')
        self.assertEqual(result['images'][0]['role'], 'page-associated-unverified')

    def test_download_preserves_bytes_and_hash(self):
        ref = self.lib.save('ref', dict(self.ref, images=[{'url': 'https://example.org/test.png'}]))
        data = b'\x89PNG\r\n\x1a\nfixture'
        with patch.object(lore, 'fetch', return_value=data), patch.object(lore.time, 'sleep'):
            output = self.lib.download(ref['id'])
        image = output['images'][0]
        self.assertEqual(Path(image['path']).read_bytes(), data)
        self.assertEqual(image['sha256'], lore.hashlib.sha256(data).hexdigest())

    def test_invalid_source(self):
        with self.assertRaises(ValueError):
            self.lib.set_source({'id': 'bad', 'name': 'Bad', 'kind': 'mediawiki', 'endpoint': '', 'enabled': True})
        with self.assertRaises(ValueError):
            lore.public_url('http://127.0.0.1/private')


if __name__ == '__main__':
    unittest.main()
