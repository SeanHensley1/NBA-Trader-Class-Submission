"""Bounded, read-only facts for the terminal chat."""

from collections import Counter
from contextlib import closing, redirect_stdout, redirect_stderr
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from markets.kalshi_parser import freshness, prop_name, stamp
from markets.opportunity_scanner import compare, load_settings, scan
from nba_platform.config import load_config
from nba_platform.query import normalize
from nba_platform.storage import connect

MAX_RESULTS = 12
RISK_MEANINGS = {
    'TEAMMATE_AVAILABILITY_EFFECT_UNVALIDATED': (
        'Teammate availability was identified as relevant context. No reliable numerical '
        'adjustment was validated. Changed touches, attempts, or creation responsibilities '
        'are possible interpretations when supported by the reported context.'
    ),
    'STALE_MARKET_SNAPSHOT': 'The quote snapshot is outside the scanner freshness limit.',
    'STALE_MODEL_SNAPSHOT': 'The production projection snapshot is older than the scanner allows.',
    'GAME_NO_LONGER_PREGAME': 'The game has started or its pregame status cannot be verified.',
    'LINE_OUTSIDE_VALIDATION_RANGE': 'The contract threshold lies outside model validation coverage.',
    'MODEL_VALIDATION_STALE': 'The validation period is older than production policy permits.',
    'MODEL_NOT_VALIDATED': 'The registered model is below production validation status.',
    'MODEL_NOT_READY': 'The production prop model is unavailable for inference.',
    'MODEL_OR_FEATURE_ERROR': 'The engine could not construct features or run the production model.',
    'INSUFFICIENT_HISTORICAL_DATA': (
        'The player and pregame game were mapped, but fewer than 20 prior appearances '
        'were available for the production features. No model probability was attached; '
        'this is a local history-coverage limitation, not a Kalshi API or scanner failure.'
    ),
    'PROBABILITY_ADAPTER_FAILED': 'The production distribution could not be evaluated at this contract threshold.',
    'OFFLINE_CONTEXT_NOT_VERIFIED': 'The engine ran with saved context and did not verify live availability.',
    'NO_UPCOMING_GAME': 'The engine could not verify an upcoming game for the player.',
    'NO_RECOMMENDATION_THRESHOLD_CONFIGURED': 'The production query engine has no recommendation probability threshold configured.',
    'INJURY_UNCERTAINTY': 'The player has an uncertain availability status.',
    'PLAYER_OUT': 'The availability snapshot lists the player as out.',
    'UNSTABLE_MINUTES': 'Historical minutes variability exceeds the configured limit.',
    'ROSTER_NOT_CONFIRMED': 'The player was absent from the latest verified team roster batch.',
    'LINEUP_UNKNOWN_OR_STALE': 'Required lineup evidence is missing or stale.',
    'REFRESH_FAILED': 'The production engine could not refresh required context.',
    'STALE_DATA': 'At least one production data source failed a freshness check.',
    'TEAM_CHANGE': 'The historical features indicate a recent team change.',
    'MODEL_DISAGREEMENT': 'Production points estimates disagree beyond the configured limit.',
    'MARKET_NOT_OPEN': 'The exchange did not report the market as open or active.',
    'MARKET_CLOSED_OR_CLOSE_UNKNOWN': 'The contract close time has passed or is unverified.',
    'UNUSABLE_YES_ASK': 'The scanner could not use the YES quote for an edge calculation.',
    'UNUSABLE_NO_ASK': 'The scanner could not use the NO quote for an edge calculation.',
    'PRELIMINARY_EDGE_THRESHOLD_UNSET': 'A candidate threshold is absent from scanner policy.',
    'PRELIMINARY_COMPARISON_FILTER_NOT_MET': 'The existing scanner candidate filters were not met.',
}


def isolated_scan(config, settings):
    """Let the unmodified scanner persist only inside a disposable SQLite snapshot."""
    with TemporaryDirectory(prefix='nba-trader-chat-') as folder:
        snapshot = str(Path(folder) / 'scan.sqlite')
        with connect(config['database'], readonly=True) as source:
            with closing(sqlite3.connect(snapshot)) as target:
                source.backup(target)
        # Existing refresh diagnostics can contain upstream error text.
        with open(os.devnull, 'w') as sink, redirect_stdout(sink), redirect_stderr(sink):
            return scan(dict(config, database=snapshot), settings)


def fields(source, names):
    return {name: source[name] for name in names.split() if source.get(name) is not None}


