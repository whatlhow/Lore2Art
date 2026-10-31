#!/usr/bin/env python3
"""Public HTML collection and source inspection, honoring site robots rules."""
import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit, urlencode
from urllib.robotparser import RobotFileParser
from lore import Library, fetch

AGENT = 'Lore2Art'


class Page(HTMLParser):
    def __init__(self, url):
        super().__init__(convert_charrefs=True)
        self.url = url
        self.ignored = 0
        self.in_title = False
        self.title = []
        self.text = []
        self.images = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ('script', 'style', 'nav', 'footer', 'noscript'):
            self.ignored += 1
        if tag == 'title':
            self.in_title = True
        if self.ignored:
            return
        if tag == 'a' and a.get('href'):
            url = urljoin(self.url, a['href']).split('#')[0]
            if urlsplit(url).scheme == 'https':
                self.links.append(url)
        if tag == 'img':
            url = urljoin(self.url, a.get('data-src') or a.get('src') or '')
            if urlsplit(url).scheme == 'https' and (a.get('data-src') or a.get('src')):
                self.images.append({'url': url, 'caption': a.get('alt', ''),
                                    'role': 'page-associated-unverified', 'verified': False,
                                    'file_page': self.url, 'author': 'unknown', 'license': 'unknown'})

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'nav', 'footer', 'noscript'):
            self.ignored = max(0, self.ignored - 1)
        if tag == 'title':
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)
        elif not self.ignored and data.strip():
            self.text.append(data.strip())


def classify(error):
    message = str(error)
    if isinstance(error, URLError) and 'Tunnel connection failed: 403' in message:
        return {'phase': 'proxy-connect', 'reason': 'network-policy-denied', 'detail': message}
    if isinstance(error, HTTPError):
        return {'phase': 'site-http', 'reason': f'http-{error.code}', 'detail': message}
    return {'phase': 'request-or-parse', 'reason': type(error).__name__, 'detail': message}


def page_url(lib, sid, url):
    source = lib.source(sid)
    base = source['endpoint']
    if not base or urlsplit(base).hostname != urlsplit(url).hostname:
        raise ValueError('网页必须属于所选源的已配置主机')
    return source


def get_page(lib, sid, url):
    page_url(lib, sid, url)
    robots_url = urljoin(url, '/robots.txt')
    parser = RobotFileParser()
    try:
        parser.parse(fetch(robots_url, 500_000).decode('utf-8', errors='replace').splitlines())
    except HTTPError as error:
        if error.code not in (404, 410):
            raise
        parser.parse([])
    if not parser.can_fetch(AGENT, url):
        raise ValueError('robots.txt 不允许此采集；请换公开来源')
    delay = parser.crawl_delay(AGENT) or parser.crawl_delay('*') or 1
    if delay > 30:
        raise ValueError('站点要求较长采集间隔；请使用专门的计划采集器')
    time.sleep(max(1, delay))
    raw = fetch(url)
    # Dynamic JS, challenge/login pages and hidden APIs are not bypassed.
    text = raw.decode('utf-8', errors='replace')
    page = Page(url)
    page.feed(text)
    return page, raw


def discover(lib, sid, url):
    page, raw = get_page(lib, sid, url)
    host = urlsplit(url).hostname
    return {'source_id': sid, 'list_url': url, 'page_sha256': hashlib.sha256(raw).hexdigest(),
            'candidate_urls': sorted({u for u in page.links if urlsplit(u).hostname == host and u != url}),
            'note': '候选链接需按作品和条目规则筛选；不自动遍历全站或推断全量覆盖'}


def ingest(lib, sid, url):
    page, raw = get_page(lib, sid, url)
    title = ''.join(page.title).strip()
    text = '\n'.join(page.text)
    if not title or len(text) < 100:
        raise ValueError('公开正文不足；可能需要站点适配，不能将壳页面当成功采集')
    if any(s in title.casefold() for s in ('just a moment', 'access denied', 'captcha', '登录', '人机验证')):
        raise ValueError('站点返回访问验证页；停止此源，不绕过验证')
    from source_inspection import inspect_page
    reviews=lib.source_reviews(sid)
    learned={}
    for review in reversed(reviews):
        learned.update(review.get('findings',{}).get('field_mapping',{}))
    observation=inspect_page(raw.decode('utf-8',errors='replace'),url,learned)
    images = [im for im in {im['url']: im for im in page.images}.values()
              if not any(k in im['caption'].casefold() for k in ('签名','簽名','signature'))][:30]
    images+=observation['signature_images']
    rid = 'REF-' + hashlib.sha256((sid + ':' + url).encode()).hexdigest()[:16]
    result=lib.save('ref', {'id': rid, 'source_id': sid, 'title': title, 'page_url': url,
                            'text': text, 'tags': [], 'inferred_tags': [], 'images': images,
                            'html_sha256': hashlib.sha256(raw).hexdigest(),
                            'raw_fields':{'source_fields':observation['profile_fields']},
                            'collection_note': '公开HTML基础提取；最多30张普通页面图，角色签名另保留；待核验类型与事实'})
    lib.save_source_review(sid,dict(page_url=url,page_sha256=hashlib.sha256(raw).hexdigest(),findings=observation['findings']))
    return result


def probe(lib, sid):
    source = lib.source(sid)
    base = source['endpoint']
    if not base:
        raise ValueError('先为来源配置已知公开主页或 API 地址')
    candidates = list(dict.fromkeys([base] if base.endswith('api.php') else
                                   [urljoin(base, '/api.php'), urljoin(base, '/w/api.php')]))
    results = []
    for endpoint in candidates:
        url = endpoint + '?' + urlencode({'action': 'query', 'format': 'json', 'meta': 'siteinfo'})
        try:
            info = json.loads(fetch(url, 1_000_000))
            if 'general' not in info.get('query', {}):
                raise ValueError('Response is not MediaWiki siteinfo')
            results.append({'endpoint': endpoint, 'state': 'mediawiki-api-verified', 'site_name': info['query']['general'].get('sitename')})
            break
        except Exception as error:
            result = {'endpoint': endpoint, 'state': 'failed', **classify(error)}
            results.append(result)
            if result['reason'] == 'network-policy-denied':
                break  # Another path on the same host cannot fix a denied CONNECT.
    return {'source_id': sid, 'attempts': results}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', required=True)
    p.add_argument('command', choices=('probe', 'discover', 'page'))
    p.add_argument('source_id')
    p.add_argument('url', nargs='?')
    a = p.parse_args()
    lib = Library(a.db)
    try:
        if a.command == 'probe':
            result = probe(lib, a.source_id)
        elif not a.url:
            raise ValueError('discover/page 需要具体公开 URL')
        else:
            result = (discover if a.command == 'discover' else ingest)(lib, a.source_id, a.url)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if a.command == 'probe' and not any(r['state'] == 'mediawiki-api-verified' for r in result['attempts']):
            return 1
        return 0
    except Exception as error:
        print(json.dumps({'state': 'failed', **classify(error)}, ensure_ascii=False), file=__import__('sys').stderr)
        return 1
    finally:
        lib.db.close()


if __name__ == '__main__':
    raise SystemExit(main())
