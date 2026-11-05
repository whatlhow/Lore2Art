import tempfile,unittest,zipfile,io,json
from pathlib import Path
from unittest.mock import patch
from test_packs import Packs,Library,dataset

class PackStorageTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.lib=Library(Path(self.tmp.name)/'library.sqlite');self.lib.init();self.p=Packs(self.lib)
 def tearDown(self):self.lib.db.close();self.tmp.cleanup()
 def test_copy_updates_real_archive_and_preserves_original(self):
  row=self.p.import_zip(dataset(),'原库');pid=row['id'];old=self.p.original(pid)
  self.p.set_role(pid,'active',0)
  target=Path(self.tmp.name)/'new';r=self.p.set_storage(str(target))
  self.assertEqual(r['copied'],1);self.assertTrue(old.is_file());self.assertEqual(old.read_bytes(),self.p.original(pid).read_bytes())
  again=Packs(self.lib);self.assertEqual(again.root,target)
  self.assertEqual(again.reference_plan()['active_libraries'][0]['archive_path'],str((target/pid/'original.zip').resolve()))
  self.assertTrue(again.image(pid,'REF-a',0)[0].startswith(b'\x89PNG'))
  with patch('packs.os.startfile',create=True) as opener:
   again.open_directory(str(target));opener.assert_called_once_with(str(target.resolve()))
 def test_new_import_only_keeps_old_paths_and_duplicate_identity(self):
  row=self.p.import_zip(dataset(),'旧库');old=self.p.original(row['id'])
  target=Path(self.tmp.name)/'future';self.p.set_storage(str(target),False)
  self.assertEqual(self.p.original(row['id']),old);self.assertTrue(self.p.import_zip(dataset(),'重复')['duplicate'])
  b=io.BytesIO()
  with zipfile.ZipFile(b,'w') as z:z.writestr('notes.txt','another pack')
  new=self.p.import_zip(b.getvalue(),'新库')
  self.assertEqual(self.p.original(new['id']).parent.parent,target)
 def test_invalid_and_conflicting_target_does_not_change_current_path(self):
  row=self.p.import_zip(dataset(),'原库');old=self.p.root;target=Path(self.tmp.name)/'conflict';folder=target/row['id'];folder.mkdir(parents=True);(folder/'original.zip').write_bytes(b'other')
  with self.assertRaises(ValueError):self.p.set_storage(str(target))
  self.assertEqual(Packs(self.lib).root,old);self.assertEqual((folder/'original.zip').read_bytes(),b'other')
  with self.assertRaises(ValueError):self.p.set_storage('relative/path')
  with self.assertRaises(ValueError):self.p.open_directory(str(Path(self.tmp.name)/'missing'))
