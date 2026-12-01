"""Atomic append-only scan bundles; same scan ID can be replayed only identically."""
from nba_platform.storage import connect, json_text, digest

TABLES = ('kalshi_scan_runs','kalshi_market_snapshots','kalshi_market_mappings','kalshi_model_comparisons')


def save_scan(database, report, records):
    payload_hash = digest([report, records])
    with connect(database) as c:
        c.execute('CREATE TABLE IF NOT EXISTS kalshi_scan_runs (scan_id TEXT PRIMARY KEY, fetched_at TEXT NOT NULL, payload_hash TEXT NOT NULL, report_json TEXT NOT NULL)')
        for table in TABLES[1:]:
            c.execute('CREATE TABLE IF NOT EXISTS '+table+' (scan_id TEXT NOT NULL REFERENCES kalshi_scan_runs(scan_id), ticker TEXT NOT NULL, payload_json TEXT NOT NULL, PRIMARY KEY(scan_id,ticker))')
        old = c.execute('SELECT payload_hash FROM kalshi_scan_runs WHERE scan_id=?',(report['scan_id'],)).fetchone()
        if old:
            if old[0] != payload_hash: raise ValueError('Scan ID already contains different data; prior snapshot preserved')
            return
        c.execute('INSERT INTO kalshi_scan_runs VALUES(?,?,?,?)',(report['scan_id'],report['started_at'],payload_hash,json_text(report)))
        for record in records:
            ticker = record['market']['ticker']
            for table, value in zip(TABLES[1:], [record['source'],record['market'],{k:v for k,v in record.items() if k != 'source'}]):
                c.execute('INSERT INTO '+table+' VALUES(?,?,?)',(report['scan_id'],ticker,json_text(value)))
