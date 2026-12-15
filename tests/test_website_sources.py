import tempfile
import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/lore2art/scripts'))
from lore import Library


class WebsiteSourcesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.lib=Library(Path(self.tmp.name)/'library.sqlite');self.lib.init()
        self.lib.set_websites_enabled([s['id'] for s in self.lib.sources() if s['group_name']=='内置示例'], False)

    def tearDown(self):
        self.lib.db.close();self.tmp.cleanup()

    def site(self,sid,home,priority=10):
        return self.lib.set_source(dict(id=sid,name=sid,kind='public-web',endpoint=home,
            site_url=home,scope='site',enabled=True,text_priority=priority,image_priority=priority))

    def test_site_is_available_across_projects_without_carrying_old_work_sources(self):
        self.site('wiki','https://wiki.example.org/wiki/Some_work')
        self.lib.set_source(dict(id='old-work',name='old',kind='manual',enabled=True))
        for pid in ('first','second'):
            self.lib.projects().create(dict(id=pid,title=pid,source_ids=[]))
            self.lib.projects().activate(pid)
            self.assertEqual([s['id'] for s in self.lib.source_plan('text')],['wiki'])
            self.assertEqual(self.lib.source('wiki')['site_url'],'https://wiki.example.org/')
            with self.assertRaises(ValueError):self.lib.source('old-work')

    def test_site_order_is_global_and_does_not_change_project_selection(self):
        self.site('a','https://a.example.org/',1);self.site('b','https://b.example.org/',2)
        self.lib.projects().create(dict(id='p',title='p',source_ids=[]));self.lib.projects().activate('p')
        self.lib.reorder_source('text','b',action='top')
        self.assertEqual([s['id'] for s in self.lib.source_plan('text')],['b','a'])
        self.assertEqual([s['id'] for s in self.lib.source_plan('image')],['a','b'])
        self.assertEqual(self.lib.projects().active()['source_ids'],[])
        self.lib.set_source(dict(self.lib.source('b'),enabled=False))
        self.assertEqual([s['id'] for s in self.lib.source_plan('text')],['a'])

    def test_site_home_deduplication_and_legacy_migration(self):
        self.site('a','https://wiki.example.org/wiki/A')
        with self.assertRaisesRegex(ValueError,'已登记'):self.site('b','https://wiki.example.org/wiki/B')
        self.assertEqual(self.lib.source('a')['site_url'],'https://wiki.example.org/')
        self.assertEqual(self.lib.source('manual')['scope'],'project')

    def test_bulk_switch_is_atomic_and_does_not_touch_project_sources(self):
        a=self.site('a','https://a.example.org/');b=self.site('b','https://b.example.org/')
        self.lib.set_source(dict(a,group_name='常用百科'))
        self.lib.set_websites_enabled(['a','b'],False)
        self.assertEqual(self.lib.source_plan('text'),[])
        self.assertTrue(self.lib.source('manual')['enabled'])
        with self.assertRaises(ValueError):self.lib.set_websites_enabled(['a','manual'],True)
        self.assertFalse(self.lib.source('a',active=False)['enabled'])
        self.lib.set_websites_enabled(['a','b'],True)
        self.assertEqual(self.lib.source('a')['group_name'],'常用百科')
        self.assertEqual(len(self.lib.source_plan('text')),2)

    def test_custom_group_create_rename_members_and_delete_preserve_enablement(self):
        self.site('a','https://a.example.org/');self.site('b','https://b.example.org/')
        self.lib.edit_website_group('空分组',[])
        self.assertIn('空分组',self.lib.website_groups())
        self.lib.edit_website_group('常用',['a'],old_name='空分组')
        self.assertEqual(self.lib.source('a')['group_name'],'常用')
        self.lib.set_websites_enabled(['a'],False)
        self.lib.edit_website_group('常用',delete=True)
        self.assertEqual(self.lib.source('a',active=False)['group_name'],'')
        self.assertFalse(self.lib.source('a',active=False)['enabled'])
        self.assertNotIn('常用',self.lib.website_groups())

    def test_custom_group_rejects_invalid_members_without_partial_changes(self):
        self.site('a','https://a.example.org/')
        self.lib.edit_website_group('原组',['a'])
        with self.assertRaises(ValueError):self.lib.edit_website_group('新组',['a','manual'],old_name='原组')
        self.assertEqual(self.lib.source('a')['group_name'],'原组')
        self.assertNotIn('新组',self.lib.website_groups())


if __name__=='__main__':unittest.main()
