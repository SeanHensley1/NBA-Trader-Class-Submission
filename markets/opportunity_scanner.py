"""Discovery, comparison and ranking; probability-price gaps are not EV."""
import json
import math
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from nba_platform.config import ROOT, load_config, utc_now
from .kalshi_client import KalshiClient, KalshiError
from .kalshi_parser import nba_series, player_prop, normalize_market, freshness, stamp
from .market_mapper import MarketMapper
from .storage import save_scan


def load_settings(path=None):
    settings = json.loads(Path(path or ROOT/'kalshi_config.json').read_text())
    for key in ('minimum_raw_edge','minimum_model_probability','maximum_ece'):
        value = settings.get(key)
        if value is not None and (not isinstance(value,(int,float)) or not math.isfinite(value) or not 0 <= value <= 1):
            raise ValueError(key+' must be null or between 0 and 1')
    if settings['max_quote_age_seconds'] <= 0 or settings['max_pages'] < 1 or settings['attempts'] < 1:
        raise ValueError('Invalid scanner resource/freshness settings')
    return settings


def compare(market, model, settings):
    result = dict(market=market, model=model, raw_yes_edge=None, raw_no_edge=None,
                  comparison_status='UNMAPPED', reasons=[], best_side=None, best_raw_edge=None,
                  policy_status='PRELIMINARY_NOT_VALIDATED')
    if market['mapping_status'] != 'MAPPED' or model is None:
        result['reasons'] = [market['mapping_reason']]; return result
    market['freshness_status'] = freshness(market['fetched_at'], settings['max_quote_age_seconds'])
    market_risks = []
    if market['freshness_status'] != 'FRESH': market_risks.append('STALE_MARKET_SNAPSHOT')
    if market['status'] not in ('open','active'): market_risks.append('MARKET_NOT_OPEN')
    close = stamp(market['close_time'])
    if close is None or close <= datetime.now(timezone.utc): market_risks.append('MARKET_CLOSED_OR_CLOSE_UNKNOWN')
    choices = []
    snapshot_usable = not market_risks
    for side in ('yes','no'):
        ask = market[side+'_ask']; probability = model['model_'+side+'_probability']
        size = market.get(side+'_ask_size')
        try: has_size = size is None or float(size) > 0
        except (ValueError, TypeError): has_size = False
        bid = market[side+'_bid']
        quote_ok = ask is not None and 0 < ask < 1 and has_size and (bid is None or bid <= ask)
        if quote_ok and probability is not None and snapshot_usable:
            edge = probability - ask
            result['raw_'+side+'_edge'] = edge
            choices.append((edge,side,probability))
        else: market_risks.append('UNUSABLE_'+side.upper()+'_ASK') if not quote_ok else None
    risks = [x for x in model['risk_flags'] if x != 'NO_RECOMMENDATION_THRESHOLD_CONFIGURED']
    if model.get('model_as_of') and freshness(model['model_as_of'], settings.get('max_model_age_seconds',900)) != 'FRESH':
        risks.append('STALE_MODEL_SNAPSHOT')
    tipoff = stamp(model.get('game_tipoff'))
    if model.get('game_tipoff') and (tipoff is None or tipoff <= datetime.now(timezone.utc)):
        risks.append('GAME_NO_LONGER_PREGAME')
    result['reasons'] = risks + market_risks
    if model['model_status'] != 'VALIDATED' or model['model_yes_probability'] is None or risks:
        result['comparison_status'] = 'MODEL_PASS'
    else: result['comparison_status'] = 'MARKET_PASS'
    # An unusable quote on one side must not prevent comparisons on the other side.
    if choices:
        edge,side,prob = max(choices)
        result.update(best_side=side.upper(),best_raw_edge=edge)
        minimum = settings.get('minimum_raw_edge')
        if minimum is None: result['reasons'].append('PRELIMINARY_EDGE_THRESHOLD_UNSET')
        elif result['comparison_status'] != 'MODEL_PASS':
            eligible = [v for v in choices if v[0] >= minimum and (settings.get('minimum_model_probability') is None or v[2] >= settings['minimum_model_probability'])]
            ece = model['confidence'].get('ece')
            confidence_ok = settings.get('maximum_ece') is None or (ece is not None and ece <= settings['maximum_ece'])
            if eligible and confidence_ok:
                edge,side,prob = max(eligible)
                result.update(comparison_status='ACTIONABLE_CANDIDATE',best_side=side.upper(),best_raw_edge=edge)
            else: result['reasons'].append('PRELIMINARY_COMPARISON_FILTER_NOT_MET')
    return result


