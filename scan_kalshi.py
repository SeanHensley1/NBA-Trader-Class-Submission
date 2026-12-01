"""Read-only Kalshi NBA market comparisons; no orders or trading API."""
import argparse
import contextlib
import json
import logging
import sys
import time
from nba_platform.config import load_config
from markets.kalshi_client import KalshiError
from markets.kalshi_parser import PROPS
from markets.opportunity_scanner import load_settings, scan, select_top


def render(report, rows):
    lines = [f"Kalshi read-only scan: {report['status']} | {report['markets_examined']} NBA-scope markets examined",
             f"Player props: {report['player_props_detected']} | Mapped: {report['mapped']} | Probabilities: {report['probabilities_attached']} | Unmapped: {report['unmapped']}",
             'PLAYER                 PROP     EVENT   PROJ   YES%   ASK   RAW EDGE  NO%   ASK   RAW EDGE ECE    STATUS']
    def fmt(x, pct=False): return '-' if x is None else (f'{x*100:.1f}%' if pct else f'{x:.2f}')
    for row in rows:
        m = row['market']; model = row['model'] or {}; confidence = model.get('confidence',{})
        event = (m['operator'] or '') + str(m['integer_threshold'] if m['integer_threshold'] is not None else '?')
        lines.append(f"{(m['player_name'] or 'Unknown')[:22]:22} {(m['prop_type'] or '?'):8} {event:7} " +
            ' '.join(f'{v:6}' for v in [fmt(model.get('projection')),fmt(model.get('model_yes_probability'),True),
                fmt(m['yes_ask']),fmt(row['raw_yes_edge'],True),fmt(model.get('model_no_probability'),True),
                fmt(m['no_ask']),fmt(row['raw_no_edge'],True),fmt(confidence.get('ece'))]) + row['comparison_status'])
        lines.append('  '+m['ticker']+' | '+(m.get('game_date') or 'date unverified')+' | '+', '.join(row['reasons']))
    lines.extend(['Prices are dollars per $1 contract. RAW EDGES are probability-price differences, NOT EV.',
                  'Probabilities are conditional on playing. Fees, slippage and nonparticipation settlement are not modeled.',
                  'ACTIONABLE_CANDIDATE means a preliminary research filter passed; no execution exists.',
                  'Scan ID: '+report['scan_id']])
    return '\n'.join(lines)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config');p.add_argument('--scanner-config')
    p.add_argument('--all',action='store_true',help='Display all records, including unmapped; overrides --top')
    p.add_argument('--top',type=int,default=6);p.add_argument('--prop',choices=list(PROPS))
    p.add_argument('--min-edge',type=float);p.add_argument('--min-probability',type=float)
    p.add_argument('--max-ece',type=float);p.add_argument('--player');p.add_argument('--team');p.add_argument('--game')
    p.add_argument('--include-passes',action='store_true');p.add_argument('--json',action='store_true')
    p.add_argument('--candidates-only',action='store_true',help='Return all preliminary candidates; no PASS or UNMAPPED rows')
    args=p.parse_args();settings=load_settings(args.scanner_config)
    if args.candidates_only and (args.all or args.include_passes):p.error('--candidates-only cannot be combined with --all or --include-passes')
    for flag,key in [(args.min_edge,'minimum_raw_edge'),(args.min_probability,'minimum_model_probability'),(args.max_ece,'maximum_ece')]:
        if flag is not None:
            if not 0<=flag<=1:p.error(key+' must be between 0 and 1')
            settings[key]=flag
    if args.top<0:p.error('--top must be nonnegative')
    logging.disable(logging.CRITICAL)
    last=[0]
    def progress(message):
        if time.monotonic()-last[0]>15:
            print(message,file=sys.stderr,flush=True);last[0]=time.monotonic()
    try:
        # Existing NBA refresh messages must not corrupt JSON output.
        with contextlib.redirect_stdout(sys.stderr):
            report,records=scan(load_config(args.config, use_private_history=True),settings,progress=progress)
        filters=dict(prop=args.prop,minimum_raw_edge=args.min_edge,minimum_model_probability=args.min_probability,
                     maximum_ece=args.max_ece,player=args.player,team=args.team,game=args.game)
        rows=select_top(records,None if args.all or args.candidates_only else args.top,include_passes=args.include_passes or args.all,include_unmapped=args.all,**filters)
        if not rows and not args.all and not args.json and not args.candidates_only:
            print('No candidates match. Showing diagnostic passes (use --json --include-passes for structured diagnostics).')
            rows=select_top(records,args.top,include_passes=True,**filters)
            if not rows:
                rows=select_top(records,args.top,include_passes=True,include_unmapped=True,**filters)
        print(json.dumps({'report':report,'opportunities':rows},indent=2,allow_nan=False) if args.json else render(report,rows))
        return 2 if report['status']=='PARTIAL' else 0
    except KalshiError as exc:
        print('Kalshi scan failed: '+str(exc),file=sys.stderr);return 1
    except Exception:
        print('Scanner failed locally; sensitive diagnostics suppressed. Check configuration, dependencies and database access.',file=sys.stderr);return 1

if __name__=='__main__':sys.exit(main())
