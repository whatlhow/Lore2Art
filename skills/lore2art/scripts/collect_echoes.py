#!/usr/bin/env python3
"""Collect the explicitly enumerated Echoes roster; cache and resume static pages.

This is a Fire Emblem Wiki source adapter, not a universal crawler. Source
portraits, official artwork and guest characters remain separate media scopes.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.parse import urljoin, unquote
from urllib.robotparser import RobotFileParser

from html_tree import Tree, Node
from lore import fetch, stamp
from reference_quality import original_file, eligible

ROSTER = 'https://fireemblemwiki.org/wiki/List_of_characters_in_Fire_Emblem_Echoes:_Shadows_of_Valentia'
GROUPS = ['Alm party', 'Celica party', 'Cipher DLC', 'Bosses', 'DLC bosses', 'Amiibo guests', 'Other named characters']


def cells(row):
    return [c for c in row.children if isinstance(c, Node) and c.tag in ('td','th')]


def full_image(url):
    # MediaWiki embeds the canonical file path before a thumbnail-size segment.
    if '/thumb/' in url:
        return url.replace('/thumb/', '/', 1).rsplit('/', 1)[0]
    return url


def discover(html):
    found = {}
    group_index = 0
    for table in Tree(html).root.descendants('table'):
        rows = list(table.descendants('tr'))
        if not rows or not rows[0].text.startswith('Portrait') or 'Name' not in rows[0].text:
            continue
        group = GROUPS[group_index]
        group_index += 1
        for row in rows[1:]:
            cols = cells(row)
            if len(cols) < 3:
                continue
            links = list(cols[1].descendants('a'))
            if not links or not links[0].attrs.get('href','').startswith('/wiki/'):
                continue
            name = re.sub(r'\s+', ' ', cols[1].text).strip()
            url = urljoin(ROSTER, links[0].attrs['href'])
            image = next(cols[0].descendants('img'), None)
            src = urljoin(ROSTER,image.attrs.get('src','')) if image else ''
            key = name.casefold()
            item = found.setdefault(key,dict(id='REF-echoes-'+re.sub('[^a-z0-9]+','-',key).strip('-'),
                                            name=name,page_url=url,groups=[],classes=[],portrait_url=full_image(src) if src else '',
                                            generic='Generic_portrait' in src,roster_source=ROSTER))
            if group not in item['groups']:
                item['groups'].append(group)
            if cols[2].text not in item['classes']:
                item['classes'].append(cols[2].text)
    if group_index != len(GROUPS):
        raise ValueError(f'Roster layout changed: expected {len(GROUPS)} groups, got {group_index}; inspect before collecting')
    return list(found.values())


def details(html, item):
    tree = Tree(html)
    fields = {}
    intro = ''
    personality = ''
    section = ''
    for node in tree.root.descendants():
        if node.tag in ('h2','h3'):
            section = node.text
        elif node.tag == 'p' and 'Personality' in section and len(personality) < 3000:
            personality += node.text+'\n'
        elif node.tag == 'p' and not intro and node.parent and ('mw-parser-output' in node.parent.attrs.get('class','')):
            if len(node.text) > 50:
                intro = node.text
    for table in tree.root.descendants('table'):
        if 'infobox' not in table.attrs.get('class',''):
            continue
        for row in table.descendants('tr'):
            cols = cells(row)
            if len(cols) == 2 and cols[0].tag == 'th':
                fields[cols[0].text] = cols[1].text
        break
    images = []
    seen = set()
    for image in tree.root.descendants('img'):
        url = urljoin(item['page_url'], image.attrs.get('src',''))
        filename = unquote(full_image(url).rsplit('/',1)[-1])
        if not re.match(r'FESoV_',filename,re.I):
            continue
        canonical = full_image(url)
        if canonical in seen:
            continue
        # Do not select some other character's art in a cross-title gallery.
        normalized = re.sub('[^a-z0-9]','',filename.casefold())
        namekey = re.sub('[^a-z0-9]','',item['name'].casefold())
        aliases = {'Conrad': ('maskedknight',)}
        matches_alias = any(alias in normalized for alias in aliases.get(item['name'],()))
        if namekey not in normalized and not matches_alias and item['name'] not in ('The Creation','Brigand Boss'):
            continue
        seen.add(canonical)
        parent = image.parent
        file_page = urljoin(item['page_url'],parent.attrs.get('href','')) if parent and parent.tag=='a' else item['page_url']
        images.append(dict(url=canonical,file_page=file_page,caption=filename,role='official-artwork-candidate',verified=False,
                           author='Hidari / Nintendo / Intelligent Systems; see file page',license='unknown; copyrighted source artwork',
                           media_work='Fire Emblem Echoes: Shadows of Valentia',supports=[],does_not_support=['unseen body parts']))
        if len(images) == 2:
            break
    return dict(fields=fields,intro=intro,personality=personality,artwork_candidates=images)


class Reader:
    def __init__(self, root):
        self.root = root
        self.policies = {}
        self.last = {}

    def get(self, url, cache):
        if cache.exists():
            return cache.read_bytes()
        host = '/'.join(url.split('/')[:3])
        if host not in self.policies:
            parser = RobotFileParser()
            from urllib.error import HTTPError
            try:
                raw = fetch(host+'/robots.txt',500000)
                parser.parse(raw.decode('utf-8',errors='replace').splitlines())
            except HTTPError as e:
                if e.code not in (404,410):
                    raise
                parser.parse([])
            self.policies[host] = parser
        policy = self.policies[host]
        if not policy.can_fetch('Lore2Art',url):
            raise ValueError('robots.txt denied: '+url)
        delay = max(1,policy.crawl_delay('Lore2Art') or policy.crawl_delay('*') or 1)
        if delay > 30:
            raise ValueError('Source requires scheduled collection: '+url)
        time.sleep(max(0,self.last.get(host,0)+delay-time.monotonic()))
        self.last[host] = time.monotonic()
        data = fetch(url,20000000)
        cache.parent.mkdir(parents=True,exist_ok=True)
        cache.write_bytes(data)
        return data


def download_candidate(reader, root, candidate):
    """Resolve the file page before caching art; pixel eligibility is not visual QA."""
    candidate = dict(candidate)
    page = candidate.get('file_page', '')
    if '/File:' in page:
        page_key = hashlib.sha256(page.encode()).hexdigest()
        raw = reader.get(page, root/'file-pages'/(page_key+'.html'))
        candidate['url'] = original_file(raw.decode('utf-8'), page)
        candidate['original_file_resolved'] = True
    url = candidate['url']
    digestname = hashlib.sha256(url.encode()).hexdigest()
    suffix = Path(url.split('?')[0]).suffix.lower()
    if suffix not in ('.png','.jpg','.jpeg','.webp','.gif'):
        suffix = '.png'
    data = reader.get(url, root/'images'/(digestname+suffix))
    candidate.update(eligible(data),package_path='images/'+digestname+suffix,
                     sha256=hashlib.sha256(data).hexdigest())
    return candidate


def collect(root):
    root.mkdir(parents=True,exist_ok=True)
    reader = Reader(root)
    raw = reader.get(ROSTER,root/'roster.html')
    roster = discover(raw.decode('utf-8'))
    (root/'discovery.json').write_text(json.dumps(roster,ensure_ascii=False,indent=2),encoding='utf-8')
    results = []
    for index,item in enumerate(roster):
        result = dict(item)
        errors = []
        if not item['generic'] and 'Amiibo guests' not in item['groups']:
            try:
                raw = reader.get(item['page_url'],root/'cache'/(item['id']+'.html'))
                result.update(details(raw.decode('utf-8'),item))
                result['page_sha256'] = hashlib.sha256(raw).hexdigest()
            except Exception as e:
                errors.append(dict(phase='detail-page',error=str(e)))
        result.setdefault('fields',{})
        candidates = result.pop('artwork_candidates',[])
        if item['portrait_url']:
            candidates.append(dict(url=item['portrait_url'],file_page=item['page_url'],caption='Echoes in-game portrait',
                                    role='portrait',verified=False,author='Nintendo / Intelligent Systems',license='unknown; copyrighted game asset',
                                    media_work='Fire Emblem Echoes: Shadows of Valentia',supports=['visible face'],does_not_support=['full-body proportions','costume below crop']))
        result['images'] = []
        for candidate in candidates:
            try:
                result['images'].append(download_candidate(reader, root, candidate))
            except Exception as e:
                errors.append(dict(phase='image',url=candidate['url'],error=str(e)))
        result['errors'] = errors
        results.append(result)
        (root/'collected.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
        if (index+1)%5==0 or errors:
            print(json.dumps(dict(progress=index+1,total=len(roster),name=item['name'],images=len(result['images']),errors=errors)),flush=True)
    manifest = dict(collected_at=stamp(),roster_url=ROSTER,discovered=len(roster),processed=len(results),
                    records_with_images=sum(bool(r['images']) for r in results),images=sum(len(r['images']) for r in results),
                    detail_failures=sum(any(e['phase']=='detail-page' for e in r['errors']) for r in results),
                    coverage_note='All enumerated rows after name deduplication; generic units and amiibo guests explicitly classified. Completeness does not imply all art is full-body or visually verified.')
    (root/'coverage.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(manifest),flush=True)


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    collect(args.output.resolve())
