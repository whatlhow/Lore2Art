import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/lore2art/scripts'))
from source_inspection import inspect_page

class SourceInspectionTests(unittest.TestCase):
    def test_signature_is_not_discarded_as_small_art_and_table_fields_remain_separate(self):
        html='''<table><tr><th>年龄</th><td>25岁</td></tr><tr><th>身高</th><td>200cm</td></tr></table>
        <a href="/wanxiang/File:签名.png"><img alt="签名-角色.png" src="https://cdn.example.org/thumb/a/b/hashed.png/234px-signature.png"></a>
        <img alt="签名-角色.png" src="https://cdn.example.org/thumb/a/b/hashed.png/234px-signature.png">'''
        r=inspect_page(html,'https://wiki.biligame.com/wanxiang/角色')
        self.assertEqual(r['profile_fields'],{'年龄':'25岁','身高':'200cm'})
        self.assertEqual(len(r['signature_images']),1)
        im=r['signature_images'][0]
        self.assertEqual(im['url'],'https://cdn.example.org/a/b/hashed.png')
        self.assertEqual(im['role'],'character-signature')
        self.assertIn('costume',im['does_not_support'])

if __name__=='__main__':unittest.main()
