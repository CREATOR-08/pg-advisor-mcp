import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastmcp import FastMCP
from markdown_it import MarkdownIt
from starlette.requests import Request
from starlette.responses import HTMLResponse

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


@mcp.custom_route("/docs", methods=["GET"])
async def documentation_page(_: Request) -> HTMLResponse:
    """Render the project documentation as a readable, dark-themed HTML page."""
    docs_path = Path(__file__).resolve().parents[2] / "docs.md"
    markdown = docs_path.read_text(encoding="utf-8")
    rendered = MarkdownIt("commonmark", {"html": False}).render(markdown)
    return HTMLResponse(
        f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="dark">
  <title>pg-advisor-mcp developer docs</title>
  <style>
    :root {{ color-scheme: dark; font-family: system-ui, sans-serif; }}
    body {{ margin: 0; background: #10141d; color: #e6edf3; line-height: 1.65; }}
    main {{ max-width: 960px; margin: 0 auto; padding: 2rem 1.25rem 5rem; }}
    h1, h2, h3 {{ color: #f0f6fc; line-height: 1.25; margin-top: 2rem; }}
    h1 {{ font-size: 2.25rem; }}
    a {{ color: #79c0ff; }}
    code {{ color: #d2a8ff; background: #1c2230; padding: .12rem .32rem; border-radius: 4px; }}
    pre {{ overflow-x: auto; padding: 1rem; background: #161b22; border: 1px solid #30363d; border-radius: 8px; }}
    pre code {{ padding: 0; background: transparent; color: inherit; }}
    table {{ width: 100%; border-collapse: collapse; display: block; overflow-x: auto; }}
    th, td {{ text-align: left; vertical-align: top; padding: .65rem .8rem; border: 1px solid #30363d; }}
    th {{ background: #1c2230; color: #f0f6fc; }}
    blockquote {{ margin-left: 0; padding: .2rem 1rem; border-left: 3px solid #58a6ff; color: #b1bac4; }}
    hr {{ border: 0; border-top: 1px solid #30363d; margin: 2rem 0; }}
  </style>
</head>
<body><main>{rendered}</main></body>
</html>"""
    )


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