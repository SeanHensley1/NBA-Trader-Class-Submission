"""Shared inputs for the terminal and local MCP tool transports."""

import json
import math

from trader_chat_tools import MAX_RESULTS


def schema(name, description, **properties):
    return {'type': 'function', 'name': name, 'description': description, 'strict': True,
            'parameters': {'type': 'object', 'properties': properties,
                           'required': list(properties), 'additionalProperties': False}}


STRING = {'type': 'string'}
OPTIONAL_STRING = {'type': ['string', 'null']}
OPTIONAL_NUMBER = {'type': ['number', 'null']}
BOOLEAN = {'type': 'boolean'}
GAME_WINDOW = {'type': ['string', 'null'], 'enum': ['today', 'tonight', None]}
TOOLS = [
    schema('scan_today_markets', 'Get coverage, counts and agreement for the current open NBA scan.',
           game_window=GAME_WINDOW),
    schema('get_top_opportunities', 'Rank a compact table of opportunities using the selected side and filters.',
           limit={'type': 'integer'}, prop_type=OPTIONAL_STRING,
           side={'type': ['string', 'null'], 'enum': ['YES', 'NO', 'either', None]},
           minimum_raw_edge=OPTIONAL_NUMBER, minimum_model_probability=OPTIONAL_NUMBER,
           include_model_pass=BOOLEAN, include_market_pass=BOOLEAN,
           ranking={'type': ['string', 'null'], 'enum': ['candidates_first', 'raw_disagreement',
                                                          'minutes_stability', None]},
           game_window=GAME_WINDOW),
    schema('analyze_player_prop', 'Find current contracts for a named player and prop.',
           player=STRING, prop=STRING, threshold={'type': ['integer', 'null']}),
    schema('get_opportunity_details', 'Look up a market by exact Kalshi ticker.', ticker=STRING),
    schema('get_player_context', 'Get verified context available for this player.', player=STRING),
    schema('get_model_status', 'Get active production versions, supported props and source freshness.'),
    schema('compare_props', 'Compare specific verified markets by two to four known tickers.',
           tickers={'type': 'array', 'items': STRING}),
    schema('explain_risk_flag', 'Get the deterministic meaning of a risk flag.', risk_flag=STRING),
]
TOOL_PROPERTIES = {tool['name']: tool['parameters']['properties'] for tool in TOOLS}


def valid_value(value, spec):
    kind = spec['type']
    if value is None:
        return isinstance(kind, list) and 'null' in kind
    if 'enum' in spec and value not in spec['enum']:
        return False
    if 'string' in kind:
        return isinstance(value, str) and bool(value.strip()) and len(value) <= 180
    if 'integer' in kind:
        return type(value) is int and 0 <= value <= 200
    if 'number' in kind:
        return type(value) in (int, float) and 0 <= value <= 1 and math.isfinite(value)
    if kind == 'boolean':
        return type(value) is bool
    return (isinstance(value, list) and 2 <= len(value) <= 4
            and all(valid_value(item, STRING) for item in value))


def decode_arguments(properties, raw):
    if not isinstance(raw, str) or len(raw) > 4000:
        raise ValueError
    args = json.loads(raw)
    if not isinstance(args, dict) or args.keys() != properties.keys():
        raise ValueError
    if any(not valid_value(value, properties[key]) for key, value in args.items()):
        raise ValueError
    if 'limit' in args:
        if args['limit'] < 1:
            raise ValueError
        args['limit'] = min(args['limit'], MAX_RESULTS)
    return args
