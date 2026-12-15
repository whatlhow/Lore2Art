#!/usr/bin/env python3
"""Launch the standalone local asset manager from any working directory."""
import argparse
from pathlib import Path
import sys
import threading
import webbrowser

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'scripts'))
from lore import Library, serve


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
