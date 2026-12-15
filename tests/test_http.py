import json
from pathlib import Path
import queue
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/lore2art/scripts/lore.py'


class HttpTests(unittest.TestCase):
    def test_ui_and_persistent_source_reference_operations(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / 'library.sqlite')
            subprocess.run([sys.executable, str(SCRIPT), '--db', db, 'init'], check=True, capture_output=True)
            conn = sqlite3.connect(db)
            try:
                with conn:
                    conn.execute("UPDATE sources SET enabled=0 WHERE group_name='内置示例'")
            finally:
                conn.close()
            proc = subprocess.Popen([sys.executable, str(SCRIPT), '--db', db, 'serve', '--port', '0'],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                ready = queue.Queue()
                threading.Thread(target=lambda: ready.put(proc.stdout.readline()), daemon=True).start()
                line = ready.get(timeout=8)
                self.assertIn('listening on port', line)
                port = int(line.split()[-1])
                base = f'http://127.0.0.1:{port}'
                opener = build_opener(ProxyHandler({}))  # loopback only; no external traffic

                def request(path, body=None, origin=None):
                    headers = {'Content-Type': 'application/json'}
                    if origin:
                        headers['Origin'] = origin
                    req = Request(base + path, data=json.dumps(body).encode() if body is not None else None, headers=headers)
                    return opener.open(req, timeout=5)

                with request('/') as r:
                    body = r.read().decode()
                    self.assertIn('百科网站', body)
                    self.assertIn('projectReferenceView', body)
                    self.assertNotIn('historySourcePicker', body)
                    self.assertIn('基础资料库', body)
                with request('/icons.svg') as r:
                    self.assertEqual(r.headers['Content-Type'],'image/svg+xml')
                    self.assertTrue('id="file-zip"' in r.read().decode())
                with request('/api/source', {'id': 'owned', 'name': '自有素材', 'kind': 'manual', 'enabled': True, 'text_priority': 1, 'image_priority': None}) as r:
                    self.assertTrue(json.load(r)['enabled'])
                with request('/api/state') as r:
                    state=json.load(r)
                    self.assertEqual(state['source_plan']['text'][0]['id'],'owned')
                    self.assertFalse(any(s['id']=='owned' for s in state['source_plan']['image']))
                with request('/api/import', {'id': 'REF-http', 'source_id': 'owned', 'title': '虎头人船员', 'text': '人工资料', 'images': []}) as r:
                    self.assertEqual(json.load(r)['version'], 1)
                images = Path(tmp) / 'images'
                images.mkdir()
                picture = b'\x89PNG\r\n\x1a\nfixture'
                (images / 'test.png').write_bytes(picture)
                with request('/api/import', {'id': 'REF-http', 'source_id': 'owned', 'title': '虎头人船员', 'text': '人工资料', 'images': [{'local_path': 'images/test.png'}]}) as r:
                    self.assertEqual(json.load(r)['version'], 2)
                with request('/api/image?ref=REF-http&version=2&index=0') as r:
                    self.assertEqual(r.headers['Content-Type'], 'image/png')
                    self.assertEqual(r.read(), picture)
                with request('/api/import', {'id': 'REF-bad-path', 'source_id': 'owned', 'title': '测试', 'text': '', 'images': [{'local_path': '../outside.png'}]}) as r:
                    self.assertEqual(json.load(r)['version'], 1)
                with self.assertRaises(HTTPError) as error:
                    request('/api/image?ref=REF-bad-path&version=1&index=0')
                self.assertEqual(error.exception.code, 400)
                with request('/api/source', {'id': 'owned', 'name': '自有素材', 'kind': 'manual', 'enabled': False}) as r:
                    self.assertFalse(json.load(r)['enabled'])
                with self.assertRaises(HTTPError) as error:
                    request('/api/import', {'id': 'REF-blocked', 'source_id': 'owned', 'title': '新条目', 'text': ''})
                self.assertEqual(error.exception.code, 400)
                with self.assertRaises(HTTPError) as error:
                    request('/api/source', {'id': 'attack'}, 'https://untrusted.example')
                self.assertEqual(error.exception.code, 403)
                with request('/api/delete-source', {'id': 'owned'}) as r:
                    self.assertTrue(json.load(r)['history_preserved'])
                with request('/api/state') as r:
                    state = json.load(r)
                    self.assertTrue(any(r['title'] == '虎头人船员' for r in state['references']))
                    self.assertFalse(any(s['id'] == 'owned' for s in state['sources']))
                result = subprocess.run([sys.executable, str(SCRIPT), '--db', db, 'refs', '--query', '虎头人'], check=True, capture_output=True, text=True)
                self.assertEqual(json.loads(result.stdout)[0]['id'], 'REF-http')
                from test_packs import dataset
                upload=Request(base+'/api/pack-upload',data=dataset(),headers={'Content-Type':'application/zip','X-Pack-Name':'fixture.zip'})
                with opener.open(upload,timeout=5) as r:
                    pid=json.load(r)['id']
                with request('/api/pack-favorite',{'id':pid,'favorite':True}) as r:
                    self.assertTrue(json.load(r)['favorite'])
                with request('/api/reference-plan',{'foundation_pack_ids':[pid],'expected_revision':0}) as r:
                    self.assertEqual(json.load(r)['revision'],1)
                with request('/api/catalog') as r:
                    catalog=json.load(r)
                    self.assertTrue(catalog['packs'][0]['favorite'])
                    self.assertEqual(catalog['reference_plan']['foundation_pack_ids'],[pid])
                with self.assertRaises(HTTPError) as error:
                    request('/api/reference-plan',{'foundation_pack_ids':[],'expected_revision':0})
                self.assertEqual(error.exception.code,400)
                with request('/api/reference-plan') as r:
                    self.assertEqual(json.load(r)['foundation_pack_ids'],[pid])
                with request('/api/pack-role',{'id':pid,'role':'active','expected_revision':1}) as r:
                    plan=json.load(r)
                    self.assertEqual(plan['active_pack_ids'],[pid])
                    self.assertEqual(plan['foundation_pack_ids'],[])
                with request('/api/pack-role',{'id':pid,'role':'foundation','expected_revision':2}) as r:
                    self.assertEqual(json.load(r)['active_pack_ids'],[])
                result=subprocess.run([sys.executable,str(SCRIPT),'--db',db,'reference-plan'],check=True,capture_output=True,text=True)
                self.assertEqual(json.loads(result.stdout)['foundation_pack_ids'],[pid])
                with request('/api/source',{'id':'historical','name':'历史来源','kind':'manual','enabled':True}) as r:json.load(r)
                with request('/api/project-create',{'id':'new-project','title':'新回声角色','source_ids':['manual'],'active_pack_ids':[pid]}) as r:
                    self.assertEqual(json.load(r)['id'],'new-project')
                with request('/api/state') as r:
                    state=json.load(r)
                    self.assertEqual(state['current_project']['title'],'新回声角色')
                    self.assertFalse(next(s for s in state['sources'] if s['id']=='historical')['project_enabled'])
                    self.assertEqual([s['id'] for s in state['source_plan']['text']],['manual'])
            finally:
                proc.terminate()
                proc.communicate(timeout=5)


if __name__ == '__main__':
    unittest.main()
