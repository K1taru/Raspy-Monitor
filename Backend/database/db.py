"""
Database helpers — connection context manager and schema initialisation.
"""
import sqlite3
import contextlib
import os

from utils.logger import ops_log
from .security_schema import migrate_security

_DEFAULT_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'monitor.db')
DB_PATH = os.environ.get('DB_PATH', _DEFAULT_DB)


@contextlib.contextmanager
def db_connection(*, write=False):
    """Context manager yielding a SQLite connection.

    - WAL journal mode: lets the background collector write while Flask
      reads concurrently without 'database is locked' errors.
    - write=True reserves the writer lock for atomic read-modify-write operations.
    - Auto-commits on clean exit; rolls back and re-raises on exception.
    """
    ops_log.debug('Opening SQLite connection to %s', DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row          # rows accessible by column name
    conn.execute('PRAGMA journal_mode=WAL') # concurrent reads + writes
    conn.execute('PRAGMA synchronous=NORMAL')  # safe + faster than FULL with WAL
    try:
        yield conn
        conn.commit()
        ops_log.debug('SQLite connection committed and closing')
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Create or upgrade the database in a single write transaction."""
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), mode=0o700, exist_ok=True)
    with contextlib.closing(sqlite3.connect(DB_PATH)) as conn:
        conn.execute('PRAGMA journal_mode=WAL').fetchone()

    with db_connection(write=True) as conn:
        ops_log.info('Creating table "users" if not exists ...')
        conn.execute('''CREATE TABLE IF NOT EXISTS users
                        (id INTEGER PRIMARY KEY AUTOINCREMENT,
                         username TEXT UNIQUE NOT NULL,
                         password_hash TEXT NOT NULL,
                         is_admin INTEGER DEFAULT 0,
                         created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
        ops_log.info('Table "users" — OK')

        ops_log.info('Creating table "metrics_history" if not exists ...')
        conn.execute('''CREATE TABLE IF NOT EXISTS metrics_history
                        (id INTEGER PRIMARY KEY AUTOINCREMENT,
                         timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                         cpu_temp REAL,
                         cpu_freq REAL,
                         cpu_percent REAL,
                         ram_percent REAL,
                         disk_percent REAL)''')
        ops_log.info('Table "metrics_history" — OK')

        # Index speeds up the time-range queries the chart endpoint runs constantly
        ops_log.info('Creating index "idx_metrics_timestamp" if not exists ...')
        conn.execute('''CREATE INDEX IF NOT EXISTS idx_metrics_timestamp
                        ON metrics_history (timestamp)''')
        ops_log.info('Index "idx_metrics_timestamp" — OK')

        ops_log.info('Creating table "fan_curve" if not exists ...')
        conn.execute('''CREATE TABLE IF NOT EXISTS fan_curve
                        (id INTEGER PRIMARY KEY AUTOINCREMENT,
                         temp INTEGER NOT NULL,
                         speed INTEGER NOT NULL)''')
        ops_log.info('Table "fan_curve" — OK')

        migrate_security(conn)

    ops_log.info('=== DATABASE INIT COMPLETE ===')
