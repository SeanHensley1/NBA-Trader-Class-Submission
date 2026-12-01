"""Run NBA Trader's eight read-only tools over MCP stdio."""

import asyncio
from inspect import Parameter, signature
import json
import logging

import anyio
from mcp import types
from mcp.server import Server
from mcp.server.stdio import stdio_server

from trader_chat_tools import MarketUnavailable, TraderTools
from trader_tool_contracts import TOOLS, TOOL_PROPERTIES, ToolArgumentError, decode_arguments

MARKET_UNAVAILABLE = 'Kalshi market data could not be refreshed.'


def create_server(tools=None):
    tools = TraderTools() if tools is None else tools
    server = Server('nba-trader')
    defaults = {
        name: {p.name: p.default for p in signature(getattr(TraderTools, name)).parameters.values()
               if p.default is not Parameter.empty}
        for name in TOOL_PROPERTIES
    }

    @server.list_tools()
    async def list_tools():
        return [
            types.Tool(
                name=tool['name'], description=tool['description'],
                inputSchema={
                    **tool['parameters'],
                    'required': [key for key in tool['parameters']['required'] if key not in defaults[tool['name']]],
                    'properties': {name: {**spec, **({'default': defaults[tool['name']][name]}
                                                    if name in defaults[tool['name']] else {})}
                                   for name, spec in tool['parameters']['properties'].items()},
                },
                annotations=types.ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                                                  openWorldHint=tool['name'] not in {
                                                      'get_model_status', 'explain_risk_flag'}),
            )
            for tool in TOOLS
        ]

    lock = asyncio.Lock()

    @server.call_tool(validate_input=False)
    async def call_tool(name, arguments):
        if name not in TOOL_PROPERTIES:
            return failure('Unsupported tool call.')
        try:
            args = decode_arguments(TOOL_PROPERTIES[name], arguments, defaults=defaults[name])
        except ToolArgumentError as exc:
            return failure(f'Malformed tool arguments: {exc}')
        async with lock:
            try:
                result = await anyio.to_thread.run_sync(run_tool, tools, name, args)
                # Reject any malformed upstream payload before writing to the protocol.
                json.dumps(result, allow_nan=False)
                return result
            except MarketUnavailable:
                return failure(MARKET_UNAVAILABLE)
            except Exception:
                return failure('Local NBA Trader data could not be retrieved.')

    return server


def run_tool(tools, name, args):
    tools.begin_turn()
    return getattr(tools, name)(**args)


def failure(message):
    return types.CallToolResult(isError=True, content=[types.TextContent(type='text', text=message)],
                                structuredContent={'error': message})


async def serve():
    server = create_server()
    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())


if __name__ == '__main__':
    logging.disable(logging.CRITICAL)
    try:
        asyncio.run(serve())
    except KeyboardInterrupt:
        pass
    except Exception:
        import sys
        print('NBA Trader MCP server unavailable.', file=sys.stderr)
        raise SystemExit(1)
