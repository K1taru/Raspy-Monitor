#!/usr/bin/env python3
"""Create an age-encrypted SQLite and environment backup for the user service."""
import argparse
import datetime
import os
import shutil
import sqlite3
import subprocess
import tarfile
import tempfile
from contextlib import closing
from pathlib import Path


def backup(database, environment, destination, recipient):
    os.umask(0o077)
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    if destination.is_symlink() or destination.stat().st_mode & 0o077:
        raise ValueError('The backup directory must be private')
    if not database.is_file() or not environment.is_file():
        raise ValueError('The database and environment file must exist')
    if not recipient.startswith('age1'):
        raise ValueError('The backup recipient must be an age public key')
    now = datetime.datetime.now(datetime.timezone.utc)
    name = now.strftime('raspy-security-%Y%m%dT%H%M%S%fZ.tar.age')
    with tempfile.TemporaryDirectory(prefix='.raspy-backup-', dir=destination) as tmp:
        staging = Path(tmp)
        snapshot = staging / 'monitor.db'
        with (closing(sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True)) as source,
              closing(sqlite3.connect(snapshot)) as copy):
            source.backup(copy)
            if copy.execute('PRAGMA integrity_check').fetchone() != ('ok',):
                raise RuntimeError('SQLite backup failed integrity check')
        shutil.copyfile(environment, staging / '.env')
        encrypted = staging / name
        with subprocess.Popen(['age', '--encrypt', '--recipient', recipient, '--output', encrypted],
                              stdin=subprocess.PIPE) as process:
            with tarfile.open(fileobj=process.stdin, mode='w|') as archive:
                for item in ('monitor.db', '.env'):
                    archive.add(staging / item, arcname=item)
            process.stdin.close()
            if process.wait():
                raise RuntimeError('Backup encryption failed')
        encrypted.replace(destination / name)

    cutoff = now.timestamp() - 30 * 86400
    for path in destination.glob('raspy-security-*.tar.age'):
        if path.is_file() and not path.is_symlink() and path.stat().st_mtime < cutoff:
            path.unlink()
    print(f'Encrypted backup created: {name}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    parser.add_argument('environment', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('recipient_file', type=Path)
    args = parser.parse_args()
    backup(args.database, args.environment, args.destination, args.recipient_file.read_text().strip())


if __name__ == '__main__':
    main()
