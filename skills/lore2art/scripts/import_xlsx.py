#!/usr/bin/env python3
"""Import a selected XLSX sheet and filename/embedded images, without executing macros."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import posixpath
import sys
import zipfile
from xml.etree import ElementTree as E
from lore import Library

N = {'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
     'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
     'x': 'http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing',
     'a': 'http://schemas.openxmlformats.org/drawingml/2006/main'}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def relationships(z, part):
    path = posixpath.join(posixpath.dirname(part), '_rels', posixpath.basename(part) + '.rels')
    if path not in z.namelist():
        return {}
    result = {}
    for item in E.fromstring(z.read(path)):
        if item.attrib.get('TargetMode') == 'External':
            continue
        target = item.attrib['Target']
        full = target.lstrip('/') if target.startswith('/') else posixpath.normpath(posixpath.join(posixpath.dirname(part), target))
        if full.startswith('../'):
            raise ValueError('Invalid archive relationship')
        result[item.attrib['Id']] = full
    return result


def read_sheet(path, sheet_name):
    with zipfile.ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist()) > 150_000_000:
            raise ValueError('Workbook exceeds 150 MB uncompressed')
        workbook = E.fromstring(z.read('xl/workbook.xml'))
        links = relationships(z, 'xl/workbook.xml')
        sheet = next((s for s in workbook.findall('s:sheets/s:sheet', N) if s.attrib['name'] == sheet_name), None)
        if sheet is None:
            raise ValueError('Sheet not found: ' + sheet_name)
        part = links[sheet.attrib['{' + N['r'] + '}id']]
        shared = []
        if 'xl/sharedStrings.xml' in z.namelist():
            shared = [''.join(t.text or '' for t in si.findall('.//s:t', N)) for si in E.fromstring(z.read('xl/sharedStrings.xml'))]
        xml = E.fromstring(z.read(part))
        rows = []
        for row in xml.findall('s:sheetData/s:row', N):
            cells = {}
            for c in row.findall('s:c', N):
                col = ''.join(x for x in c.attrib['r'] if x.isalpha())
                if c.find('s:f', N) is not None:
                    # Do not evaluate or silently rely on a stale formula cache.
                    value = '[formula not imported]'
                elif c.attrib.get('t') == 'inlineStr':
                    value = ''.join(t.text or '' for t in c.findall('.//s:t', N))
                else:
                    value = c.findtext('s:v', '', N)
                    if c.attrib.get('t') == 's':
                        value = shared[int(value)]
                cells[col] = value
            rows.append((int(row.attrib['r']), cells))
        embedded = {}
        sheet_links = relationships(z, part)
        for drawing in xml.findall('s:drawing', N):
            dp = sheet_links[drawing.attrib['{' + N['r'] + '}id']]
            image_links = relationships(z, dp)
            for anchor in E.fromstring(z.read(dp)):
                row = anchor.findtext('x:from/x:row', None, N)
                if row is None:
                    continue  # absolute anchors cannot be paired safely to a data row
                for blip in anchor.findall('.//a:blip', N):
                    target = image_links.get(blip.attrib.get('{' + N['r'] + '}embed'))
                    if target:
                        embedded.setdefault(int(row) + 1, []).append((target, z.read(target)))
        return rows, embedded


def import_book(lib, book, sheet, title_column, source_id, image_dir=None, filename_column=None):
    lib.source(source_id)
    book = Path(book)
    rows, embedded = read_sheet(book, sheet)
    index = next((i for i, (_, cells) in enumerate(rows) if title_column in cells.values()), None)
    if index is None:
        raise ValueError('Title column not found: ' + title_column)
    headers = {c: v.strip() for c, v in rows[index][1].items() if v.strip()}
    if len(set(headers.values())) != len(headers):
        raise ValueError('Duplicate headers require explicit correction')
    title_col = next(c for c, v in headers.items() if v == title_column)
    data = [(r, c) for r, c in rows[index + 1:] if c.get(title_col, '').strip()]
    duplicate = [n for n, count in Counter(c[title_col].strip() for _, c in data).items() if count > 1]
    if duplicate:
        raise ValueError('Ambiguous duplicate names; split variants before import: ' + ', '.join(duplicate))
    files = {}
    if image_dir:
        for p in Path(image_dir).resolve().rglob('*'):
            if p.suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp'):
                files.setdefault(p.stem, []).append(p)
    image_root = lib.path.parent / 'images'
    image_root.mkdir(exist_ok=True)
    report = {'sheet': sheet, 'records': 0, 'paired_records': 0, 'images': 0,
              'missing_images': [], 'ambiguous_images': [], 'references': []}
    book_hash = digest(book.read_bytes())
    for row_num, cells in data:
        title = cells[title_col].strip()
        fields = {header: cells.get(col, '') for col, header in headers.items()}
        candidates = list(embedded.get(row_num, []))
        if not candidates:
            key = Path(fields.get(filename_column, title) if filename_column else title).stem
            found = files.get(key, [])
            if len(found) == 1:
                candidates = [(found[0].name, found[0].read_bytes())]
            elif len(found) > 1:
                report['ambiguous_images'].append(title)
        images = []
        for original, content in candidates:
            suffix = Path(original).suffix.lower()
            if suffix not in ('.jpg', '.jpeg', '.png', '.webp'):
                continue
            sha = digest(content)
            local = image_root / (sha + suffix)
            local.write_bytes(content)
            images.append({'local_path': str(local.relative_to(lib.path.parent)), 'sha256': sha,
                           'caption': title, 'role': 'unclassified', 'verified': False,
                           'license': 'unknown', 'author': 'unknown', 'original_file': original})
        rid = 'REF-' + digest(f'{source_id}:{sheet}:{title}'.encode())[:16]
        ref = lib.save('ref', {'id': rid, 'source_id': source_id, 'title': title,
                              'text': '\n'.join(f'{k}: {v}' for k, v in fields.items()),
                              'raw_fields': fields, 'tags': [], 'inferred_tags': [], 'images': images,
                              'provenance': {'source_type': 'user-supplied-unverified', 'workbook': book.name,
                                             'workbook_sha256': book_hash, 'sheet': sheet, 'row': row_num},
                              'collection_note': '图文位置／文件名配对，未证明属性官方正确、图像类型或许可'})
        report['records'] += 1
        report['paired_records'] += bool(images)
        report['images'] += len(images)
        report['references'].append({'ref_id': rid, 'version': ref['version'], 'title': title})
        if not images:
            report['missing_images'].append(title)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('workbook')
    p.add_argument('--db', required=True)
    p.add_argument('--source-id', required=True)
    p.add_argument('--sheet', required=True)
    p.add_argument('--title-column', required=True)
    p.add_argument('--image-dir')
    p.add_argument('--filename-column')
    a = p.parse_args()
    lib = Library(a.db)
    try:
        result = import_book(lib, a.workbook, a.sheet, a.title_column, a.source_id, a.image_dir, a.filename_column)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    finally:
        lib.db.close()


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, zipfile.BadZipFile) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
