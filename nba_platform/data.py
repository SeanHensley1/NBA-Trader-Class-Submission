"""Incremental collection. API batches are fetched fully before database writes."""
from datetime import date, datetime, timedelta, timezone
import json
import math
from database import convert_minutes
from .config import today, utc_now
from .storage import connect, event, freshness, json_text

BASIC_MAP = {'points':'pts','rebounds':'reb','assists':'ast','threes':'fg3m',
             'steals':'stl','blocks':'blk','turnovers':'turnover','personal_fouls':'pf'}
BASIC_STATS = ['points','rebounds','assists','threes','fgm','fga','fg_pct','fg3a','fg3_pct',
               'ftm','fta','ft_pct','oreb','dreb','steals','blocks','turnovers','personal_fouls','plus_minus']


def state(game):
    if game.get('status_state'):
        return game['status_state']
    if game.get('postponed'):
        return 'postponed'
    if str(game.get('status','')).lower().startswith('final'):
        return 'final'
    if game.get('period', 0) > 0:
        return 'in_progress'
    # Older API responses use an ISO start time in status.
    try:
        datetime.fromisoformat(game.get('status','').replace('Z','+00:00'))
        return 'scheduled'
    except ValueError:
        return 'unknown'


def pregame(game, now=None):
    if state(game) != 'scheduled':
        return False
    tipoff = game.get('datetime')
    if not tipoff:
        return False  # Unknown tipoff cannot establish that this is still pregame.
    try:
        start = datetime.fromisoformat(tipoff.replace('Z','+00:00'))
        return start > (now or datetime.now(timezone.utc))
    except (ValueError, TypeError):
        return False


def save_schedule(conn, games, stamp):
    for g in games:
        home, away = g['home_team'], g['visitor_team']
        conn.execute('''INSERT INTO schedule_games VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
          ON CONFLICT(game_id) DO UPDATE SET game_date=excluded.game_date,
          tipoff_at=excluded.tipoff_at,status=excluded.status,status_state=excluded.status_state,
          season=excluded.season,postseason=excluded.postseason,
          home_team_id=excluded.home_team_id,home_team_name=excluded.home_team_name,
          away_team_id=excluded.away_team_id,away_team_name=excluded.away_team_name,
          fetched_at=excluded.fetched_at,raw_json=excluded.raw_json''',
          (g['id'],g['date'][:10],g.get('datetime'),g.get('status'),state(g),g['season'],
           int(g.get('postseason',False)),home['id'],home['full_name'],away['id'],away['full_name'],stamp,json_text(g)))


def discover_games(config, client, now=None):
    current = now or today(config)
    # Query bounded windows until the first date with eligible games is found.
    for offset in range(0, config['prediction_horizon_days'] + 1, 14):
        start = current + timedelta(days=offset)
        end = min(current + timedelta(days=config['prediction_horizon_days']), start + timedelta(days=13))
        games = client.all('/v1/games', {'start_date':str(start),'end_date':str(end)})
        stamp = utc_now()
        with connect(config['database']) as conn:
            save_schedule(conn, games, stamp)
        eligible = [g for g in games if pregame(g)]
        if eligible:
            first = min(g['date'][:10] for g in eligible)
            result = sorted((g for g in eligible if g['date'][:10] == first), key=lambda g:g['id'])
            with connect(config['database']) as conn:
                freshness(conn,'schedule',True,{'games':len(result),'date':first},timestamp=stamp)
            return result
    with connect(config['database']) as conn:
        freshness(conn,'schedule',True,{'games':0,'searched_through':str(end)})
    return []


