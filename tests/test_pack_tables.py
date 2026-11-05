import hashlib,io,json,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from test_packs import Packs,Library

class PackTablesTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.lib=Library(Path(self.tmp.name)/'library.sqlite');self.lib.init();self.packs=Packs(self.lib)
 def tearDown(self):self.lib.db.close();self.tmp.cleanup()
 def bundle(self):
  b=io.BytesIO()
  with zipfile.ZipFile(b,'w') as z:
   z.writestr('manifest.json',json.dumps({'format_version':1}))
   z.writestr('references.json',json.dumps([{'id':'A','title':'A','page_url':'https://wiki.example.org/wiki/A','images':[]}]))
   z.writestr('资料/人物.csv','姓名,性格\n甲,热情'.encode('utf-8-sig'))
   z.writestr('bad.xlsm','not a supported quick-open table')
  return b.getvalue()
 def test_import_registers_home_and_table_open_keeps_original_bytes(self):
  pack=self.packs.import_zip(self.bundle(),'test.zip')
  self.assertEqual([t['path'] for t in pack['tables']],['资料/人物.csv'])
  sites=[s for s in self.lib.sources() if s['site_url']=='https://wiki.example.org/']
  self.assertEqual(len(sites),1);self.assertFalse(sites[0]['enabled'])
  raw,name=self.packs.table(pack['id'],'资料/人物.csv');self.assertEqual(name,'人物.csv')
  with patch('packs.os.startfile',create=True) as open_file:
   self.packs.open_table(pack['id'],'资料/人物.csv')
   self.assertEqual(Path(open_file.call_args.args[0]).read_bytes(),raw)
  for bad in ['../人物.csv','bad.xlsm','missing.csv']:
   with self.assertRaises(ValueError):self.packs.table(pack['id'],bad)
 def test_site_use_deduplicates_preserving_preferences(self):
  first=self.lib.record_site_use('https://wiki.example.org/wiki/A',work='A')
  self.lib.set_source(dict(first,enabled=False,group_name='收藏网站',text_priority=3,image_priority=None))
  again=self.lib.record_site_use('https://wiki.example.org/wiki/B',work='B')
  self.assertEqual(again['id'],first['id']);self.assertFalse(again['enabled']);self.assertEqual(again['group_name'],'收藏网站');self.assertIsNone(again['image_priority'])
  self.assertEqual(self.lib.db.execute('SELECT count(*) FROM site_usage').fetchone()[0],2)
  with self.assertRaises(ValueError):self.lib.record_site_use('https://127.0.0.1/private')
