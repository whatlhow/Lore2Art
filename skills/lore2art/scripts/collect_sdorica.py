"""Resume Sdorica BWIKI character pages, labelled stage art and signatures."""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import re
import threading
import time
from urllib.error import HTTPError
from urllib.parse import quote, unquote, urljoin
from urllib.request import Request, urlopen

from html_tree import Tree, Node
from reference_quality import image_size

HOME='https://wiki.biligame.com/wanxiang/'
GROUPS=('常驻','SP','联动','MZ','OS')
ACCESS_STOP=threading.Event()


def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(json.dumps(data,ensure_ascii=False,indent=2).encode('utf8'))


def get(url):
    if ACCESS_STOP.is_set():raise RuntimeError('来源访问限制已触发，停止本次自动采集')
    time.sleep(.5)
    try:
        with urlopen(Request(url,headers={'User-Agent':'Lore2Art/1.0 (personal reference library)'}),timeout=40) as r:
            return r.read()
    except HTTPError as exc:
        if exc.code in (401,403,429,567):ACCESS_STOP.set()
        raise


def children(node,tag=None,cls=None):
    return [c for c in node.children if isinstance(c,Node) and (not tag or c.tag==tag)
            and (not cls or cls in c.attrs.get('class','').split())]


def full_image(im):
    url=urljoin(HOME,im.attrs.get('data-src') or im.attrs.get('src',''))
    if '/thumb/' in url:url=url.replace('/thumb/','/',1).rsplit('/',1)[0]
    return url