def select_top(records, limit=6, prop=None, minimum_raw_edge=None, minimum_model_probability=None,
               maximum_ece=None, game=None, team=None, player=None, include_passes=False, include_unmapped=False):
    selected = []
    for row in records:
        market, model = row['market'], row['model'] or {}
        status = row['comparison_status']
        if status == 'UNMAPPED' and not include_unmapped: continue
        if status not in ('ACTIONABLE_CANDIDATE','UNMAPPED') and not include_passes: continue
        if prop and market['prop_type'] != prop: continue
        if player and player.casefold() not in (market['player_name'] or '').casefold(): continue
        if team and team.casefold() not in (market.get('team') or '').casefold(): continue
        if game and str(game) not in (str(market.get('game_id')), market.get('event_ticker'), market.get('game_date')): continue
        if minimum_raw_edge is not None and (row['best_raw_edge'] is None or row['best_raw_edge'] < minimum_raw_edge): continue
        side = (row['best_side'] or 'YES').lower()
        prob = model.get('model_'+side+'_probability')
        if minimum_model_probability is not None and (prob is None or prob < minimum_model_probability): continue
        ece = model.get('confidence',{}).get('ece')
        if maximum_ece is not None and (ece is None or ece > maximum_ece): continue
        selected.append({k:v for k,v in row.items() if k != 'source'})
    priority = {'ACTIONABLE_CANDIDATE':0,'MARKET_PASS':1,'MODEL_PASS':2,'UNMAPPED':3}
    selected.sort(key=lambda r:(priority[r['comparison_status']],-(r['best_raw_edge'] if r['best_raw_edge'] is not None else -2),
                               r['market']['prop_type'] is None,r['market']['ticker']))
    return selected if limit is None else selected[:max(0,limit)]


