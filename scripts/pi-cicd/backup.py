"""Snapshot state before release activation. SQLite uses its online backup API."""
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile

source, dest = map(Path, sys.argv[1:])
if not source.is_dir() or not any(source.iterdir()):
    raise SystemExit(0)
os.umask(0o077)
dest.mkdir(mode=0o700, parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(dir=dest) as temporary:
    output = Path(temporary) / 'snapshot'
    output.mkdir(mode=0o700)
    for item in source.rglob('*'):
        target = output / item.relative_to(source)
        if item.is_symlink():
            raise ValueError(f'Backup source contains a symlink: {item}')
        if item.is_dir():
            target.mkdir(mode=0o700, exist_ok=True)
        elif item.is_file():
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            if item.name.endswith(('-wal', '-shm', '-journal')):
                continue
            with item.open('rb') as stream:
                sqlite_header = stream.read(16) == b'SQLite format 3\x00'
            if sqlite_header:
                with sqlite3.connect(item.resolve().as_uri() + '?mode=ro', uri=True) as db:
                    with sqlite3.connect(target) as backup:
                        db.backup(backup)
            else:
                shutil.copyfile(item, target)
        elif not item.name.endswith('.sock'):
            raise ValueError(f'Unsupported backup entry: {item}')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    output.rename(dest / stamp)
for snapshot in sorted(dest.glob('????????T??????.??????Z'), reverse=True)[5:]:
    if snapshot.is_dir() and not snapshot.is_symlink():
        shutil.rmtree(snapshot)
