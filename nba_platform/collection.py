"""Optional endpoint families retain all returned fields without inventing mappings."""
import json
from datetime import datetime,timedelta,timezone
from .config import utc_now,today
from .storage import connect,digest,event,freshness,json_text

FAMILIES={name:('/nba/v1/stats/tracking',{'type':name}) for name in
          ['passing','drives','possessions','rebounding','catchshoot','pullupshot','painttouch','posttouch']}
FAMILIES.update(defense=('/nba/v1/stats/defense',{'type':'overall'}),matchups=('/nba/v1/matchups',{}))


def capability(conn,family,endpoint,rows=None,error=None):
    status='AVAILABLE' if error is None else 'UNAVAILABLE'
    conn.execute('INSERT OR REPLACE INTO api_capabilities VALUES(?,?,?,?,?,?)',
                 (family,endpoint,utc_now(),status,len(rows) if rows is not None else None,str(error) if error else None))


def store_raw(conn,family,rows):
    for row in rows:
        game_id=row.get('game_id') or (row.get('game') or {}).get('id')
        player_id=row.get('player_id') or (row.get('player') or {}).get('id')
        key=str(row['id']) if row.get('id') is not None else digest(row)
        conn.execute('''INSERT INTO raw_stat_records VALUES(?,?,?,?,?,?) ON CONFLICT(family,record_key)
            DO UPDATE SET captured_at=excluded.captured_at,payload_json=excluded.payload_json''',
            (family,key,game_id,player_id,utc_now(),json_text(row)))


def refresh_supplemental(config,client):
    """Small recent-date overlap; no automatic full historical download."""
    results={}
    for family in config.get('supplemental_families',[]):
        endpoint,extra=FAMILIES[family]
        with connect(config['database']) as c:
            previous=c.execute('SELECT * FROM api_capabilities WHERE family=?',(family,)).fetchone()
        if previous and previous['status']=='UNAVAILABLE' and any(code in (previous['message'] or '') for code in ('HTTP 401','HTTP 403')) and (datetime.now(timezone.utc)-datetime.fromisoformat(previous['checked_at'])).total_seconds()<config['optional_retry_hours']*3600:
            results[family]='UNAVAILABLE (retry deferred)'; continue
        try:
            rows=client.all(endpoint,dict(extra,start_date=str(today(config)-timedelta(days=config['supplemental_days'])),end_date=str(today(config))))
            with connect(config['database']) as c:
                store_raw(c,family,rows); capability(c,family,endpoint,rows)
                freshness(c,'tracking:'+family,True,{'rows':len(rows),'coverage':'recent window only'})
                c.execute('INSERT OR REPLACE INTO supplemental_sync VALUES(?,?,?,?,?)',
                          (family,str(today(config)),utc_now(),len(rows),'AVAILABLE' if rows else 'EMPTY'))
            results[family]=len(rows)
        except Exception as exc:
            with connect(config['database']) as c:
                capability(c,family,endpoint,error=str(exc)); freshness(c,'tracking:'+family,False,error=str(exc))
                event(c,'optional_data',str(exc),'WARNING')
            results[family]='UNAVAILABLE'
    with connect(config['database']) as c:
        freshness(c,'tracking',all(isinstance(v,int) for v in results.values()),results)
    return results


def refresh_lineups(config,client,games):
    if not games: return 0
    endpoint='/nba/v1/projected_lineups'
    try:
        rows=client.all(endpoint,{'game_ids[]':[g['id'] for g in games]})
        stamp=utc_now()
        with connect(config['database']) as c:
            for row in rows:
                key=digest(row)
                c.execute('INSERT OR IGNORE INTO lineup_snapshots VALUES(?,?,?,?,?,?,?)',
                          (key,stamp,row['game_id'],row['team_id'],row['status'],row.get('updated_at'),json_text(row)))
            capability(c,'lineups',endpoint,rows); freshness(c,'lineups',True,{'rows':len(rows)})
        from .engine import invalidate_changed_context
        invalidate_changed_context(config)
        return len(rows)
    except Exception as exc:
        with connect(config['database']) as c:
            capability(c,'lineups',endpoint,error=str(exc)); freshness(c,'lineups',False,error=str(exc)); event(c,'lineups',str(exc),'WARNING')
        return 0


def collect_live(config,client):
    rows=client.all('/nba/v1/box_scores/live')
    with connect(config['database']) as c:
        for row in rows:
            home=row.get('home_team_score'); away=row.get('visitor_team_score')
            c.execute('INSERT INTO live_snapshots VALUES(?,?,?,?,?,?,?,?,?)',
                      (digest([utc_now(),row]),utc_now(),row['id'],row.get('period'),row.get('time'),home,away,
                       None if home is None or away is None else home-away,json_text(row)))
    return len(rows)
