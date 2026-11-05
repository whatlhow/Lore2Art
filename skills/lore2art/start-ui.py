#!/usr/bin/env python3
"""Launch the standalone local asset manager from any working directory."""
import argparse
from io import BytesIO
from pathlib import Path
import sys
import threading
import webbrowser
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'scripts'))
from lore import Library, serve
from packs import Packs


def install_examples(lib):
    examples = ROOT / 'scripts' / 'examples'
    if not examples.is_dir():
        return
    packs = Packs(lib)
    for folder in sorted(examples.iterdir()):
        if not (folder / 'lore2art-catalog.json').is_file():
            continue
        archive_data = BytesIO()
        with ZipFile(archive_data, 'w') as archive:
            for path in sorted(folder.rglob('*')):
                if path.is_file():
                    member = ZipInfo(path.relative_to(folder).as_posix())
                    archive.writestr(member, path.read_bytes())
        packs.import_zip(archive_data.getvalue(), folder.name + '.zip')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--port', type=int, default=8765)
    p.add_argument('--data-dir', type=Path, default=ROOT / '.lore2art')
    p.add_argument('--no-browser', action='store_true')
    args = p.parse_args()
    db = args.data_dir.resolve() / 'library.sqlite'
    first = not db.exists()
    lib = Library(db)
    try:
        if first:
            lib.init()
            install_examples(lib)
        else:
            lib.ensure_builtin_sites()
    finally:
        lib.db.close()
    if not args.no_browser:
        timer = threading.Timer(1, lambda: webbrowser.open(f'http://127.0.0.1:{args.port}'))
        timer.daemon = True
        timer.start()
    try:
        serve(db, args.port)
    except KeyboardInterrupt:
        pass
    except OSError as e:
        print(f'Unable to start local UI: {e}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
