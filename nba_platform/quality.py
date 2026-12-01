"""Data checks used before training and recommendations. Unknowns are not filled as zeros."""
import pandas as pd
from .storage import connect


def invalid_rows(frame):
    invalid = frame['minutes'].lt(0) | frame['minutes'].gt(80)
    for made,attempt in [('fgm','fga'),('threes','fg3a'),('ftm','fta')]:
        invalid |= frame[made].lt(0) | frame[attempt].lt(0) | frame[made].gt(frame[attempt])
    for col in ['points','rebounds','assists','turnovers']:
        invalid |= frame[col].lt(0)
    invalid |= frame['threes'].gt(frame['fgm']) | frame['fg3a'].gt(frame['fga'])
    return invalid


def inspect_quality(config):
    with connect(config['database'],readonly=True) as c:
        frame=pd.read_sql_query('SELECT * FROM player_game_stats',c)
        advanced=pd.read_sql_query('SELECT * FROM player_advanced_stats WHERE period=0',c)
        pending=c.execute('SELECT COUNT(*) FROM game_sync WHERE basic_complete_at IS NULL').fetchone()[0]
        raw=[dict(r) for r in c.execute('SELECT family,COUNT(*) rows,COUNT(DISTINCT game_id) games FROM raw_stat_records GROUP BY family')]
    keys=['player_id','game_id','season','game_date','team_id','opponent_team_id','minutes','points','rebounds','assists','fga','fgm','threes','fg3a','fta','ftm','turnovers']
    report={'rows':len(frame),'games':int(frame.game_id.nunique()),'players':int(frame.player_id.nunique()),
            'latest_game_date':str(frame.game_date.max()),'duplicate_player_games':int(frame.duplicated(['player_id','game_id']).sum()),
            'duplicate_player_dates':int(frame.duplicated(['player_id','game_date']).sum()),
            'invalid_rows':int(invalid_rows(frame).sum()),'missing_key_fields':{k:int(frame[k].isna().sum()) for k in keys},
            'basic_coverage_percent':{k:round(100*frame[k].notna().mean(),2) for k in keys},
            'advanced_field_coverage_percent':{k:round(100*advanced[k].notna().mean(),2) for k in advanced if k not in keys},
            'raw_families':raw,'raw_family_game_coverage_percent':{r['family']:round(100*r['games']/max(1,frame.game_id.nunique()),2) for r in raw},'known_missing_game_batches':pending,
            'missing_games_note':'Full schedule completeness cannot be inferred from selected-player history; pending sync batches are known gaps.'}
    report['blocking']=bool(report['duplicate_player_games'] or report['invalid_rows'])
    return report
