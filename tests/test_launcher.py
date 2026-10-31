import json
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib.request import ProxyHandler, build_opener
from test_import_xlsx import SCRIPTS
from lore import Library
from test_packs import dataset


class LauncherTests(unittest.TestCase):
    def test_restart_preserves_catalog_and_removed_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / 'library.sqlite'
            launcher = SCRIPTS.parent / 'start-ui.py'
            cli = SCRIPTS / 'lore.py'

            def run_service():
                proc = subprocess.Popen([sys.executable, str(launcher), '--data-dir', str(root), '--port', '0', '--no-browser'],
                                        cwd=tempfile.gettempdir(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                try:
                    ready = queue.Queue()
                    threading.Thread(target=lambda: ready.put(proc.stdout.readline()), daemon=True).start()
                    line = ready.get(timeout=8)
                    self.assertIn('listening on port', line)
                    port = int(line.split()[-1])
                    opener = build_opener(ProxyHandler({}))
                    with opener.open(f'http://127.0.0.1:{port}/api/state', timeout=5) as response:
                        return json.load(response)
                finally:
                    proc.terminate()
                    proc.communicate(timeout=5)

            first = run_service()
            self.assertTrue(any(s['id'] == 'wikipedia-zh' for s in first['sources']))
            lib = Library(db)
            try:
                lib.delete_source('wikipedia-zh')
            finally:
                lib.db.close()
            pack_file = root / 'sample.zip'
            pack_file.write_bytes(dataset())
            imported = subprocess.run([sys.executable, str(cli), '--db', str(db), 'pack-import', str(pack_file)], cwd=tempfile.gettempdir(), capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(imported.stdout)['status'], 'indexed')
            second = run_service()
            self.assertFalse(any(s['id'] == 'wikipedia-zh' for s in second['sources']))
            self.assertEqual(len(second['packs']), 1)
            listed = subprocess.run([sys.executable, str(cli), '--db', str(db), 'pack-list'], cwd=tempfile.gettempdir(), capture_output=True, text=True, check=True)
            pid = json.loads(listed.stdout)[0]['id']
            info = subprocess.run([sys.executable, str(cli), '--db', str(db), 'pack-info', pid], cwd=tempfile.gettempdir(), capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(info.stdout)['references'][0]['title'], '角色A')
