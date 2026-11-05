"""Build a resumable character reference library from public Miyoushe wiki data.

Uses the API and app_sn exposed by the supplied page's public frontend.
No account, cookies or authentication; no progression/guide modules in delivery.
"""
import argparse
import concurrent.futures
import hashlib
import html
import json
from pathlib import Path
import re
import time
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen

from reference_quality import image_size

API = 'https://act-api-takumi-static.mihoyo.com/common/blackboard/sr_wiki'
HOME = 'https://bbs.mihoyo.com/'


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json.dumps(value, ensure_ascii=False, indent=2).encode('utf8'))


def get(url):
    if urlsplit(url).scheme != 'https':
        raise ValueError('Public HTTPS only')
    req = Request(url, headers={'User-Agent': 'Lore2Art/1.0 (personal reference library)', 'Referer': HOME})
    with urlopen(req, timeout=45) as response:
        return response.read()


def clean(value):
    value = re.sub(r'\\+n', '\n', str(value or ''))
    value = re.sub(r'<(?:br\s*/?|/p|/div|/tr|/li|/summary)>', '\n', value)
    return html.unescape(re.sub('<[^>]+>', '', value)).strip()


def legacy_parts(content):
    for tab in content.get('contents', []):
        for encoded in re.findall(r'data-data="([^"]+)"', tab['text']):
            for part in json.loads(unquote(html.unescape(encoded))):
                yield tab['name'], part


def parse(content):
    template = content.get('rpg_new_tmp_content') or {}
    info, stories, voices, gallery, excluded = {}, [], [], [], []
    base = template.get('base', {}).get('userInfo', {})
    introduction = ''
    if template:
        for module in template.get('modules', []):
            name = module['name']
            if name not in ('角色信息', '角色故事', '角色语音', '角色画廊'):
                excluded.append(name)
                continue
            for component in module.get('components', []):
                data = json.loads(component.get('data') or '{}')
                if name == '角色信息':
                    for row in data.get('list', []):
                        for side in ('left', 'right'):
                            key, value = row.get(side+'Key'), row.get(side+'Value')
                            if key and value:
                                info[clean(key)] = clean(value)
                elif name == '角色故事':
                    introduction = clean(data.get('detail', ''))
                    stories.extend(dict(title=clean(r.get('tabName')), text=clean(r.get('desc')))
                                   for r in data.get('list', []) if clean(r.get('desc')))
                elif name == '角色语音':
                    for tab in data.get('list', []):
                        rows = [dict(category=r.get('type'), title=clean(r.get('name')), text=clean(r.get('content')))
                                for r in tab.get('table', []) if clean(r.get('content'))]
                        if rows:
                            voices.append(dict(language=tab.get('tabName'), cv=tab.get('cvName'), rows=rows))
                else:
                    for tab in data.get('list', []):
                        if tab.get('tabName') == '图片':
                            gallery.extend(r for r in tab.get('table', []) if r.get('image'))
    else:
        for tab, part in legacy_parts(content):
            kind, data = part['partKey'], part['data']
            if kind == 'newMain':
                base = dict(name=data.get('name'), figurePath=data.get('pc'), rarity=data.get('star'))
                for row in data.get('mainFields', []):
                    for side in ('L', 'R'):
                        if row.get('name'+side):
                            info[clean(row['name'+side])] = clean(row.get('value'+side))
            elif tab == '角色百科' and kind == 'desc' and clean(data.get('title')) == '角色故事':
                introduction = clean(data.get('text'))
                stories.append(dict(title='角色故事（旧模板全文）', text=introduction))
            elif tab == '角色百科' and kind == 'voiceTab':
                for group in data.get('attr', []):
                    voices.append(dict(language=group.get('name_'), cv=group.get('name_'),
                                       rows=[dict(title=clean(r.get('name')), text=clean(r.get('content')))
                                             for r in group.get('items', []) if clean(r.get('content'))]))
            elif tab == '角色百科' and kind == 'painting':
                gallery.extend(dict(name=r.get('name'), image=r.get('image'), source='旧模板角色绘图栏目')
                               for r in data.get('painting', []))
            else:
                excluded.append(tab+'/'+kind)
    labelled = [r for r in gallery if '立绘' in r.get('name', '') and '光锥' not in r.get('name', '')
                and r.get('source') in ('官方', '旧模板角色绘图栏目')]
    # This named field is the full figure in the public character template, not icon.
    # Audited exception: Kafka's gallery labels another composition as role art.
    if content['id'] == 1298:
        labelled = []
    candidates = labelled or ([dict(image=base['figurePath'], name='角色模板 figurePath', source='角色模板立绘字段')]
                             if base.get('figurePath') else [])
    return dict(base=base, facts=info, introduction=introduction, stories=stories, voices=voices,
                gallery_metadata=gallery, candidates=candidates, excluded_modules=excluded)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.output
    snapshots, art = root/'snapshots', root/'art'
    snapshots.mkdir(parents=True, exist_ok=True)
    art.mkdir(exist_ok=True)
    roster_raw = get(API+'/v1/home/content/list?app_sn=sr_wiki&channel_id=18')
    (root/'channel.json').write_bytes(roster_raw)
    response = json.loads(roster_raw)
    if response.get('retcode') != 0:
        raise ValueError(response)
    channel = response['data']['list'][0]
    assert channel['id'] == 18 and not channel['children']
    roster = channel['list']
    assert len({r['content_id'] for r in roster}) == len(roster)
    save(root/'roster.json', roster)

    def collect(row):
        cid = str(row['content_id'])
        result = dict(id=cid, name=row['title'], source_url=HOME+'sr/wiki/content/'+cid+'/detail', errors=[])
        try:
            f = snapshots/(cid+'.json')
            if not f.exists():
                f.write_bytes(get(API+'/v1/content/info?app_sn=sr_wiki&content_id='+cid))
            data = json.loads(f.read_bytes())
            if data.get('retcode') != 0:
                raise ValueError(data.get('message'))
            content = data['data']['content']
            result.update(parse(content), source_version=content['version'], source_modified=content['mtime'], images=[])
            for candidate in result['candidates']:
                url = candidate['image']
                cache = art/(hashlib.sha256(url.encode()).hexdigest()+'.png')
                try:
                    if not cache.exists():
                        cache.write_bytes(get(url))
                    raw = cache.read_bytes()
                    width, height = image_size(raw)
                    if not width or not height:
                        raise ValueError('Unrecognized image')
                    result['images'].append(dict(path=str(cache), source_url=url,
                        evidence=candidate['name'], source_label=candidate['source'],
                        width=width, height=height, bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                        format='png' if raw.startswith(b'\x89PNG') else 'other'))
                except Exception as exc:
                    result['errors'].append(dict(url=url, error=str(exc)))
            if not result['images'] and result.get('base', {}).get('figurePath'):
                result['errors'].append(dict(error='Main image unavailable; retained in missing report'))
        except Exception as exc:
            result['errors'].append(dict(error=str(exc)))
        save(root/'parsed'/(cid+'.json'), result)
        return result

    results = []
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for i, row in enumerate(pool.map(collect, roster), 1):
            results.append(row)
            print(i, row['name'], len(row.get('images', [])), 'images', len(row['errors']), 'errors', flush=True)
    save(root/'results.json', results)
    print('DONE', len(results), 'entries;', sum(len(r.get('images', [])) for r in results), 'images', flush=True)


if __name__ == '__main__':
    main()
