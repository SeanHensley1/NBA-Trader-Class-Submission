"""One production authenticated GET; no account mutations or credential output.

Official requirements: https://docs.kalshi.com/getting_started/api_keys
Credentials are read from environment variables after loading the local .env.
"""
import base64
import logging
import os
from pathlib import Path
import sys
import time
import warnings


BASE_URL = 'https://external-api.kalshi.com'
PATH = '/trade-api/v2/portfolio/balance'


def fail(message, fix):
    print('Kalshi authentication: FAILED')
    print(message)
    print('Fix: ' + fix)
    return 1


def main():
    # Do not allow library logging to emit request details or dotenv parse text.
    logging.disable(logging.CRITICAL)
    try:
        with warnings.catch_warnings():
            warnings.filterwarnings('ignore', message='urllib3 v2 only supports OpenSSL.*')
            import requests
        from dotenv import load_dotenv
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding, rsa, ed25519
    except ImportError:
        return fail('Required dependency missing; no request sent.',
                    'Run .venv/bin/python -m pip install -r requirements-kalshi-auth.txt')
    root = Path(__file__).resolve().parents[2]
    load_dotenv(root / '.env', override=False)
    key_id = os.environ.get('KALSHI_API_KEY_ID', '').strip()
    key_path = os.environ.get('KALSHI_PRIVATE_KEY_PATH', '').strip()
    if not key_id or not key_path:
        return fail('Required environment variable missing; no request sent.',
                    'Set KALSHI_API_KEY_ID and KALSHI_PRIVATE_KEY_PATH in the local .env or environment.')
    path = Path(key_path).expanduser()
    if not path.is_absolute():
        path = root / path
    try:
        with path.open('rb') as key_file:
            key = serialization.load_pem_private_key(key_file.read(), password=None)
    except OSError:
        return fail('Private key file could not be read; no request sent.',
                    'Point KALSHI_PRIVATE_KEY_PATH to the existing readable private key file.')
    except (ValueError, TypeError):
        return fail('Private key is not a readable unencrypted PEM key; no request sent.',
                    'Check the local PEM file format. Encrypted keys are not supported by this verifier.')
    timestamp = str(time.time_ns() // 1_000_000)
    message = (timestamp + 'GET' + PATH).encode('utf-8')
    if isinstance(key, rsa.RSAPrivateKey):
        signature = key.sign(message, padding.PSS(mgf=padding.MGF1(hashes.SHA256()),
                                                  salt_length=hashes.SHA256().digest_size), hashes.SHA256())
    elif isinstance(key, ed25519.Ed25519PrivateKey):
        signature = key.sign(message)
    else:
        return fail('Unsupported private key algorithm; no request sent.',
                    'Use the RSA or Ed25519 private key associated with your production API key ID.')
    headers = {'KALSHI-ACCESS-KEY': key_id, 'KALSHI-ACCESS-TIMESTAMP': timestamp,
               'KALSHI-ACCESS-SIGNATURE': base64.b64encode(signature).decode('ascii')}
    try:
        with requests.Session() as session:
            # Avoid implicit netrc authentication and environment proxy forwarding.
            session.trust_env = False
            response = session.get(BASE_URL + PATH, headers=headers, timeout=(10, 20),
                                   allow_redirects=False)
    except requests.RequestException:
        return fail('Network/TLS request failed; no HTTP response available. No retry attempted.',
                    'Check internet access, TLS trust and firewall access to external-api.kalshi.com, then rerun.')
    status = response.status_code
    if status == 200:
        print('Kalshi authentication: SUCCESS')
        print('Authenticated endpoint responded with HTTP 200')
        return 0
    # Never print arbitrary server bodies, exception strings, headers or signatures.
    known_code = None
    try:
        payload = response.json()
        error = payload.get('error', payload) if isinstance(payload, dict) else {}
        code = error.get('code') if isinstance(error, dict) else None
        if code in ('header_timestamp_expired', 'authentication_error', 'insufficient_scope'):
            known_code = code
    except ValueError:
        pass
    message = f'Authenticated endpoint responded with HTTP {status}.'
    if known_code:
        message += ' Error: ' + known_code + '.'
    if known_code == 'header_timestamp_expired':
        fix = 'Enable automatic system date/time; Kalshi requires a timestamp within 30 seconds of its clock. Rerun.'
    elif status == 401:
        fix = ('Verify the environment contains the matching production API key ID and PEM file, '
               'not demo credentials; unset stale shell overrides if needed. Enable automatic system date/time and rerun.')
    elif status == 403:
        fix = 'Check that this production key/account permits read::portfolio_balance. No permissions were changed.'
    elif status == 429:
        fix = 'Wait for the API rate limit to clear, then rerun once.'
    elif status >= 500:
        fix = 'Kalshi returned a server error; rerun after the service recovers.'
    else:
        fix = 'Check the official production balance endpoint documentation. Redirects are intentionally not followed.'
    return fail(message, fix)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:
        # Safe boundary: unexpected exceptions must not expose credential values.
        sys.exit(fail('Unexpected local verification error; sensitive diagnostics suppressed.',
                      'Check the verifier dependencies and local configuration.'))
