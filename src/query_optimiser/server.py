import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastmcp import FastMCP
from markdown_it import MarkdownIt
from starlette.requests import Request
from starlette.responses import HTMLResponse, PlainTextResponse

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
    """Render the interactive developer portal from the repository documentation."""
    project_root = Path(__file__).resolve().parents[2]
    static_root = Path(__file__).resolve().parent / "static"
    markdown = (project_root / "docs.md").read_text(encoding="utf-8")
    rendered = MarkdownIt("commonmark", {"html": False}).enable("table").render(markdown)
    styles = (static_root / "docs.css").read_text(encoding="utf-8")
    script = (static_root / "docs.js").read_text(encoding="utf-8")
    return HTMLResponse(
        f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="dark">
  <title>pg-advisor-mcp — Developer Portal</title>
  <style>{styles}</style>
</head>
<body>
  <button class="mobile-menu-toggle" type="button" aria-label="Open documentation menu" aria-expanded="false">☰</button>
  <div class="sidebar-backdrop" hidden></div>
  <aside class="sidebar" aria-label="Documentation navigation">
    <a class="brand" href="#top"><span class="brand-mark">pg</span><span>pg-advisor<span class="brand-muted">.mcp</span></span></a>
    <label class="filter-label" for="docs-filter">Quick filter</label>
    <input id="docs-filter" class="docs-filter" type="search" placeholder="Find a tool or section…" autocomplete="off">
    <nav id="docs-navigation"></nav>
    <div class="sidebar-footer">PostgreSQL · MCP · FastMCP</div>
  </aside>
  <main id="top" class="docs-main">{rendered}</main>
  <script>{script}</script>
</body>
</html>"""
    )


@mcp.custom_route("/health", methods=["GET"])
async def health_check(_: Request) -> PlainTextResponse:
    """Report that the web process is responding without connecting to PostgreSQL."""
    return PlainTextResponse("ok")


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