def scan(config=None, settings=None, client=None, mapper=None, progress=None):
    config = config or load_config(use_private_history=True); settings = settings or load_settings()
    client = client or KalshiClient(settings); mapper = mapper or MarketMapper(config)
    started = utc_now(); records = []; errors = []; examined = 0; nba_count = 0; detected = 0
    all_series = client.series(); series = [s for s in all_series if nba_series(s)]
    seen = set()
    for index,s in enumerate(series):
        if progress: progress(f"Discovering NBA series {index+1}/{len(series)}: {s['title']}")
        try:
            markets = client.markets(s['ticker'])
            events = {e['event_ticker']:e for e in client.events(s['ticker'])} if markets else {}
        except KalshiError as exc:
            errors.append({'series':s['ticker'],'reason':str(exc)}); continue
        fetched = utc_now()
        for raw in markets:
            if raw['ticker'] in seen: continue
            seen.add(raw['ticker']); examined += 1; nba_count += 1
            if not player_prop(raw,s): continue
            detected += 1
            event = events.get(raw.get('event_ticker'), {})
            try: normalized = normalize_market(raw,event,s,fetched,settings['max_quote_age_seconds'])
            except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
                normalized = normalize_market({'ticker':raw['ticker']},event,s,fetched,settings['max_quote_age_seconds'])
                normalized['mapping_reason'] = 'MALFORMED_MARKET'
            records.append({'market':normalized,'source':{'market':raw,'event':event,'series':s,'fetched_at':fetched}})
    if progress: progress('Preparing production feature batches and verifying current player teams')
    mapper.prepare([r['market'] for r in records])
    # Keep a player's props together so the engine's short-lived current-team
    # verification is reused, rather than refreshed once per series.
    records.sort(key=lambda r:(r['market']['player_name'] or '',r['market']['prop_type'] or '',r['market']['ticker']))
    for i,row in enumerate(records):
        if progress and row['market']['mapping_status'] == 'PARSED':
            progress(f"Comparing {i+1}/{len(records)}: {row['market']['player_name']} {row['market']['prop_type']}")
        model = mapper.attach(row['market'])
        row.update(compare(row['market'],model,settings))
    # Quotes obtained before inference can expire while NBA context is refreshed.
    # Refresh each relevant series once; old discovery payloads remain in the audit.
    for ticker in sorted({r['market']['series_ticker'] for r in records if r['model'] is not None}):
        if progress: progress('Refreshing executable quotes: '+ticker)
        try:
            latest = {m['ticker']:m for m in client.markets(ticker)}
        except KalshiError as exc:
            errors.append({'series':ticker,'reason':str(exc)})
            latest = {}
        fetched = utc_now()
        for row in records:
            if row['market']['series_ticker'] != ticker or row['model'] is None: continue
            raw = latest.get(row['market']['ticker'])
            if raw is None:
                row['market']['freshness_status']='STALE_OR_UNKNOWN'
                row['market']['fetched_at']=None
                continue
            try:
                current = normalize_market(raw,row['source']['event'],row['source']['series'],fetched,settings['max_quote_age_seconds'])
            except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
                row['market'].update(mapping_status='UNMAPPED',mapping_reason='MALFORMED_QUOTE_REFRESH')
                row['model']=None
                continue
            semantic_fields = ('player_name','prop_type','operator','integer_threshold','game_date','game_teams','original_contract_wording')
            if current['mapping_status']!='PARSED' or any(current[k]!=row['market'][k] for k in semantic_fields):
                row['market'].update(mapping_status='UNMAPPED',mapping_reason='CONTRACT_CHANGED_DURING_SCAN')
                row['model']=None
                continue
            row['source']['quote_refresh']={'market':raw,'fetched_at':fetched}
            for key in ('yes_bid','yes_ask','no_bid','no_ask','last_price','yes_ask_size','no_ask_size','volume','open_interest','status','close_time','fetched_at','source_updated_at','freshness_status'):
                row['market'][key]=current[key]
    # Re-evaluate quote age after a potentially long discovery/inference run.
    for row in records:
        row.update(compare(row['market'], row['model'], settings))
    report = dict(scan_id=str(uuid4()),started_at=started,completed_at=utc_now(),
        status='PARTIAL' if errors else 'COMPLETE',errors=errors,series_examined=len(all_series),nba_series=len(series),
        markets_examined=examined,nba_markets_detected=nba_count,player_props_detected=detected,
        parsed=sum(r['market']['operator'] is not None and r['market'].get('probability_line') is not None for r in records),
        mapped=sum(r['market']['mapping_status']=='MAPPED' for r in records),
        unmapped=sum(r['market']['mapping_status']=='UNMAPPED' for r in records),
        probabilities_attached=sum(r['model'] is not None and r['model']['model_yes_probability'] is not None for r in records),
        yes_edges=sum(r['raw_yes_edge'] is not None for r in records),no_edges=sum(r['raw_no_edge'] is not None for r in records),
        by_prop=dict(Counter(r['market']['prop_type'] or 'unsupported' for r in records)),
        mapped_by_prop=dict(Counter(r['market']['prop_type'] for r in records if r['market']['mapping_status']=='MAPPED')),
        statuses=dict(Counter(r['comparison_status'] for r in records)),settings=settings,
        discovery_scope='All open markets in metadata-identified NBA Sports series; not all exchange markets',
        price_note='REST snapshots may lag. Conditional probability minus displayed ask, not EV or a profitability claim.')
    report['mapping_success_rate'] = report['mapped']/detected if detected else None
    save_scan(config['database'],report,records)
    return report,records


def get_top_opportunities(limit=6, *, records=None, config=None, settings=None, **filters):
    """A fresh read-only scan unless records are supplied; returns structured records."""
    if records is None: _,records = scan(config=config,settings=settings)
    return select_top(records,limit=limit,**filters)


def get_actionable_opportunities(*, records=None, config=None, settings=None, **filters):
    """All preliminary candidates. Empty is valid; this never executes anything."""
    filters.pop('include_passes',None); filters.pop('include_unmapped',None)
    return get_top_opportunities(limit=None,records=records,config=config,settings=settings,**filters)
