"""Shared inputs for the terminal and local MCP tool transports."""

import json
from decimal import Decimal, InvalidOperation

from trader_chat_tools import MAX_RESULTS


def schema(name, description, **properties):
    return {'type': 'function', 'name': name, 'description': description, 'strict': True,
            'parameters': {'type': 'object', 'properties': properties,
                           'required': list(properties), 'additionalProperties': False}}


STRING = {'type': 'string'}
OPTIONAL_STRING = {'type': ['string', 'null']}
OPTIONAL_EDGE = {
    'type': ['number', 'null'],
    'description': 'A probability-price difference as a fraction from 0 to 1; 10% is 0.10.',
}
OPTIONAL_PROBABILITY = {
    'type': ['number', 'null'],
    'description': 'A probability as a fraction from 0 to 1; 10% is 0.10.',
}
BOOLEAN = {'type': 'boolean'}
GAME_WINDOW = {'type': ['string', 'null'], 'enum': ['today', 'tonight', None]}
TOOLS = [
    schema('scan_today_markets', 'Get coverage, counts and agreement for the current open NBA scan.',
           game_window=GAME_WINDOW),
    schema('get_top_opportunities', 'Rank a compact table of opportunities using the selected side and filters.',
           limit={'type': 'integer'}, prop_type=OPTIONAL_STRING,
           side={'type': ['string', 'null'], 'enum': ['YES', 'NO', 'either', None]},
           minimum_raw_edge=OPTIONAL_EDGE, minimum_model_probability=OPTIONAL_PROBABILITY,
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
TOOL_DEFAULT_ARGUMENTS = {
    'scan_today_markets': {'game_window': None},
    'get_top_opportunities': {
        'limit': 6,
        'prop_type': None,
        'side': None,
        'minimum_raw_edge': None,
        'minimum_model_probability': None,
        'include_model_pass': False,
        'include_market_pass': False,
        'ranking': None,
        'game_window': None,
    },
    'analyze_player_prop': {'threshold': None},
}


class ToolArgumentError(ValueError):
    """A safe, user-facing explanation of invalid tool arguments."""


def _types(spec):
    kind = spec['type']
    return kind if isinstance(kind, list) else [kind]


def _decimal(value, name):
    if isinstance(value, bool):
        raise ToolArgumentError(f'{name} must be a number.')
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        raise ToolArgumentError(f'{name} must be a number.') from None
    if not number.is_finite():
        raise ToolArgumentError(f'{name} must be finite.')
    return number


def _normalize_number(value, name, integer=False):
    explicit_percent = isinstance(value, str) and value.strip().endswith('%')
    if explicit_percent:
        value = value.strip()[:-1].strip()
    number = _decimal(value, name)
    if name in ('minimum_raw_edge', 'minimum_model_probability') and (explicit_percent or number > 1):
        if number > 100:
            raise ToolArgumentError(f'{name} percentage must be between 0% and 100%.')
        number /= 100
    if integer:
        if number != number.to_integral_value():
            raise ToolArgumentError(f'{name} must be a whole number.')
        return int(number)
    return float(number)


def _normalize_value(name, value, spec):
    kinds = _types(spec)
    if value is None:
        if 'null' in kinds:
            return None
        raise ToolArgumentError(f'{name} is required.')
    if 'string' in kinds:
        if not isinstance(value, str):
            raise ToolArgumentError(f'{name} must be a string.')
        value = value.strip()
        if not value:
            if 'null' in kinds:
                return None
            raise ToolArgumentError(f'{name} cannot be blank.')
        if len(value) > 180:
            raise ToolArgumentError(f'{name} is too long.')
        if 'enum' in spec:
            for option in spec['enum']:
                if isinstance(option, str) and value.casefold() == option.casefold():
                    return option
                if option is None and value.casefold() == 'null':
                    return None
            choices = ', '.join(str(option) for option in spec['enum'] if option is not None)
            suffix = ', or null' if any(option is None for option in spec['enum']) else ''
            raise ToolArgumentError(f'{name} must be one of {choices}{suffix}.')
        return value
    if 'integer' in kinds or 'number' in kinds:
        if isinstance(value, str):
            text = value.strip()
            if not text:
                raise ToolArgumentError(f'{name} must be a number.')
            value = text
        number = _normalize_number(value, name, integer='integer' in kinds)
        if 'integer' in kinds:
            if number < 0 or number > 200:
                raise ToolArgumentError(f'{name} must be between 0 and 200.')
        elif number < 0 or number > 1:
            raise ToolArgumentError(f'{name} must be between 0 and 1 (use 0.10 for 10%).')
        return number
    if 'boolean' in kinds:
        if type(value) is not bool:
            raise ToolArgumentError(f'{name} must be true or false.')
        return value
    if 'array' in kinds:
        if not isinstance(value, list) or not 2 <= len(value) <= 4:
            raise ToolArgumentError(f'{name} must contain between 2 and 4 strings.')
        item_spec = spec.get('items', STRING)
        return [_normalize_value(name, item, item_spec) for item in value]
    raise ToolArgumentError(f'{name} has an unsupported argument type.')


def decode_arguments(properties, raw, defaults=None):
    if isinstance(raw, str):
        if len(raw) > 4000:
            raise ToolArgumentError('arguments are too long.')
        try:
            args = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            raise ToolArgumentError('arguments must be valid JSON.') from None
    elif isinstance(raw, dict):
        args = raw
    else:
        raise ToolArgumentError('arguments must be a JSON object.')
    if not isinstance(args, dict):
        raise ToolArgumentError('arguments must be a JSON object.')
    unexpected = args.keys() - properties.keys()
    if unexpected:
        raise ToolArgumentError('unexpected argument: ' + ', '.join(sorted(unexpected)) + '.')
    defaults = defaults or {}
    missing = properties.keys() - args.keys() - defaults.keys()
    if missing:
        raise ToolArgumentError('missing required argument: ' + ', '.join(sorted(missing)) + '.')
    args = {**defaults, **args}
    args = {name: _normalize_value(name, value, properties[name]) for name, value in args.items()}
    if 'limit' in args:
        if args['limit'] < 1:
            raise ToolArgumentError('limit must be at least 1.')
        args['limit'] = min(args['limit'], MAX_RESULTS)
    return args
