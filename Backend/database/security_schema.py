"""Additive authentication migration for existing Raspy Monitor databases."""


def migrate_security(conn):
    version = conn.execute('PRAGMA user_version').fetchone()[0]
    if version == 1:
        return
    if version != 0:
        raise RuntimeError('Unsupported database schema version')
    for statement in (
        'ALTER TABLE users ADD COLUMN password_update_required INTEGER NOT NULL DEFAULT 1',
        'ALTER TABLE users ADD COLUMN totp_secret BLOB',
        'ALTER TABLE users ADD COLUMN last_totp_step INTEGER NOT NULL DEFAULT -1',
        '''CREATE TABLE activation_codes (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            digest TEXT UNIQUE NOT NULL, expires INTEGER NOT NULL
        )''',
        '''CREATE TABLE login_challenges (
            digest TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            expires INTEGER NOT NULL, password_hash TEXT NOT NULL, pending_seed BLOB
        )''',
        '''CREATE TABLE auth_sessions (
            id TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            expires INTEGER NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
        )''',
        'CREATE INDEX auth_sessions_user ON auth_sessions(user_id)',
        '''CREATE TABLE refresh_tokens (
            digest TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES auth_sessions(id) ON DELETE CASCADE,
            used INTEGER NOT NULL DEFAULT 0
        )''',
        'CREATE INDEX refresh_tokens_session ON refresh_tokens(session_id)',
        'PRAGMA user_version=1',
    ):
        conn.execute(statement)
