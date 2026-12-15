import json
from pathlib import Path
import tempfile
import unittest
from test_packs import dataset
from lore import Library
from packs import Packs


class ArtistTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.lib=Library(Path(self.tmp.name)/'library.sqlite')
        self.packs=Packs(self.lib)
        self.artist={'id':'hidari','name':'左','romanized':'Hidari','aliases':['左','Hidari'],
                     'source_url':'https://www.ndw.jp/post-1632/'}

    def tearDown(self):
        self.lib.db.close();self.tmp.cleanup()

    def test_name_aliases_share_one_record_across_multiple_packs(self):
        a=self.packs.import_zip(dataset('a/'),'甲库')['id']
        b=self.packs.import_zip(dataset('b/'),'乙库')['id']
        self.packs.artists.link(a,self.artist)
        self.packs.artists.link(b,{'id':'another-spelling','name':'HIDARI','aliases':['左']})
        self.assertEqual(self.lib.db.execute('SELECT count(*) FROM artists').fetchone()[0],1)
        self.assertEqual(self.packs.info(a)['artists'][0]['id'],self.packs.info(b)['artists'][0]['id'])
        self.packs.update(a,'甲库',['左','Hidari','画师：左','角色','角色'])
        tags=self.packs.info(a)['tags']
        self.assertEqual(tags,['角色库','名录待核','无透明图','画师：左（Hidari）'])
        self.packs.remove(a)
        self.assertEqual(len(self.packs.info(b)['artists']),1)

    def test_export_import_preserves_credit_scope_and_deduplicates(self):
        pid=self.packs.import_zip(dataset(),'作品库')['id']
        self.packs.artists.link(pid,self.artist,'角色设计','只标主画风，不给未知图片补署名')
        data=self.packs.export(pid)
        copied=self.packs.import_zip(data,'复制库')
        self.assertEqual(copied['artists'][0]['scope'],'只标主画风，不给未知图片补署名')
        self.assertEqual(copied['tags'].count('画师：左（Hidari）'),1)
        self.assertEqual(self.lib.db.execute('SELECT count(*) FROM artists').fetchone()[0],1)
        self.assertTrue(self.packs.import_zip(data,'再次导入')['duplicate'])

    def test_conflicting_aliases_do_not_merge_two_people(self):
        self.packs.artists.put(self.artist)
        self.packs.artists.put({'id':'other','name':'其他画师'})
        with self.assertRaisesRegex(ValueError,'多个已有画师'):
            self.packs.artists.put({'id':'bad','name':'Hidari','aliases':['其他画师']})
        self.assertEqual(self.lib.db.execute('SELECT count(*) FROM artists').fetchone()[0],2)
