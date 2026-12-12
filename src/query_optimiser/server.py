import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastmcp import FastMCP

from prompts.audit import register_prompts
from resources.schema import register_db_resources
from tools.explain import register_explain_tools

mcp = FastMCP(
    "database-query-optimiser",
    instructions="Local PostgreSQL Query & Migration Safety Analyzer.",
)

# Register tool modules
register_explain_tools(mcp)

# Register resource for schema inspection
register_db_resources(mcp)

# register mcp prompts
register_prompts(mcp)

app = mcp.http_app(path="/mcp", stateless_http=True)


# if __name__ == "__main__":
#     if sys.platform == "win32":
#         asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

#     port = int(os.getenv("PORT", 8000))
#     host = os.getenv("HOST", "0.0.0.0")
#     print(f" Starting Remote MCP Server on http://{host}:{port}/mcp ...")
#     asyncio.run(mcp.run_async(transport="streamable-http", host=host, port=port, stateless_http=True))




# Fix psycopg Windows ProactorEventLoop incompatibility
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

async def _run_server():
    """
    Dual-Transport Entrypoint:
    - If running remotely (where PORT or --remote is set) -> Runs as stateless Streamable HTTP.
    - If running locally via uvx / Claude Desktop -> Runs as Local Stdio.
    """
    is_remote = "--remote" in sys.argv or "PORT" in os.environ

    if is_remote:
        port = int(os.getenv("PORT", 8000))
        host = os.getenv("HOST", "0.0.0.0")
        print(f"🌐 Starting Remote Streamable HTTP Server on http://{host}:{port}/mcp ...")
        await mcp.run_async(
            transport="streamable-http",
            host=host,
            port=port,
            stateless_http=True,
        )
    else:
        # Standard local stdio mode (used by Claude Desktop and uvx)
        await mcp.run_async(transport="stdio")


def main():
    asyncio.run(_run_server())


if __name__ == "__main__":
    main()