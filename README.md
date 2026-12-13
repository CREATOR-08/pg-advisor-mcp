# `pg-advisor-mcp`

> **Detailed Use Cases, Live Tool Schemas & Architecture Walkthroughs:** **[https://pg-advisor-mcp.vercel.app/docs](https://pg-advisor-mcp.vercel.app/docs)**

[![Interactive Docs](https://img.shields.io/badge/Interactive_Docs-pg--advisor--mcp.vercel.app%2Fdocs-000000?style=for-the-badge&logo=vercel)](https://pg-advisor-mcp.vercel.app/docs)
[![Video Demo](https://img.shields.io/badge/YouTube-Watch_Full_Demo-FF0000?style=for-the-badge&logo=youtube)](https://youtu.be/YOUR_VIDEO_ID)
[![FastMCP](https://img.shields.io/badge/FastMCP-Streamable_HTTP_%26_STDIO-blue?style=for-the-badge)](https://pg-advisor-mcp.vercel.app/docs)

An autonomous PostgreSQL query optimization, index recommendation, and zero-downtime migration analysis server built on the **Model Context Protocol (MCP)**.

`pg-advisor-mcp` connects AI agents (Claude Desktop, Cursor, VS Code Copilot, Claude Code, or any MCP-compatible client) directly to live PostgreSQL instances through a strictly guarded, read-only execution layer. It inspects `pg_catalog` telemetry, runs real `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` plans, verifies hypothetical indexes without writing to disk via **`HypoPG`**, rewrites anti-pattern SQL via **`SQLGlot` AST parsing**, and audits DDL migrations for table-locking hazards.

---

## Quick Start

### Option 1: Use the Deployed Remote Server (Zero Setup — Recommended)

Connect directly to the hosted Vercel endpoint without cloning the repo or installing Python locally. Every tool accepts an optional `database_url` parameter at call time (or works offline for static SQL/DDL auditing).

1. **Claude Desktop (`Settings → Plugins / Connectors → Add Custom Connector`):**
   - **Endpoint URL:** `https://pg-advisor-mcp.vercel.app/mcp`
   - **Authorization:** No sign-in required
2. **Cursor / VS Code / MCP Client Config (`mcp.json`):**

```json
{
  "mcpServers": {
    "pg-advisor-mcp": {
      "url": "https://pg-advisor-mcp.vercel.app/mcp"
    }
  }
}
```

> **Tip:** When using the remote endpoint, simply pass your PostgreSQL connection string (preferably a read-only user URI) in your prompt, or run `analyze_and_rewrite_query` and `check_migration_safety` immediately with zero database connection.

---

### Option 2: Run Locally (`STDIO` or Local `HTTP` via `uv`)

For private/VPC-restricted databases or local development:

#### 1. Clone & Install Dependencies

```bash
git clone https://github.com/CREATOR-08/pg-advisor-mcp.git
cd pg-advisor-mcp
uv sync
```

#### 2. Configure Environment

```bash
cp .env.example .env
```

```env
DATABASE_URL=postgresql://readonly_user:password@localhost:5432/your_database?sslmode=prefer
MCP_TRANSPORT=stdio
```

*(Note: Optional `CREATE EXTENSION IF NOT EXISTS hypopg;` enables live virtual index simulation; if absent, `simulate_hypothetical_index` gracefully returns a setup hint.)*

#### 3. Connect to Claude Desktop / Cursor / VS Code (`STDIO`)

```json
{
  "mcpServers": {
    "pg-advisor-mcp": {
      "command": "uv",
      "args": [
        "--directory",
        "/absolute/path/to/pg-advisor-mcp",
        "run",
        "src/query_optimiser/server.py"
      ],
      "env": {
        "DATABASE_URL": "postgresql://readonly_user:password@host:5432/dbname?sslmode=require"
      }
    }
  }
}
```

#### 4. Optional: Local HTTP Transport & MCP Inspector

```bash
# Run as local HTTP service
MCP_TRANSPORT=http MCP_HOST=127.0.0.1 MCP_PORT=8000 uv run src/query_optimiser/server.py

# Or inspect interactively
npx @modelcontextprotocol/inspector uv run src/query_optimiser/server.py
```

---

## What Each Tool, Resource & Prompt Does

For interactive examples and full input/output schemas for every capability below, visit **[https://pg-advisor-mcp.vercel.app/docs](https://pg-advisor-mcp.vercel.app/docs)**.

### 1. Seven Diagnostic & Optimization Tools

| Tool | Purpose | Safety & Internals |
| :--- | :--- | :--- |
| **`simulate_hypothetical_index`** | Tests proposed `CREATE INDEX` statements virtually using PostgreSQL's `HypoPG` extension to measure planner cost reduction before creating real indexes. | Validates `SELECT` and `CREATE INDEX` via `SQLGlot` AST; strips `CONCURRENTLY` for `hypopg_create_index`; guarantees `hypopg_reset()` cleanup in `finally`. |
| **`explain_query_plan`** | Executes `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` on slow `SELECT` queries to expose real execution latency, node types, and shared buffer hits/reads. | Enforces single-statement `SELECT` AST validation (`SQLGlot`), session-level `TRANSACTION READ ONLY`, and a `5000ms` statement timeout. |
| **`find_missing_foreign_key_indexes`** | Scans `pg_constraint`, `pg_index`, and `pg_attribute` to detect foreign key columns lacking an index where the FK is the **leading column** (`indkey[0]`). | Prevents full-table scans on parent `DELETE`/`UPDATE` cascades and child joins; generates quoted `CREATE INDEX CONCURRENTLY` DDL. |
| **`auto_recommend_indexes`** | Correlates high sequential-scan hotspots (`pg_stat_user_tables`) with column selectivity (`pg_stats`) to recommend targeted B-Tree indexes. | Filters out small tables (`< 1,000` live tuples) and low-cardinality flags (`n_distinct`), generating `CREATE INDEX CONCURRENTLY` fixes. |
| **`analyze_and_rewrite_query`** | Parses SQL into a PostgreSQL AST using `SQLGlot` to detect anti-patterns (`SELECT *`, leading-wildcard `LIKE '%...'`, and `IN (SELECT ...)`). | Pure static AST analysis—works offline without requiring a live database connection. |
| **`check_migration_safety`** | Audits DDL migration scripts (`CREATE INDEX`, `ALTER TABLE`, `DROP`, `TRUNCATE`) for `ACCESS EXCLUSIVE` or `SHARE` table locks before production deployment. | Flags missing `CONCURRENTLY` keywords, `NOT NULL` columns without defaults, and column type rewrites with zero-downtime alternatives. |
| **`get_database_health_metrics`** | Summarizes active/idle connections, buffer cache hit ratio, transaction commit/rollback rates, and dead tuple bloat across user tables. | Queries `pg_stat_database`, `pg_stat_activity`, and `pg_stat_user_tables` under a read-only transaction. |

### 2. Five Live Catalog Resources (`postgres://...`)

- `postgres://schema/tables` — Table sizes, estimated row counts (`n_live_tup`), and index footprints across user schemas.
- `postgres://tables/seq-scans` — Top tables ranked by sequential scan counts and tuples read via sequential scans.
- `postgres://indexes/unused` — Non-unique, non-primary indexes with zero scans (`idx_scan = 0`) consuming disk and write overhead.
- `postgres://queries/slow` — Top slowest queries by mean and total execution time (via `pg_stat_statements` when enabled).
- `postgres://locks/active` — Currently blocked queries, waiting lock modes, and blocking PIDs from `pg_locks` and `pg_stat_activity`.

### 3. Two Guided DBA Audit Prompts

- **`audit_query_performance`** — End-to-end workflow guiding the LLM to run `analyze_and_rewrite_query`, inspect execution plans via `explain_query_plan`, verify candidate indexes with `simulate_hypothetical_index` (`index_utilized: true` gate), and validate deployment safety via `check_migration_safety`.
- **`full_database_performance_checkup`** — Holistic database health audit combining `get_database_health_metrics`, `find_missing_foreign_key_indexes`, `auto_recommend_indexes`, and `HypoPG` index verification.

---

## Verified Benchmark Results

Validated against a **1,050,000-row** multi-table e-commerce schema (`users`, `orders`, `order_items`, `audit_logs`) on PostgreSQL 16/18:

| Optimization Scenario | Baseline Plan & Metric | Optimized Plan & Metric | Verified Gain |
| :--- | :--- | :--- | :--- |
| **Composite Filter & Join** (`orders` 300K rows) | `Parallel Seq Scan` + `Gather` (`44.65 ms`, `2,610` shared buffer hits) | `Index Scan` via `idx_orders_user_status` (`0.234 ms`, `6` buffer hits) | **99.5% faster** (~191× speedup), **99.8%** fewer buffer reads |
| **Leading-Column FK Fix** (`order_items` 500K rows, 3-table join) | Non-leading `(quantity, order_id)` index (`11.299 ms`, `11` B-Tree skip-scan probes) | Dedicated leading-column `(order_id)` index (`2.914 ms`, `1` B-Tree probe) | **74.2% faster**, **91%** fewer B-Tree index searches |
| **Zero-Write Virtual Index** (`HypoPG` on 100K-row `orders`) | `Seq Scan` (Planner Cost: `2,137.00`) | `Bitmap Heap Scan` + `Bitmap Index Scan` (Planner Cost: `1,176.87`) | **44.93% planner cost reduction** with zero disk writes |

---

## Security & Defense-in-Depth Architecture

Allowing an LLM to run `EXPLAIN ANALYZE` against a database carries real risk because PostgreSQL executes the underlying statement during `EXPLAIN ANALYZE` (meaning `EXPLAIN ANALYZE DELETE FROM users;` actually deletes rows). `pg-advisor-mcp` prevents destructive execution through four independent layers:

1. **AST Whitelisting (`SQLGlot`):** Every query passed to `explain_query_plan` or `simulate_hypothetical_index` is parsed with `sqlglot.parse(..., read="postgres")`. Multi-statement payloads and any AST containing `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `CREATE`, `TRUNCATE`, or `COMMAND` nodes are rejected before opening a socket.
2. **Session-Level Read-Only Enforcement:** Every database connection executes `SET default_transaction_read_only = ON` immediately upon connecting.
3. **Bounded Execution Timeouts:** Connections enforce `statement_timeout = 5000` (`5s`) and `lock_timeout = 2000` (`2s`) so runaway analytical queries cannot exhaust database CPU or block production traffic.
4. **Guaranteed Virtual Index Cleanup:** `simulate_hypothetical_index` wraps `hypopg_create_index` and `EXPLAIN (FORMAT JSON)` inside a `try ... finally` block that always executes `SELECT hypopg_reset();` before closing the connection.

---

## Project Structure

```text
pg-advisor-mcp/
├── pyproject.toml                  # Project metadata, dependencies, and entry points
├── .env.example                    # Environment configuration template
├── docs.md                         # Full developer guide rendered at /docs
├── vercel.json                     # Vercel serverless HTTP deployment config
└── src/
    ├── db/
    │   └── connection.py           # Async psycopg 3 connection factory with read-only & timeout guards
    ├── tools/
    │   ├── explain.py              # explain_query_plan & simulate_hypothetical_index (HypoPG + SQLGlot)
    │   ├── indexes.py              # find_missing_foreign_key_indexes & auto_recommend_indexes
    │   ├── advisor.py              # analyze_and_rewrite_query & check_migration_safety
    │   └── metrics.py              # get_database_health_metrics
    ├── resources/
    │   └── schema.py               # 5 live postgres:// catalog & lock inspection resources
    ├── prompts/
    │   └── audit.py                # 2 guided DBA audit prompts with HypoPG verification gates
    └── query_optimiser/
        ├── server.py               # FastMCP server registration & STDIO / HTTP transport entrypoint
        └── static/                 # Interactive /docs frontend assets
```

---

## Tech Stack

- **Protocol & Server Framework:** Python 3.11+, [FastMCP](https://github.com/jlowin/fastmcp)
- **Database Driver:** [psycopg 3](https://www.psycopg.org/psycopg3/) (async)
- **SQL AST Parser & Rewriter:** [SQLGlot](https://github.com/tobymao/sqlglot)
- **Virtual Index Simulation:** [HypoPG](https://github.com/HypoPG/hypopg)
- **Dependency & Environment Management:** [uv](https://docs.astral.sh/uv/)

---

For detailed use cases, endpoint testing, and full schema specifications, visit **[https://pg-advisor-mcp.vercel.app/docs](https://pg-advisor-mcp.vercel.app/docs)**.