def discover_rosters(config, client, games):
    ids = sorted({g[k]['id'] for g in games for k in ('home_team','visitor_team')})
    if not ids:
        return []
    players = client.all('/v1/players/active', {'team_ids[]':ids})
    stamp = utc_now()
    roster = []
    for p in players:
        team = p.get('team') or {}
        if team.get('id') not in ids:
            raise ValueError('Active player endpoint returned a team outside requested rosters')
        roster.append({'player_id':p['id'],'player_name':f"{p['first_name']} {p['last_name']}",
                       'team_id':team['id'],'team_name':team['full_name']})
    if set(ids) - {p['team_id'] for p in roster}:
        raise ValueError('Current roster response is missing an upcoming team')
    with connect(config['database']) as conn:
        for p in roster:
            conn.execute('INSERT INTO roster_snapshots VALUES(?,?,?,?,?)',
                         (stamp,p['player_id'],p['player_name'],p['team_id'],p['team_name']))
        freshness(conn,'rosters',True,{'players':len(roster)},timestamp=stamp)
    return roster


def upsert(conn, table, row, keys):
    columns = list(row)
    prior = conn.execute(f"SELECT {','.join(columns)} FROM {table} WHERE " + ' AND '.join(k+'=?' for k in keys),
                         [row[k] for k in keys]).fetchone()
    # Missing provider fields must not erase previously stored observations.
    if prior:
        row = {c: prior[c] if row[c] is None else row[c] for c in columns}
    if prior and all(prior[c] == row[c] for c in columns):
        return 'unchanged'
    updates = ','.join(f'{c}=excluded.{c}' for c in columns if c not in keys)
    conn.execute(f"INSERT INTO {table} ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)}) "
                 f"ON CONFLICT({','.join(keys)}) DO UPDATE SET {updates}",list(row.values()))
    return 'updated' if prior else 'inserted'


def save_basic(conn, stats, game):
    from .collection import store_raw
    store_raw(conn, 'basic', stats)
    counts = {'inserted':0,'updated':0,'unchanged':0}
    teams = {game['home_team']['id'],game['visitor_team']['id']}
    if not stats or {s['team']['id'] for s in stats} != teams:
        raise ValueError(f"Game {game['id']}: incomplete box scores; will retry")
    for team_id, score in [(game['home_team']['id'],game['home_team_score']),
                           (game['visitor_team']['id'],game['visitor_team_score'])]:
        points = [s.get('pts') for s in stats if s['team']['id'] == team_id]
        if score is None or any(p is None for p in points) or sum(points) != score:
            raise ValueError(f"Game {game['id']}: player points do not reconcile to team score; will retry")
    for s in stats:
        if s['game']['id'] != game['id'] or s.get('pts') is None or s.get('min') is None:
            raise ValueError('Incomplete or mismatched player box score; will retry')
        minutes = str(s['min'])
        try:
            parts = minutes.split(':')
            parsed_minutes = float(parts[0]) + (float(parts[1])/60 if len(parts) == 2 else 0)
            if len(parts)>2 or (len(parts)==2 and not 0<=float(parts[1])<60): raise ValueError()
            if not math.isfinite(parsed_minutes) or not 0<=parsed_minutes<=80: raise ValueError()
            for field in ['pts','reb','ast','fg3m','fgm','fga','fg3a','ftm','fta','turnover']:
                value=s.get(field)
                if value is not None and (not math.isfinite(float(value)) or float(value)<0): raise ValueError()
            for made, attempted in [('fgm','fga'),('fg3m','fg3a'),('ftm','fta'),('fg3m','fgm'),('fg3a','fga')]:
                if s.get(made) is not None and s.get(attempted) is not None and s[made]>s[attempted]: raise ValueError()
        except (TypeError,ValueError):
            raise ValueError(f"Game {game['id']}: invalid box-score values; transaction rejected") from None
        team = s['team']['id']
        home = team == game['home_team']['id']
        row = dict(player_id=s['player']['id'],game_id=game['id'],season=game['season'],
                   game_date=game['date'],minutes=parsed_minutes,team_id=team,
                   opponent_team_id=game['visitor_team']['id'] if home else game['home_team']['id'],
                   is_home=int(home),home_team_score=game['home_team_score'],visitor_team_score=game['visitor_team_score'],
                   postseason=int(game.get('postseason',False)))
        row.update({col:s.get(BASIC_MAP.get(col,col)) for col in BASIC_STATS})
        counts[upsert(conn,'player_game_stats',row,['player_id','game_id'])] += 1
    return counts


