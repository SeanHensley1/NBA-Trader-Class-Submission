"""Discover or call the local MCP server, or route terminal live tools to it."""

import argparse
import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from nba_platform.config import ROOT
from trader_chat_tools import MarketUnavailable
from trader_tool_contracts import TOOL_PROPERTIES

MARKET_UNAVAILABLE = 'Kalshi market data could not be refreshed.'


@asynccontextmanager
async def connect_local():
    extra_env = {name: os.environ[name] for name in ('NBA_CONFIG',) if name in os.environ}
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / 'trader_mcp.py')],
                                   cwd=str(ROOT), env=extra_env)
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer, read_timeout_seconds=timedelta(minutes=15)) as session:
            await session.initialize()
            yield session


class MCPTraderTools:
    """Synchronous adapter for Chat, which runs in a worker thread."""

    def __init__(self, session, loop):
        self.session = session
        self.loop = loop

    def begin_turn(self):
        pass

    def __getattr__(self, name):
        if name not in TOOL_PROPERTIES:
            raise AttributeError(name)

        def call(**args):
            future = asyncio.run_coroutine_threadsafe(self.session.call_tool(name, args), self.loop)
            result = future.result().structuredContent
            if not isinstance(result, dict):
                return {'error': 'Local NBA Trader MCP tool returned no structured result.'}
            if result.get('error') == MARKET_UNAVAILABLE:
                raise MarketUnavailable
            return result

        return call


async def run_chat(main):
    async with connect_local() as session:
        proxy = MCPTraderTools(session, asyncio.get_running_loop())
        return await asyncio.to_thread(main, tools=proxy)


async def run_command(args):
    async with connect_local() as session:
        if args.mode == 'list':
            result = await session.list_tools()
            for tool in result.tools:
                print(f'{tool.name} — {tool.description}')
            return 0
        values = json.loads(args.arguments)
        if not isinstance(values, dict) or args.tool not in TOOL_PROPERTIES:
            raise ValueError
        result = await session.call_tool(args.tool, values)
        print(json.dumps(result.structuredContent, ensure_ascii=False, indent=2))
        return int(result.isError or not isinstance(result.structuredContent, dict)
                   or 'error' in result.structuredContent)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='mode', required=True)
    commands.add_parser('list')
    call = commands.add_parser('call')
    call.add_argument('tool', choices=sorted(TOOL_PROPERTIES))
    call.add_argument('arguments', nargs='?', default='{}')
    try:
        return asyncio.run(run_command(parser.parse_args()))
    except (ValueError, TypeError):
        print('MCP arguments must be a JSON object.', file=sys.stderr)
        return 1
    except Exception:
        print('NBA Trader MCP connection unavailable.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
