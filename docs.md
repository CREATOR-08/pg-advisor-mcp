# pg-advisor-mcp

An interactive guide to the PostgreSQL MCP server. Browse the live catalog,
copy example prompts, and use the benchmark and guardrail controls below.

## Getting Started

Connect to the deployed server for the fastest start: it already has a
server-side `DATABASE_URL` for the demo database. A local stdio process uses
its own environment instead.

### Claude Desktop · Remote Connector

1. Open Claude Desktop **Settings → Connectors** and add a custom remote
   connector.
2. Set its URL to:

   ```text
   https://pg-advisor-mcp.vercel.app/mcp
   ```

3. Save it, then ask Claude to list the available tools. No database URL or
   local server process is needed for the hosted demo.

### MCP Inspector

Start the Inspector:

```sh
npx @modelcontextprotocol/inspector
```

Select **Streamable HTTP** and enter
`https://pg-advisor-mcp.vercel.app/mcp`. To inspect a local stdio process from
the repository root instead:

```sh
npx @modelcontextprotocol/inspector uv run --directory . pg-advisor
```

### Local STDIO (uv)

Install dependencies and run the project's console entrypoint:

```sh
uv sync
uv run --directory . pg-advisor
```

For Claude Desktop, use a local MCP entry like this and replace the path with
your checkout's absolute Windows path:

```json
{
  "mcpServers": {
    "pg-advisor": {
      "command": "uv",
      "args": [
        "run",
        "--directory",
        "D:\\path\\to\\pg-advisor-mcp",
        "pg-advisor"
      ]
    }
  }
}
```

Local stdio mode connects using the local process's `DATABASE_URL`. Set it in
`.env` or in the process environment only when you want the local server to
query a database. Keep credentials out of this file and source control.

## Demo Database

> **Zero-setup hosted demo:** You do not need to supply your own PostgreSQL URL
> to test the deployed server. When a database-backed tool's `database_url`
> argument is omitted, the server uses `DATABASE_URL` from its environment.
> The deployed service configures that variable for its pre-seeded, read-only
> benchmark database.

The connection URL is intentionally not shown here. The repository's local
`.env.example` is only a commented placeholder; deployment credentials belong
in the server environment. A custom PostgreSQL URL can be supplied as
`database_url` to the tools that connect to a database. Resources always use
the server's configured `DATABASE_URL`.

The repository README describes a 1,050,000-row benchmark with these public
tables:

| Table | What the benchmark uses it for |
| --- | --- |
| `users` | E-commerce benchmark table; the README does not give a per-table row count |
| `orders` | Filter/join and index-plan examples |
| `order_items` | Foreign-key index example |
| `audit_logs` | E-commerce benchmark table; the README does not give a per-table row count |

The source does not create or seed those tables; tools inspect the live database.
Use `postgres://tables` and the schema resources below to confirm its current
contents before running a query. These example queries use the benchmark column
names documented with its index examples:

```sql
SELECT user_id, status
FROM orders
WHERE user_id = 42 AND status = 'pending';
```

```sql
SELECT order_id, quantity
FROM order_items
WHERE order_id = 42;
```

When testing another database, inspect `postgres://schema/{table_name}` first
and adjust the query and candidate index to its actual columns. The parameter
name in the tools is `database_url` (not `db_url`); it is optional and defaults
to the server's configured demo URL when a connection is needed.

## Tools

The seven tools below mirror the functions registered in `src/tools/explain.py`.
Parameters marked **OPTIONAL** default to `None`. For database-backed calls,
omitting `database_url` uses the server's `DATABASE_URL`. The two static SQL
analyzers accept `database_url` for schema compatibility but do not use it or
open a connection.

### `explain_query_plan`

Runs PostgreSQL `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` for one read-only
`SELECT`.

| Parameter | Type and default |
| --- | --- |
| REQUIRED · `sql_query` | `string` — one PostgreSQL `SELECT` statement |
| OPTIONAL · `database_url` | `string \| null = None` — uses server `DATABASE_URL` |

