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


def site_home(url):
    parsed=urlsplit(url);host=(parsed.hostname or '').lower()
    aliases={'mobile.moegirl.org.cn':'zh.moegirl.org.cn','m.moegirl.org.cn':'zh.moegirl.org.cn',
             'www.github.com':'github.com','zh.m.wikipedia.org':'zh.wikipedia.org','en.m.wikipedia.org':'en.wikipedia.org'}
    host=aliases.get(host,host)
    port=':'+str(parsed.port) if parsed.port and parsed.port not in (80,443) else ''
    return 'https://'+host+port+'/'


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
        CREATE TABLE IF NOT EXISTS source_reviews (
          source_id TEXT NOT NULL, version INTEGER NOT NULL, body TEXT NOT NULL,
          PRIMARY KEY(source_id,version));
        CREATE TABLE IF NOT EXISTS website_groups (name TEXT PRIMARY KEY);
        ''')
        # Additive migration: preserve existing source choices and reference data.
        columns = {r[1] for r in self.db.execute('PRAGMA table_info(sources)')}
        for name in ('text_priority', 'image_priority'):
            if name not in columns:
                self.db.execute(f'ALTER TABLE sources ADD COLUMN {name} INTEGER DEFAULT 100')
        for name, declaration in (('user_provided','INTEGER NOT NULL DEFAULT 0'),
                                  ('provided_url',"TEXT NOT NULL DEFAULT ''"),('notes',"TEXT NOT NULL DEFAULT ''"),
                                  ('scope',"TEXT NOT NULL DEFAULT 'project'"),('site_url',"TEXT NOT NULL DEFAULT ''"),
                                  ('group_name',"TEXT NOT NULL DEFAULT ''")):
            if name not in columns:
                self.db.execute(f'ALTER TABLE sources ADD COLUMN {name} {declaration}')
        self.db.commit()

    def init(self):
        templates = [
            ('manual', '人工整理／自有资料', 'manual', '', 1),
            ('wikipedia-zh', '中文维基百科', 'mediawiki', 'https://zh.wikipedia.org/w/api.php', 0),
            ('moegirl', '萌娘百科（需验证 API）', 'mediawiki', '', 0),
            ('endfield', '终末地 Wiki（请选择具体站点／API）', 'mediawiki', '', 0),
            ('starrail', '星穹铁道 Wiki（请选择具体站点／API）', 'mediawiki', '', 0),
        ]
        self.db.executemany('INSERT OR IGNORE INTO sources(id,name,kind,endpoint,enabled) VALUES(?,?,?,?,?)', templates)
        self.db.commit()
        self.ensure_builtin_sites()
        return self.sources()

    def ensure_builtin_sites(self):
        """Seed example homepages, without inventing visits or resetting preferences."""
        with self.db:
            self.db.execute("UPDATE sources SET enabled=1, notes=? WHERE scope='site' AND notes=?",
                ('内置网站示例；默认启用，启用不等于已验证采集接口。不限作品或美术领域。', '内置网站示例；默认停用，启用不等于已验证采集接口。不限作品或美术领域。'))
        templates=json.loads(Path(__file__).with_name('builtin-sites.json').read_text(encoding='utf8'))
        for example in templates:
            home=example['home']
            if any(s['scope']=='site' and site_home(s['site_url'])==home for s in self.sources()):continue
            self.set_source(dict(id='site-'+hashlib.sha256(home.encode()).hexdigest()[:16],
                name=example['name'],kind='public-web',endpoint=home,site_url=home,scope='site',
                enabled=True,group_name='内置示例',text_priority=100,image_priority=100,
                notes='内置网站示例；默认启用，启用不等于已验证采集接口。不限作品或美术领域。'))

    def sources(self):
        result=[dict(zip(('id', 'name', 'kind', 'endpoint', 'enabled', 'text_priority', 'image_priority','user_provided','provided_url','notes','scope','site_url','group_name'), row))
                for row in self.db.execute('SELECT id,name,kind,endpoint,enabled,text_priority,image_priority,user_provided,provided_url,notes,scope,site_url,group_name FROM sources ORDER BY id')]
        project=self.projects().active()
        for s in result:s['project_enabled']=bool(s['enabled']) if s['scope']=='site' else s['id'] in project['source_ids'] if project else bool(s['enabled'])
        return result

    def projects(self):
        if not hasattr(self,'_projects'):
            from projects import Projects
            self._projects=Projects(self)
        return self._projects

    def reorder_source(self, purpose, sid, before_id=None, action='before'):
        if purpose not in ('text','image') or action not in ('before','top','up','down'):
            raise ValueError('无效的来源排序操作')
        key=purpose+'_priority'
        project=self.projects().active()
        is_site=self.source(sid,active=False)['scope']=='site'
        items=sorted((s for s in self.sources() if s['scope']=='site' and s[key] is not None),key=lambda s:(s[key],s['id'])) if is_site else self.source_plan(purpose) if project else sorted((s for s in self.sources() if s[key] is not None),key=lambda s:(s[key],s['id']))
        ids=[s['id'] for s in items]
        if sid not in ids:
            raise ValueError('该来源未用于当前用途；请先在设置中启用此用途')
        if before_id is not None and before_id not in ids:
            raise ValueError('目标来源不存在或未用于当前用途')
        index=ids.index(sid)
        if action=='up':
            if index:ids[index-1],ids[index]=ids[index],ids[index-1]
        elif action=='down':
            if index+1<len(ids):ids[index+1],ids[index]=ids[index],ids[index+1]
        elif action=='top':ids.remove(sid);ids.insert(0,sid)
        elif before_id!=sid:
            ids.remove(sid);ids.insert(ids.index(before_id) if before_id is not None else len(ids),sid)
        if len(ids)>999:raise ValueError('来源数量超过排序范围')
        if project and not is_site:self.projects().order_sources(purpose,ids)
        else:
            with self.db:self.db.executemany(f'UPDATE sources SET {key}=? WHERE id=?',[(i+1,k) for i,k in enumerate(ids)])
        return self.sources()

    def source_reviews(self, sid):
        return [json.loads(row[0]) for row in self.db.execute(
            'SELECT body FROM source_reviews WHERE source_id=? ORDER BY version DESC',(sid,))]

    def save_source_review(self, sid, body):
        self.source(sid,active=False)
        if not body.get('page_url') or not isinstance(body.get('findings'),dict):
            raise ValueError('来源总结需要page_url和findings对象')
        self.db.execute('BEGIN IMMEDIATE')
        try:
            version=self.db.execute('SELECT COALESCE(MAX(version),0)+1 FROM source_reviews WHERE source_id=?',(sid,)).fetchone()[0]
            review=dict(body,source_id=sid,version=version,created_at=stamp())
            self.db.execute('INSERT INTO source_reviews VALUES(?,?,?)',(sid,version,dump(review)))
            self.db.commit()
            return review
        except Exception:
            self.db.rollback();raise

    def source_plan(self, purpose):
        if purpose not in ('text', 'image'):
            raise ValueError('来源用途需要 text 或 image')
        key = purpose + '_priority'
        sites=[s for s in self.sources() if s['scope']=='site' and (s['enabled'] or s['notes'] not in ('内置网站示例；默认停用，启用不等于已验证采集接口。不限作品或美术领域。', '内置网站示例；默认启用，启用不等于已验证采集接口。不限作品或美术领域。'))]
        if sites:
            return sorted((s for s in sites if s['enabled'] and s[key] is not None),key=lambda s:(s[key],s['id']))
        project=self.projects().active();order={sid:i for i,sid in enumerate(project.get('source_order',{}).get(purpose,[]))} if project else {}
        return sorted((s for s in self.sources() if s['enabled'] and s['project_enabled'] and s[key] is not None),
                      key=lambda s:(0,order[s['id']]) if s['scope']!='site' and s['id'] in order else (1,s[key],s['id']))

    def source(self, sid, active=True):
        s = next((s for s in self.sources() if s['id'] == sid), None)
        if not s:
            raise ValueError('源不存在: ' + sid)
        if active and not s['enabled']:
            raise ValueError('源已停用: ' + sid)
        if active and not s['project_enabled']:
            raise ValueError('当前创作项目未选用该来源: '+sid)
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
        old = next((v for v in self.sources() if v['id'] == s['id']), {})
        group_name=s.get('group_name',old.get('group_name',''))
        if not isinstance(group_name,str) or len(group_name)>80:raise ValueError('分组名需为80字以内的文本')
        group_name=group_name.strip()
        scope=s.get('scope',old.get('scope','project'))
        if scope not in ('site','project'):raise ValueError('来源范围需为site或project')
        site_url=s.get('site_url',old.get('site_url',''))
        if scope=='site':
            parsed=urlsplit(site_url or endpoint)
            if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password:
                raise ValueError('百科网站需要公开HTTPS主页')
            site_url=site_home(site_url or endpoint)
            if s['kind']=='manual':raise ValueError('百科网站不能是人工资料库')
            if s['kind']=='public-web':endpoint=site_url
            duplicate=self.db.execute("SELECT id FROM sources WHERE scope='site' AND site_url=? AND id<>?",(site_url,s['id'])).fetchone()
            if duplicate:raise ValueError('这个百科网站已登记，请编辑已有入口')
        user_provided=int(bool(s.get('user_provided',old.get('user_provided',False))))
        provided_url=s.get('provided_url',old.get('provided_url',''))
        notes=s.get('notes',old.get('notes',''))
        if old and bool(s.get('enabled'))!=bool(old.get('enabled')) and notes=='内置网站示例；默认停用，启用不等于已验证采集接口。不限作品或美术领域。':
            notes+=' 已配置启停。'
        if not isinstance(provided_url,str) or not isinstance(notes,str):
            raise ValueError('用户提供网址及备注需为文本')
        if provided_url:
            parsed=urlsplit(provided_url)
            if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password:
                raise ValueError('用户提供网址需要公开HTTPS地址')
        priorities = []
        for key in ('text_priority', 'image_priority'):
            value = s.get(key, old.get(key, 100))
            if value is not None and (type(value) is not int or not 1 <= value <= 999):
                raise ValueError('来源优先级需为1至999的整数；null表示不用作该用途')
            priorities.append(value)
        self.db.execute('''INSERT INTO sources(id,name,kind,endpoint,enabled,text_priority,image_priority,user_provided,provided_url,notes)
                        VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,kind=excluded.kind,
                        endpoint=excluded.endpoint,enabled=excluded.enabled,text_priority=excluded.text_priority,
                        image_priority=excluded.image_priority,user_provided=excluded.user_provided,
                        provided_url=excluded.provided_url,notes=excluded.notes''',
                        (s['id'], s['name'], s['kind'], endpoint, int(bool(s.get('enabled'))), *priorities,user_provided,provided_url,notes))
        self.db.commit()
        with self.db:self.db.execute('UPDATE sources SET scope=?,site_url=?,group_name=? WHERE id=?',(scope,site_url,group_name,s['id']))
        return self.source(s['id'], active=False)

    def set_websites_enabled(self, ids, enabled):
        if type(enabled) is not bool or not isinstance(ids,list) or not ids or any(not isinstance(s,str) for s in ids):
            raise ValueError('需要网站ID列表和布尔启用状态')
        sites={s['id']:s for s in self.sources() if s['scope']=='site'}
        if set(ids)-sites.keys():raise ValueError('只能批量开关百科网站')
        if enabled and any(not sites[s]['endpoint'] for s in ids):raise ValueError('存在未配置采集入口的网站')
        with self.db:
            self.db.executemany('UPDATE sources SET enabled=? WHERE id=?',[(int(enabled),s) for s in set(ids)])
            self.db.executemany("UPDATE sources SET notes=notes||' 已配置启停。' WHERE id=? AND notes=?",[(s,'内置网站示例；默认停用，启用不等于已验证采集接口。不限作品或美术领域。') for s in set(ids)])
        return self.sources()

    def website_groups(self):
        return sorted({r[0] for r in self.db.execute("SELECT name FROM website_groups UNION SELECT group_name FROM sources WHERE scope='site' AND group_name<>''")})

    def edit_website_group(self, name, ids=None, old_name='', delete=False):
        if not isinstance(name,str) or not name.strip() or len(name)>80 or name.strip()=='未分组':
            raise ValueError('分组名需为1至80字，且不能使用未分组')
        name=name.strip()
        if not isinstance(old_name,str):raise ValueError('原分组名无效')
        known=self.website_groups()
        if delete:
            if name not in known:raise ValueError('分组不存在')
            with self.db:
                self.db.execute("UPDATE sources SET group_name='' WHERE scope='site' AND group_name=?",(name,))
                self.db.execute('DELETE FROM website_groups WHERE name=?',(name,))
        else:
            if old_name and old_name not in known:raise ValueError('原分组不存在')
            if name!=old_name and name in known:raise ValueError('分组名已存在')
            sites={s['id'] for s in self.sources() if s['scope']=='site'}
            if not isinstance(ids,list) or any(not isinstance(s,str) for s in ids) or set(ids)-sites:
                raise ValueError('分组成员需为百科网站ID列表')
            with self.db:
                if old_name:
                    self.db.execute("UPDATE sources SET group_name='' WHERE scope='site' AND group_name=?",(old_name,))
                    self.db.execute('DELETE FROM website_groups WHERE name=?',(old_name,))
                self.db.execute('INSERT INTO website_groups(name) VALUES(?)',(name,))
                self.db.executemany('UPDATE sources SET group_name=? WHERE id=?',[(name,s) for s in set(ids)])
        return self.website_groups()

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
        self.reference_source(ref)

    def reference_source(self, ref):
        """Selected local packs permit their indexed references, not network access."""
        try:
            return self.source(ref['source_id'])
        except ValueError:
            from packs import Packs
            packs=Packs(self);plan=packs.reference_plan()
            for pid in plan['active_pack_ids']+plan['foundation_pack_ids']:
                if any(r['id']==ref['id'] and r.get('source_id')==ref['source_id'] for r in packs.info(pid)['references']):
                    return {'id':ref['source_id'],'local_pack_id':pid}
            raise

    def save(self, kind, body):
        body = dict(body)
        for key in ('version', 'content_hash', 'fetched_at'):
            body.pop(key, None)
        if not isinstance(body.get('id'), str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,120}', body['id']):
            raise ValueError('记录需要稳定的 ASCII ID')
        if kind == 'ref':
            self.reference_source(body)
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
            project=self.projects().active()
            if project and not body.get('project_id'):body['project_id']=project['id']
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
            if body.get('status') == 'ready-to-generate':
                from packs import Packs
                plan = Packs(self).reference_plan()
                if 'reference_plan' in body and (not isinstance(body['reference_plan'],dict) or body['reference_plan'].get('revision') != plan['revision']):
                    raise ValueError('UI基础库设置已改变，请读取reference-plan并重新核对配方')
                from matching import recipe_issues
                issues = recipe_issues(self, body)
                if issues:
                    raise ValueError('生成前检查未通过: ' + '；'.join(issues))
                body['reference_plan'] = plan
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

    def record_site_use(self, url, name='', work='', usage='search', enabled=True):
        """Remember an actually consulted page, without resetting site preferences."""
        parsed = urlsplit(url)
        if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password or parsed.port not in (None, 80, 443):
            raise ValueError('来源需要公开网站地址')
        host = parsed.hostname.lower()
        if host == 'localhost' or host.endswith(('.local', '.localhost')):
            raise ValueError('不能登记本地地址')
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            address = None
        if address is not None and not address.is_global:
            raise ValueError('不能登记私有地址')
        home = site_home(url)
        old = next((s for s in self.sources() if s['scope']=='site' and site_home(s['site_url'])==home), None)
        if old:
            site = old
        else:
            sites = [s for s in self.sources() if s['scope']=='site']
            site = self.set_source(dict(id='site-'+hashlib.sha256(home.encode()).hexdigest()[:16],
                name=name or host, kind='public-web', endpoint=home, site_url=home, scope='site',
                enabled=bool(enabled and parsed.scheme=='https'), group_name='自动收录',
                text_priority=min(999,max((s['text_priority'] or 0 for s in sites),default=0)+1),
                image_priority=min(999,max((s['image_priority'] or 0 for s in sites),default=0)+1),
                notes='实际使用的网站自动登记；具体词条保存在使用记录中。'+('原访问地址使用HTTP，HTTPS入口尚未验证。' if parsed.scheme=='http' else '')))
        self.db.execute('CREATE TABLE IF NOT EXISTS site_usage (source_id TEXT, url TEXT, work TEXT, usage TEXT, used_at TEXT, PRIMARY KEY(source_id,url,work,usage))')
        self.db.execute('INSERT OR REPLACE INTO site_usage VALUES(?,?,?,?,?)',(site['id'],url,str(work)[:200],str(usage)[:80],stamp()))
        self.db.commit()
        return site

    def search(self, sid, query):
        result = self.api(sid, {'list': 'search', 'srsearch': query, 'srlimit': 8})
        source = self.source(sid)
        self.record_site_use(source.get('site_url') or source['endpoint'], source['name'], query)
        return result['query']['search']

    def ingest(self, sid, title):
        result = self.api(sid, {'titles': title, 'redirects': 1,
                               'prop': 'extracts|images|info|revisions', 'explaintext': 1,
                               'inprop': 'url', 'rvprop': 'ids', 'imlimit': 20})
        p = result['query']['pages'][0]
        if p.get('missing') or not p.get('extract'):
            raise ValueError('页面不存在或不支持 extracts；请使用人工导入／适配器')
        source = self.source(sid)
        self.record_site_use(p.get('fullurl') or source.get('site_url') or source['endpoint'], source['name'], title, 'ingest')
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
    from packs import Packs
    lib = Library(path)
    try:
        lib.ensure_builtin_sites()
        packs = Packs(lib)
        packs.install_examples()
        packs.refresh_catalog_tags()
    finally:
        lib.db.close()

    def catalog(lib,packs):
        return {'storage':packs.storage(),'packs':packs.list(),'reference_plan':packs.reference_plan(),'sources':lib.sources(),'website_groups':lib.website_groups(),
                'source_plan':{p:lib.source_plan(p) for p in ('text','image')},
                'current_project':lib.projects().context(),'projects':lib.projects().summaries()}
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
                return self.reply(200, Path(__file__).with_name('ui.html').read_bytes(), 'text/html; charset=utf-8')
            if route == '/icons.svg':
                return self.reply(200,Path(__file__).with_name('icons').joinpath('phosphor-regular.svg').read_bytes(),'image/svg+xml')
            lib = Library(path)
            try:
                from packs import Packs
                packs = Packs(lib)
                if route == '/api/state':
                    current=lib.projects().active()
                    self.reply(200,dict(catalog(lib,packs),source_reviews={s['id']:lib.source_reviews(s['id'])[:1] for s in lib.sources()},
                        references=[r for r in lib.records('ref') if not current or r['source_id'] in current['source_ids']],
                        styles=lib.records('style'),recipes=[r for r in lib.records('recipe') if not current or r.get('project_id')==current['id']]))
                elif route == '/api/reference-plan':
                    self.reply(200, packs.reference_plan())
                elif route == '/api/catalog':
                    self.reply(200,catalog(lib,packs))
                elif route == '/api/pack-table':
                    q=parse_qs(urlsplit(self.path).query);raw,name=packs.table(q['id'][0],q['path'][0])
                    self.reply(200,raw,mimetypes.guess_type(name)[0] or 'application/octet-stream',name)
                elif route == '/api/project':
                    self.reply(200,lib.projects().get(parse_qs(urlsplit(self.path).query)['id'][0]))
                elif route == '/api/project-image':
                    q=parse_qs(urlsplit(self.path).query);content,suffix=lib.projects().image(q['id'][0],q['sha'][0])
                    self.reply(200,content,mimetypes.guess_type('image'+suffix)[0] or 'image/png')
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
                limit = MAX_UPLOAD if route == '/api/pack-upload' else 384 * 1024 * 1024 if route == '/api/pack-folder' else 2_000_000
                if not 0 < length <= limit:
                    raise ValueError('请求大小无效')
                if route == '/api/pack-upload':
                    return self.reply(200, packs.import_zip(self.rfile.read(length), unquote(self.headers.get('X-Pack-Name', '资料包')), self.headers.get('X-Replace-Pack')))
                data = json.loads(self.rfile.read(length))
                if route == '/api/pack-storage':
                    result=packs.set_storage(data['path'],data.get('copy_existing',True))
                elif route == '/api/open-directory':
                    result=packs.open_directory(data['path'])
                elif route == '/api/site-use':
                    result=lib.record_site_use(data['url'],data.get('name',''),data.get('work',''),data.get('usage','search'))
                elif route == '/api/pack-table-open':
                    result=packs.open_table(data['id'],data['path'])
                elif route == '/api/source':
                    result = lib.set_source(data)
                    if lib.projects().active() and data.get('enabled') and result['scope']!='site':lib.projects().set_source(data['id'],True)
                elif route == '/api/website-group':
                    result=lib.edit_website_group(data['name'],data.get('ids'),data.get('old_name',''),data.get('action')=='delete')
                elif route == '/api/websites-enabled':
                    result=lib.set_websites_enabled(data['ids'],data['enabled'])
                elif route == '/api/project-source':
                    if data['enabled']:
                        source=lib.source(data['source_id'],active=False)
                        if not source['enabled'] and (source['kind']=='manual' or source['endpoint']):lib.set_source(dict(source,enabled=True))
                    result=lib.projects().set_source(data['source_id'],data['enabled'])
                elif route == '/api/project-activate':
                    result=lib.projects().activate(data['id'])
                elif route == '/api/project-create':
                    lib.projects().create(data);result=lib.projects().activate(data['id'])
                elif route == '/api/project-delete':
                    if data.get('confirmed') is not True:raise ValueError('请确认永久删除项目')
                    result=lib.projects().delete(data['id'])
                elif route == '/api/project-temp-library':
                    result=lib.projects().temporary_library(data['id'])
                elif route == '/api/source-order':
                    result = lib.reorder_source(data['purpose'],data['source_id'],data.get('before_id'),data.get('action','before'))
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
                    result = packs.update(data['id'],data['name'],data.get('tags',[]),data.get('face_profile'))
                elif route == '/api/pack-favorite':
                    result = packs.set_favorite(data['id'], data['favorite'])
                elif route == '/api/reference-plan':
                    if 'active_pack_ids' in data:
                        result=packs.set_selection(data['active_pack_ids'],data['foundation_pack_ids'],data['expected_revision'])
                    else:
                        result=packs.set_foundations(data['foundation_pack_ids'], data['expected_revision'])
                elif route == '/api/pack-role':
                    result=packs.set_role(data['id'],data['role'],data['expected_revision'])
                elif route == '/api/pack-remove':
                    result = packs.remove(data['id'],data.get('delete_files',False))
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
    parser.add_argument('command', choices=['init','sources','source-plan','set-source','source-reviews','review-source','record-site-use','delete-source','search','ingest','import-ref','refs','get','download','save-style','styles','check-recipe','save-recipe','recipes','serve','pack-list','pack-info','pack-import','pack-update','reference-plan','project-start','project-list','project-context','record-generation'])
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
        elif a.command == 'source-plan':
            result = lib.source_plan(a.args[0])
        elif a.command == 'reference-plan':
            from packs import Packs
            result = Packs(lib).reference_plan()
        elif a.command == 'project-start':
            body=json.loads(Path(a.args[0]).read_text(encoding='utf-8'));lib.projects().create(body);result=lib.projects().activate(body['id'])
        elif a.command == 'project-list':result=lib.projects().summaries()
        elif a.command == 'project-context':result=lib.projects().context()
        elif a.command == 'record-generation':
            body=json.loads(Path(a.args[0]).read_text(encoding='utf-8'));result=lib.projects().record_event(body['project_id'],body)
        elif a.command == 'source-reviews':
            result = lib.source_reviews(a.args[0])
        elif a.command == 'record-site-use':
            result=lib.record_site_use(a.args[0],work=a.query)
        elif a.command == 'review-source':
            result = lib.save_source_review(a.args[0],json.loads(Path(a.args[1]).read_text(encoding='utf-8')))
        elif a.command == 'set-source':
            result = lib.set_source(json.loads(Path(a.args[0]).read_text()))
        elif a.command == 'delete-source':
            result = lib.delete_source(a.args[0])
        elif a.command == 'check-recipe':
            from matching import recipe_issues
            issues = recipe_issues(lib, json.loads(Path(a.args[0]).read_text(encoding='utf-8')))
            result = {'ready': not issues, 'issues': issues}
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
        elif a.command in ('pack-list', 'pack-info', 'pack-import', 'pack-update'):
            from packs import Packs
            packs = Packs(lib)
            if a.command == 'pack-list':
                result = packs.list()
            elif a.command == 'pack-info':
                result = packs.info(a.args[0])
            else:
                pack_file = Path(a.args[0])
                result = packs.import_zip(pack_file.read_bytes(), pack_file.name, a.args[1] if a.command == 'pack-update' else None)
        else:
            result = lib.records({'refs': 'ref', 'styles': 'style', 'recipes': 'recipe'}[a.command], a.query)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, KeyError, IndexError, OSError) as e:
        print('Lore2Art: ' + str(e), file=sys.stderr)
        return 1
    finally:
        lib.db.close()
    return 1 if a.command == 'check-recipe' and not result['ready'] else 0


if __name__ == '__main__':
    sys.exit(main())
