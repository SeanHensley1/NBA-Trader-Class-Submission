import argparse
from nba_platform.config import load_config
from nba_platform.storage import initialize
from nba_platform.prop_models import train_suite

if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Train new prop artifacts without overwriting V3')
    parser.add_argument('--config');parser.add_argument('--version');args=parser.parse_args()
    config=load_config(args.config);initialize(config)
    report=train_suite(config,args.version)
    for target,metrics in report['targets'].items():
        print(target,metrics['status'],'MAE',round(metrics['continuous']['mae'],3),'Brier',round(metrics['probability']['brier'],4))
