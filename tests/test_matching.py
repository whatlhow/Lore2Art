import copy
import hashlib
import sys
import tempfile
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/lore2art/scripts'))
from lore import Library
from matching import recipe_issues


class MatchingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.lib=Library(Path(self.tmp.name)/'db.sqlite');self.lib.init()
        p=Path(self.tmp.name)/'art.png';p.write_bytes(b'reference fixture')
        digest=hashlib.sha256(p.read_bytes()).hexdigest()
        self.ref=self.lib.save('ref',dict(id='REF-native',source_id='manual',title='原生角色',text='可靠但少言',
            images=[dict(sha256=digest,native_to_work=True)]))
        self.recipe=dict(id='BATCH-checked',status='ready-to-generate',references=[dict(ref_id='REF-native',version=1)],
            shared_style={k:'已核看参考并写入此维度采用规则' for k in ('face','costume','palette','light','value','edge','contrast','texture')},
            matching=dict(library_scope=['demo'],corpus_review=[dict(library_id='demo',candidate_ids=['REF-native'],scope_note='用户指定的主角团库')]),
            characters=[dict(id='CHAR-one',role_assessment=dict(narrative_role='主角侧',moral_position='正派倾向',basis='救助他人的动机'),
                search_record=dict(criteria='先按可靠、少言及保护职责独立筛选',candidate_ids=['REF-native'],required_gaps=[]),
                matches=[dict(ref_id='REF-native',version=1,library_id='demo',profile_basis='少言且可靠与职责相符',use='style',
                    dimensions=dict(personality=1,face=1,palette=1),image=dict(index=0,path=str(p),sha256=digest))])])
    def tearDown(self):
        self.lib.db.close();self.tmp.cleanup()
    def test_ready_requires_each_character_to_have_profile_and_actual_image(self):
        self.assertEqual(recipe_issues(self.lib,self.recipe),[])
        self.lib.save('recipe',self.recipe)
        bad=copy.deepcopy(self.recipe);bad['characters'].append(dict(id='CHAR-missing'))
        with self.assertRaisesRegex(ValueError,'未记录逐人匹配'):self.lib.save('recipe',bad)
        self.assertEqual(len(self.lib.records('recipe')),1)

    def test_ready_recipe_freezes_ui_plan_and_rejects_an_outdated_selection(self):
        from packs import Packs
        from test_packs import dataset
        packs=Packs(self.lib)
        pid=packs.import_zip(dataset(),'基础库')['id']
        saved=self.lib.save('recipe',self.recipe)
        self.assertEqual(saved['reference_plan']['foundation_pack_ids'],[])
        packs.set_foundations([pid],0)
        self.assertEqual(self.lib.get('recipe',self.recipe['id'])['reference_plan']['revision'],0)
        self.assertTrue(any('UI基础库设置已改变' in issue for issue in recipe_issues(self.lib,saved)))
        with self.assertRaisesRegex(ValueError,'UI基础库设置已改变'):
            self.lib.save('recipe',saved)
        fresh=copy.deepcopy(self.recipe)
        fresh['reference_plan']=packs.reference_plan()
        updated=self.lib.save('recipe',fresh)
        self.assertEqual(updated['reference_plan']['foundation_pack_ids'],[pid])
        self.assertEqual(updated['version'],2)
    def test_guest_can_supply_identity_but_not_native_style(self):
        self.lib.save('ref',dict(self.ref,images=[dict(self.ref['images'][0],native_to_work=False)]))
        r=copy.deepcopy(self.recipe);r['references'][0]['version']=2;r['characters'][0]['matches'][0]['version']=2
        self.assertTrue(any('本作原生' in s for s in recipe_issues(self.lib,r)))
        r['characters'][0]['matches'][0]['use']='identity'
        self.assertEqual(recipe_issues(self.lib,r),[])
    def test_weights_and_image_evidence_cannot_be_invented(self):
        r=copy.deepcopy(self.recipe);use=r['characters'][0]['matches'][0]
        use['dimensions']['palette']=0.2
        self.assertTrue(any('palette维度权重' in s for s in recipe_issues(self.lib,r)))
        use['image']['sha256']='0'*64
        self.assertTrue(any('哈希' in s for s in recipe_issues(self.lib,r)))

    def test_shared_batch_candidates_cannot_replace_individual_search(self):
        r=copy.deepcopy(self.recipe);r['characters'][0].pop('search_record')
        with self.assertRaisesRegex(ValueError,'独立检索'):self.lib.save('recipe',r)

    def test_signature_cannot_supply_anatomy_or_main_style(self):
        self.lib.save('ref',dict(self.ref,images=[dict(self.ref['images'][0],role='character-signature')]))
        r=copy.deepcopy(self.recipe);r['references'][0]['version']=2;r['characters'][0]['matches'][0]['version']=2
        self.assertTrue(any('签名图仅用于' in s for s in recipe_issues(self.lib,r)))

    def test_excluded_progression_art_cannot_be_used(self):
        self.lib.save('ref',dict(self.ref,images=[dict(self.ref['images'][0],reference_eligible=False)]))
        r=copy.deepcopy(self.recipe);r['references'][0]['version']=2;r['characters'][0]['matches'][0]['version']=2
        self.assertTrue(any('阶段/变体' in s for s in recipe_issues(self.lib,r)))

if __name__=='__main__':unittest.main()
