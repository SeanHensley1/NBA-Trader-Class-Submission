"""Check documented account access without printing credentials or raw responses."""
from nba_platform.api import NBAClient
from nba_platform.config import load_config,today
from nba_platform.storage import initialize,connect
from nba_platform.collection import capability,FAMILIES

def main():
    config=load_config();initialize(config);client=NBAClient(config)
    checks=[('games','/v1/games',{}),('rosters','/v1/players/active',{}),
            ('injuries','/v1/player_injuries',{}),('basic','/v1/stats',{'period':0}),
            ('advanced','/nba/v2/stats/advanced',{'period':0}),
            ('lineups','/nba/v1/projected_lineups',{'dates[]':[str(today(config))]})]
    checks += [(family,endpoint,params) for family,(endpoint,params) in FAMILIES.items()]
    for family,endpoint,params in checks:
        try:
            rows=client.get(endpoint,dict(params,per_page=1))['data']
            with connect(config['database']) as c:capability(c,family,endpoint,rows)
            print(f'{family}: AVAILABLE ({len(rows)} sample rows)')
        except Exception as exc:
            with connect(config['database']) as c:capability(c,family,endpoint,error=str(exc))
            print(f'{family}: {exc}')


if __name__ == '__main__':
    main()
