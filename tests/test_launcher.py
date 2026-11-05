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
from packs import Packs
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
            examples = {pack['paired_count']: pack['id'] for pack in first['packs']}
            self.assertEqual(set(examples), {14, 35})
            self.assertFalse(first['reference_plan']['active_pack_ids'])
            self.assertFalse(first['reference_plan']['foundation_pack_ids'])
            lib = Library(db)
            try:
                lib.delete_source('wikipedia-zh')
                Packs(lib).remove(examples[14], delete_files=True)
            finally:
                lib.db.close()
            pack_file = root / 'sample.zip'
            pack_file.write_bytes(dataset())
            imported = subprocess.run([sys.executable, str(cli), '--db', str(db), 'pack-import', str(pack_file)], cwd=tempfile.gettempdir(), capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(imported.stdout)['status'], 'indexed')
            second = run_service()
            self.assertFalse(any(s['id'] == 'wikipedia-zh' for s in second['sources']))
            self.assertEqual(len(second['packs']), 2)
            self.assertIn(examples[35], {pack['id'] for pack in second['packs']})
            self.assertNotIn(examples[14], {pack['id'] for pack in second['packs']})
            listed = subprocess.run([sys.executable, str(cli), '--db', str(db), 'pack-list'], cwd=tempfile.gettempdir(), capture_output=True, text=True, check=True)
            pid = next(pack['id'] for pack in json.loads(listed.stdout) if pack['original_name'] == 'sample.zip')
            info = subprocess.run([sys.executable, str(cli), '--db', str(db), 'pack-info', pid], cwd=tempfile.gettempdir(), capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(info.stdout)['references'][0]['title'], '角色A')
