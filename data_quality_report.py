import json
from nba_platform.config import load_config
from nba_platform.storage import initialize
from nba_platform.reporting import quality_report
from nba_platform.quality import inspect_quality

if __name__ == '__main__':
    config=load_config()
    initialize(config)
    print(json.dumps({'summary':quality_report(config),'quality':inspect_quality(config)},indent=2))
