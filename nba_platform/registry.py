"""Explicit prop-version activation; incumbent registry remains untouched."""
import argparse
import json
from .config import load_config
from .storage import connect,initialize


def activate(config,version):
    with connect(config['database']) as conn:
        rows=conn.execute('SELECT * FROM prop_model_registry WHERE model_version=?',(version,)).fetchall()
        if not rows:raise ValueError('Unknown prop model version')
        accepted=[]
        for row in rows:
            metrics=json.loads(row['metrics_json'])
            if row['status']!='VALIDATED' or not all(metrics.get('gates',{}).values()) or not metrics.get('gates'):continue
            conn.execute('UPDATE prop_model_registry SET active=0 WHERE target=?',(row['target'],))
            conn.execute('UPDATE prop_model_registry SET active=1 WHERE target=? AND model_version=?',(row['target'],version))
            accepted.append(row['target'])
        if not accepted:raise ValueError('No targets passed validation; nothing activated')
    return accepted


def main():
    parser=argparse.ArgumentParser(description='Explicitly activate a reviewed, validated prop version')
    parser.add_argument('version');parser.add_argument('--config');args=parser.parse_args()
    cfg=load_config(args.config);initialize(cfg)
    print('Activated prop targets:',', '.join(activate(cfg,args.version)))

if __name__=='__main__':main()
