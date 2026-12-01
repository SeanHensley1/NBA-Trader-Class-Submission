"""Optional single live-data snapshot. This command makes no predictions."""
from nba_platform.api import NBAClient
from nba_platform.config import load_config
from nba_platform.storage import initialize
from nba_platform.collection import collect_live

if __name__=='__main__':
    config=load_config();initialize(config)
    print('Live games captured:',collect_live(config,NBAClient(config)))