def player_context(row):
    model, market = row['model'] or {}, row['market']
    displayed = model.get('displayed_context') or {}
    availability = displayed.get('availability') or {}
    projections = displayed.get('projections') or {}
    feature_evidence = model.get('numerical_feature_evidence') or {}
    features = feature_evidence.get('feature_values') or {}
    return {
        **fields(market, 'player_name team opponent game_date'),
        **fields(model, 'expected_minutes injury_status lineup_status model_as_of game_tipoff'),
        **fields(displayed, 'pace expected_margin_context'),
        **fields(features, 'is_home rest_days minutes_std20 minutes_cv usage_percentage_last20 '
                           'fga_last20 fg3a_last20'),
        'attempt_projections': fields(projections, 'fga fg3a'),
        'reported_teammate_availability': [fields(item, 'name status')
                                           for item in availability.get('teammates', [])[:12]],
        **fields(availability, 'injury_captured_at'),
    }


def evidence(row):
    model, market = row['model'] or {}, row['market']
    quote_fresh = market.get('freshness_status') == 'FRESH'
    return {
        **fields(market, 'ticker player_name prop_type game_date operator integer_threshold '
                         'yes_meaning no_meaning mapping_status mapping_reason freshness_status fetched_at close_time status'),
        **(fields(market, 'yes_ask no_ask yes_bid no_bid') if quote_fresh else {}),
        **fields(model, 'projection model_yes_probability model_no_probability model_version '
                        'model_status probability_basis model_as_of game_tipoff'),
        **fields(row, 'raw_yes_edge raw_no_edge comparison_status best_side best_raw_edge'),
        'model_risk_flags': model.get('risk_flags', []),
        'comparison_reasons': row['reasons'],
        'calibration': fields(model.get('confidence', {}), 'ece brier mae test_rows minutes_cv'),
    }


class MarketUnavailable(Exception):
    pass


