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
        self.lib.set_websites_enabled([s['id'] for s in self.lib.sources() if s['group_name']=='内置示例'], False)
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

    def test_purpose_priorities_persist_and_do_not_reset_on_toggle(self):
        self.lib.set_source(dict(self.lib.source('manual'),text_priority=2,image_priority=None))
        self.lib.set_source(dict(id='art',name='图片源',kind='manual',enabled=True,text_priority=5,image_priority=1))
        self.assertEqual([s['id'] for s in self.lib.source_plan('text')],['manual','art'])
        self.assertEqual([s['id'] for s in self.lib.source_plan('image')],['art'])
        self.lib.set_source(dict(id='manual',name='人工资料',kind='manual',enabled=False))
        self.lib.init()
        self.assertIsNone(self.lib.source('manual',False)['image_priority'])
        self.assertEqual([s['id'] for s in self.lib.source_plan('text')],['art'])
        for value in (0,1000,True,1.5):
            with self.subTest(value=value),self.assertRaises(ValueError):
                self.lib.set_source(dict(self.lib.source('art'),text_priority=value))

    def test_existing_five_column_source_database_migrates_without_reset(self):
        import sqlite3
        path=Path(self.tmp.name)/'old.sqlite'
        db=sqlite3.connect(path)
        db.execute('CREATE TABLE sources(id TEXT PRIMARY KEY,name TEXT,kind TEXT,endpoint TEXT,enabled INTEGER)')
        db.execute("INSERT INTO sources VALUES('owned','旧资料','manual','',0)")
        db.commit();db.close()
        upgraded=lore.Library(path)
        try:
            row=upgraded.source('owned',False)
            self.assertEqual(row['name'],'旧资料')
            self.assertFalse(row['enabled'])
            self.assertEqual(row['text_priority'],100)
        finally:upgraded.db.close()

    def test_source_drag_order_is_persistent_and_purpose_specific(self):
        for sid in ('a','b','c'):
            self.lib.set_source(dict(id=sid,name=sid,kind='manual',enabled=True,text_priority=20,image_priority=70))
        self.lib.set_source(dict(self.lib.source('manual'),text_priority=None))
        self.lib.reorder_source('text','c','a')
        self.assertEqual([s['id'] for s in self.lib.source_plan('text')],['c','a','b'])
        self.lib.reorder_source('text','b',action='top')
        self.assertEqual([s['id'] for s in self.lib.source_plan('text')],['b','c','a'])
        self.assertEqual(self.lib.source('a')['image_priority'],70)
        self.assertIsNone(self.lib.source('manual')['text_priority'])
        before=self.lib.sources()
        with self.assertRaises(ValueError):self.lib.reorder_source('text','c','missing')
        self.assertEqual(self.lib.sources(),before)

    def test_user_source_provenance_and_reviews_survive_edits(self):
        self.lib.set_source(dict(self.lib.source('manual'),user_provided=True,provided_url='https://example.org/characters',notes='保留签名'))
        for n in range(2):self.lib.save_source_review('manual',dict(page_url='https://example.org/a',findings={'field_mapping':{'年龄':'age'},'pass':n}))
        self.lib.set_source(dict(id='manual',name='改名',kind='manual',enabled=True))
        self.assertTrue(self.lib.source('manual')['user_provided'])
        self.assertEqual(self.lib.source('manual')['notes'],'保留签名')
        self.assertEqual([r['version'] for r in self.lib.source_reviews('manual')],[2,1])


if __name__ == '__main__':
    unittest.main()
