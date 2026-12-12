# pg-advisor-mcp Developer Guide

`pg-advisor-mcp` is an MCP server for PostgreSQL query and schema diagnostics. It
offers seven tools, five database resources, and two guided prompts. Database
tools inspect a configured PostgreSQL database; the static SQL tools work
without opening a database connection.

## Quickstart and the demo database

### Try the deployed demo without a database URL

Connect an MCP client to the deployed Streamable HTTP endpoint:

```text
https://pg-advisor-mcp.vercel.app/mcp
```

The deployed server has its own `DATABASE_URL` environment variable for the
read-only demo database. For database-backed tools, omit `database_url` and the
server uses that configured URL. You do not need to provide your own PostgreSQL
URL to try the deployed demo.

The deployment is provisioned with the roughly 1-million-row benchmark database.
The source code does not create or hard-code its tables: it discovers the live
public schema. Use `postgres://tables` to see the available tables, then
`postgres://schema/{table_name}` and `postgres://indexes/{table_name}` for their
columns, keys, and indexes. This keeps the documentation useful if the demo
schema changes.

The connection string is intentionally not printed here. Keep the username,
password, host-specific parameters, and SSL options in the server's environment,
not in this file or in source control. The local `.env.example` is only a
commented placeholder; it does not contain a usable URL.

### Run the server locally with stdio

1. Install the project:

   ```sh
   uv sync
   ```

2. Set `DATABASE_URL` in a local `.env` file (or in the environment where the
   server process starts) if you want database-backed tools to work locally:

   ```dotenv
   DATABASE_URL=postgresql://<user>:<password>@<host>:5432/<database>?sslmode=require
   ```

   Use a database account with read-only privileges as an additional safeguard.
   Do not commit `.env`.

3. Start the server in stdio mode:

   ```sh
   uv run --directory . pg-advisor
   ```

When neither `PORT` nor `--remote` is set, the entrypoint uses stdio. A local
process uses its own `DATABASE_URL`; it does not automatically inherit the
deployed Vercel environment variable.

Database-backed tools also accept an optional `database_url` parameter to use a
different PostgreSQL database for one call. The actual parameter name is
`database_url` (not `db_url`). When omitted, it uses the server's
`DATABASE_URL`. `check_migration_safety` and `analyze_and_rewrite_query` are
static SQL analysis tools; they accept the compatibility parameter but do not
open a connection or use its value. Resources always use the server's configured
`DATABASE_URL`.

## Connect with Claude Desktop or MCP Inspector

### Claude Desktop: deployed remote connector

1. Open Claude Desktop settings and go to **Connectors**.
2. Add a custom remote connector.
3. Enter:

   ```text
   https://pg-advisor-mcp.vercel.app/mcp
   ```

4. Save the connector. No local process or database URL is needed to use the
   deployed demo.

### Claude Desktop: local stdio process

For a local checkout, add an MCP server entry. Replace the directory with the
absolute path to your checkout. Set `DATABASE_URL` in this process only if the
local server should connect to a database:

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

If needed, add an `"env"` object containing `"DATABASE_URL"` to that entry.
Treat its value as a secret.

### MCP Inspector

To inspect the deployed server, start Inspector:

```sh
npx @modelcontextprotocol/inspector
```

Choose **Streamable HTTP** and enter
`https://pg-advisor-mcp.vercel.app/mcp`.

To inspect a local stdio server from the repository root:

```sh
npx @modelcontextprotocol/inspector uv run --directory . pg-advisor
```

## Tools reference

For each tool, `database_url` is an optional string override with a default of
`None`. If the tool opens a database connection and the parameter is omitted,
the server uses its configured `DATABASE_URL` (the deployed read-only demo
database on the hosted service).

### `explain_query_plan`

Runs PostgreSQL `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` for exactly one
read-only `SELECT`.

| Parameter | Required | Type and default |
| --- | --- | --- |
| `sql_query` | Yes | `string`; one PostgreSQL `SELECT` statement |
| `database_url` | No | `string \| null`; default `None`, uses server `DATABASE_URL` |

**Returns:** A JSON-formatted string containing the execution plan, or an error
string if the SQL is invalid, is not a single `SELECT`, or execution fails.

**Try:** “Run `explain_query_plan` for `SELECT 1` against the demo database and
explain the plan in plain English.”

### `simulate_hypothetical_index`

Compares query plan costs before and after a hypothetical index using HypoPG.
It does not create a persistent index.

| Parameter | Required | Type and default |
| --- | --- | --- |
| `sql_query` | Yes | `string`; one PostgreSQL `SELECT` statement |
| `index_ddl` | Yes | `string`; exactly one `CREATE INDEX` statement |
| `database_url` | No | `string \| null`; default `None`, uses server `DATABASE_URL` |

**Returns:** A dictionary with `index_utilized`, the hypothetical index name,
baseline and projected plan roots and costs, `cost_reduction_percentage`,
`verdict`, and the projected JSON plan. Errors use an `error` field. If HypoPG
is missing, the result also includes a `setup_hint`.

**Try:** “Inspect the demo schema, choose a real table and a read-only query that
could benefit from an index, then test one candidate with
`simulate_hypothetical_index`. Explain the baseline and projected costs.”

### `check_migration_safety`

Checks migration SQL for patterns that can block writes, fail on existing data,
or create deployment risk. It parses SQL but does not execute it or connect to a
database.

| Parameter | Required | Type and default |
| --- | --- | --- |
| `ddl_statement` | Yes | `string`; one or more PostgreSQL DDL statements |
| `database_url` | No | `string \| null`; default `None`; accepted for compatibility but unused by this static tool |

