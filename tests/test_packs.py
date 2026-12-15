import base64
import hashlib
import io
import json
import sqlite3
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

    def test_replace_pack_preserves_identity_and_rejects_broken_update(self):
        original = self.packs.import_zip(dataset(), '原包.zip')
        pid = original['id']
        self.packs.update(pid, '自定义名称', ['名录待核验'])
        self.packs.set_favorite(pid, True)
        updated = self.packs.import_zip(dataset('更新/'), '更新.zip', pid)
        self.assertEqual(len(self.packs.list()), 1)
        self.assertEqual((updated['id'], updated['name'], updated['original_name']),
                         (pid, '自定义名称', '原包.zip'))
        self.assertTrue(updated['favorite'])
        self.assertEqual(updated['tags'].count('名录待核'), 1)
        self.assertEqual(updated['prefix'], '更新/')
        with self.assertRaises(ValueError):
            self.packs.import_zip(dataset(sha='bad'), '损坏.zip', pid)
        self.assertEqual(self.packs.info(pid)['prefix'], '更新/')
        self.assertEqual(self.packs.image(pid, 'REF-a', 0)[0], PNG)

    def test_duplicate_preserves_tags_and_export_reimports_tags(self):
        data = dataset()
        result = self.packs.import_zip(data, '原包')
        self.packs.update(result['id'], '自定义名称', ['JOJO', '角色', 'JOJO'])
        duplicate = self.packs.import_zip(data, '另一个文件名')
        self.assertTrue(duplicate['duplicate'])
        self.assertEqual(duplicate['name'], '自定义名称')
        self.assertEqual(duplicate['tags'], ['角色库', '名录待核', '无透明图', 'JOJO'])
        copied = self.packs.import_zip(self.packs.export(result['id']), '导出.zip')
        self.assertEqual(copied['name'], '自定义名称')
        self.assertEqual(copied['tags'], ['角色库', '名录待核', '无透明图', 'JOJO'])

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

    def test_favorites_and_foundations_persist_independently_and_reject_stale_changes(self):
        first = self.packs.import_zip(dataset('first/'), '第一库')['id']
        second = self.packs.import_zip(dataset('second/'), '第二库')['id']
        self.packs.set_favorite(first, True)
        self.assertEqual(self.packs.reference_plan()['foundation_pack_ids'], [])
        plan = self.packs.set_foundations([second,first], 0)
        self.assertEqual(plan['revision'], 1)
        self.assertEqual(plan['foundation_pack_ids'], [second,first])
        self.assertTrue(Path(plan['foundation_libraries'][0]['archive_path']).is_file())
        self.assertEqual(self.packs.set_foundations([second,first],1)['revision'], 1)
        with self.assertRaisesRegex(ValueError, '其他窗口'):
            self.packs.set_foundations([],0)
        for ids in ([first,first], ['PACK-missing'], 'not-a-list'):
            with self.assertRaises(ValueError):
                self.packs.set_foundations(ids,1)
        with self.assertRaises(ValueError):
            self.packs.set_favorite(first,'false')
        self.lib.db.close()
        self.lib = Library(Path(self.tmp.name) / 'library.sqlite')
        self.packs = Packs(self.lib)
        self.assertTrue(self.packs.info(first)['favorite'])
        self.assertFalse(self.packs.info(second)['favorite'])
        self.assertEqual(self.packs.reference_plan()['foundation_pack_ids'], [second,first])
        self.packs.set_favorite(first,False)
        self.assertEqual(self.packs.reference_plan()['revision'],1)

    def test_removing_active_foundation_updates_plan_and_retains_original(self):
        pid = self.packs.import_zip(dataset(), '基础库')['id']
        self.packs.set_foundations([pid],0)
        original = self.packs.original(pid)
        self.packs.remove(pid)
        self.assertEqual(self.packs.reference_plan()['foundation_pack_ids'],[])
        self.assertEqual(self.packs.reference_plan()['revision'],2)
        self.assertTrue(original.exists())

    def test_move_current_library_to_foundation_is_exclusive_and_persistent(self):
        first=self.packs.import_zip(dataset('a/'),'主库')['id']
        second=self.packs.import_zip(dataset('b/'),'已有基础库')['id']
        self.packs.set_selection([first],[second],0)
        plan=self.packs.set_role(first,'foundation',1)
        self.assertEqual(plan['active_pack_ids'],[])
        self.assertEqual(plan['foundation_pack_ids'],[second,first])
        self.assertEqual(plan['revision'],2)
        with self.assertRaisesRegex(ValueError,'其他窗口'):
            self.packs.set_role(first,'active',1)
        self.assertEqual(self.packs.reference_plan()['foundation_pack_ids'],[second,first])
        self.assertEqual(Packs(self.lib).reference_plan()['active_pack_ids'],[])

    def test_role_selection_cannot_overlap_and_removal_cleans_current_pool(self):
        pid=self.packs.import_zip(dataset(),'主库')['id']
        with self.assertRaisesRegex(ValueError,'同时'):
            self.packs.set_selection([pid],[pid],0)
        self.packs.set_role(pid,'active',0)
        self.packs.remove(pid)
        self.assertEqual(self.packs.reference_plan()['active_pack_ids'],[])

    def test_old_pack_catalog_migration_preserves_names_tags_and_originals(self):
        path=Path(self.tmp.name)/'old.sqlite'
        db=sqlite3.connect(path)
        db.execute('CREATE TABLE packs(id TEXT PRIMARY KEY,name TEXT,tags TEXT,summary TEXT,index_json TEXT)')
        db.execute('INSERT INTO packs VALUES(?,?,?,?,?)',('PACK-old','旧名称','["旧标签"]','{}','[]'))
        db.commit();db.close()
        old=Library(path)
        try:
            packs=Packs(old)
            self.assertEqual(packs.info('PACK-old')['tags'],['旧标签'])
            self.assertFalse(packs.info('PACK-old')['favorite'])
            self.assertEqual(packs.reference_plan()['foundation_pack_ids'],[])
            imported=packs.import_zip(dataset(),'新库')
            self.assertFalse(imported['favorite'])
        finally:
            old.db.close()
