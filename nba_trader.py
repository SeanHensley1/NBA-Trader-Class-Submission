"""Local deterministic NBA Trader conversation."""
import argparse
from nba_platform.config import load_config
from nba_platform.engine import QueryEngine,format_response


def main():
    parser=argparse.ArgumentParser(description='NBA Trader — local prop research, no betting execution')
    parser.add_argument('--config');parser.add_argument('--offline',action='store_true',help='Use cached context and force PASS')
    parser.add_argument('--query',help='Ask one question and exit')
    args=parser.parse_args();engine=QueryEngine(load_config(args.config),args.offline)
    print('NBA Trader 🏀 — type a player, prop and line. Type quit to exit.')
    while True:
        try:
            text=args.query or input('> ')
            if text.strip().lower() in ['quit','exit']:break
            print(format_response(engine.ask(text)))
        except (EOFError,KeyboardInterrupt):break
        except Exception as exc:print(f'Unable to answer: {exc}')
        if args.query:break

if __name__=='__main__':main()
