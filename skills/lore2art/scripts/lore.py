#!/usr/bin/env python3
"""Local, dependency-free source registry and versioned reference library."""
import argparse
import hashlib
import ipaddress
import json
import math
import mimetypes
from pathlib import Path
import re
import socket
import sqlite3
import sys
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlencode, urlsplit, parse_qs, quote, unquote
from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler, getproxies, proxy_bypass


def stamp():
    return datetime.now(timezone.utc).isoformat()


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def public_url(url):
    p = urlsplit(url)
    if p.scheme != 'https' or not p.hostname or p.username or p.password or p.port not in (None, 443):
        raise ValueError('仅支持无凭据的公开 HTTPS 地址（443）')
    if p.hostname == 'localhost' or p.hostname.endswith(('.localhost', '.local')):
        raise ValueError('不允许访问本地或私有网络地址')
    try:
        address = ipaddress.ip_address(p.hostname)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise ValueError('不允许访问本地或私有网络地址')
    # HTTPS proxies resolve destination names remotely. Requiring local DNS here
    # breaks managed environments before their proxy policy can be evaluated.
    if not getproxies().get('https') or proxy_bypass(p.hostname):
        addresses = socket.getaddrinfo(p.hostname, 443, type=socket.SOCK_STREAM)
        if any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
            raise ValueError('不允许访问本地或私有网络地址')
    return url


class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, limit=8_000_000):
    public_url(url)
    req = Request(url, headers={'User-Agent': 'Lore2Art/0.1 (small-batch reference research)'})
    # Honor inherited proxies and TLS trust. Never bypass site access controls.
    with build_opener(SafeRedirect()).open(req, timeout=25) as response:
        body = response.read(limit + 1)
        if len(body) > limit:
            raise ValueError('响应超过大小限制')
        return body


