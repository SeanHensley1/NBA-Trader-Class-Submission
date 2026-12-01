"""Conservative rule-driven normalization of discrete full-game player props."""
import math
import re
from datetime import datetime, timezone
from nba_platform.query import normalize

PROPS = {
 'points': ['points', 'point', 'pts'], 'rebounds': ['rebounds', 'rebound'],
 'assists': ['assists', 'assist'], 'threes': ['threes', 'three pointers', '3 pointers', '3pm', 'three pointers made', 'made three pointers'],
 'turnovers': ['turnovers'], 'fgm': ['field goals made', 'fgm'], 'fga': ['field goal attempts', 'fga'],
 'pra': ['points rebounds assists', 'points and rebounds and assists', 'pra'],
 'pr': ['points rebounds', 'points and rebounds'], 'pa': ['points assists', 'points and assists'],
 'ra': ['rebounds assists', 'rebounds and assists']}


def nba_series(series):
    text = ' '.join([series.get('title', ''), ' '.join(series.get('tags') or [])])
    return bool(re.search(r'\b(?:NBA|National Basketball Association)\b', text, re.I)) and not bool(re.search(r'\b(?:WNBA|NCAA)\b', text, re.I))


def player_prop(market, series):
    return (market.get('primary_participant_key') == 'basketball_player'
            or 'basketball_player' in (market.get('custom_strike') or {})
            or bool(re.search(r'\bplayer\b', series.get('title', ''), re.I)))


def prop_name(text):
    text = normalize(text)
    text = re.sub(r'^combined ', '', text).replace(' and ', ' ')
    for prop, names in PROPS.items():
        if text in names: return prop
    return None


def discrete_line(operator, threshold):
    if isinstance(threshold, bool) or int(threshold) != threshold or not 0 <= threshold <= 200:
        raise ValueError('Expected a nonnegative integer threshold <= 200')
    if operator == '>=': return threshold - .5, 'over'
    if operator == '>': return threshold + .5, 'over'
    if operator == '<=': return threshold + .5, 'under'
    if operator == '<': return threshold - .5, 'under'
    if operator == '==': return float(threshold), 'push'
    raise ValueError('Unsupported discrete operator')


def discrete_probability(probabilities, operator, threshold):
    _, side = discrete_line(operator, threshold)
    yes = float(probabilities[side])
    if not math.isfinite(yes) or not 0 <= yes <= 1: raise ValueError('Invalid model probability')
    return {'yes': yes, 'no': 1 - yes, 'push': 0.0}


def price(raw, field):
    try:
        value = float(raw[field + '_dollars']) if field + '_dollars' in raw else float(raw[field]) / 100
        return value if math.isfinite(value) and 0 <= value <= 1 else None
    except (KeyError, TypeError, ValueError): return None


def stamp(value):
    try:
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return dt if dt.tzinfo is not None else None
    except (AttributeError, ValueError, TypeError): return None


def freshness(fetched, max_age, now=None):
    dt = stamp(fetched); now = now or datetime.now(timezone.utc)
    return 'FRESH' if dt and 0 <= (now - dt).total_seconds() <= max_age else 'STALE_OR_UNKNOWN'


