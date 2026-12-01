"""Settle completed prospective forecasts without editing their original records."""
import argparse
import json
from pathlib import Path
from nba_platform.config import load_config
from nba_platform.research.monitoring import settle, monitoring_report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sidecar',default='data/research/prospective.sqlite')
    p.add_argument('--report',default='docs/v1_1/prospective.json')
    args=p.parse_args();config=load_config()
    result=dict(settlement=settle(config['database'],args.sidecar),monitoring=monitoring_report(config['database'],args.sidecar))
    path=Path(args.report);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(result,indent=2,allow_nan=False))
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