**Returns:** A dictionary containing `safe_for_zero_downtime` (boolean),
`detected_risks` (list of strings), and `recommendations` (list of strings).

**Try:** “Check this migration for downtime risks and suggest a safer rollout:
`CREATE INDEX example_idx ON example_table (example_column);`”

### `find_missing_foreign_key_indexes`

Finds foreign-key columns without an index whose first (leading) index column
matches the foreign-key column.

| Parameter | Required | Type and default |
| --- | --- | --- |
| `database_url` | No | `string \| null`; default `None`, uses server `DATABASE_URL` |

**Returns:** A list of dictionaries with `child_table`, `foreign_key_column`,
`parent_table`, and quoted `suggested_sql` for a concurrent index.

**Try:** “Run `find_missing_foreign_key_indexes` on the demo database and explain
which suggested indexes address the missing leading-column indexes.”

### `auto_recommend_indexes`

Summarizes sequential-scan activity and returns index suggestions for public
tables. If no table is supplied, it checks up to five tables with sequential
scans, ordered by tuples read.

| Parameter | Required | Type and default |
| --- | --- | --- |
| `table_name` | No | `string \| null`; default `None`, scans up to five matching public tables |
| `database_url` | No | `string \| null`; default `None`, uses server `DATABASE_URL` |

**Returns:** A list of dictionaries containing the table name, approximate live
row count, scan counts, existing index definitions, unindexed foreign-key
columns, a diagnosis, and `actionable_fix` SQL suggestions.

**Try:** “Run `auto_recommend_indexes` against the demo database without a table
filter. Summarize the tables with the most sequential-scan reads.”

### `analyze_and_rewrite_query`

Parses SQL locally and flags common patterns: `SELECT *`, a leading wildcard in
`LIKE`, and `IN (SELECT ...)`. It does not connect to a database.

| Parameter | Required | Type and default |
| --- | --- | --- |
| `sql_query` | Yes | `string`; PostgreSQL query text |
| `database_url` | No | `string \| null`; default `None`; accepted for compatibility but unused by this static tool |

**Returns:** A dictionary containing `original_query`, `anti_patterns_found`,
`recommended_optimizations`, and a pretty-printed `ast_representation`. Parse
errors return an `error` field.

**Try:** “Analyze this query with `analyze_and_rewrite_query` and suggest
improvements: `SELECT * FROM example_table WHERE name LIKE '%term%';`”

### `get_database_health_metrics`

Reports database connection counts and the cache hit ratio across user tables.

| Parameter | Required | Type and default |
| --- | --- | --- |
| `database_url` | No | `string \| null`; default `None`, uses server `DATABASE_URL` |

**Returns:** A dictionary containing `active_connections`, `idle_connections`,
`total_connections`, `cache_hit_ratio_percentage`, and a `status` string.

**Try:** “Run `get_database_health_metrics` on the demo database and explain what
the connection counts and cache hit ratio suggest.”

## Resources

Resources are read-only database views. They take no connection argument and
always use the server's configured `DATABASE_URL`.

| URI | Arguments | Data provided |
| --- | --- | --- |
| `postgres://tables` | None | Alphabetical list of table names in the `public` schema |
| `postgres://schema/{table_name}` | `table_name`: public table name | Column names, types, nullability, defaults, and primary/foreign-key columns |
| `postgres://indexes/{table_name}` | `table_name`: public table name | Index names and PostgreSQL index definitions |
| `postgres://tables/seq-scans` | None | Up to ten public tables with sequential scans, ordered by tuples read; includes scan counts and estimated live rows |
| `postgres://locks/active` | None | Up to ten current locks in selected lock modes, with process, table, query, state, and duration details |

## Prompts

Prompts are reusable workflows available to the MCP client. They do not accept a
database URL; any tools they call use the server's configured `DATABASE_URL`.

| Prompt | Arguments | Workflow |
| --- | --- | --- |
| `audit_query_performance` | `sql_query`: PostgreSQL query to review | Requests an execution plan, schema inspection, candidate index testing with HypoPG, and recommendations only for indexes the simulation reports as used |
| `full_database_performance_checkup` | None | Requests health metrics, index recommendations, schema checks, and HypoPG verification before suggesting indexes |

## Safety guardrails

- **SQLGlot AST checks:** `explain_query_plan` and
  `simulate_hypothetical_index` parse the query as PostgreSQL SQL. They require
  one `SELECT` and reject ASTs containing write or schema-changing operations
  such as `INSERT`, `UPDATE`, `DELETE`, `CREATE`, `DROP`, `ALTER`, `TRUNCATE`,
  or `COMMAND`. The hypothetical-index tool separately accepts only one
  `CREATE INDEX` statement for HypoPG.
- **Read-only transactions:** Every database connection sets session
  characteristics to `TRANSACTION READ ONLY`. `explain_query_plan` also sets
  `transaction_read_only` locally for its execution transaction. The database
  account should still have read-only privileges.
- **Five-second statement timeout:** Connections set PostgreSQL
  `statement_timeout` to `5000` milliseconds. This limits how long an individual
  database statement can run; it is not a total tool-call timeout.
- **HypoPG cleanup:** The hypothetical index is reset with `hypopg_reset()` in a
  `finally` block and is not stored as a real index.
- **Client hints are not enforcement:** MCP read-only annotations describe the
  tools to clients. The SQL checks and PostgreSQL session settings provide the
  actual safeguards.

`check_migration_safety` only analyzes DDL text; it does not apply migrations.
Generated SQL suggestions are recommendations and should be reviewed before use.
