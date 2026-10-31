import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/lore2art/scripts'))
from collect_echoes import discover, details, full_image, download_candidate


class EchoesAdapterTests(unittest.TestCase):
    def test_roster_preserves_membership_without_duplicate_characters(self):
        header='<tr><th>Portrait</th><th>Name</th><th>Class</th></tr>'
        def row(name, image='Portrait_faye_status_fe15.png'):
            return f'<tr><td><img src="https://cdn.fireemblemwiki.org/a/b/{image}"></td><td><a href="/wiki/{name}">{name}</a></td><td>Mage</td></tr>'
        groups=[row('Faye'),row('Faye'),row('Emma'),row('Berkut'),row('Brigand','Generic_portrait_brigand_enemy_status_fe15.png'),row('Marth'),row('Mila')]
        html=''.join('<table>'+header+body+'<tr><td colspan="3">footer</td></tr></table>' for body in groups)
        records=discover(html)
        self.assertEqual(len(records),6)
        self.assertEqual(records[0]['groups'],['Alm party','Celica party'])
        self.assertTrue(next(r for r in records if r['name']=='Brigand')['generic'])

    def test_layout_change_cannot_silently_claim_completeness(self):
        with self.assertRaisesRegex(ValueError,'layout changed'):
            discover('<table><tr><th>Changed</th></tr></table>')

    def test_artwork_must_match_work_and_character(self):
        html='''<table class="infobox"><tr><th>Gender</th><td>Female</td></tr></table>
        <img src="https://cdn.fireemblemwiki.org/thumb/a/b/FEH_Silque.png/100px-FEH_Silque.png">
        <img src="https://cdn.fireemblemwiki.org/thumb/a/b/FESoV_Sonya.png/100px-FESoV_Sonya.png">
        <a href="/wiki/File:FESoV_Silque.png"><img src="https://cdn.fireemblemwiki.org/thumb/a/b/FESoV_Silque.png/100px-FESoV_Silque.png"></a>'''
        result=details(html,dict(name='Silque',page_url='https://fireemblemwiki.org/wiki/Silque'))
        self.assertEqual(len(result['artwork_candidates']),1)
        self.assertFalse(result['artwork_candidates'][0]['verified'])
        self.assertNotIn('Height',result['fields'])
        self.assertEqual(result['artwork_candidates'][0]['url'],'https://cdn.fireemblemwiki.org/a/b/FESoV_Silque.png')

    def test_masked_knight_alias_keeps_conrad_artwork(self):
        html='<img src="https://cdn.fireemblemwiki.org/thumb/a/b/FESoV_Masked_Knight.png/100px-FESoV_Masked_Knight.png">'
        result=details(html,dict(name='Conrad',page_url='https://fireemblemwiki.org/wiki/Conrad'))
        self.assertEqual(len(result['artwork_candidates']),1)

    def test_file_page_original_overrides_embedded_image_and_checks_pixels(self):
        import struct
        page='https://example.org/wiki/File:art.png'
        original='https://example.org/original.png'
        calls=[]
        class FakeReader:
            def get(self,url,cache):
                calls.append(url)
                if url==page:
                    return b'<a href="/original.png">Original file</a>'
                if url==original:
                    return b'\x89PNG\r\n\x1a\n'+b'\0'*8+struct.pack('>II',600,1800)
                raise AssertionError('Must not download the embedded thumbnail')
        result=download_candidate(FakeReader(),Path('unused'),dict(url='https://example.org/small.png',file_page=page))
        self.assertEqual(calls,[page,original])
        self.assertEqual((result['width'],result['height']),(600,1800))
        self.assertTrue(result['reference_ready'])


if __name__=='__main__':
    unittest.main()
