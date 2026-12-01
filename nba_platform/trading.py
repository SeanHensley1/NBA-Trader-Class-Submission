"""Future market boundary and configurable decisions. No order-placement implementation."""
from dataclasses import dataclass
from typing import Optional, Protocol, Iterable
from uuid import uuid4
from .config import utc_now
from .storage import json_text


@dataclass(frozen=True)
class ProbabilityEstimate:
    probability: Optional[float] = None
    calibration_version: Optional[str] = None
    reason: str = 'CALIBRATED_PROBABILITY_UNAVAILABLE'


class ProbabilityModel(Protocol):
    def estimate(self, prediction, prop_type, prop_line) -> ProbabilityEstimate: ...


class MarketDataProvider(Protocol):
    def snapshots(self, games) -> Iterable[dict]: ...


class DisabledMarketData:
    def snapshots(self, games):
        return []


@dataclass(frozen=True)
class Decision:
    accepted: bool
    reason: str


def strategy_decision(opportunity, config):
    if not config.get('enabled') or not config.get('version') or not config.get('rules'):
        return Decision(False,'NO_STRATEGY_CONFIGURED')
    if opportunity.get('model_probability') is None or not opportunity.get('calibration_version'):
        return Decision(False,'CALIBRATED_PROBABILITY_UNAVAILABLE')
    rules=config['rules']
    comparisons={'minimum_edge':('edge',lambda a,b:a>=b),
                 'maximum_entry_price':('entry_price',lambda a,b:a<=b),
                 'minimum_model_confidence':('confidence',lambda a,b:a>=b),
                 'minimum_liquidity':('liquidity',lambda a,b:a>=b),
                 'maximum_spread':('spread',lambda a,b:a<=b)}
    memberships={'allowed_markets':'market_id','allowed_prediction_stages':'prediction_stage',
                 'allowed_injury_statuses':'injury_status','allowed_players':'player_id','allowed_props':'prop_type'}
    for rule,threshold in rules.items():
        if rule in comparisons:
            field,compare=comparisons[rule]
            value=opportunity.get(field)
            if value is None or not compare(value,threshold): return Decision(False,rule)
        elif rule in memberships:
            if opportunity.get(memberships[rule]) not in threshold: return Decision(False,rule)
        else:
            return Decision(False,'UNSUPPORTED_RULE: '+rule)
    return Decision(True,'STRATEGY_PASS')


def risk_decision(context, config):
    if not config.get('enabled') or not config.get('limits'):
        return Decision(False,'NO_RISK_LIMITS_CONFIGURED')
    if context.get('mode')!='PAPER': return Decision(False,'LIVE_DISABLED')
    if context.get('duplicate_trade') is not False: return Decision(False,'DUPLICATE_CHECK_REQUIRED_OR_FAILED')
    fields={'max_position_size':'requested_size','daily_loss_limit':'daily_loss',
            'total_exposure_limit':'total_exposure_after','player_exposure_limit':'player_exposure_after',
            'game_exposure_limit':'game_exposure_after','correlated_exposure_limit':'correlated_exposure_after',
            'max_open_positions':'open_positions_after','max_data_age_seconds':'data_age_seconds',
            'max_market_age_seconds':'market_age_seconds','max_spread':'spread'}
    for rule,limit in config['limits'].items():
        if rule=='minimum_liquidity':
            if context.get('liquidity') is None or context['liquidity']<limit: return Decision(False,rule)
        elif rule=='allowed_injury_statuses':
            if context.get('injury_status') not in limit: return Decision(False,rule)
        elif rule in fields:
            if context.get(fields[rule]) is None or context[fields[rule]]>limit: return Decision(False,rule)
        else: return Decision(False,'UNSUPPORTED_RISK_LIMIT: '+rule)
    return Decision(True,'RISK_PASS')


def record_decision(conn, opportunity_id, layer, decision, config):
    conn.execute('INSERT INTO decisions VALUES(?,?,?,?,?,?,?)',
                 (str(uuid4()),opportunity_id,utc_now(),layer,int(decision.accepted),decision.reason,json_text(config)))


def execute(*args, **kwargs):
    raise RuntimeError('Execution is intentionally unavailable in this release, including live orders.')
