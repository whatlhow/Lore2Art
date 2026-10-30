"""Local pack catalog. Original uploads are retained and never executed."""
import base64
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import sqlite3
import stat
import zipfile

MAX_UPLOAD = 64 * 1024 * 1024
MAX_EXPANDED = 256 * 1024 * 1024


def safe_member(name):
    p = PurePosixPath(name)
    if not name or '\\' in name or '\x00' in name or p.is_absolute() or '..' in p.parts or ':' in p.parts[0]:
        raise ValueError('资料包中含不安全的相对路径')
    return str(p)


class Packs:
    def __init__(self, lib):
        self.db = lib.db
        self.root = lib.path.parent / 'packs'
        self.db.execute('''CREATE TABLE IF NOT EXISTS packs (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, tags TEXT NOT NULL,
            summary TEXT NOT NULL, index_json TEXT NOT NULL)''')
        self.db.commit()

    def list(self):
        return [dict(json.loads(summary), id=pid, name=name, tags=json.loads(tags))
                for pid, name, tags, summary in self.db.execute('SELECT id,name,tags,summary FROM packs ORDER BY rowid DESC')]

    def info(self, pid):
        result = next((p for p in self.list() if p['id'] == pid), None)
        if result is None:
            raise ValueError('资料包不存在')
        row = self.db.execute('SELECT index_json FROM packs WHERE id=?', (pid,)).fetchone()
        return dict(result, references=json.loads(row[0]))

    def original(self, pid):
        self.info(pid)
        return self.root / pid / 'original.zip'

    def update(self, pid, name, tags):
        self.info(pid)
        if not isinstance(name, str) or not name.strip() or len(name) > 200:
            raise ValueError('资料包名称需为 1–200 个字符')
        if not isinstance(tags, list) or len(tags) > 40 or any(not isinstance(t, str) or not t.strip() or len(t) > 80 for t in tags):
            raise ValueError('标签需为最多40个非空短文本')
        tags = list(dict.fromkeys(t.strip() for t in tags))
        self.db.execute('UPDATE packs SET name=?,tags=? WHERE id=?', (name.strip(), json.dumps(tags, ensure_ascii=False), pid))
        self.db.commit()
        return self.info(pid)

    def remove(self, pid):
        self.info(pid)
        self.db.execute('DELETE FROM packs WHERE id=?', (pid,))
        self.db.commit()
        return {'removed': pid, 'original_retained': True}

    def import_zip(self, data, name):
        if not 0 < len(data) <= MAX_UPLOAD:
            raise ValueError('ZIP 大小需在 1 字节到 64 MiB 之间')
        pid = 'PACK-' + hashlib.sha256(data).hexdigest()
        if self.db.execute('SELECT 1 FROM packs WHERE id=?', (pid,)).fetchone():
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
        self.db.execute('INSERT INTO packs VALUES(?,?,?,?,?)', (pid, display_name, json.dumps(tags, ensure_ascii=False), json.dumps(summary, ensure_ascii=False), json.dumps(refs, ensure_ascii=False)))
        self.db.commit()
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
                if total > MAX_UPLOAD:
                    raise ValueError('文件夹原始文件总量超过64 MiB')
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
            out.writestr('lore2art-catalog.json', json.dumps({'format_version': 1, 'name': pack['name'], 'tags': pack['tags']}, ensure_ascii=False, indent=2))
        return stream.getvalue()
