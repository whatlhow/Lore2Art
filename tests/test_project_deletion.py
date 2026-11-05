import json
from pathlib import Path
import sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/lore2art/scripts'))
from lore import Library
from packs import Packs

class ProjectDeletionTests(unittest.TestCase):
 def test_delete_active_project_purges_records_and_files_keeps_shared_data(self):
  with tempfile.TemporaryDirectory() as tmp:
   lib=Library(Path(tmp)/'library.sqlite');lib.init();projects=lib.projects();packs=Packs(lib)
   projects.create(dict(id='remove-me',title='remove',source_ids=[]));projects.activate('remove-me')
   projects.create(dict(id='keep-me',title='keep',source_ids=[]))
   folder=projects.root/'remove-me';(folder/'private.txt').write_text('private')
   outside=Path(tmp)/'source.png';outside.write_bytes(b'original')
   lib.db.execute("INSERT INTO records(kind,id,version,hash,body) VALUES('recipe','recipe-remove',1,'fixture',?)",(json.dumps(dict(project_id='remove-me')),));lib.db.commit()
   sites=len(lib.sources());projects.delete('remove-me')
   self.assertFalse(folder.exists());self.assertTrue(outside.exists());self.assertEqual(projects.get('keep-me')['title'],'keep')
   self.assertIsNone(projects.active());self.assertEqual(packs.reference_plan()['active_pack_ids'],[])
   self.assertEqual(lib.db.execute("SELECT count(*) FROM records WHERE id='recipe-remove'").fetchone()[0],0)
   self.assertEqual(len(lib.sources()),sites)
   with self.assertRaises(ValueError):projects.delete('../outside')
   lib.db.close()

 def test_delete_other_project_preserves_current_selection_and_context(self):
  with tempfile.TemporaryDirectory() as tmp:
   lib=Library(Path(tmp)/'library.sqlite');lib.init();p=lib.projects();packs=Packs(lib)
   for pid in ['active','other']:p.create(dict(id=pid,title=pid,source_ids=[]))
   p.activate('active');before=packs.reference_plan();p.delete('other')
   self.assertEqual(p.active()['id'],'active');self.assertEqual(packs.reference_plan()['revision'],before['revision']);lib.db.close()

class BuiltinSitesTests(unittest.TestCase):
 def test_builtin_examples_idempotent_and_deduplicated(self):
  with tempfile.TemporaryDirectory() as tmp:
   lib=Library(Path(tmp)/'library.sqlite');lib.init()
   sites=[s for s in lib.sources() if s['scope']=='site'];self.assertEqual(len(sites),5);self.assertFalse(any(s['enabled'] for s in sites))
   source=next(s for s in sites if s['name']=='萌娘百科');lib.set_source(dict(source,enabled=True,group_name='收藏源',text_priority=2))
   lib.ensure_builtin_sites();lib.record_site_use('https://mobile.moegirl.org.cn/电影作品',work='电影');lib.record_site_use('https://zh.moegirl.org.cn/传统非遗',work='传统非遗')
   self.assertEqual(len([s for s in lib.sources() if s['scope']=='site']),5)
   preserved=lib.source(source['id'],active=False);self.assertTrue(preserved['enabled']);self.assertEqual(preserved['group_name'],'收藏源');self.assertEqual(preserved['text_priority'],2)
   a=lib.record_site_use('https://art.example.org/film');b=lib.record_site_use('https://art.example.org/craft');self.assertEqual(a['id'],b['id']);lib.db.close()
