import json
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import unittest
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/lore2art/scripts/lore.py'


class HttpTests(unittest.TestCase):
    def test_ui_and_persistent_source_reference_operations(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / 'library.sqlite')
            subprocess.run([sys.executable, str(SCRIPT), '--db', db, 'init'], check=True, capture_output=True)
            proc = subprocess.Popen([sys.executable, str(SCRIPT), '--db', db, 'serve', '--port', '0'],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                if not select.select([proc.stdout], [], [], 8)[0]:
                    self.fail('HTTP server did not start')
                line = proc.stdout.readline()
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
                    self.assertIn('百科源管理', body)
                    self.assertIn('资料包资产', body)
                with request('/api/source', {'id': 'owned', 'name': '自有素材', 'kind': 'manual', 'enabled': True}) as r:
                    self.assertTrue(json.load(r)['enabled'])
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
            finally:
                proc.terminate()
                proc.communicate(timeout=5)


if __name__ == '__main__':
    unittest.main()