class TraderTools:
    def __init__(self, config=None, settings=None, scanner=isolated_scan, clock=None, on_refresh=None):
        self.config = load_config(use_private_history=True) if config is None else config
        self.settings = load_settings() if settings is None else settings
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.scanner = scanner
        self.on_refresh = on_refresh
        self.snapshot = None
        self.turn_snapshot = None
        self.turn_failed = False

    def begin_turn(self):
        self.turn_snapshot = None
        self.turn_failed = False

    def _current(self):
        now = self.clock()
        age = min(180, self.settings['max_quote_age_seconds'])
        if self.turn_failed:
            raise MarketUnavailable
        if self.turn_snapshot is None:
            if self.snapshot:
                report, rows = self.snapshot
                quotes = {freshness(row['market'].get('fetched_at'), age, now)
                          for row in rows if row['model'] is not None}
                complete = report['status'] == 'COMPLETE' and 'STALE_OR_UNKNOWN' not in quotes
                # A short reuse window keeps an immediate follow-up practical
                # while reminding the user of the same coverage gaps.
                cache_age = age if complete else min(60, age)
                reusable = ((complete or 'FRESH' in quotes)
                            and freshness(report['completed_at'], cache_age, now) == 'FRESH')
            else:
                reusable = False
            if not reusable:
                self.snapshot = None
                if self.on_refresh:
                    self.on_refresh()
                try:
                    self.snapshot = self.scanner(self.config, self.settings)
                except Exception:
                    self.turn_failed = True
                    raise MarketUnavailable from None
            self.turn_snapshot = self.snapshot
        report, source_rows = self.turn_snapshot
        if freshness(report['completed_at'], age, self.clock()) != 'FRESH':
            self.turn_failed = True
            raise MarketUnavailable
        # Reevaluate the original policy as quotes age, markets close and games tip.
        rows = []
        now = self.clock()
        settings = dict(self.settings, max_quote_age_seconds=age)
        for source in source_rows:
            market = dict(source['market'])
            row = compare(market, source['model'], settings)
            if source['model'] is None:
                market['freshness_status'] = freshness(market.get('fetched_at'), age, now)
            rows.append(row)
        return report, rows

    @staticmethod
    def _metadata(report, rows):
        counts = Counter(row['comparison_status'] for row in rows)
        quote_gap = any(row['model'] is not None and row['market'].get('freshness_status') != 'FRESH'
                        for row in rows)
        return {
            **fields(report, 'completed_at markets_examined player_props_detected mapped probabilities_attached'),
            'coverage': 'PARTIAL' if quote_gap else report['status'],
            'count_scope': 'All open markets in the NBA series scan.',
            'candidate_count': counts['ACTIONABLE_CANDIDATE'],
            'pass_count': counts['MODEL_PASS'] + counts['MARKET_PASS'],
            'candidate_policy': 'Existing preliminary scanner policy. Raw edges are probability minus displayed ask.',
        }

    def _in_window(self, row, window, now):
        if window is None:
            return True
        tip = stamp((row['model'] or {}).get('game_tipoff'))
        local_tip = tip.astimezone(now.tzinfo) if tip else None
        day = str(local_tip.date()) if local_tip else row['market'].get('game_date')
        if day != str(now.date()):
            return False
        return window != 'tonight' or (local_tip is not None and local_tip.hour >= 17)

    def scan_today_markets(self, game_window=None):
        report, rows = self._current()
        if game_window:
            now = self.clock().astimezone(ZoneInfo(self.config['timezone']))
            scoped_rows = [r for r in rows if self._in_window(r, game_window, now)]
            report = dict(report, player_props_detected=len(scoped_rows),
                          mapped=sum(r['market']['mapping_status'] == 'MAPPED' for r in scoped_rows),
                          probabilities_attached=sum(
                              (r['model'] or {}).get('model_yes_probability') is not None for r in scoped_rows))
            metadata = self._metadata(report, scoped_rows)
            metadata['coverage'] = self._metadata(report, rows)['coverage']
            metadata['game_window'] = game_window
            metadata['count_scope'] = f'Player props in the {game_window} slate.'
            metadata['markets_examined_scope'] = 'Entire open NBA discovery, before date filtering.'
            rows = scoped_rows
        else:
            metadata = self._metadata(report, rows)
        gaps = [max(abs(edge) for edge in edges if edge is not None) for edges in
                ((r['raw_yes_edge'], r['raw_no_edge']) for r in rows)
                if any(edge is not None for edge in edges)]
        return {**metadata, 'agreement_breakdown': {
            'markets_with_at_least_one_comparable_side': len(gaps),
            'markets_with_all_comparable_gaps_below_10pp': sum(gap < .10 - 1e-12 for gap in gaps),
            'definition': 'Absolute probability-minus-ask gap; unpriced sides and markets are excluded.',
        }}

    def get_top_opportunities(self, limit=6, prop_type=None, side=None, minimum_raw_edge=None,
                              minimum_model_probability=None, include_model_pass=False,
                              include_market_pass=False, ranking=None, game_window=None):
        if prop_type:
            prop_type = prop_name(prop_type)
            if not prop_type:
                return {'error': 'Unsupported prop type.'}
        report, rows = self._current()
        meta = self._metadata(report, rows)
        now = self.clock().astimezone(ZoneInfo(self.config['timezone']))
        selected = []
        for row in rows:
            market, model = row['market'], row['model']
            status = row['comparison_status']
            allowed = (status == 'ACTIONABLE_CANDIDATE'
                       or (status == 'MODEL_PASS' and include_model_pass)
                       or (status == 'MARKET_PASS' and include_market_pass))
            if not allowed or (prop_type and market['prop_type'] != prop_type):
                continue
            if not self._in_window(row, game_window, now):
                continue
            choices = []
            for choice in ('YES', 'NO') if side in (None, 'either') else (side,):
                key = choice.lower()
                edge = row['raw_' + key + '_edge']
                probability = model.get('model_' + key + '_probability')
                if edge is None or probability is None:
                    continue
                if minimum_raw_edge is not None and edge + 1e-12 < minimum_raw_edge:
                    continue
                if minimum_model_probability is not None and probability < minimum_model_probability:
                    continue
                side_candidate = status == 'ACTIONABLE_CANDIDATE' and (
                    self.settings.get('minimum_raw_edge') is not None
                    and edge >= self.settings['minimum_raw_edge']
                    and (self.settings.get('minimum_model_probability') is None
                         or probability >= self.settings['minimum_model_probability']))
                side_status = status if side_candidate or status != 'ACTIONABLE_CANDIDATE' else 'MARKET_PASS'
                if side_status == 'MARKET_PASS' and not include_market_pass:
                    continue
                choices.append((edge, probability, choice, side_status))
            if choices:
                edge, probability, choice, side_status = max(choices)
                item = evidence(row)
                if side_status != status:
                    item['comparison_reasons'] = [*item['comparison_reasons'],
                                                  'PRELIMINARY_COMPARISON_FILTER_NOT_MET']
                item.update(side=choice, raw_edge=edge, side_status=side_status, model_probability=probability,
                            ask=market[choice.lower() + '_ask'])
                if ranking == 'minutes_stability' and item['calibration'].get('minutes_cv') is None:
                    continue
                selected.append(item)
        priority = {'ACTIONABLE_CANDIDATE': 0, 'MARKET_PASS': 1, 'MODEL_PASS': 2}
        selected.sort(key=lambda item: (
            0 if ranking == 'raw_disagreement' else priority[item['side_status']],
            item['calibration']['minutes_cv'] if ranking == 'minutes_stability' else 0,
            -item['raw_edge'], -item['model_probability'], item['ticker'],
        ))
        return {
            'scan': meta, 'game_window': game_window, 'matching_count': len(selected),
            'matching_candidates': sum(r['side_status'] == 'ACTIONABLE_CANDIDATE' for r in selected),
            'results': [dict(item, rank=i) for i, item in enumerate(selected[:limit], 1)],
        }

    def _player_rows(self, player, rows):
        name = normalize(player)
        if not name:
            return []
        exact = [row for row in rows if normalize(row['market'].get('player_name') or '') == name]
        if exact:
            return exact
        partial = [row for row in rows
                   if name in normalize(row['market'].get('player_name') or '').split()]
        return partial if len({normalize(r['market']['player_name']) for r in partial}) == 1 else []

    @staticmethod
    def _details(row):
        return {**evidence(row), 'context': player_context(row)}

    def analyze_player_prop(self, player, prop, threshold=None):
        prop = prop_name(prop)
        if not prop:
            return {'error': 'Unsupported prop type.'}
        report, rows = self._current()
        matches = [r for r in self._player_rows(player, rows) if r['market']['prop_type'] == prop
                   and (threshold is None or r['market']['integer_threshold'] == threshold)]
        matches.sort(key=lambda r: (r['model'] is None, r['market'].get('game_date') or '',
                                    r['market']['integer_threshold'] or 0, r['market']['ticker']))
        return {'scan': self._metadata(report, rows), 'matching_count': len(matches),
                'results': [self._details(row) for row in matches[:4]],
                **({} if matches else {'error': 'No unambiguous player prop was found in the current scan.'})}

    def get_opportunity_details(self, ticker):
        report, rows = self._current()
        for row in rows:
            if row['market']['ticker'].casefold() == ticker.casefold():
                return {'scan': self._metadata(report, rows), 'result': self._details(row)}
        return {'error': 'Market ticker was not found in the current scan.'}

    def get_player_context(self, player):
        report, rows = self._current()
        matches = [r for r in self._player_rows(player, rows) if r['model'] is not None]
        if not matches:
            return {'error': 'Verified production context is unavailable for that player in the current scan.'}
        row = max(matches, key=lambda r: r['model'].get('model_as_of') or '')
        return {'scan': self._metadata(report, rows), 'context': player_context(row)}

    def get_model_status(self):
        with connect(self.config['database'], readonly=True) as db:
            models = [dict(r) for r in db.execute(
                'SELECT target,model_version,status,validation_end FROM prop_model_registry '
                'WHERE active=1 ORDER BY target')]
            benchmark = [r[0] for r in db.execute('SELECT model_version FROM model_registry WHERE active=1')]
            data = [dict(r) for r in db.execute(
                'SELECT source,last_success,status FROM data_freshness ORDER BY source LIMIT 25')]
        return {'active_prop_models': models, 'points_benchmark_versions': benchmark,
                'enabled_props': self.config['enabled_props'], 'source_freshness': data,
                'research_models': 'Experimental. Current scanner uses the active production registry.',
                'limitations': ['Probabilities are conditional on playing.',
                                'Teammate availability can be context without a validated numerical effect.',
                                'Raw probability-price gaps exclude fees, slippage and settlement effects.']}

    def compare_props(self, tickers):
        report, rows = self._current()
        lookup = {r['market']['ticker'].casefold(): r for r in rows}
        return {'scan': self._metadata(report, rows),
                'results': [self._details(lookup[t.casefold()]) if t.casefold() in lookup
                            else {'ticker': t, 'error': 'Market not found in the current scan.'}
                            for t in tickers]}

    def explain_risk_flag(self, risk_flag):
        code = risk_flag.strip().upper().replace(' ', '_').replace('-', '_')
        meaning = RISK_MEANINGS.get(code)
        return {'risk_flag': code, 'meaning': meaning} if meaning else {'error': 'Risk flag meaning unavailable.'}
