"""Manage local accounts from a private terminal as the application service user."""
import argparse
import getpass
import os
import secrets
import sys

from core.config import load_environment

load_environment()

from werkzeug.security import generate_password_hash
from core.authentication import digest, now, password_problem, revoke_user, valid_username
from database import db_connection, init_db


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('create', 'activate', 'recover', 'reset-password', 'revoke-sessions'))
    parser.add_argument('username', nargs='?')
    parser.add_argument('--admin', action='store_true', help='Grant administrator role when creating an account')
    args = parser.parse_args()
    if args.action == 'revoke-sessions':
        if args.admin or (args.username is not None and not valid_username(args.username)):
            parser.error('revoke-sessions takes an optional username')
    elif not valid_username(args.username) or (args.admin and args.action != 'create'):
        parser.error('Provide a printable username of at most 128 characters. --admin applies to create.')
    if not sys.stdin.isatty() or not sys.stdout.isatty() or os.geteuid() == 0:
        parser.error('Run from a private terminal as the non-root application user')

    os.umask(0o077)
    init_db()
    if args.action == 'revoke-sessions':
        with db_connection(write=True) as conn:
            if args.username is None:
                conn.execute('DELETE FROM auth_sessions')
                conn.execute('DELETE FROM login_challenges')
                conn.execute('DELETE FROM activation_codes')
            else:
                user = conn.execute('SELECT id FROM users WHERE username=?', (args.username,)).fetchone()
                if not user:
                    parser.error('Account does not exist')
                revoke_user(conn, user['id'])
        print('Sessions and pending sign-ins revoked.')
        return

    password_hash = None
    if args.action in ('create', 'reset-password'):
        password = getpass.getpass('New password: ')
        problem = password_problem(password)
        if problem or password != getpass.getpass('Confirm password: '):
            parser.error(problem or 'Passwords differ')
        password_hash = generate_password_hash(password)

    code = None
    with db_connection(write=True) as conn:
        user = conn.execute('SELECT * FROM users WHERE username = ?', (args.username,)).fetchone()
        if args.action == 'create':
            if user:
                parser.error('Account already exists')
            user_id = conn.execute(
                'INSERT INTO users(username, password_hash, is_admin, password_update_required) VALUES (?, ?, ?, 0)',
                (args.username, password_hash, args.admin),
            ).lastrowid
        elif not user:
            parser.error('Account does not exist')
        else:
            user_id = user['id']
        if args.action == 'activate' and user['totp_secret'] is not None:
            parser.error('Account already has an authenticator. Use recover to replace it.')
        revoke_user(conn, user_id)
        if args.action == 'reset-password':
            conn.execute('UPDATE users SET password_hash = ?, password_update_required = 0 WHERE id = ?',
                         (password_hash, user_id))
        if args.action == 'recover':
            conn.execute('UPDATE users SET totp_secret = NULL, last_totp_step = -1 WHERE id = ?', (user_id,))
        if args.action != 'reset-password' or user['totp_secret'] is None:
            code = secrets.token_urlsafe(24)
            conn.execute('INSERT INTO activation_codes(user_id, digest, expires) VALUES (?, ?, ?)',
                         (user_id, digest(code), now() + 600))
    if code:
        print('Activation code (expires in 10 minutes, deliver privately):', code)
    else:
        print('Password updated and sessions revoked.')


if __name__ == '__main__':
    main()