**Returns:** A JSON-formatted string with the execution plan, or an error string
for invalid SQL, multiple statements, a non-`SELECT`, or execution failure.

**Copyable prompt:**

```text
Run explain_query_plan for the benchmark query
SELECT user_id, status FROM orders WHERE user_id = 42 AND status = 'pending'.
Explain the plan, execution time, and buffer activity in plain English.
```

### `simulate_hypothetical_index`

Compares a query's planner output before and after a temporary HypoPG index.
The index is not persisted.

| Parameter | Type and default |
| --- | --- |
| REQUIRED · `sql_query` | `string` — one PostgreSQL `SELECT` statement |
| REQUIRED · `index_ddl` | `string` — exactly one `CREATE INDEX` statement |
| OPTIONAL · `database_url` | `string \| null = None` — uses server `DATABASE_URL` |

**Returns:** A dictionary with `index_utilized`, `hypothetical_index_name`,
`baseline_plan_root`, `projected_plan_root`, `baseline_total_cost`,
`projected_total_cost`, `cost_reduction_percentage`, `verdict`, and
`projected_plan`. Errors include `error`; missing HypoPG also includes
`setup_hint`.

**Copyable prompt:**

```text
Inspect the orders schema, then use simulate_hypothetical_index to test
CREATE INDEX ON orders (user_id, status) against this query:
SELECT user_id, status FROM orders WHERE user_id = 42 AND status = 'pending'.
Only recommend the index if the result says index_utilized is true.
```

### `check_migration_safety`

Reviews DDL text for migration patterns that may block writes or cause
downtime. It parses but does not execute the SQL or connect to a database.

| Parameter | Type and default |
| --- | --- |
| REQUIRED · `ddl_statement` | `string` — one or more PostgreSQL DDL statements |
| OPTIONAL · `database_url` | `string \| null = None` — accepted for compatibility; unused by this static tool |

**Returns:** A dictionary with `safe_for_zero_downtime` (boolean),
`detected_risks` (string list), and `recommendations` (string list).

**Copyable prompt:**

```text
Check this migration for write-blocking risks and suggest a safer rollout:
CREATE INDEX example_idx ON example_table (example_column);
```

### `find_missing_foreign_key_indexes`

Finds foreign-key columns without an index whose first (leading) index column
matches that foreign-key column.

| Parameter | Type and default |
| --- | --- |
| OPTIONAL · `database_url` | `string \| null = None` — uses server `DATABASE_URL` |

**Returns:** A list of dictionaries with `child_table`, `foreign_key_column`,
`parent_table`, and quoted `suggested_sql` for a concurrent index.

**Copyable prompt:**

```text
Run find_missing_foreign_key_indexes on the demo database. Explain each result
and distinguish a missing leading-column index from other index coverage.
```

### `auto_recommend_indexes`

Summarizes sequential-scan activity and returns recommendations based on
unindexed foreign-key columns.

| Parameter | Type and default |
| --- | --- |
| OPTIONAL · `table_name` | `string \| null = None` — if omitted, checks up to five public tables with sequential scans |
| OPTIONAL · `database_url` | `string \| null = None` — uses server `DATABASE_URL` |

**Returns:** A list of dictionaries with `table`, `total_rows`,
`sequential_scans`, `rows_read_via_seq_scan`, `existing_indexes`,
`unindexed_foreign_key_columns`, `diagnosis`, and `actionable_fix`.

**Copyable prompt:**

```text
Run auto_recommend_indexes without a table filter. Summarize the tables with
the largest sequential-scan reads and explain each suggested index.
```

### `analyze_and_rewrite_query`

Uses SQLGlot locally to flag `SELECT *`, leading-wildcard `LIKE`, and
`IN (SELECT ...)` patterns. It does not connect to a database.

| Parameter | Type and default |
| --- | --- |
| REQUIRED · `sql_query` | `string` — PostgreSQL query text |
| OPTIONAL · `database_url` | `string \| null = None` — accepted for compatibility; unused by this static tool |

**Returns:** A dictionary with `original_query`, `anti_patterns_found`,
`recommended_optimizations`, and pretty-printed `ast_representation`. Parse
errors return an `error` field.

