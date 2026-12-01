"""Public market-data GETs only. Credentials are unnecessary for these endpoints.

Authentication remains in verify_kalshi_auth.py; this client cannot access account
or execution routes. Errors never include request headers or server bodies.
"""
import re
import time
import warnings
with warnings.catch_warnings():
    warnings.filterwarnings('ignore', message='urllib3 v2 only supports OpenSSL.*')
    import requests

BASE_URL = 'https://external-api.kalshi.com/trade-api/v2'


class KalshiError(RuntimeError):
    pass


class KalshiClient:
    def __init__(self, settings, session=None, sleep=time.sleep):
        self.settings = settings
        self.session = session or requests.Session()
        self.session.trust_env = False
        self.sleep = sleep
        self.requests = 0

    def get(self, path, params=None):
        if not re.fullmatch(r'/(?:series|events|markets)(?:/[A-Za-z0-9_-]+(?:/(?:orderbook|metadata))?)?', path):
            raise KalshiError('Only allowlisted public market-data GET endpoints are supported')
        attempts = max(1, int(self.settings['attempts']))
        for attempt in range(attempts):
            self.sleep(self.settings['request_delay_seconds'])
            self.requests += 1
            try:
                response = self.session.get(BASE_URL + path, params=params or {},
                    timeout=(10, self.settings['timeout_seconds']), allow_redirects=False)
            except requests.RequestException:
                message = 'Kalshi network/TLS failure; check connectivity and retry'
            else:
                if response.status_code == 200:
                    try:
                        value = response.json()
                        if not isinstance(value, dict): raise ValueError()
                        return value
                    except ValueError:
                        raise KalshiError('Kalshi returned malformed JSON') from None
                message = 'Kalshi HTTP %d' % response.status_code
                if response.status_code != 429 and response.status_code < 500:
                    raise KalshiError(message)
            if attempt + 1 < attempts: self.sleep(min(2 ** attempt, 8))
        raise KalshiError(message) from None

    def all(self, path, key, params=None):
        params = dict(params or {})
        rows, seen, ids = [], set(), set()
        for _ in range(self.settings['max_pages']):
            payload = self.get(path, params)
            page = payload.get(key)
            if not isinstance(page, list) or any(not isinstance(x, dict) for x in page):
                raise KalshiError('Kalshi listing missing expected records')
            for row in page:
                identifier = row.get('ticker') or row.get('event_ticker')
                if not identifier: raise KalshiError('Kalshi record missing identifier')
                if identifier not in ids: rows.append(row); ids.add(identifier)
            cursor = payload.get('cursor')
            if not cursor: return rows
            if cursor in seen: raise KalshiError('Kalshi pagination repeated cursor; scan incomplete')
            seen.add(cursor); params['cursor'] = cursor
        raise KalshiError('Kalshi pagination limit reached; scan incomplete')

    def series(self):
        return self.all('/series', 'series', {'category': 'Sports', 'include_product_metadata': 'true'})

    def events(self, ticker):
        return self.all('/events', 'events', {'series_ticker': ticker, 'status': 'open', 'limit': 200})

    def markets(self, ticker):
        return self.all('/markets', 'markets', {'series_ticker': ticker, 'status': 'open', 'limit': 1000})

    def market(self, ticker):
        return self.get('/markets/' + ticker)['market']

    def orderbook(self, ticker):
        return self.get('/markets/' + ticker + '/orderbook')
