"""Production query adapter. No fitting, alternate models, or registry mutations."""
import json
import time
import numpy as np
import pandas as pd
from nba_platform.query import resolve_player, normalize
from nba_platform.engine import QueryEngine
from nba_platform.prop_models import load_suite
from nba_platform.storage import connect
from nba_platform.data import pregame
from .kalshi_parser import discrete_line, discrete_probability
from .batch_features import BatchFeatures


class MarketMapper:
    def __init__(self, config, engine=None):
        self.config = config
        self.batch = BatchFeatures()
        self.engine = engine or QueryEngine(config, feature_provider=self.batch)
        self.cache = {}
        self.suites = {}
        self.player_catalog = None
        self.scheduled_dates = {}

    def prepare(self, markets):
        """Prepare batches from cached schedule/rosters; ask verifies each player live."""
        self.scheduled_dates.clear()
        self.batch.candidates = []
        with connect(self.config['database']) as c:
            c.execute('CREATE INDEX IF NOT EXISTS kalshi_roster_player_time ON roster_snapshots(player_id,captured_at)')
        try: self.engine.refresh_context()
        except Exception: pass  # ask records normal refresh failure/freshness flags.
        players = self.engine.players()
        self.player_catalog = players
        names = {m['player_name'] for m in markets if m['mapping_status']=='PARSED'}
        for name in sorted(names):
            try:
                p = resolve_player(name,players)
                if normalize(name) != normalize(p['player_name']): continue
                with connect(self.config['database'],readonly=True) as c:
                    rows = c.execute('SELECT raw_json FROM schedule_games WHERE home_team_id=? OR away_team_id=? ORDER BY game_date,tipoff_at',(p['team_id'],p['team_id'])).fetchall()
                games = [json.loads(r[0]) for r in rows if pregame(json.loads(r[0]))]
                if games: self.batch.candidates.append((p,games[0]))
            except Exception:
                continue  # Normal ask records refresh/model risks; never fabricate a player/game.

    def attach(self, market):
        if market['mapping_status'] != 'PARSED': return None
        # A next-game model must never be computed or attached for an already
        # started contract game. Kalshi can keep these markets open during play.
        day = market['game_date']
        if day not in self.scheduled_dates:
            with connect(self.config['database'], readonly=True) as c:
                rows = c.execute('SELECT raw_json FROM schedule_games WHERE game_date=?',(day,)).fetchall()
            self.scheduled_dates[day] = [json.loads(r[0]) for r in rows]
        matching = [g for g in self.scheduled_dates[day] if self._teams_match(market,g)]
        if len(matching)==1 and not pregame(matching[0]):
            market.update(mapping_status='UNMAPPED',mapping_reason='MARKET_GAME_ALREADY_STARTED_OR_FINISHED')
            return None
        try:
            if self.player_catalog is None: self.player_catalog = self.engine.players()
            player = resolve_player(market['player_name'], self.player_catalog)
            # Fuzzy matching is useful interactively, but not enough evidence for a financial contract.
            if normalize(player['player_name']) != normalize(market['player_name']):
                raise ValueError('PLAYER_NAME_NOT_EXACT')
        except ValueError:
            market.update(mapping_status='UNMAPPED', mapping_reason='PLAYER_NOT_UNIQUELY_RESOLVED')
            return None
        key = (player['player_id'], market['prop_type'])
        line, _ = discrete_line(market['operator'], market['integer_threshold'])
        if line < 0:
            market.update(mapping_status='UNMAPPED', mapping_reason='BOUNDARY_OUTSIDE_QUERY_SUPPORT')
            return None
        try:
            cached = self.cache.get(key)
            if not cached or time.monotonic() - cached[0] > 300:
                response = self.engine.ask(f"{player['player_name']} {market['prop_type']} {line:g}")
                self.cache[key] = (time.monotonic(), response)
            else: response = cached[1]
        except Exception:
            market.update(mapping_status='UNMAPPED', mapping_reason='PRODUCTION_QUERY_FAILED')
            return None
        if not self._same_game(market, response):
            market.update(mapping_status='UNMAPPED', mapping_reason='MARKET_GAME_NOT_VERIFIED_AS_NEXT_PREGAME')
            return None
        market.update(mapping_status='MAPPED', mapping_reason='PLAYER_AND_GAME_VERIFIED',
                      game_id=response['game_id'], team=response['team_name'], opponent=response['opponent_name'])
        risks = json.loads(response['risks_json'])
        context = json.loads(response['context_json'])
        probabilities = None
        numerical_inputs = None
        try:
            if response['over_probability'] is not None:
                skey = (market['prop_type'], response['model_version'])
                if skey not in self.suites: self.suites[skey] = load_suite(self.config, market['prop_type'])[0]
                suite = self.suites[skey]
                if suite is None or suite.version != response['model_version']: raise ValueError()
                if line == response['user_line']:
                    p = {k: response[k + '_probability'] for k in ('over','under','push')}
                else:
                    # Reuse the exact production probability function and saved inference inputs.
                    row = pd.DataFrame([json.loads(response['features_json'])])
                    means = {k: np.array([v]) for k,v in context['projections'].items()}
                    p = suite.probabilities(means, row, market['prop_type'], line)
                probabilities = discrete_probability(p, market['operator'], market['integer_threshold'])
                risks = [r for r in risks if r != 'LINE_OUTSIDE_VALIDATION_RANGE']
                if not min(suite.lines[market['prop_type']]) <= line <= max(suite.lines[market['prop_type']]):
                    risks.append('LINE_OUTSIDE_VALIDATION_RANGE')
                numerical_inputs = {'selected_method': suite.chosen.get(market['prop_type'], 'sum_of_components'),
                    'feature_values': json.loads(response['features_json']),
                    'note': 'Prepared feature values, not per-factor contributions. Only the selected estimator consumes its selected columns; no causal attribution computed.'}
        except Exception:
            probabilities = None; risks.append('PROBABILITY_ADAPTER_FAILED')
        with connect(self.config['database'], readonly=True) as c:
            saved_game = c.execute('SELECT raw_json FROM schedule_games WHERE game_id=?',(response['game_id'],)).fetchone()
        tipoff = json.loads(saved_game[0]).get('datetime') if saved_game else None
        return dict(projection=response['projection'], model_yes_probability=probabilities['yes'] if probabilities else None,
            model_no_probability=probabilities['no'] if probabilities else None, push_probability=0 if probabilities else None,
            probability_basis='Conditional on player entering the game; fair-price nonparticipation settlement is not modeled',
            model_version=response['model_version'], model_status=response['model_status'],
            source_prediction_id=response['prediction_id'], model_as_of=response['created_at'], game_tipoff=tipoff,
            confidence=json.loads(response['confidence_json']), expected_minutes=response['expected_minutes'],
            risk_flags=risks, data_freshness=json.loads(response['freshness_json']),
            injury_status=response['injury_status'], lineup_status=response['lineup_status'],
            displayed_context={k:v for k,v in context.items() if k not in ('refresh_error','model_error')},
            numerical_feature_evidence=numerical_inputs,
            explanation_note='Displayed injury, lineup and defender context is not evidence of a numerical model adjustment.')

    def _same_game(self, market, response):
        if market['game_date'] != response['game_date'] or response['game_id'] is None: return False
        with connect(self.config['database'], readonly=True) as c:
            row = c.execute('SELECT raw_json FROM schedule_games WHERE game_id=?', (response['game_id'],)).fetchone()
        if not row: return False
        game = json.loads(row[0])
        if not pregame(game): return False
        return self._teams_match(market,game)

    @staticmethod
    def _teams_match(market, game):
        teams = [game['home_team'], game['visitor_team']]
        def matches(label, team):
            label = {'los angeles c':'Los Angeles Clippers','los angeles l':'Los Angeles Lakers'}.get(normalize(label),label)
            return normalize(label) in {normalize(team.get(k,'')) for k in ('full_name','name','city','abbreviation') if team.get(k)}
        a,b = market['game_teams']
        # Both teams must match; city-only Los Angeles is ambiguous and is rejected.
        return ((matches(a,teams[0]) and matches(b,teams[1]) and not matches(a,teams[1]) and not matches(b,teams[0]))
                or (matches(a,teams[1]) and matches(b,teams[0]) and not matches(a,teams[0]) and not matches(b,teams[1])))