**Copyable prompt:**

```text
Analyze this query with analyze_and_rewrite_query and explain each finding:
SELECT * FROM orders WHERE status LIKE '%pending%';
```

### `get_database_health_metrics`

Reports active/idle connection counts and the cache hit ratio across user
tables.

| Parameter | Type and default |
| --- | --- |
| OPTIONAL · `database_url` | `string \| null = None` — uses server `DATABASE_URL` |

**Returns:** A dictionary with `active_connections`, `idle_connections`,
`total_connections`, `cache_hit_ratio_percentage`, and `status`.

**Copyable prompt:**

```text
Run get_database_health_metrics and explain whether the connection counts and
cache hit ratio look healthy.
```

## Resources

Resources take no database URL argument; they use the server's configured
`DATABASE_URL`. Three are fixed URIs and two are templates.

### `postgres://tables`

Lists table names in the `public` schema, alphabetically. No arguments.

### `postgres://schema/{table_name}`

Returns a table name, its columns (name, type, nullability, default), and its
primary-key and foreign-key columns.

**Argument:** `table_name` — required table name in the `public` schema.

### `postgres://indexes/{table_name}`

Returns index names and PostgreSQL definitions for a table.

**Argument:** `table_name` — required table name in the `public` schema.

### `postgres://tables/seq-scans`

Returns up to ten public tables with sequential scans, ordered by tuples read.
Includes sequential scan count, tuples read, index scan count, and estimated
live rows. No arguments.

### `postgres://locks/active`

Returns up to ten currently held locks in the `AccessExclusiveLock`,
`ExclusiveLock`, or `RowExclusiveLock` modes, with process, user, table, query,
state, and duration details. No arguments.

## Prompts

### `audit_query_performance`

**Argument:** `sql_query` — required PostgreSQL query string.

Guides Claude through `explain_query_plan`, table-schema inspection, candidate
index simulation, and recommending only simulated indexes reported as used.

### `full_database_performance_checkup`

**Arguments:** None.

Guides an end-to-end health review using the health, index recommendation,
schema, and hypothetical-index tools. It asks for only verified index
recommendations.

## Safety Guardrails

### Performance & HypoPG Benchmarks

The figures below are the benchmark results recorded in the repository README.
They are examples, not live performance promises; actual results depend on the
database, its statistics, and its load.

[benchmark-comparison]

The README's composite-filter benchmark uses `orders` with
`idx_orders_user_status`. Its foreign-key example compares a non-leading
`(quantity, order_id)` index with a leading `(order_id)` index. Query text is
provided above so you can try the related tools against the configured demo.

### Query Guardrail Simulator

The server-side validation path is described below. Use this small client-side
preview to see the idea; it does not send SQL to PostgreSQL and is not the
server's SQL parser.

[guardrail-simulator]

### What the server enforces

- **SQLGlot AST checks:** `explain_query_plan` and
  `simulate_hypothetical_index` require exactly one PostgreSQL `SELECT` and
  reject AST nodes for `INSERT`, `UPDATE`, `DELETE`, `CREATE`, `DROP`, `ALTER`,
  `TRUNCATE`, or `COMMAND`. The hypothetical-index tool separately accepts
  exactly one `CREATE INDEX` statement.
- **Read-only transaction:** Database connections set session transaction
  characteristics to `TRANSACTION READ ONLY`. `explain_query_plan` also sets
  `transaction_read_only` locally for its execution transaction. A read-only
  database account is still recommended.
- **5,000 ms statement timeout:** Connections set
  `statement_timeout = 5000`. This is a per-statement limit, not a total
  request deadline.
- **HypoPG cleanup:** A hypothetical index is reset with `hypopg_reset()` in a
  `finally` block; it is not a real index on disk.
- **Tool annotations are hints:** MCP clients are told the seven tools are
  read-only, but annotations do not enforce safety. SQL checks and PostgreSQL
  session settings are the actual safeguards.

`check_migration_safety` analyzes DDL without applying it. Review all generated
SQL recommendations before using them in a real migration.