class Library:
    def __init__(self, path):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS sources (
          id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL,
          endpoint TEXT NOT NULL, enabled INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS records (
          kind TEXT NOT NULL, id TEXT NOT NULL, version INTEGER NOT NULL,
          hash TEXT NOT NULL, body TEXT NOT NULL,
          PRIMARY KEY(kind,id,version));
        CREATE TABLE IF NOT EXISTS downloads (
          ref_id TEXT NOT NULL, version INTEGER NOT NULL, url TEXT NOT NULL,
          hash TEXT NOT NULL, path TEXT NOT NULL, downloaded_at TEXT NOT NULL,
          PRIMARY KEY(ref_id,version,url));
        ''')

    def init(self):
        templates = [
            ('manual', '人工整理／自有资料', 'manual', '', 1),
            ('wikipedia-zh', '中文维基百科', 'mediawiki', 'https://zh.wikipedia.org/w/api.php', 0),
            ('moegirl', '萌娘百科（需验证 API）', 'mediawiki', '', 0),
            ('endfield', '终末地 Wiki（请选择具体站点／API）', 'mediawiki', '', 0),
            ('starrail', '星穹铁道 Wiki（请选择具体站点／API）', 'mediawiki', '', 0),
        ]
        self.db.executemany('INSERT OR IGNORE INTO sources VALUES(?,?,?,?,?)', templates)
        self.db.commit()
        return self.sources()

    def sources(self):
        return [dict(zip(('id', 'name', 'kind', 'endpoint', 'enabled'), row))
                for row in self.db.execute('SELECT * FROM sources ORDER BY id')]

    def source(self, sid, active=True):
        s = next((s for s in self.sources() if s['id'] == sid), None)
        if not s:
            raise ValueError('源不存在: ' + sid)
        if active and not s['enabled']:
            raise ValueError('源已停用: ' + sid)
        return s

    def set_source(self, s):
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}', s['id']):
            raise ValueError('源 ID 仅可用字母、数字、下划线和短横线')
        if not s.get('name') or s.get('kind') not in ('manual', 'mediawiki', 'public-web'):
            raise ValueError('需要名称；当前支持 manual、mediawiki 或 public-web')
        endpoint = s.get('endpoint', '')
        if endpoint:
            p = urlsplit(endpoint)
            if p.scheme != 'https' or not p.hostname or p.query or p.fragment or p.username or p.password:
                raise ValueError('API 端点需要不带查询、凭据的 HTTPS 地址')
        if s.get('enabled') and s['kind'] in ('mediawiki', 'public-web') and not endpoint:
            raise ValueError('启用前请设置实际 MediaWiki API 地址')
        self.db.execute('INSERT INTO sources VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,kind=excluded.kind,endpoint=excluded.endpoint,enabled=excluded.enabled',
                        (s['id'], s['name'], s['kind'], endpoint, int(bool(s.get('enabled')))))
        self.db.commit()
        return self.source(s['id'], active=False)

    def delete_source(self, sid):
        # Preserve reference snapshots even when a source is removed.
        self.db.execute('DELETE FROM sources WHERE id=?', (sid,))
        self.db.commit()
        return {'removed': sid, 'history_preserved': True}

    def records(self, kind, query=''):
        rows = self.db.execute('''SELECT r.body FROM records r JOIN
          (SELECT id,MAX(version) v FROM records WHERE kind=? GROUP BY id) latest
          ON r.id=latest.id AND r.version=latest.v WHERE r.kind=? ORDER BY r.id''', (kind, kind))
        return [b for (raw,) in rows if query.casefold() in (b := json.loads(raw)).__str__().casefold()]

    def get(self, kind, rid, version=None):
        if version is None:
            row = self.db.execute('SELECT body FROM records WHERE kind=? AND id=? ORDER BY version DESC LIMIT 1', (kind, rid)).fetchone()
        else:
            row = self.db.execute('SELECT body FROM records WHERE kind=? AND id=? AND version=?', (kind, rid, version)).fetchone()
        if not row:
            raise ValueError(f'记录或版本不存在: {kind}/{rid}@{version}')
        return json.loads(row[0])

    def check_ref(self, link):
        if not isinstance(link.get('version'), int) or isinstance(link['version'], bool):
            raise ValueError('参考必须固定整数版本')
        ref = self.get('ref', link['ref_id'], link['version'])
        self.source(ref['source_id'])

    def save(self, kind, body):
        body = dict(body)
        for key in ('version', 'content_hash', 'fetched_at'):
            body.pop(key, None)
        if not isinstance(body.get('id'), str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,120}', body['id']):
            raise ValueError('记录需要稳定的 ASCII ID')
        if kind == 'ref':
            self.source(body['source_id'])
            if not body.get('title') or not isinstance(body.get('text'), str):
                raise ValueError('条目需要 title 和 text')
            if not isinstance(body.get('images', []), list):
                raise ValueError('images 需要列表')
        elif kind == 'style':
            if not body.get('name') or not body.get('definition') or not body.get('members'):
                raise ValueError('风格需要 name、definition、非空 members')
            for link in body['members']:
                self.check_ref(link)
        elif kind == 'recipe':
            if not body.get('characters') or not body.get('references'):
                raise ValueError('配方需要非空 characters 和 references')
            for link in body['references']:
                self.check_ref(link)
            mix = body.get('style_mix', [])
            for part in mix:
                w = part['weight']
                if isinstance(w, bool) or not isinstance(w, (int, float)) or not math.isfinite(w) or w < 0:
                    raise ValueError('风格权重必须为有限非负数')
                if not isinstance(part.get('version'), int):
                    raise ValueError('风格必须固定版本')
                style = self.get('style', part['style_id'], part['version'])
                for member in style['members']:
                    self.check_ref(member)
            if mix and not math.isclose(sum(p['weight'] for p in mix), 1, abs_tol=1e-6):
                raise ValueError('风格权重之和必须为 1')
        else:
            raise ValueError('未知记录类型')
        digest = hashlib.sha256(dump(body).encode()).hexdigest()
        old = self.db.execute('SELECT version,hash,body FROM records WHERE kind=? AND id=? ORDER BY version DESC LIMIT 1', (kind, body['id'])).fetchone()
        if old and old[1] == digest:
            return json.loads(old[2])
        version = old[0] + 1 if old else 1
        body.update(version=version, content_hash=digest, fetched_at=stamp())
        self.db.execute('INSERT INTO records VALUES(?,?,?,?,?)', (kind, body['id'], version, digest, dump(body)))
        self.db.commit()
        return body

    def api(self, sid, params):
        s = self.source(sid)
        if s['kind'] != 'mediawiki' or not s['endpoint']:
            raise ValueError('此源没有可用的 MediaWiki API')
        params.update(action='query', format='json', formatversion=2)
        result = json.loads(fetch(s['endpoint'] + '?' + urlencode(params)))
        if 'error' in result:
            raise ValueError('MediaWiki: ' + dump(result['error']))
        return result

    def search(self, sid, query):
        result = self.api(sid, {'list': 'search', 'srsearch': query, 'srlimit': 8})
        return result['query']['search']

    def ingest(self, sid, title):
        result = self.api(sid, {'titles': title, 'redirects': 1,
                               'prop': 'extracts|images|info|revisions', 'explaintext': 1,
                               'inprop': 'url', 'rvprop': 'ids', 'imlimit': 20})
        p = result['query']['pages'][0]
        if p.get('missing') or not p.get('extract'):
            raise ValueError('页面不存在或不支持 extracts；请使用人工导入／适配器')
        images = []
        titles = [im['title'] for im in p.get('images', [])]
        if titles:
            time.sleep(0.5)
            info = self.api(sid, {'titles': '|'.join(titles), 'prop': 'imageinfo',
                                  'iiprop': 'url|extmetadata', 'iilimit': 1})
            for page in info['query']['pages']:
                for im in page.get('imageinfo', []):
                    meta = im.get('extmetadata', {})
                    images.append({'url': im['url'], 'file_page': im.get('descriptionurl', ''),
                                   'caption': page['title'], 'role': 'page-associated-unverified',
                                   'verified': False, 'author': meta.get('Artist', {}).get('value', 'unknown'),
                                   'license': meta.get('LicenseShortName', {}).get('value', 'unknown')})
        rid = 'REF-' + hashlib.sha256(f'{sid}:{p["pageid"]}'.encode()).hexdigest()[:16]
        return self.save('ref', {'id': rid, 'source_id': sid, 'title': p['title'],
                                'page_url': p.get('fullurl', ''), 'revision': p.get('revisions', [{}])[0].get('revid'),
                                'text': p['extract'], 'tags': [], 'inferred_tags': [], 'images': images,
                                'collection_note': '最多采集20张页面关联图；非完整图库，需逐张核实'})

    def download(self, rid):
        ref = self.get('ref', rid)
        self.source(ref['source_id'])
        root = self.path.parent / 'images'
        root.mkdir(exist_ok=True)
        results = []
        for im in ref.get('images', []):
            try:
                data = fetch(im['url'], 20_000_000)
                # Reject HTML/error documents; retain original image bytes.
                if not (data.startswith(b'\x89PNG\r\n\x1a\n') or data.startswith(b'\xff\xd8\xff') or data.startswith((b'GIF87a', b'GIF89a')) or (data[:4] == b'RIFF' and data[8:12] == b'WEBP')):
                    raise ValueError('不是支持的 PNG/JPEG/GIF/WebP 图片')
                digest = hashlib.sha256(data).hexdigest()
                path = root / digest
                path.write_bytes(data)
                self.db.execute('INSERT OR REPLACE INTO downloads VALUES(?,?,?,?,?,?)',
                                (rid, ref['version'], im['url'], digest, str(path), stamp()))
                self.db.commit()
                results.append({'url': im['url'], 'sha256': digest, 'path': str(path)})
            except Exception as e:
                results.append({'url': im.get('url'), 'error': str(e)})
            time.sleep(0.5)
        return {'ref_id': rid, 'version': ref['version'], 'images': results}


def serve(path, port):
    html = Path(__file__).with_name('ui.html').read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reply(self, status, value, content_type='application/json; charset=utf-8', filename=None):
            payload = value if isinstance(value, bytes) else dump(value).encode()
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Cache-Control', 'no-store')
            if filename:
                self.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + quote(filename, safe=''))
            self.end_headers()
            self.wfile.write(payload)

        def allowed(self):
            host = f'127.0.0.1:{self.server.server_port}'
            return self.headers.get('Host') == host and self.headers.get('Origin', 'http://' + host) == 'http://' + host

        def do_GET(self):
            if not self.allowed():
                return self.reply(403, {'error': '仅接受本地同源请求'})
            route = urlsplit(self.path).path
            if route == '/':
                return self.reply(200, html, 'text/html; charset=utf-8')
            lib = Library(path)
            try:
                from packs import Packs
                packs = Packs(lib)
                if route == '/api/state':
                    self.reply(200, {'sources': lib.sources(), 'packs': packs.list(), 'references': lib.records('ref'), 'styles': lib.records('style'), 'recipes': lib.records('recipe')})
                elif route in ('/api/pack', '/api/pack-download', '/api/pack-image'):
                    q = parse_qs(urlsplit(self.path).query)
                    pid = q['id'][0]
                    if route == '/api/pack':
                        self.reply(200, packs.info(pid))
                    elif route == '/api/pack-download':
                        self.reply(200, packs.export(pid), 'application/zip', packs.info(pid)['name'] + '.zip')
                    else:
                        content, suffix = packs.image(pid, q['ref'][0], int(q['index'][0]))
                        mime = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.gif': 'image/gif'}.get(suffix)
                        if not mime:
                            raise ValueError('不支持的图片格式')
                        self.reply(200, content, mime)
                elif route == '/api/image':
                    q = parse_qs(urlsplit(self.path).query)
                    ref = lib.get('ref', q['ref'][0], int(q['version'][0]))
                    item = ref['images'][int(q['index'][0])]
                    local = (lib.path.parent / item['local_path']).resolve()
                    if not local.is_relative_to((lib.path.parent / 'images').resolve()):
                        raise ValueError('图片必须位于本地图库中')
                    mime = mimetypes.guess_type(local.name)[0]
                    if mime not in ('image/png', 'image/jpeg', 'image/webp'):
                        raise ValueError('不支持的本地图片类型')
                    self.reply(200, local.read_bytes(), mime)
                else:
                    self.reply(404, {'error': 'not found'})
            except (ValueError, KeyError, IndexError, OSError) as e:
                self.reply(400, {'error': str(e)})
            finally:
                lib.db.close()

        def do_POST(self):
            if not self.allowed():
                return self.reply(403, {'error': '仅接受本地同源请求'})
            lib = Library(path)
            try:
                from packs import Packs, MAX_UPLOAD
                packs = Packs(lib)
                route = urlsplit(self.path).path
                length = int(self.headers.get('Content-Length', 0))
                limit = MAX_UPLOAD if route == '/api/pack-upload' else 96 * 1024 * 1024 if route == '/api/pack-folder' else 2_000_000
                if not 0 < length <= limit:
                    raise ValueError('请求大小无效')
                if route == '/api/pack-upload':
                    return self.reply(200, packs.import_zip(self.rfile.read(length), unquote(self.headers.get('X-Pack-Name', '资料包'))))
                data = json.loads(self.rfile.read(length))
                if route == '/api/source':
                    result = lib.set_source(data)
                elif route == '/api/delete-source':
                    result = lib.delete_source(data['id'])
                elif route == '/api/import':
                    result = lib.save('ref', data)
                elif route == '/api/search':
                    result = lib.search(data['source_id'], data['query'])
                elif route == '/api/ingest':
                    result = lib.ingest(data['source_id'], data['title'])
                elif route == '/api/pack-folder':
                    result = packs.import_folder(data['files'], data.get('name', '文件夹资料包'))
                elif route == '/api/pack-edit':
                    result = packs.update(data['id'], data['name'], data.get('tags', []))
                elif route == '/api/pack-remove':
                    result = packs.remove(data['id'])
                else:
                    return self.reply(404, {'error': 'not found'})
                self.reply(200, result)
            except Exception as e:
                self.reply(400, {'error': str(e)})
            finally:
                lib.db.close()

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    print(f'Lore2Art local manager listening on port {server.server_port}', flush=True)
    server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', default='.lore2art/library.sqlite')
    parser.add_argument('command', choices=['init', 'sources', 'set-source', 'delete-source', 'search', 'ingest', 'import-ref', 'refs', 'get', 'download', 'save-style', 'styles', 'save-recipe', 'recipes', 'serve', 'pack-list', 'pack-info', 'pack-import'])
    parser.add_argument('args', nargs='*')
    parser.add_argument('--query', default='')
    parser.add_argument('--port', type=int, default=8765)
    a = parser.parse_args()
    lib = Library(a.db)
    try:
        if a.command == 'serve':
            lib.db.close()
            return serve(a.db, a.port)
        if a.command == 'init':
            result = lib.init()
        elif a.command == 'sources':
            result = lib.sources()
        elif a.command == 'set-source':
            result = lib.set_source(json.loads(Path(a.args[0]).read_text()))
        elif a.command == 'delete-source':
            result = lib.delete_source(a.args[0])
        elif a.command == 'search':
            result = lib.search(*a.args)
        elif a.command == 'ingest':
            result = lib.ingest(*a.args)
        elif a.command in ('import-ref', 'save-style', 'save-recipe'):
            kind = {'import-ref': 'ref', 'save-style': 'style', 'save-recipe': 'recipe'}[a.command]
            result = lib.save(kind, json.loads(Path(a.args[0]).read_text()))
        elif a.command == 'get':
            result = lib.get(a.args[0], a.args[1], int(a.args[2]) if len(a.args) > 2 else None)
        elif a.command == 'download':
            result = lib.download(a.args[0])
        elif a.command in ('pack-list', 'pack-info', 'pack-import'):
            from packs import Packs
            packs = Packs(lib)
            if a.command == 'pack-list':
                result = packs.list()
            elif a.command == 'pack-info':
                result = packs.info(a.args[0])
            else:
                pack_file = Path(a.args[0])
                result = packs.import_zip(pack_file.read_bytes(), pack_file.name)
        else:
            result = lib.records({'refs': 'ref', 'styles': 'style', 'recipes': 'recipe'}[a.command], a.query)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, KeyError, IndexError, OSError) as e:
        print('Lore2Art: ' + str(e), file=sys.stderr)
        return 1
    finally:
        lib.db.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
