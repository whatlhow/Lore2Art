"""Resume public HoYoWiki character/outfit snapshots; exclude progression data.

No authentication, browser challenge bypass or Fandom fallback endpoint probing.
The roster is the live encyclopedia list, not a hardcoded character count.
"""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import time
import urllib.request
from urllib.parse import urlencode, quote
from urllib.robotparser import RobotFileParser

API = 'https://sg-wiki-api.hoyolab.com/hoyowiki/wapi/'
HEADERS = {'User-Agent': 'Lore2Art/1.0 (personal reference library)',
           'x-rpc-language': 'zh-cn', 'x-rpc-wiki_app': 'genshin',
           'Content-Type': 'application/json', 'Referer': 'https://wiki.hoyolab.com/'}
EXCLUDED = ('突破', '命之座', '武器&圣遗物推荐', '配装', '阵容', '攻略', '培养')


def request(url, data=None):
    url = quote(url, safe=':/?&=%+#@,;')
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None,
                                 headers=HEADERS)
    with urllib.request.urlopen(req, timeout=40) as response:
        return response.read()


def api(path, data=None):
    result = json.loads(request(API + path, data))
    if result.get('retcode') != 0:
        raise ValueError(str(result))
    return result['data']


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.output
    root.mkdir(parents=True, exist_ok=True)
    snapshots = root / 'snapshots'
    snapshots.mkdir(exist_ok=True)
    robots = request('https://wiki.hoyolab.com/robots.txt').decode()
    rp = RobotFileParser(); rp.parse(robots.splitlines())
    if not rp.can_fetch(HEADERS['User-Agent'], 'https://wiki.hoyolab.com/pc/genshin'):
        raise ValueError('robots disallows collection')
    (root / 'robots.txt').write_text(robots, encoding='utf-8')
    save(root / 'menus.json', api('get_menus'))
    roster = []
    counts = {}
    for menu, category in [('2', '角色图鉴'), ('34', '衣装')]:
        page = 1; found = {}; expected = None
        while True:
            data = api('get_entry_page_list', {'filters': [], 'menu_id': menu,
                       'page_num': page, 'page_size': 30, 'use_es': True})
            expected = int(data['total'])
            save(root / f'list-{menu}-{page}.json', data)
            for item in data['list']:
                found[item['entry_page_id']] = dict(item, category=category, menu_id=menu)
            if len(found) >= expected: break
            if not data['list'] or page > 200: raise ValueError('Incomplete roster pagination')
            page += 1
            time.sleep(.2)
        roster.extend(found.values())
        counts[category] = {'expected': expected, 'discovered': len(found)}
    save(root / 'roster.json', roster)
    save(root / 'coverage.json', counts)
    print('ROSTER', counts, flush=True)

    def detail(item):
        path = snapshots / (item['entry_page_id'] + '.json')
        if path.exists(): return item['name'], 'cached'
        page = api('entry_page?' + urlencode({'entry_page_id': item['entry_page_id']}))['page']
        # Preserve source columns and useful descriptive modules, not level tables.
        retained = []; removed = []
        for module in page.get('modules', []):
            name = module['name']
            if any(term in name for term in EXCLUDED): removed.append(name); continue
            components = []
            for c in module.get('components', []):
                if c['component_id'] in ('ascension', 'map', 'video_collection'): continue
                if c['component_id'] == 'talent':
                    d = json.loads(c['data'])
                    d['list'] = [{k: v for k, v in row.items() if k in ('key', 'title', 'desc')}
                                 for row in d.get('list', [])]
                    c = dict(c, data=json.dumps(d, ensure_ascii=False))
                components.append(c)
            if components: retained.append(dict(module, components=components))
        page['modules'] = retained
        # Remove the growth-stat filter, keep region/element/weapon/rarity taxonomy.
        page.get('filter_values', {}).pop('character_property', None)
        save(path, {'page': page, 'excluded_modules': removed,
                    'source_url': 'https://wiki.hoyolab.com/pc/genshin/entry/' + page['id'],
                    'api_url': API + 'entry_page?entry_page_id=' + page['id'],
                    'retrieved_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})
        return item['name'], 'ok'

    errors = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futures = {pool.submit(detail, item): item for item in roster}
        for n, future in enumerate(concurrent.futures.as_completed(futures), 1):
            try: print(n, *future.result(), flush=True)
            except Exception as exc:
                errors.append({'id': futures[future]['entry_page_id'], 'error': str(exc)})
                print('ERROR', errors[-1], flush=True)
    save(root / 'errors.json', errors)
    if errors: raise SystemExit(1)


if __name__ == '__main__':
    main()
