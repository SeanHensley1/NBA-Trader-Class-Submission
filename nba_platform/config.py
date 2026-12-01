import json
import os
from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent


def load_config(path=None, *, use_private_history=False):
    path = Path(path or os.getenv('NBA_CONFIG', ROOT / 'config.json')).resolve()
    config = json.loads(path.read_text())
    for key in ('database', 'model_path', 'model_directory'):
        config[key] = str((path.parent / config[key]).resolve())
    if use_private_history:
        history_path = os.getenv('NBA_TRADER_DB_PATH')
        if history_path is None:
            history_path = dotenv_values(ROOT / '.env', interpolate=False).get('NBA_TRADER_DB_PATH')
        if history_path and history_path.strip():
            resolved_history = Path(history_path.strip()).expanduser()
            if not resolved_history.is_absolute():
                resolved_history = ROOT / resolved_history
            resolved_history = resolved_history.resolve()
            local_database = Path(config['database']).resolve()
            if resolved_history == local_database:
                raise ValueError('NBA_TRADER_DB_PATH must be separate from the local writable database.')
            if not resolved_history.is_file():
                raise FileNotFoundError('NBA_TRADER_DB_PATH must point to an existing database file.')
            config['historical_database'] = str(resolved_history)
    if config['paper_mode'] is not True or config['live_trading_enabled'] is not False:
        raise ValueError('This release supports PAPER only; live execution is disabled.')
    return config


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def today(config):
    return datetime.now(ZoneInfo(config['timezone'])).date()


def registry_path(path):
    """Store bundled artifacts relative to the repository, keeping external paths usable."""
    artifact = Path(path).resolve()
    try:
        return artifact.relative_to(ROOT).as_posix()
    except ValueError:
        return str(artifact)


def resolve_prop_artifact(config, row):
    """Resolve bundled references and relocate a missing legacy absolute path by version."""
    stored = Path(row['artifact_path'])
    if not stored.is_absolute():
        artifact = (ROOT / stored).resolve()
        if not artifact.is_relative_to(ROOT):
            raise ValueError('Model artifact path escapes the repository')
        return artifact
    if stored.is_file():
        return stored
    version = row['model_version']
    if not version or Path(version).name != version or version in ('.', '..'):
        raise ValueError('Invalid registered prop version')
    return Path(config['model_directory']) / version / stored.name


def legacy_v3_dataset():
    local = ROOT / 'training_dataset_v3.csv'
    return local if local.is_file() else ROOT / 'research/legacy/training_dataset_v3.csv'
