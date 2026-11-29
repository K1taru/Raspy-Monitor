#!/usr/bin/env python3
"""Verify a privately extracted backup and revoke restored credentials before use."""
import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from cryptography.fernet import Fernet
from dotenv import dotenv_values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('restore_directory', type=Path)
    args = parser.parse_args()
    root = args.restore_directory
    database, environment = root / 'monitor.db', root / '.env'
    if root.is_symlink() or not root.is_dir() or root.stat().st_mode & 0o077:
        parser.error('Use a private isolated restore directory')
    if any(path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077
           for path in (database, environment)):
        parser.error('Restore the database and environment as private regular files')
    cipher = Fernet(dotenv_values(environment, interpolate=False)['TOTP_ENCRYPTION_KEY'])
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute('PRAGMA foreign_keys=ON')
        if conn.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
            raise RuntimeError('Backup database failed integrity check')
        if conn.execute('PRAGMA foreign_key_check').fetchone():
            raise RuntimeError('Backup contains invalid account relationships')
        if not conn.execute('SELECT 1 FROM users WHERE is_admin=1').fetchone():
            raise RuntimeError('Backup contains no administrator. Provision one offline before recovery.')
        for (seed,) in conn.execute('SELECT totp_secret FROM users WHERE totp_secret IS NOT NULL'):
            cipher.decrypt(seed)
        for table in ('auth_sessions', 'login_challenges', 'activation_codes'):
            conn.execute(f'DELETE FROM {table}')
    print('Restore integrity and TOTP keys verified. Restored sessions and pending sign-ins were revoked.')


if __name__ == '__main__':
    main()