def save_advanced(conn, stats, game_id):
    from .collection import store_raw
    store_raw(conn, 'advanced', stats)
    columns = [r['name'] for r in conn.execute('PRAGMA table_info(player_advanced_stats)')]
    count = 0
    for s in stats:
        if s['game']['id'] != game_id or s.get('period',0) != 0:
            raise ValueError('Mismatched advanced stats')
        row = {col:s.get(col) for col in columns}
        row.update(player_id=s['player']['id'],game_id=game_id,season=s['game']['season'],
                   game_date=s['game']['date'],period=0)
        count += upsert(conn,'player_advanced_stats',row,['player_id','game_id','period']) == 'inserted'
    # Missing active player rows remain pending for another run.
    missing = conn.execute('''SELECT COUNT(*) FROM player_game_stats g WHERE g.game_id=? AND g.minutes>0
        AND NOT EXISTS(SELECT 1 FROM player_advanced_stats a WHERE a.player_id=g.player_id
                       AND a.game_id=g.game_id AND a.period=0)''',(game_id,)).fetchone()[0]
    return count, bool(stats) and missing == 0


def update_injuries(config, client):
    injuries = client.all('/v1/player_injuries')
    stamp = utc_now()
    with connect(config['database']) as conn:
        for injury in injuries:
            p = injury['player']
            conn.execute('''INSERT INTO injury_snapshots(captured_at,player_id,team_id,first_name,last_name,
                           status,return_date,description) VALUES(?,?,?,?,?,?,?,?)''',
                         (stamp,p['id'],p.get('team_id'),p.get('first_name'),p.get('last_name'),
                          injury.get('status'),injury.get('return_date'),injury.get('description')))
        conn.execute('INSERT INTO injury_batches VALUES(?,?)',(stamp,len(injuries)))
        freshness(conn,'injuries',True,{'rows':len(injuries)},timestamp=stamp)
    from .engine import invalidate_changed_context
    invalidate_changed_context(config)
    return len(injuries)