def parse_page(html,name):
    root=Tree(html).root
    container=next((n for n in root.descendants('div') if n.attrs.get('id')=='roleDetails'),None)
    if container is None:raise ValueError('缺少roleDetails，须人工检查，不猜测阶段')
    nav=children(container,'ul')[0]
    labels=[n.text.strip() for n in children(nav,'li')]
    panels=children(container,cls='tab_con')
    if len(labels)!=len(panels):raise ValueError('页签与阶段面板数量不符')
    stages=[];excluded=[]
    for label,panel in zip(labels,panels):
        if label not in ('一阶','三阶'):
            excluded.append(label);continue
        facts={};introduction='';candidates=[]
        for im in panel.descendants('img'):
            caption=im.attrs.get('alt','')
            if caption.startswith('立绘-'):
                candidates.append(dict(role='character-art',caption=caption,url=full_image(im),stage=1 if label=='一阶' else 3,
                                       stage_label=label,evidence='roleDetails明确页签：'+label))
        for table in panel.descendants('table'):
            headers=[n.text.strip() for n in table.descendants('th')]
            if not any(k in headers for k in ('年龄','身高','配音')):continue
            for row in table.descendants('tr'):
                cells=children(row)
                cells=[n for n in cells if n.tag in ('th','td')]
                if len(cells)==1 and not introduction:
                    paragraphs=[n.text for n in cells[0].descendants('p') if n.text.strip()]
                    introduction='\n'.join(paragraphs) or cells[0].text
                elif len(cells)>=2:
                    key,value=cells[0].text.strip(),cells[1].text.strip()
                    if key:facts[key]=value
            for im in table.descendants('img'):
                if im.attrs.get('alt','').startswith('签名-'):
                    candidates.append(dict(role='character-signature',caption=im.attrs['alt'],url=full_image(im),stage=None,
                                           stage_label=label,evidence='人物资料表中的签名图，非主立绘'))
            break
        role_name=next((n.text for n in panel.descendants('div') if n.attrs.get('id')=='roleName'),name)
        stages.append(dict(label=label,stage=1 if label=='一阶' else 3,title=role_name,introduction=introduction,facts=facts,candidates=candidates))
    cat=next((n for n in root.descendants('div') if n.attrs.get('id')=='mw-normal-catlinks'),None)
    categories=[a.text for a in cat.descendants('a')] if cat else []
    revision=re.search(r'"wgRevisionId":(\d+)',html)
    return dict(stages=stages,excluded_stages=excluded,source_categories=categories,source_revision=int(revision.group(1)) if revision else None)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);ap.add_argument('--db');args=ap.parse_args()
    root=args.output;root.mkdir(parents=True,exist_ok=True)
    if (root/'access-error.html').exists():
        raise RuntimeError('该缓存记录了站点安全拦截。请先由用户/站点恢复访问，不自动重试或切换路径。')
    if args.db:
        from lore import Library
        lib=Library(args.db);site=lib.record_site_use(HOME+'首页','哔哩哔哩游戏百科','万象物语','library-build')
        lib.set_source(dict(site,enabled=True,user_provided=True,provided_url=HOME+quote('首页')));lib.db.close()
    f=root/'home.html'
    if not f.exists():f.write_bytes(get(HOME+quote('首页')))
    tree=Tree(f.read_text(encoding='utf8')).root
    catalog=next(n for n in tree.descendants('div') if n.attrs.get('id')=='details')
    labels=[n.text.strip() for n in children(children(catalog,'ul')[0],'li')]
    home_rows={}
    excluded=[]
    for label,panel in zip(labels,children(catalog,cls='tab_con')):
        if label not in GROUPS:excluded.append(label);continue
        for a in panel.descendants('a'):
            name=a.attrs.get('title','');href=a.attrs.get('href','')
            if name and href.startswith('/wanxiang/') and ':' not in unquote(href):
                home_rows[name]=dict(name=name,category=label,url=urljoin(HOME,href))
    f=root/'category.json'
    data=json.loads(f.read_text(encoding='utf8')) if f.exists() else json.loads(get(HOME+'api.php?action=query&format=json&list=categorymembers&cmtitle='+quote('分类:角色')+'&cmlimit=500'))
    save(f,data)
    if data.get('continue'):raise ValueError('分类存在续页，须先实现并核对分页，不能称完整')
    roster=[]
    for row in data['query']['categorymembers']:
        if row['ns']!=0:continue
        name=row['title'];entry=home_rows.get(name,dict(name=name,category='DR' if name.endswith('DR') else '分类新增待核',url=HOME+quote(name)))
        roster.append(dict(entry,pageid=row['pageid']))
    save(root/'roster.json',roster)
    save(root/'scope.json',dict(source_category='分类:角色',expected=len(roster),homepage_count=len(home_rows),
                               category_additions=[r['name'] for r in roster if r['name'] not in home_rows],
                               included_categories=list(GROUPS)+['DR'],excluded=excluded,stages=[1,3]))
    (root/'snapshots').mkdir(exist_ok=True);(root/'art').mkdir(exist_ok=True)
    print('ROSTER',len(roster),'homepage',len(home_rows),flush=True)

    def collect(row):
        cid=str(row['pageid']);f=root/'snapshots'/(cid+'.html');result=dict(row,errors=[],images=[])
        try:
            if not f.exists():f.write_bytes(get(row['url']))
            result.update(parse_page(f.read_text(encoding='utf8'),row['name']))
            candidates=[];seen=set()
            for stage in result['stages']:
                for image in stage['candidates']:
                    if image['url'] in seen:continue
                    seen.add(image['url']);candidates.append(image)
            hashes=set()
            for candidate in candidates:
                url=candidate['url'];cache=root/'art'/(hashlib.sha256(url.encode()).hexdigest()+'.asset')
                try:
                    if not cache.exists():cache.write_bytes(get(url))
                    raw=cache.read_bytes();w,h=image_size(raw);sha=hashlib.sha256(raw).hexdigest()
                    if not w or not h:raise ValueError('无法识别图片')
                    if sha in hashes:continue
                    hashes.add(sha)
                    result['images'].append(dict(candidate,path=str(cache),width=w,height=h,bytes=len(raw),sha256=sha))
                except Exception as exc:result['errors'].append(dict(url=url,error=str(exc)))
        except Exception as exc:result['errors'].append(dict(page=row['url'],error=str(exc)))
        save(root/'parsed'/(cid+'.json'),result)
        return result
    rows=[]
    with concurrent.futures.ThreadPoolExecutor(1) as pool:
        for i,row in enumerate(pool.map(collect,roster),1):
            rows.append(row)
            if i%10==0 or row['errors']:print(i,row['name'],len(row['images']),'images',len(row['errors']),'errors',flush=True)
    save(root/'results.json',rows)
    print('DONE',len(rows),'entries',sum(len(r['images']) for r in rows),'images',flush=True)


if __name__=='__main__':main()
