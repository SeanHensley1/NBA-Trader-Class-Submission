"""Batch the unchanged production feature builder by game date.

All incoming outcomes are absent and share one date cutoff. This changes only
computation reuse, not feature definitions, histories, estimators or chronology.
"""
from nba_platform.prop_features import build_features


class BatchFeatures:
    def __init__(self):
        self.candidates = []
        self.cache = {}
        self.history = None

    def __call__(self, history, config, player, game):
        if self.history is not history:
            self.cache.clear(); self.history = history
        day = game['date'][:10]
        key = (player['player_id'],game['id'],player['team_id'])
        if key not in self.cache:
            pairs = {p['player_id']:(p,g) for p,g in self.candidates if g['date'][:10] == day}
            pairs[player['player_id']] = (player,game)
            incoming=[]
            for p,g in pairs.values():
                home=p['team_id']==g['home_team']['id']
                opp=g['visitor_team'] if home else g['home_team']
                incoming.append(dict(player_id=p['player_id'],game_id=g['id'],team_id=p['team_id'],
                    opponent_team_id=opp['id'],is_home=int(home),postseason=int(g.get('postseason',False)),
                    season=g['season'],game_date=day))
            frame,columns=build_features(history,config,incoming)
            for p,g in pairs.values():
                row=frame[(frame.player_id==p['player_id']) & (frame.game_id==g['id'])]
                self.cache[(p['player_id'],g['id'],p['team_id'])]=(row,columns)
        row,columns=self.cache[key]
        if len(row)!=1:raise ValueError('INSUFFICIENT_HISTORY: at least 20 prior appearances required')
        return row,columns
