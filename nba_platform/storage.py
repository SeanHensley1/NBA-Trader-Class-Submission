import hashlib
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from .config import utc_now


def json_text(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, default=str)


@contextmanager
def connect(path, readonly=False):
    uri = Path(path).resolve().as_uri() + ('?mode=ro' if readonly else '?mode=rw')
    conn = sqlite3.connect(uri, uri=True, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def initialize(config):
    with connect(config['database']) as conn:
        conn.executescript(Path(__file__).with_name('base_schema.sql').read_text())
        conn.executescript(Path(__file__).with_name('schema.sql').read_text())
        conn.executescript(Path(__file__).with_name('engine_schema.sql').read_text())


def event(conn, category, message, level='INFO', run_id=None, game_id=None, player_id=None):
    conn.execute('INSERT INTO events(created_at,run_id,level,category,message,game_id,player_id) VALUES(?,?,?,?,?,?,?)',
                 (utc_now(), run_id, level, category, message, game_id, player_id))
    if level in ('ERROR', 'WARNING'):
        print(f'{level}: {category}: {message}')


def freshness(conn, source, success, details=None, error=None, timestamp=None):
    stamp = timestamp or utc_now()
    conn.execute('''INSERT INTO data_freshness VALUES(?,?,?,?,?,?)
        ON CONFLICT(source) DO UPDATE SET last_attempt=excluded.last_attempt,
        last_success=COALESCE(excluded.last_success,data_freshness.last_success),
        status=excluded.status,error=excluded.error,details_json=excluded.details_json''',
        (source, stamp, stamp if success else None, 'OK' if success else 'ERROR', error, json_text(details)))


def store_prediction(conn, row):
    keys = list(row)
    conn.execute(f"INSERT OR IGNORE INTO predictions ({','.join(keys)}) VALUES ({','.join('?' for _ in keys)})",
                 [row[k] for k in keys])
    return conn.execute('SELECT prediction_id FROM predictions WHERE game_id=? AND player_id=? AND prediction_stage=? AND model_version=? AND input_hash=?',
                        tuple(row[k] for k in ('game_id','player_id','prediction_stage','model_version','input_hash'))).fetchone()[0]


def digest(value):
    return hashlib.sha256(json_text(value).encode()).hexdigest()
