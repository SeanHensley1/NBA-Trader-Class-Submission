"""Read-only production and V1.1 research status."""
import argparse
import json
from pathlib import Path
from nba_platform.config import load_config
from nba_platform.storage import connect


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--research',default='models/research/v1_1_20261112')
    args=p.parse_args();cfg=load_config()
    with connect(cfg['database'],readonly=True) as c:
        print('ACTIVE INCUMBENTS')
        for r in c.execute('SELECT model_version FROM model_registry WHERE active=1'):print('points benchmark:',r[0])
        for r in c.execute('SELECT target,model_version,status FROM prop_model_registry WHERE active=1 ORDER BY target'):
            print(f'{r[0]:10} {r[1]:25} {r[2]}')
    path=Path(args.research)/'results.json'
    if path.exists():
        print('\nRESEARCH ONLY — not activated; no automatic promotion')
        for r in json.loads(path.read_text()):
            if r['fold']=='current':
                print(f"{r['target']:10} {r['challenger']:20} {r['status']:12} MAE {r['incumbent']['mae']:.3f} -> {r['challenger_metrics']['mae']:.3f}")
    else:print('No completed research report at',path)


if __name__=='__main__':main()