def normalize_market(raw, event, series, fetched_at, max_age=300):
    result = dict(provider='kalshi', ticker=raw.get('ticker'), event_ticker=raw.get('event_ticker'),
        series_ticker=series.get('ticker'), player_name=None, team=None, opponent=None, game_id=None,
        game_date=None, game_teams=None, prop_type=None, original_market_title=raw.get('title', ''),
        original_contract_wording=raw.get('rules_primary', '') + '\n' + raw.get('rules_secondary', ''),
        operator=None, integer_threshold=None, equivalent_half_point_line=None, yes_meaning=None, no_meaning=None,
        volume=raw.get('volume_fp', raw.get('volume')), open_interest=raw.get('open_interest_fp', raw.get('open_interest')),
        status=raw.get('status'), close_time=raw.get('close_time'), fetched_at=fetched_at,
        source_updated_at=raw.get('updated_time'), freshness_status=freshness(fetched_at, max_age),
        mapping_status='UNMAPPED', mapping_reason=None, settlement_note='Conditional on playing; consult original settlement rules')
    result.update({k: price(raw, k) for k in ['yes_bid','yes_ask','no_bid','no_ask','last_price']})
    result['yes_ask_size'] = raw.get('yes_ask_size_fp')
    result['no_ask_size'] = raw.get('no_ask_size_fp', raw.get('yes_bid_size_fp'))
    def reject(reason): result['mapping_reason'] = reason; return result
    if not nba_series(series): return reject('NOT_NBA')
    if not player_prop(raw, series): return reject('NOT_PLAYER_PROP')
    if raw.get('market_type') != 'binary': return reject('NON_BINARY_CONTRACT')
    if re.search(r'\bprotected\b',raw.get('rules_secondary',''),re.I): return reject('UNSUPPORTED_CONTRACT_VARIANT')
    words = ' '.join([series.get('title',''),raw.get('title',''),raw.get('rules_primary','')])
    if re.search(r'\b(protected|range|quarter|half|ladder|escalator|average|playoffs|season|highest|double|triple|parlay)\b', words, re.I) or raw.get('mve_selected_legs'):
        return reject('UNSUPPORTED_CONTRACT_VARIANT')
    # Require the resolution clause, rather than guessing from a ticker/strike.
    rule = re.fullmatch(r'If (.+?) (?:records|scores|makes|has) (.+?) in the (.+?) (?:Pro Basketball|NBA) game originally scheduled for ([A-Za-z]+ \d{1,2}, \d{4}), then the market resolves to Yes\.', raw.get('rules_primary','').strip(), re.I)
    if not rule: return reject('UNRECOGNIZED_RESOLUTION_RULE')
    name, condition, teams, date = rule.groups()
    match = re.fullmatch(r'(\d+)\+ (.+)', condition)
    operator = '>='
    if not match:
        match = re.fullmatch(r'(at least|more than|over|at most|no more than|less than|under|exactly|>=|>|<=|<|==) (\d+) (.+)', condition, re.I)
        if not match: return reject('UNSUPPORTED_THRESHOLD_WORDING')
        wording, number, stat = match.groups()
        operator = {'at least':'>=','more than':'>','over':'>','at most':'<=','no more than':'<=','less than':'<','under':'<','exactly':'=='}.get(wording.lower(),wording)
    else: number, stat = match.groups()
    prop = prop_name(stat)
    result.update(player_name=name, prop_type=prop, operator=operator, integer_threshold=int(number))
    if prop is None: return reject('UNSUPPORTED_PROP')
    try:
        line, side = discrete_line(operator, int(number))
        dt = next(datetime.strptime(date, fmt) for fmt in ['%b %d, %Y','%B %d, %Y'] if _date_matches(date, fmt))
    except (ValueError, StopIteration): return reject('INVALID_THRESHOLD_OR_DATE')
    pair = re.split(r'\s+(?:vs\.?|versus|at)\s+', teams, flags=re.I)
    if len(pair) != 2: return reject('AMBIGUOUS_GAME_TEAMS')
    # Explicit strike contradictions are rejected; strike alone never establishes meaning.
    strike = raw.get('strike_type')
    if strike:
        expected = 'greater' if side == 'over' else 'less' if side == 'under' else None
        boundary = raw.get('floor_strike') if side == 'over' else raw.get('cap_strike')
        if expected is None or strike != expected or boundary is None or float(boundary) != line:
            return reject('RULE_STRIKE_CONFLICT')
    title = raw.get('title','')
    title_match = re.fullmatch(r'(.+?): (\d+)\+ (.+)', title)
    if title_match and (normalize(title_match[1]) != normalize(name) or int(title_match[2]) != int(number) or prop_name(title_match[3]) != prop or operator != '>='):
        return reject('TITLE_RULE_CONFLICT')
    result.update(game_date=dt.date().isoformat(),game_teams=pair,
        equivalent_half_point_line=line if side != 'push' else None, probability_line=line,
        yes_meaning=f'{name} {prop} {operator} {number}', no_meaning=f'NOT ({name} {prop} {operator} {number})',
        mapping_status='PARSED',mapping_reason='EXPLICIT_RESOLUTION_RULE')
    return result


def _date_matches(value, fmt):
    try: datetime.strptime(value, fmt); return True
    except ValueError: return False
