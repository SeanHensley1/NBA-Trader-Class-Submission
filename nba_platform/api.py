"""Documented BALLDONTLIE endpoints, paginated with bounded retries; no secrets in errors."""
import os
import time
import requests
from dotenv import load_dotenv
from .config import ROOT


class APIError(RuntimeError):
    pass


class NBAClient:
    def __init__(self, config):
        load_dotenv(ROOT / '.env')
        key = os.getenv('BALLDONTLIE_API_KEY')
        if not key:
            raise APIError('BALLDONTLIE_API_KEY is missing; set it in your existing .env.')
        self.session = requests.Session()
        self.session.headers['Authorization'] = key
        self.delay = config['request_delay_seconds']
        self.last_request = 0
        self.attempts = config.get("api_attempts", 3)
        self.timeout = config.get("api_timeout_seconds", 20)

    def get(self, endpoint, params):
        for attempt in range(self.attempts):
            time.sleep(max(0, self.delay - (time.monotonic() - self.last_request)))
            self.last_request = time.monotonic()
            try:
                response = self.session.get('https://api.balldontlie.io' + endpoint, params=params, timeout=self.timeout)
            except requests.RequestException:
                if attempt == self.attempts - 1:
                    raise APIError(f'{endpoint}: network request failed') from None
                continue
            if response.status_code == 429 or response.status_code >= 500:
                if attempt == self.attempts - 1:
                    raise APIError(f'{endpoint}: HTTP {response.status_code}; retry later')
                try:
                    delay = float(response.headers.get('Retry-After', 2 ** (attempt + 1)))
                except ValueError:
                    delay = 15
                time.sleep(min(45, max(1, delay)))
                continue
            if not response.ok:
                raise APIError(f'{endpoint}: HTTP {response.status_code}; check API access/subscription')
            try:
                result = response.json()
                if not isinstance(result.get('data'), list):
                    raise ValueError()
                return result
            except (ValueError, AttributeError):
                raise APIError(f'{endpoint}: invalid response format') from None
        raise APIError(f'{endpoint}: retry limit reached')

    def all(self, endpoint, params=None):
        params = dict(params or {}, per_page=100)
        rows, seen = [], set()
        while True:
            payload = self.get(endpoint, params)
            rows.extend(payload['data'])
            cursor = payload.get('meta', {}).get('next_cursor')
            if cursor is None:
                return rows
            if cursor in seen:
                raise APIError(f'{endpoint}: repeated pagination cursor')
            seen.add(cursor)
            params['cursor'] = cursor