def update_data(config, client, run_id=None):
    summary = dict(games_checked=0,new_games_found=0,player_rows_inserted=0,player_rows_updated=0,
                   advanced_rows_inserted=0,injury_snapshot_rows=0,duplicates_skipped=0,errors=0)
    current = today(config)
    with connect(config['database']) as conn:
        last = conn.execute("SELECT details_json FROM data_freshness WHERE source='games' AND status='OK'").fetchone()
        latest = conn.execute('SELECT MAX(date(game_date)) FROM player_game_stats').fetchone()[0]
    checkpoint = json.loads(last[0]).get('checked_through') if last else latest
    start = date.fromisoformat(checkpoint) if checkpoint else date(current.year if current.month>=10 else current.year-1,10,1)
    start -= timedelta(days=config['refresh_overlap_days'])
    try:
        games = client.all('/v1/games',{'start_date':str(start),'end_date':str(current)})
        summary['games_checked'] = len(games)
        completed = {g['id']:g for g in games if state(g)=='final'}
        with connect(config['database']) as conn:
            save_schedule(conn,games,utc_now())
            pending = conn.execute('''SELECT s.raw_json FROM game_sync g JOIN schedule_games s USING(game_id)
                WHERE g.basic_complete_at IS NULL OR g.advanced_complete_at IS NULL''').fetchall()
            for row in pending:
                g = json.loads(row[0]); completed.setdefault(g['id'],g)
        basic_failed = advanced_failed = False
        basic_needed, advanced_needed = {}, {}
        for gid, g in completed.items():
            with connect(config['database']) as conn:
                sync = conn.execute('SELECT * FROM game_sync WHERE game_id=?',(gid,)).fetchone()
                exists = conn.execute('SELECT 1 FROM player_game_stats WHERE game_id=? LIMIT 1',(gid,)).fetchone()
                conn.execute('INSERT OR IGNORE INTO game_sync(game_id,game_date) VALUES(?,?)',(gid,g['date'][:10]))
            summary['new_games_found'] += not bool(exists)
            recent = g['date'][:10] >= str(current-timedelta(days=config['refresh_overlap_days']))
            if not sync or not sync['basic_complete_at'] or recent: basic_needed[gid] = g
            if not sync or not sync['advanced_complete_at'] or recent: advanced_needed[gid] = g
        # Batch game IDs so first-run catch-up does not make two requests per game.
        for family, needed, endpoint in [('basic', basic_needed, '/v1/stats'),
                                        ('advanced', advanced_needed, '/nba/v2/stats/advanced')]:
            ids = list(needed)
            for offset in range(0, len(ids), 25):
                batch_ids = ids[offset:offset+25]
                try:
                    rows = client.all(endpoint, {'game_ids[]': batch_ids, 'period': 0})
                    by_game = {gid: [] for gid in batch_ids}
                    for row in rows:
                        gid = row['game']['id']
                        if gid not in by_game: raise ValueError('API returned an unrequested game')
                        by_game[gid].append(row)
                    for gid in batch_ids:
                        try:
                            with connect(config['database']) as conn:
                                if family == 'basic':
                                    counts = save_basic(conn, by_game[gid], needed[gid])
                                    conn.execute('UPDATE game_sync SET basic_complete_at=?,last_error=NULL WHERE game_id=?',(utc_now(),gid))
                                    summary['player_rows_inserted'] += counts['inserted']
                                    summary['player_rows_updated'] += counts['updated']
                                    summary['duplicates_skipped'] += counts['unchanged']
                                else:
                                    count, complete = save_advanced(conn, by_game[gid], gid)
                                    conn.execute('UPDATE game_sync SET advanced_complete_at=? WHERE game_id=?',(utc_now() if complete else None,gid))
                                    summary['advanced_rows_inserted'] += count
                                    if not complete: advanced_failed = True
                        except Exception as exc:
                            if family == 'basic': basic_failed = True
                            else: advanced_failed = True
                            summary['errors'] += 1
                            with connect(config['database']) as conn:
                                event(conn,family,str(exc),'ERROR',run_id,gid)
                                conn.execute('UPDATE game_sync SET last_error=? WHERE game_id=?',(str(exc),gid))
                except Exception as exc:
                    if family == 'basic': basic_failed = True
                    else: advanced_failed = True
                    summary['errors'] += 1
                    with connect(config['database']) as conn: event(conn,family,str(exc),'ERROR',run_id)
        with connect(config['database']) as conn:
            freshness(conn,'games',not basic_failed,{'checked_through':str(current),**summary},error='Incomplete box scores' if basic_failed else None)
            freshness(conn,'advanced',not (advanced_failed or basic_failed),summary,
                      error='Advanced stats pending or collection failed' if advanced_failed or basic_failed else None)
    except Exception as exc:
        summary['errors'] += 1
        with connect(config['database']) as conn:
            freshness(conn,'games',False,error=str(exc)); event(conn,'updater',str(exc),'ERROR',run_id)
    try:
        summary['injury_snapshot_rows'] = update_injuries(config,client)
    except Exception as exc:
        summary['errors'] += 1
        with connect(config['database']) as conn:
            freshness(conn,'injuries',False,error=str(exc)); event(conn,'injuries',str(exc),'ERROR',run_id)
    print('\nDATA UPDATE COMPLETE')
    for key,value in summary.items(): print(f'{key.replace("_"," ").capitalize()}: {value}')
    return summary
