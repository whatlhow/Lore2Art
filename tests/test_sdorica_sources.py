import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/lore2art/scripts'))
import collect_sdorica
from collect_sdorica_public import read_sources


class SdoricaSourceTests(unittest.TestCase):
    def test_stage_labels_override_model_number_and_skip_enhancement(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            hero=dict(id='1',enName='Test',fullname='測試',gender='Unknown',model='h1',name='測試',scName='测试',series='Normal',slot='金',enable=True,
                skillSets=[dict(type='Normal',rank=r,model=m,name=r) for r,m in [('一階','h1s5'),('二階','h1s3'),('三階','h1s7'),('三階+','h1s7_r1')]])
            (root/'community-Heroes.json').write_text(json.dumps([hero]),encoding='utf8')
            (root/'community-uploaded_assets.json').write_text(json.dumps(['assets/game/character/character_image/figure/h1s5_figure.jpg','assets/game/character/character_image/figure/h1s7_figure.jpg','assets/game/character/character_image/figure_m/h1s3.png']),encoding='utf8')
            with (root/'community-localization-chinese-only.csv').open('w',encoding='utf8',newline='') as f:
                csv.writer(f).writerows([['##### Table #####','HeroInfo'],['Key','Chinese'],['h1s5_info1','段一\\n段二'],['h1s7_info1','三阶介绍']])
            entry=read_sources(root)[0]
            self.assertEqual([(s['stage'],s['model']) for s in entry['stages']],[(1,'h1s5'),(3,'h1s7')])
            self.assertEqual(entry['stages'][0]['introduction'],'段一\n段二')
            self.assertEqual(len(entry['assets']),2)
            self.assertTrue(entry['assets'][0]['url'].endswith('figure/h1s5_figure.webp'))

    def test_site_security_error_stops_subsequent_network_requests(self):
        collect_sdorica.ACCESS_STOP.clear()
        try:
            with patch.object(collect_sdorica,'urlopen',side_effect=HTTPError('https://example.org',567,'blocked',{},None)) as request, patch.object(collect_sdorica.time,'sleep'):
                with self.assertRaises(HTTPError): collect_sdorica.get('https://example.org')
                with self.assertRaises(RuntimeError): collect_sdorica.get('https://example.org/other')
                self.assertEqual(request.call_count,1)
        finally:collect_sdorica.ACCESS_STOP.clear()


if __name__=='__main__':unittest.main()
