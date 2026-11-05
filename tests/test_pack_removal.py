import tempfile,unittest
from pathlib import Path
from test_packs import Packs,Library,dataset

class PackRemovalTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.lib=Library(Path(self.tmp.name)/'library.sqlite');self.lib.init();self.p=Packs(self.lib);self.pid=self.p.import_zip(dataset(),'测试库')['id']
 def tearDown(self):self.lib.db.close();self.tmp.cleanup()
 def test_remove_only_preserves_files_and_cleans_saved_project_selections(self):
  archive=self.p.original(self.pid)
  self.lib.projects().create(dict(id='history',title='项目',active_pack_ids=[self.pid],foundation_pack_ids=[]))
  self.p.remove(self.pid)
  self.assertTrue(archive.exists());self.assertEqual(self.lib.projects().get('history')['active_pack_ids'],[])
 def test_delete_removes_only_managed_pack_directory(self):
  folder=self.p.original(self.pid).parent;cache=folder/'tables';cache.mkdir();(cache/'temp.csv').write_text('x')
  unrelated=folder.parent/'keep.txt';unrelated.write_text('keep')
  result=self.p.remove(self.pid,True)
  self.assertFalse(folder.exists());self.assertTrue(unrelated.exists());self.assertFalse(result['original_retained'])
 def test_arbitrary_archive_directory_cannot_be_deleted(self):
  external=Path(self.tmp.name)/'external';external.mkdir();archive=external/'original.zip';archive.write_bytes(dataset())
  self.lib.db.execute('UPDATE packs SET archive_path=? WHERE id=?',(str(archive),self.pid));self.lib.db.commit()
  with self.assertRaises(ValueError):self.p.remove(self.pid,True)
  self.assertTrue(archive.exists());self.assertEqual(len(self.p.list()),1)
