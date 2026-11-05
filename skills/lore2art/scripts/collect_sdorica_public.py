"""Build a resumable Sdorica source index from public community exports.

No game API, authentication or blocked BWIKI requests are performed here.
"""
import argparse
import csv
import concurrent.futures
import hashlib
import json
from pathlib import Path
import re
import time
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from reference_quality import image_size

REPO = 'https://github.com/stu43005/sdorica-wiki-bot/tree/data'
HOST = 'https://d2a7ryqx23ztyg.cloudfront.net/'


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf8')


def read_sources(root):
    heroes = json.loads((root/'community-Heroes.json').read_text(encoding='utf-8-sig'))
    assets = set(json.loads((root/'community-uploaded_assets.json').read_text(encoding='utf-8-sig')))
    sections = {}; section = None
    with (root/'community-localization-chinese-only.csv').open(encoding='utf-8-sig', newline='') as f:
        for row in csv.reader(f):
            if len(row)<2: continue
            if row[0]=='##### Table #####':
                section=row[1]; sections[section]={}
            elif section and row[0] not in ('Key','String','##### Data #####'):
                sections[section][row[0]]=row[1].replace('\\n','\n')
    info=sections['HeroInfo']; entries=[]
    for hero in heroes:
        if not hero.get('enable'): continue
        entry={k:hero[k] for k in ('id','enName','fullname','gender','model','name','scName','series','slot')}
        entry['scName']=entry['scName'].strip(); entry['stages']=[]; entry['assets']=[]
        for stage in hero['skillSets']:
            if stage['type']!='Normal' or stage['rank'] not in ('一階','三階'): continue
            model=stage['model']; rank=1 if stage['rank']=='一階' else 3
            entry['stages'].append(dict(stage=rank,model=model,title=stage['name'],
                introduction=info.get(model+'_info1',''), facts_text=info.get(model+'_info2','')))
            matches=sorted(a for a in assets if a.startswith('assets/game/character/character_image/figure/') and
                           a.rsplit('/',1)[-1].rsplit('.',1)[0]==model+'_figure')
            if matches:
                a=matches[0]; url=HOST+a.rsplit('.',1)[0].lower()+'.webp'
                entry['assets'].append(dict(role='character-art',stage=rank,asset_path=a,url=url,
                    evidence=f'Heroes.json skillSets: {model}, rank={stage["rank"]}, type=Normal; uploaded_assets.json exact figure path'))
            else:
                entry.setdefault('missing',[]).append(dict(role='character-art',stage=rank,reason='公开资产清单没有此阶段全立绘'))
        sig=next((a for a in sorted(assets) if '/autograph/' in a and a.rsplit('/',1)[-1].rsplit('.',1)[0]==hero['model']+'_ag'),None)
        if sig:
            entry['assets'].append(dict(role='character-signature',stage=None,asset_path=sig,
                url=HOST+sig.rsplit('.',1)[0].lower()+'.webp',evidence='uploaded_assets.json exact autograph path'))
        entries.append(entry)
    return entries


def collect(root):
    entries=read_sources(root); cache=root/'public-art'; cache.mkdir(exist_ok=True)
    blocked=threading.Event(); count=0
    def collect_entry(entry):
        for asset in entry['assets']:
            key=hashlib.sha256(asset['url'].encode()).hexdigest(); path=cache/(key+'.webp')
            if not path.exists() and blocked.is_set():
                asset['error']='本次采集已因源限制停止'; continue
            try:
                if not path.exists():
                    time.sleep(.3)
                    with urlopen(Request(asset['url'],headers={'User-Agent':'Lore2Art/1.0'}),timeout=45) as response:
                        raw=response.read()
                    w,h=image_size(raw)
                    if not w or not h: raise ValueError('响应不是可识别图片')
                    path.write_bytes(raw)
                raw=path.read_bytes(); w,h=image_size(raw)
                asset.update(path=str(path),width=w,height=h,sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw))
            except HTTPError as exc:
                asset['error']=f'HTTP {exc.code}'
                if exc.code in (401,403,429,567): blocked.set()
            except Exception as exc:
                asset['error']=str(exc)
        return entry
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        for entry in pool.map(collect_entry, entries):
            count+=sum('path' in a for a in entry['assets'])
            save(root/'public-results.json',entries)
            print(entry['scName'],count,'images','BLOCKED' if blocked.is_set() else '',flush=True)
    save(root/'public-results.json',entries)
    print('DONE',len(entries),'entries',count,'images',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--output',type=Path,required=True)
    collect(parser.parse_args().output)
