import json
from .storage import connect
from .config import today


def quality_report(config):
    with connect(config['database'],readonly=True) as conn:
        row=conn.execute('''SELECT COUNT(*) player_rows,COUNT(DISTINCT game_id) total_games,
             COUNT(DISTINCT player_id) total_players,MAX(date(game_date)) latest_game_date,
             GROUP_CONCAT(DISTINCT season) seasons FROM player_game_stats''').fetchone()
        report=dict(row)
        report['advanced_matched_rows']=conn.execute('''SELECT COUNT(*) FROM player_game_stats g
            WHERE EXISTS(SELECT 1 FROM player_advanced_stats a WHERE a.player_id=g.player_id
                         AND a.game_id=g.game_id AND a.period=0)''').fetchone()[0]
        report['advanced_coverage_percent']=round(100*report['advanced_matched_rows']/max(1,report['player_rows']),2)
        report['injury_snapshots']=conn.execute('SELECT COUNT(*) FROM injury_snapshots').fetchone()[0]
        report['upcoming_games']=conn.execute("SELECT COUNT(*) FROM schedule_games WHERE game_date>=? AND status_state='scheduled'",(str(today(config)),)).fetchone()[0]
        run=conn.execute("SELECT run_id FROM predictions ORDER BY generated_at DESC LIMIT 1").fetchone()
        report['latest_prediction_run']=run[0] if run else None
        report['prediction_counts']={r[0]:r[1] for r in conn.execute('SELECT status,COUNT(*) FROM predictions WHERE run_id=? GROUP BY status',(run[0] if run else None,))}
        report['skip_reasons']={r[0]:r[1] for r in conn.execute("SELECT skip_reason,COUNT(*) FROM predictions WHERE run_id=? AND status!='SUCCESS' GROUP BY skip_reason",(run[0] if run else None,))}
        report['players_eligible_for_prediction']=conn.execute('''SELECT COUNT(*) FROM roster_snapshots r
          WHERE captured_at=(SELECT MAX(captured_at) FROM roster_snapshots)
          AND (SELECT COUNT(*) FROM player_game_stats g WHERE g.player_id=r.player_id
               AND g.minutes>0 AND date(g.game_date)<?)>=20''',(str(today(config)),)).fetchone()[0]
        report['eligibility_note']='Current roster plus 20 prior appearances; final eligibility also checks injuries and feature validity.'
        report['database_check']=conn.execute('PRAGMA quick_check').fetchone()[0]
        return report
