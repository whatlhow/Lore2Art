"""Local pack catalog. Original uploads are retained and never executed."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import sqlite3
import stat
import tempfile
import shutil
import zipfile
from datetime import datetime, timezone
from artists import Artists
from pack_tags import VERSION as TAG_VERSION, analyze as analyze_tags, normalize as normalize_tags

MAX_UPLOAD = 1024 * 1024 * 1024
MAX_EXPANDED = 2048 * 1024 * 1024
MAX_FOLDER_BYTES = 256 * 1024 * 1024


def safe_member(name):
    p = PurePosixPath(name)
    if not name or '\\' in name or '\x00' in name or p.is_absolute() or '..' in p.parts or ':' in p.parts[0]:
        raise ValueError('资料包中含不安全的相对路径')
    return str(p)


class Packs:
    def __init__(self, lib):
        self.lib=lib
        self.db = lib.db
        self.root = lib.path.parent / 'packs'
        self.db.execute('''CREATE TABLE IF NOT EXISTS packs (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, tags TEXT NOT NULL,
            summary TEXT NOT NULL, index_json TEXT NOT NULL)''')
        columns = {r[1] for r in self.db.execute('PRAGMA table_info(packs)')}
        if 'favorite' not in columns:
            self.db.execute('ALTER TABLE packs ADD COLUMN favorite INTEGER NOT NULL DEFAULT 0')
        if 'face_profile' not in columns:
            self.db.execute("ALTER TABLE packs ADD COLUMN face_profile TEXT NOT NULL DEFAULT '{}'")
        if 'archive_path' not in columns:
            self.db.execute("ALTER TABLE packs ADD COLUMN archive_path TEXT NOT NULL DEFAULT ''")
            for (pid,) in self.db.execute('SELECT id FROM packs').fetchall():
                self.db.execute('UPDATE packs SET archive_path=? WHERE id=?',(str((self.root/pid/'original.zip').resolve()),pid))
        self.db.execute('CREATE TABLE IF NOT EXISTS pack_storage (id INTEGER PRIMARY KEY CHECK(id=1), path TEXT NOT NULL)')
        configured=self.db.execute('SELECT path FROM pack_storage WHERE id=1').fetchone()
        if configured:self.root=Path(configured[0])
        self.db.execute('''CREATE TABLE IF NOT EXISTS reference_policy (
            id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL,
            foundation_ids TEXT NOT NULL, updated_at TEXT)''')
        self.db.execute("INSERT OR IGNORE INTO reference_policy(id,revision,foundation_ids,updated_at) VALUES(1,0,'[]',NULL)")
        policy_columns={r[1] for r in self.db.execute('PRAGMA table_info(reference_policy)')}
        if 'active_ids' not in policy_columns:
            self.db.execute("ALTER TABLE reference_policy ADD COLUMN active_ids TEXT NOT NULL DEFAULT '[]'")
        self.db.commit()
        self.artists=Artists(self.db)

    def reclassify(self,pid,force=False):
        row=self.db.execute('SELECT name,tags,summary,index_json FROM packs WHERE id=?',(pid,)).fetchone()
        if row is None:raise ValueError('资料包不存在')
        name,tags,summary,refs=row;tags=json.loads(tags);summary=json.loads(summary)
        if force or not summary.get('classification'):
            with zipfile.ZipFile(self.archive_path(pid)) as z:
                summary['classification']=analyze_tags(z,json.loads(refs),summary.get('prefix',''),name)
        tags=normalize_tags(tags,summary['classification'])
        self.db.execute('UPDATE packs SET tags=?,summary=? WHERE id=?',(json.dumps(tags,ensure_ascii=False),json.dumps(summary,ensure_ascii=False),pid));self.db.commit()
        return self.info(pid)

    def storage(self):
        return dict(path=str(self.root.resolve()))

    def archive_path(self,pid):
        row=self.db.execute('SELECT archive_path FROM packs WHERE id=?',(pid,)).fetchone()
        if row is None:raise ValueError('资料包不存在')
        return Path(row[0]) if row[0] else self.root/pid/'original.zip'

    def set_storage(self,path,copy_existing=True):
        if not isinstance(path,str) or not path.strip() or not Path(path).is_absolute():
            raise ValueError('请填写绝对文件夹路径')
        if type(copy_existing) is not bool:raise ValueError('复制选项需要布尔值')
        target=Path(path).resolve()
        if target.exists() and not target.is_dir():raise ValueError('目标必须是文件夹')
        target.mkdir(parents=True,exist_ok=True)
        updates=[]
        if copy_existing:
            for (pid,) in self.db.execute('SELECT id FROM packs').fetchall():
                source=self.archive_path(pid)
                if not source.is_file():raise ValueError('原资料包文件缺失：'+pid)
                destination=target/pid/'original.zip'
                if source.resolve()==destination.resolve():continue
                destination.parent.mkdir(parents=True,exist_ok=True)
                if destination.exists():
                    def digest(p):
                        h=hashlib.sha256()
                        with p.open('rb') as f:
                            for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
                        return h.digest()
                    if digest(source)!=digest(destination):raise ValueError('目标已有不同文件：'+str(destination))
                else:
                    shutil.copy2(source,destination)
                updates.append((str(destination.resolve()),pid))
        with self.db:
            self.db.execute('INSERT INTO pack_storage VALUES(1,?) ON CONFLICT(id) DO UPDATE SET path=excluded.path',(str(target),))
            self.db.executemany('UPDATE packs SET archive_path=? WHERE id=?',updates)
        self.root=target
        return dict(path=str(target),copied=len(updates))

    def open_directory(self,path):
        if not isinstance(path,str) or not Path(path).is_absolute():raise ValueError('请填写绝对文件夹路径')
        folder=Path(path).resolve()
        if not folder.is_dir():raise ValueError('文件夹不存在，请先保存路径')
        if not hasattr(os,'startfile'):raise ValueError('此系统不支持直接打开文件夹')
        os.startfile(str(folder))
        return dict(opened=True,path=str(folder))

    def list(self):
        result=[]
        for pid,name,tags,summary,favorite,face in self.db.execute('SELECT id,name,tags,summary,favorite,face_profile FROM packs ORDER BY rowid DESC'):
            artists=self.artists.for_pack(pid)
            result.append(dict(json.loads(summary),id=pid,name=name,tags=self.artists.tags(normalize_tags(json.loads(tags),json.loads(summary).get('classification')),artists),artists=artists,favorite=bool(favorite),face_profile=json.loads(face)))
        return result

    def reference_plan(self):
        revision, raw, updated, active = self.db.execute('SELECT revision,foundation_ids,updated_at,active_ids FROM reference_policy WHERE id=1').fetchone()
        catalog = {p['id']: p for p in self.list()}
        def resolve(ids):
            selected=[]
            for pid in ids:
                if pid in catalog:
                    p=catalog[pid]
                    selected.append({k:p[k] for k in ('id','name','status','record_count','image_count','source_ids','artists')})
                    selected[-1]['archive_path']=str(self.archive_path(pid).resolve())
            return selected
        selected=resolve(json.loads(raw));current=resolve(json.loads(active))
        context=self.lib.projects().context()
        return {'revision': revision, 'updated_at': updated, 'mode': 'gap-only','project':context,
                'active_pack_ids':[p['id'] for p in current],'active_libraries':current,
                'foundation_pack_ids': [p['id'] for p in selected], 'foundation_libraries': selected,
                'routing': '先查高权重库；必要资料或实际效果不足时，按此顺序定向补缺。局部采用，主目标决定整体画法。'}

    def set_selection(self,active_ids,ids,expected_revision,sync_project=True):
        for value in (active_ids,ids):
            if not isinstance(value,list) or len(value)>50 or any(not isinstance(pid,str) for pid in value) or len(set(value))!=len(value):
                raise ValueError('资料库需为最多50个不同资料包ID组成的列表')
        if set(active_ids)&set(ids):raise ValueError('同一个库不能同时为当前库和基础库')
        if type(expected_revision) is not int:
            raise ValueError('需要当前基础库设置版本')
        self.db.execute('BEGIN IMMEDIATE')
        try:
            revision, old, old_active = self.db.execute('SELECT revision,foundation_ids,active_ids FROM reference_policy WHERE id=1').fetchone()
            if revision != expected_revision:
                raise ValueError('基础库已在其他窗口修改，请刷新后重试')
            valid = {r[0] for r in self.db.execute('SELECT id FROM packs')}
            if any(pid not in valid for pid in [*ids,*active_ids]):
                raise ValueError('基础库包含不存在或已移除的资料包')
            if ids != json.loads(old) or active_ids != json.loads(old_active):
                self.db.execute('UPDATE reference_policy SET revision=?,foundation_ids=?,active_ids=?,updated_at=? WHERE id=1',
                                (revision+1,json.dumps(ids),json.dumps(active_ids),datetime.now(timezone.utc).isoformat()))
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        if sync_project:
            project=self.lib.projects().active()
            if project:self.lib.projects().save(dict(project,active_pack_ids=active_ids,foundation_pack_ids=ids))
        return self.reference_plan()

    def set_foundations(self,ids,expected_revision):
        active=self.reference_plan()['active_pack_ids']
        return self.set_selection([i for i in active if i not in ids],ids,expected_revision)

    def set_role(self,pid,role,expected_revision):
        if role not in ('active','foundation','inactive'):raise ValueError('无效的资料库用途')
        self.info(pid)
        plan=self.reference_plan()
        active=[i for i in plan['active_pack_ids'] if i!=pid]
        foundation=[i for i in plan['foundation_pack_ids'] if i!=pid]
        if role=='active':active.append(pid)
        if role=='foundation':foundation.append(pid)
        return self.set_selection(active,foundation,expected_revision)

    def set_favorite(self, pid, favorite):
        if type(favorite) is not bool:
            raise ValueError('收藏状态需要布尔值')
        with self.db:
            changed = self.db.execute('UPDATE packs SET favorite=? WHERE id=?', (int(favorite),pid))
            if not changed.rowcount:
                raise ValueError('资料包不存在')
        return self.info(pid)

    def info(self, pid):
        result = next((p for p in self.list() if p['id'] == pid), None)
        if result is None:
            raise ValueError('资料包不存在')
        row = self.db.execute('SELECT index_json FROM packs WHERE id=?', (pid,)).fetchone()
        tables=[]
        archive=self.archive_path(pid)
        if archive.is_file():
            with zipfile.ZipFile(archive) as z:
                tables=[dict(path=i.filename, name=PurePosixPath(i.filename).name, bytes=i.file_size)
                        for i in z.infolist() if not i.is_dir() and PurePosixPath(i.filename).suffix.lower() in ('.xlsx','.xls','.csv','.tsv')]
        return dict(result, references=json.loads(row[0]), tables=tables, archive_path=str(archive.resolve()))

    def table(self, pid, member):
        pack=self.info(pid)
        if member not in {t['path'] for t in pack['tables']}:
            raise ValueError('资料包中不存在该表格')
        safe_member(member)
        with zipfile.ZipFile(self.archive_path(pid)) as z:
            if z.getinfo(member).file_size > 32*1024*1024:
                raise ValueError('快速打开仅支持32 MiB以内的表格，请下载完整资料包')
            return z.read(member), PurePosixPath(member).name

    def open_table(self, pid, member):
        raw,name=self.table(pid,member)
        if not hasattr(os,'startfile'):
            raise ValueError('此系统不支持直接打开，请下载表格')
        folder=self.archive_path(pid).parent/'tables';folder.mkdir(exist_ok=True)
        target=folder/(hashlib.sha256(raw).hexdigest()[:16]+'_'+name)
        target.write_bytes(raw)
        os.startfile(str(target.resolve()))
        return dict(opened=True,name=name)

    def register_sites(self, pid):
        """Import provenance homepages, never image CDN URLs or artist links."""
        from urllib.parse import urlsplit
        pack=self.info(pid)
        candidates=[]
        for ref in pack['references']:
            candidates.extend(ref.get(k) for k in ('page_url','source_url'))
            for image in ref.get('images',[]):
                candidates.extend(image.get(k) for k in ('source_page','page_url'))
        with zipfile.ZipFile(self.archive_path(pid)) as z:
            for item in z.infolist():
                if PurePosixPath(item.filename).name=='来源与采集经验.json' and item.file_size<1_000_000:
                    try:
                        data=json.loads(z.read(item))
                        candidates.extend(s.get('url') for s in data.get('sources',[]) if isinstance(s,dict))
                        candidates.append(data.get('home'))
                    except (ValueError,AttributeError):
                        pass
        found={}
        for url in candidates:
            if not isinstance(url,str):continue
            try:
                host=urlsplit(url).hostname
                if host and host not in found:
                    found[host]=self.lib.record_site_use(url,work=pack['name'],usage='library-provenance',enabled=False)['id']
            except ValueError:
                continue
        return list(found.values())

    def original(self, pid):
        self.info(pid)
        return self.archive_path(pid)

    def update(self, pid, name, tags, face_profile=None):
        self.info(pid)
        if not isinstance(name, str) or not name.strip() or len(name) > 200:
            raise ValueError('资料包名称需为 1–200 个字符')
        if not isinstance(tags, list) or len(tags) > 40 or any(not isinstance(t, str) or not t.strip() or len(t) > 80 for t in tags):
            raise ValueError('标签需为最多40个非空短文本')
        tags = normalize_tags(tags,self.info(pid).get('classification'))
        if face_profile is not None:
            keys={'features','bone_structure','coloring','lighting'}
            if not isinstance(face_profile,dict) or set(face_profile)-keys or any(not isinstance(v,str) or len(v)>5000 for v in face_profile.values()):
                raise ValueError('面部资料需包含五官、骨相、上色、光影四类短文本')
            self.db.execute('UPDATE packs SET face_profile=? WHERE id=?',(json.dumps(face_profile,ensure_ascii=False),pid))
        self.db.execute('UPDATE packs SET name=?,tags=? WHERE id=?', (name.strip(), json.dumps(tags, ensure_ascii=False), pid))
        self.db.commit()
        return self.info(pid)

    def remove(self, pid, delete_files=False):
        self.info(pid)
        if type(delete_files) is not bool:raise ValueError('删除文件选项需要布尔值')
        if delete_files:
            archive=self.archive_path(pid)
            folder=archive.parent
            # Only remove this managed pack directory, never the storage root or
            # a user-supplied source archive outside the content-addressed folder.
            if not re.fullmatch(r'PACK-[0-9a-f]{64}',pid) or archive.name!='original.zip' or folder.name!=pid or folder.is_symlink() or archive.is_symlink():
                raise ValueError('无法验证资料包文件目录，拒绝删除文件')
            resolved=folder.resolve()
            if resolved.name!=pid or resolved.parent==resolved:
                raise ValueError('无效的资料包删除路径')
            if folder.exists():shutil.rmtree(resolved)
        with self.db:
            row = self.db.execute('SELECT revision,foundation_ids,active_ids FROM reference_policy WHERE id=1').fetchone()
            ids = json.loads(row[1])
            active=json.loads(row[2])
            if pid in ids or pid in active:
                self.db.execute('UPDATE reference_policy SET revision=?,foundation_ids=?,active_ids=?,updated_at=? WHERE id=1',
                                (row[0]+1,json.dumps([i for i in ids if i!=pid]),json.dumps([i for i in active if i!=pid]),datetime.now(timezone.utc).isoformat()))
            self.db.execute('DELETE FROM packs WHERE id=?', (pid,))
        for project in self.lib.projects().all():
            changed=False
            for key in ('active_pack_ids','foundation_pack_ids'):
                if pid in project.get(key,[]):
                    project[key]=[value for value in project[key] if value!=pid];changed=True
            if changed:self.lib.projects().save(project)
        return {'removed': pid, 'original_retained': not delete_files}

    def refresh_catalog_tags(self):
        for pid, summary in self.db.execute('SELECT id,summary FROM packs').fetchall():
            classification = json.loads(summary).get('classification', {})
            if classification.get('version') != TAG_VERSION and self.archive_path(pid).is_file():
                try:
                    self.reclassify(pid, force=True)
                except (OSError, zipfile.BadZipFile):
                    continue

    def install_examples(self):
        examples = Path(__file__).with_name('examples')
        if not examples.is_dir():
            return
        self.db.execute('CREATE TABLE IF NOT EXISTS installed_examples (name TEXT PRIMARY KEY)')
        for folder in sorted(examples.iterdir()):
            if not (folder / 'lore2art-catalog.json').is_file():
                continue
            if self.db.execute('SELECT 1 FROM installed_examples WHERE name=?', (folder.name,)).fetchone():
                continue
            archive_data = io.BytesIO()
            with zipfile.ZipFile(archive_data, 'w') as archive:
                for path in sorted(folder.rglob('*')):
                    if path.is_file():
                        member = zipfile.ZipInfo(path.relative_to(folder).as_posix())
                        archive.writestr(member, path.read_bytes())
            self.import_zip(archive_data.getvalue(), folder.name + '.zip')
            self.db.execute('INSERT OR IGNORE INTO installed_examples VALUES (?)', (folder.name,))
            self.db.commit()


    def import_zip(self, data, name, replace_id=None):
        if not 0 < len(data) <= MAX_UPLOAD:
            raise ValueError('ZIP 大小需在 1 字节到 1 GiB 之间')
        pid = 'PACK-' + hashlib.sha256(data).hexdigest()
        if replace_id is None and self.db.execute('SELECT 1 FROM packs WHERE id=?', (pid,)).fetchone():
            self.reclassify(pid)
            self.register_sites(pid)
            return dict(self.info(pid), duplicate=True)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            if len(infos) > 5000 or sum(i.file_size for i in infos) > MAX_EXPANDED:
                raise ValueError('资料包文件数或解压大小超过限制')
            names = set()
            for i in infos:
                n = safe_member(i.filename)
                if n in names:
                    raise ValueError('资料包内有重复路径')
                names.add(n)
                if i.flag_bits & 1 or stat.S_ISLNK(i.external_attr >> 16):
                    raise ValueError('不支持加密文件或符号链接')
            indexes = [i.filename for i in infos if PurePosixPath(i.filename).name == 'references.json']
            refs, warnings, prefix = [], [], ''
            indexed = False
            if len(indexes) == 1:
                index = indexes[0]
                prefix = index[:-len('references.json')]
                manifest_name = prefix + 'manifest.json'
                if manifest_name in z.namelist():
                    if z.getinfo(index).file_size > 8_000_000 or z.getinfo(manifest_name).file_size > 1_000_000:
                        raise ValueError('资料包索引过大')
                    manifest = json.loads(z.read(manifest_name))
                    if not isinstance(manifest, dict) or manifest.get('format_version') != 1:
                        warnings.append('未知格式版本；作为原始资料包保留')
                    else:
                        refs = json.loads(z.read(index))
                        if not isinstance(refs, list) or len(refs) > 5000:
                            raise ValueError('references.json 必须是条目列表，最多5000条')
                        ids = set()
                        for ref in refs:
                            if not isinstance(ref, dict) or not isinstance(ref.get('id'), str) or not ref.get('title') or not isinstance(ref.get('images', []), list):
                                raise ValueError('索引条目需含 id、title 和 images 列表')
                            if ref['id'] in ids:
                                raise ValueError('索引有重复 ID；变体需使用不同 ID')
                            ids.add(ref['id'])
                            for image in ref.get('images', []):
                                if not isinstance(image, dict):
                                    raise ValueError('图片元数据必须为对象')
                                path = image.get('package_path')
                                if path:
                                    member = prefix + safe_member(path)
                                    if member not in z.namelist():
                                        raise ValueError('索引指向不存在的图片: ' + path)
                                    if z.getinfo(member).file_size > 20_000_000:
                                        raise ValueError('单张图片超过20MB')
                                    if image.get('sha256') and hashlib.sha256(z.read(member)).hexdigest() != image['sha256']:
                                        raise ValueError('图片哈希不匹配: ' + path)
                        indexed = True
                else:
                    warnings.append('缺少 manifest.json；保留原文件，待建立索引')
            else:
                warnings.append('没有唯一的 references.json；保留原文件，待图文对齐')
            paired = sum(any(im.get('package_path') for im in r.get('images', [])) for r in refs)
            images = [i for i in infos if PurePosixPath(i.filename).suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp', '.gif')]
            summary = {'status': 'indexed' if indexed and refs and paired == len(refs) else 'partial' if indexed else 'raw',
                       'record_count': len(refs), 'paired_count': paired, 'image_count': len(images),
                       'file_count': len([i for i in infos if not i.is_dir()]), 'size_bytes': len(data),
                       'warnings': warnings, 'prefix': prefix, 'original_name': str(name)[:200],
                       'source_ids': sorted({str(r.get('source_id', 'unknown')) for r in refs})}
            if replace_id is not None:
                if not indexed:
                    raise ValueError('更新包必须包含有效的图文索引')
                existing = self.info(replace_id)
                summary['original_name'] = existing['original_name']
                summary['classification'] = analyze_tags(z, refs, prefix, existing['name'])
        if replace_id is not None:
            archive = self.archive_path(replace_id)
            with tempfile.TemporaryDirectory(dir=archive.parent) as staging:
                replacement = Path(staging) / 'new.zip'
                backup = Path(staging) / 'old.zip'
                replacement.write_bytes(data)
                with self.db:
                    self.db.execute('BEGIN IMMEDIATE')
                    shutil.copyfile(archive, backup)
                    try:
                        self.db.execute('UPDATE packs SET summary=?,index_json=? WHERE id=?',
                            (json.dumps(summary, ensure_ascii=False), json.dumps(refs, ensure_ascii=False), replace_id))
                        os.replace(replacement, archive)
                        self.db.commit()
                    except Exception:
                        if not replacement.exists():
                            os.replace(backup, archive)
                        raise
            self.register_sites(replace_id)
            return self.info(replace_id)
        self.root.mkdir(parents=True, exist_ok=True)
        folder = self.root / pid
        folder.mkdir(exist_ok=True)
        (folder / 'original.zip').write_bytes(data)
        display_name, tags = (str(name).strip() or '未命名资料包')[:200], []
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if 'lore2art-catalog.json' in z.namelist() and z.getinfo('lore2art-catalog.json').file_size < 100_000:
                catalog = json.loads(z.read('lore2art-catalog.json'))
                if isinstance(catalog, dict) and catalog.get('format_version') == 1:
                    if isinstance(catalog.get('name'), str) and catalog['name'].strip():
                        display_name = catalog['name'].strip()[:200]
                    raw_tags = catalog.get('tags', [])
                    if isinstance(raw_tags, list):
                        tags = list(dict.fromkeys(t.strip()[:80] for t in raw_tags[:40] if isinstance(t, str) and t.strip()))
        self.db.execute('INSERT INTO packs(id,name,tags,summary,index_json,archive_path) VALUES(?,?,?,?,?,?)', (pid, display_name, json.dumps(tags, ensure_ascii=False), json.dumps(summary, ensure_ascii=False), json.dumps(refs, ensure_ascii=False),str((folder/'original.zip').resolve())))
        self.db.commit()
        if 'catalog' in locals() and isinstance(catalog,dict) and catalog.get('format_version')==1:
            if isinstance(catalog.get('face_profile'),dict):self.update(pid,display_name,tags,catalog['face_profile'])
            artist_rows=catalog.get('artists',[])
            links=catalog.get('artist_links',[])
            if isinstance(artist_rows,list) and isinstance(links,list):
                for artist in artist_rows[:50]:
                    if isinstance(artist,dict):
                        link=next((x for x in links if isinstance(x,dict) and x.get('artist_id')==artist.get('id')),None)
                        if link:self.artists.link(pid,artist,link.get('role','角色设计／主要原画'),link.get('scope','资料包主画风'))
        self.reclassify(pid)
        self.register_sites(pid)
        return self.info(pid)

    def import_folder(self, files, name):
        if not isinstance(files, list) or not 0 < len(files) <= 5000:
            raise ValueError('文件夹需含1–5000个文件')
        stream = io.BytesIO()
        total = 0
        paths = set()
        with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_DEFLATED) as z:
            for item in sorted(files, key=lambda f: f['path']):
                path = safe_member(item['path'])
                if path in paths:
                    raise ValueError('文件夹有重复路径')
                paths.add(path)
                content = base64.b64decode(item['data'], validate=True)
                total += len(content)
                if total > MAX_FOLDER_BYTES:
                    raise ValueError('文件夹原始文件总量超过256 MiB')
                # Fixed timestamp makes repeated folder imports deduplicate.
                info = zipfile.ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, content)
        return self.import_zip(stream.getvalue(), name)

    def image(self, pid, rid, index):
        pack = self.info(pid)
        ref = next((r for r in pack['references'] if r['id'] == rid), None)
        if ref is None:
            raise ValueError('资料包条目不存在')
        path = ref['images'][index]['package_path']
        member = pack['prefix'] + safe_member(path)
        with zipfile.ZipFile(self.original(pid)) as z:
            return z.read(member), PurePosixPath(member).suffix.lower()

    def export(self, pid):
        pack = self.info(pid)
        stream = io.BytesIO()
        with zipfile.ZipFile(self.original(pid)) as original, zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_DEFLATED) as out:
            for item in original.infolist():
                if item.filename != 'lore2art-catalog.json':
                    out.writestr(item, original.read(item.filename))
            artists=[{k:v for k,v in a.items() if k not in ('role','scope')} for a in pack['artists']]
            links=[{k:a[k] for k in ('role','scope')}|{'artist_id':a['id']} for a in pack['artists']]
            out.writestr('lore2art-catalog.json', json.dumps({'format_version':1,'name':pack['name'],'tags':pack['tags'],'artists':artists,'artist_links':links,'face_profile':pack['face_profile'],'classification':pack.get('classification',{})},ensure_ascii=False,indent=2))
        return stream.getvalue()
