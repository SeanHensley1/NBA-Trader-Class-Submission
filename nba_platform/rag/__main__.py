"""Build or demonstrate the approved project knowledge index."""

import argparse
import json

from .index import ProjectKnowledge, build_index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('update')
    search = commands.add_parser('search')
    search.add_argument('query')
    args = parser.parse_args()
    if args.command == 'search':
        result = ProjectKnowledge().search(args.query)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return int('error' in result)
    try:
        changed, count = build_index()
    except (OSError, ValueError):
        print('Project knowledge could not be indexed. Check the approved source files.')
        return 1
    print(f'Project knowledge index {"updated" if changed else "unchanged"} ({count} passages).')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
