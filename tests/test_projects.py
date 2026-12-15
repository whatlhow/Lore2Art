import json
from pathlib import Path
import tempfile
import unittest
from test_packs import dataset,PNG
from lore import Library
from packs import Packs


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.lib=Library(self.root/'library.sqlite');self.lib.init();self.packs=Packs(self.lib)
        self.lib.set_websites_enabled([s['id'] for s in self.lib.sources() if s['group_name']=='内置示例'], False)
        self.lib.set_source({'id':'old-jojo','name':'旧JOJO来源','kind':'manual','enabled':True})

    def tearDown(self):self.lib.db.close();self.tmp.cleanup()

    def test_new_project_limits_sources_and_restores_independent_library_roles(self):
        pid=self.packs.import_zip(dataset(),'主库')['id'];projects=self.lib.projects()
        projects.create({'id':'new-echoes','title':'新回声角色','source_ids':['manual'],'active_pack_ids':[pid]})
        projects.activate('new-echoes')
        self.assertEqual([s['id'] for s in self.lib.source_plan('text')],['manual'])
        with self.assertRaisesRegex(ValueError,'当前创作项目未选用'):self.lib.source('old-jojo')
        self.assertTrue(next(s for s in self.lib.sources() if s['id']=='old-jojo')['enabled'])
        self.packs.set_role(pid,'foundation',self.packs.reference_plan()['revision'])
        projects.create({'id':'other','title':'另一个项目','source_ids':['old-jojo']});projects.activate('other')
        self.assertEqual(self.packs.reference_plan()['foundation_pack_ids'],[])
        self.assertEqual([s['id'] for s in self.lib.source_plan('text')],['old-jojo'])
        projects.activate('new-echoes')
        self.assertEqual(self.packs.reference_plan()['foundation_pack_ids'],[pid])

    def test_project_order_does_not_modify_global_registry(self):
        projects=self.lib.projects();projects.create({'id':'p','title':'项目','source_ids':['manual','old-jojo']});projects.activate('p')
        old={s['id']:s['text_priority'] for s in self.lib.sources()}
        self.lib.reorder_source('text','old-jojo',action='top')
        self.assertEqual(self.lib.source_plan('text')[0]['id'],'old-jojo')
        self.assertEqual({s['id']:s['text_priority'] for s in self.lib.sources()},old)

    def test_recipe_cannot_reuse_a_different_project_with_identical_pack_selection(self):
        from matching import recipe_issues
        projects=self.lib.projects();projects.create({'id':'p','title':'项目一','source_ids':[]});projects.activate('p')
        plan=self.packs.reference_plan()
        projects.create({'id':'q','title':'项目二','source_ids':[]});projects.activate('q')
        self.assertEqual(plan['revision'],self.packs.reference_plan()['revision'])
        issues=recipe_issues(self.lib,{'project_id':'p','reference_plan':plan})
        self.assertTrue(any('其他创作项目' in i for i in issues))
        self.assertTrue(any('UI创作项目已改变' in i for i in issues))

    def test_selected_local_pack_allows_its_indexed_refs_without_enabling_network_source(self):
        pid=self.packs.import_zip(dataset(),'定向补缺库')['id']
        projects=self.lib.projects();projects.create({'id':'p','title':'项目','source_ids':[]});projects.activate('p')
        ref=self.packs.info(pid)['references'][0]
        with self.assertRaises(ValueError):self.lib.save('ref',ref)
        self.packs.set_role(pid,'foundation',self.packs.reference_plan()['revision'])
        saved=self.lib.save('ref',ref)
        self.lib.check_ref({'ref_id':saved['id'],'version':saved['version']})
        with self.assertRaises(ValueError):self.lib.source(ref['source_id'])
        with self.assertRaises(ValueError):self.lib.save('ref',dict(ref,id='OUTSIDE-PACK'))
        self.packs.set_role(pid,'inactive',self.packs.reference_plan()['revision'])
        with self.assertRaises(ValueError):self.lib.check_ref({'ref_id':saved['id'],'version':saved['version']})

    def test_actual_generation_files_deduplicate_and_form_an_importable_temporary_library(self):
        projects=self.lib.projects();projects.create({'id':'p','title':'真实生成','work':'回声','source_ids':['manual']});projects.activate('p')
        inp=self.root/'reference.png';inp.write_bytes(PNG)
        out=self.root/'generated.png';out.write_bytes(PNG+b'generated')
        projects.record_event('p',{'id':'g1','actual_input_paths':[str(inp)],'output_paths':[str(out)]})
        p=projects.record_event('p',{'id':'g2','actual_input_paths':[str(inp),str(out)],'output_paths':[str(out)]})
        self.assertEqual(len(p['assets']),2)
        self.assertEqual(p['events'][1]['inputs'][1]['kind'],'generated')
        pack=projects.temporary_library('p')
        self.assertEqual(pack['record_count'],2)
        generated=[r for r in pack['references'] if r['provenance']['asset_kind']=='generated'][0]
        self.assertFalse(generated['images'][0]['native_to_work'])
        self.assertIn('project-p',projects.active()['source_ids'])
        self.assertTrue((self.root/'projects/p/project.json').is_file())

    def test_faces_survive_export_and_unrelated_metadata_edits(self):
        pid=self.packs.import_zip(dataset(),'画风库')['id']
        face={'features':'细长眼型','bone_structure':'明确下颌转折','coloring':'色面塑形','lighting':'软阴影，左上主光'}
        self.packs.update(pid,'画风库',[],face)
        self.packs.set_favorite(pid,True)
        self.packs.update(pid,'改名',[])
        copied=self.packs.import_zip(self.packs.export(pid),'副本')
        self.assertEqual(copied['face_profile'],face)
        with self.assertRaises(ValueError):self.packs.update(pid,'改名',[],{'unknown':'不支持'})

    def test_alternate_catalog_cannot_overwrite_primary_project_files(self):
        project=self.lib.projects().create({'id':'p','title':'正式目录','source_ids':[]})
        original=(self.root/'projects/p/project.json').read_bytes()
        other=Library(self.root/'isolated.sqlite');other.init()
        try:
            other.projects().create({'id':'p','title':'隔离测试','source_ids':[]})
            self.assertEqual((self.root/'projects/p/project.json').read_bytes(),original)
            self.assertTrue((self.root/'projects-isolated/p/project.json').is_file())
        finally:other.db.close()
