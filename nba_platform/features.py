"""Reuse the V3 feature formulas; the saved estimator owns the input schema."""
import contextlib
import io
import hashlib
from datetime import datetime, timezone
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from build_pregame_features import build_pregame_features, load_team_history
from .config import utc_now, registry_path
from .storage import connect, json_text


def load_model(config):
    model = joblib.load(config['model_path'])
    columns = list(model.feature_names_in_)
    if len(columns) != len(set(columns)) or any(c.startswith('target_') or c == 'game_date' for c in columns):
        raise ValueError('Unsafe model feature schema')
    fingerprint = hashlib.sha256(Path(config['model_path']).read_bytes()).hexdigest()
    with connect(config['database']) as conn:
        registered = conn.execute('SELECT * FROM model_registry WHERE model_version=?',(config['model_version'],)).fetchone()
        active = conn.execute('SELECT model_version FROM model_registry WHERE active=1').fetchone()
        if active and active[0] != config['model_version']:
            raise ValueError('Configured model differs from registry active model; explicit promotion required')
        if registered and registered['artifact_sha256'] != fingerprint:
            raise ValueError('Model artifact changed under an existing version; register a new version explicitly')
        if not registered:
            modified = datetime.fromtimestamp(Path(config['model_path']).stat().st_mtime,timezone.utc).isoformat()
            conn.execute('INSERT INTO model_registry VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                         (config['model_version'],'V3 Gradient Boosting points',registry_path(config['model_path']),fingerprint,
                          utc_now(),modified,config['feature_version'],json_text(columns),4.655662197417376,
                          'Existing reported holdout MAE; original split is row-based, not date-isolated. Not a new validation.',1))
    return model, fingerprint


class FeatureBuilder:
    def __init__(self, config, model):
        self.config = config
        self.columns = list(model.feature_names_in_)
        with connect(config['database'],readonly=True) as conn:
            self.teams = load_team_history(conn.cursor())

    def build(self, player, game):
        home = player['team_id'] == game['home_team']['id']
        if player['team_id'] not in (game['home_team']['id'],game['visitor_team']['id']):
            raise ValueError('Player is not on either current roster')
        opponent = game['visitor_team'] if home else game['home_team']
        with contextlib.redirect_stdout(io.StringIO()):
            frame = build_pregame_features(player_id=player['player_id'],team_id=player['team_id'],
                    opponent_team_id=opponent['id'],game_date=game['date'][:10],season=game['season'],
                    is_home=int(home),postseason=int(game.get('postseason',False)),
                    db_path=self.config['database'],expected_columns=self.columns,
                    team_histories=self.teams,write_preview=False)
        return validate_frame(frame,self.columns)


def validate_frame(frame, columns):
    if list(frame.columns) != columns or any(c.startswith('target_') for c in frame.columns):
        raise ValueError('Feature schema mismatch: missing, extra, reordered, or target columns')
    frame = frame.apply(pd.to_numeric,errors='raise').astype(float)
    if np.isinf(frame.to_numpy()).any():
        raise ValueError('Infinite feature values')
    required = ['player_id','team_id','opponent_team_id','season','last10_ppg','last10_minutes']
    if frame[required].isna().any().any():
        raise ValueError('Missing essential features')
    return frame


def calendar_split(frame, test_fraction=0.2):
    dates = pd.to_datetime(frame['game_date']).dt.normalize()
    unique = sorted(dates.unique())
    if len(unique)<2 or not 0<test_fraction<1:
        raise ValueError('Need at least two dates and a valid test fraction')
    boundary = unique[min(len(unique)-1,max(1,int(len(unique)*(1-test_fraction))))]
    return frame.loc[dates<boundary].copy(),frame.loc[dates>=boundary].copy()
