import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/lore2art/scripts'))
from progression_art import sdorica_variants

class ProgressionTests(unittest.TestCase):
    def test_labelled_tabs_exclude_transition_and_unrequested_skins(self):
        html='<div id="roleDetails"><ul><li>一阶</li><li>二阶</li><li>三阶</li><li>造型书</li></ul>'
        for i in range(4):html+=f'<div class="tab_con"><img alt="立绘-洛-{i}.png" src="https://cdn.example.org/{i}.png"></div>'
        html+='</div>'
        variants=sdorica_variants(html,'https://example.org/洛','洛')
        self.assertEqual([v['progression']['stage'] for v in variants],[1,2,3,None])
        self.assertEqual([v['reference_eligible'] for v in variants],[True,False,True,False])
    def test_layout_mismatch_must_not_guess_stages(self):
        with self.assertRaisesRegex(ValueError,'do not infer'):
            sdorica_variants('<div id="roleDetails"><ul><li>三阶</li></ul></div>','https://example.org/a','洛')

if __name__=='__main__':unittest.main()
