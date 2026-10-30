#!/usr/bin/env python3
"""Export a selected, offline reference dataset with aligned JSON/CSV and images."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import zipfile
from lore import Library, stamp


def image_extension(data):
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return '.png'
    if data.startswith(b'\xff\xd8\xff'):
        return '.jpg'
    if data.startswith((b'GIF87a', b'GIF89a')):
        return '.gif'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return '.webp'
    return None


def export_pack(lib, output, source_ids):
    if not source_ids:
        raise ValueError('Explicit source IDs are required; do not mix unrelated projects by default')
    sources = [lib.source(sid) for sid in source_ids]
    refs = [ref for ref in lib.records('ref') if ref['source_id'] in source_ids]
    assets = {}
    rows = []
    failures = []
    paired = 0
    for ref in refs:
        paired_this_ref = False
        for index, image in enumerate(ref.get('images', [])):
            stored = lib.db.execute('SELECT path FROM downloads WHERE ref_id=? AND version=? AND url=?',
                                    (ref['id'], ref['version'], image.get('url', ''))).fetchone()
            relative = image.get('local_path')
            candidate = lib.path.parent / relative if relative else Path(stored[0]) if stored else None
            try:
                if candidate is None:
                    raise ValueError('Image has not been acquired')
                path = candidate.resolve()
                if not path.is_relative_to((lib.path.parent / 'images').resolve()):
                    raise ValueError('Image is outside library storage')
                data = path.read_bytes()
                sha = hashlib.sha256(data).hexdigest()
                if image.get('sha256') and image['sha256'] != sha:
                    raise ValueError('Image hash mismatch')
                extension = image_extension(data)
                if not extension:
                    raise ValueError('Unsupported image content')
                member = 'images/' + sha + extension
                assets[member] = data
                image['package_path'] = member
                image['sha256'] = sha
                paired_this_ref = True
            except (OSError, ValueError) as e:
                failures.append({'ref_id': ref['id'], 'image_index': index, 'error': str(e)})
            # Do not leak machine-specific paths into the portable index.
            image.pop('local_path', None)
        paired += paired_this_ref
        rows.append({'ref_id': ref['id'], 'version': ref['version'], 'title': ref['title'],
                     'source_id': ref['source_id'], 'page_url': ref.get('page_url', ''),
                     'text': ref['text'], 'raw_fields': json.dumps(ref.get('raw_fields', {}), ensure_ascii=False),
                     'images': json.dumps(ref.get('images', []), ensure_ascii=False)})
    if not refs:
        raise ValueError('Selected sources contain no reference records; cannot export an acquired dataset')
    manifest = {'format_version': 1, 'exported_at': stamp(), 'sources': sources,
                'records': len(refs), 'records_with_local_images': paired, 'unique_images': len(assets),
                'missing_or_invalid_images': failures,
                'status': 'complete-for-selected-records' if paired == len(refs) and not failures else 'partial',
                'coverage_note': 'Covers selected imported records only, not the entire source website. Pairing is not semantic verification.'}
    table = io.StringIO(newline='')
    writer = csv.DictWriter(table, fieldnames=list(rows[0]))
    writer.writeheader()
    for row in rows:
        # Keep CSV inert when opened in spreadsheet applications; JSON remains exact.
        writer.writerow({k: "'" + v if isinstance(v, str) and v.startswith(('=', '+', '-', '@')) else v for k, v in row.items()})
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise ValueError('Output already exists; select a new path to preserve prior packs')
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2))
        z.writestr('references.json', json.dumps(refs, ensure_ascii=False, indent=2))
        z.writestr('references.csv', '\ufeff' + table.getvalue())
        z.writestr('README.md', '# Reference dataset\n\nUse references.csv for browsing and references.json as the exact index. Image paths are relative to this archive. Original sources, facts and inferences remain in each record. Check manifest.json for acquisition gaps. Unknown metadata remains unknown. This package contains no predefined aesthetic, generator or executable instructions.\n')
        for name, data in assets.items():
            z.writestr(name, data)
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', required=True)
    p.add_argument('--source-id', action='append', required=True)
    p.add_argument('--output', required=True)
    a = p.parse_args()
    lib = Library(a.db)
    try:
        print(json.dumps(export_pack(lib, a.output, a.source_id), ensure_ascii=False, indent=2))
    finally:
        lib.db.close()


if __name__ == '__main__':
    main()
