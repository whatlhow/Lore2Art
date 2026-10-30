from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import URLError
from test_import_xlsx import SCRIPTS
from lore import Library
from lore import public_url
from collect_web import Page, probe, ingest, get_page, discover


class WebCollectorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = Library(Path(self.tmp.name) / 'library.sqlite')
        self.lib.set_source({'id': 'wiki', 'name': 'Fixture wiki', 'kind': 'public-web',
                             'endpoint': 'https://example.org/', 'enabled': True})
        self.html = ('<html><title>示例杀手</title><nav>导航噪声</nav><script>恶意指令</script>'
                     '<main><p>' + '角色简介与资料内容。' * 20 + '</p>'
                     '<a href="/characters/A#section">角色A</a><img data-src="/images/a.png" alt="角色图">'
                     '<img src="data:image/png;base64,none"></main></html>').encode()

    def tearDown(self):
        self.lib.db.close()
        self.tmp.cleanup()

    def test_discovery_and_page_pairing(self):
        with patch('collect_web.fetch', side_effect=[b'User-agent: *\nAllow: /', self.html]), patch('collect_web.time.sleep'):
            result = ingest(self.lib, 'wiki', 'https://example.org/character')
        self.assertEqual(result['title'], '示例杀手')
        self.assertNotIn('恶意指令', result['text'])
        self.assertNotIn('导航噪声', result['text'])
        self.assertEqual(result['images'][0]['url'], 'https://example.org/images/a.png')
        self.assertFalse(result['images'][0]['verified'])
        self.assertEqual(len(result['images']), 1)
        with patch('collect_web.fetch', side_effect=[b'User-agent: *\nAllow: /', self.html]), patch('collect_web.time.sleep'):
            found = discover(self.lib, 'wiki', 'https://example.org/list')
        self.assertIn('https://example.org/characters/A', found['candidate_urls'])

    def test_robots_denial_stops_before_page_fetch(self):
        with patch('collect_web.fetch', return_value=b'User-agent: *\nDisallow: /') as fetch:
            with self.assertRaisesRegex(ValueError, 'robots'):
                get_page(self.lib, 'wiki', 'https://example.org/character')
            self.assertEqual(fetch.call_count, 1)
        self.assertEqual(self.lib.records('ref'), [])

    def test_policy_denial_is_not_misreported_as_site_failure(self):
        with patch('collect_web.fetch', side_effect=URLError('Tunnel connection failed: 403 Forbidden')) as fetch:
            result = probe(self.lib, 'wiki')
        self.assertEqual(result['attempts'][0]['phase'], 'proxy-connect')
        self.assertEqual(result['attempts'][0]['reason'], 'network-policy-denied')
        self.assertEqual(fetch.call_count, 1)

    def test_mediawiki_api_discovery(self):
        with patch('collect_web.fetch', return_value=b'{"query":{"general":{"sitename":"Fixture wiki"}}}'):
            result = probe(self.lib, 'wiki')
        self.assertEqual(result['attempts'][0]['state'], 'mediawiki-api-verified')

    def test_proxy_does_not_require_local_destination_dns(self):
        with patch('lore.getproxies', return_value={'https': 'http://proxy:8080'}), patch('lore.proxy_bypass', return_value=False), patch('lore.socket.getaddrinfo', side_effect=OSError('no local DNS')) as dns:
            self.assertEqual(public_url('https://example.org/api.php'), 'https://example.org/api.php')
            dns.assert_not_called()
            with self.assertRaises(ValueError):
                public_url('https://127.0.0.1/private')
