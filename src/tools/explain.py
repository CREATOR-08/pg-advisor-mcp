import json
from typing import Annotated

import sqlglot
from fastmcp import FastMCP
from mcp_types import ToolAnnotations
from pydantic import Field
from sqlglot import exp

from db.connection import get_readonly_connection


READ_ONLY_TOOL_ANNOTATIONS = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
)

_DATABASE_URL_DESCRIPTION = (
    "Optional PostgreSQL URL override. When omitted, this uses the server's "
    "DATABASE_URL, configured as the read-only demo database for the deployed service."
)

_TRUNCATE_NODE_TYPES = tuple(
    node_type
    for node_type in (getattr(exp, "Truncate", None), getattr(exp, "TruncateTable", None))
    if node_type is not None
)


def _quote_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def register_explain_tools(mcp: FastMCP):
    @mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)
    async def explain_query_plan(
        sql_query: Annotated[
            str, Field(description="One PostgreSQL SELECT statement to measure.")
        ],
        database_url: Annotated[
            str | None, Field(description=_DATABASE_URL_DESCRIPTION)
        ] = None,
    ) -> str:
        """Return the JSON execution plan for one read-only SELECT query."""
        try:
            statements = sqlglot.parse(sql_query, read="postgres")
        except Exception as e:
            return f"Error: Invalid SQL syntax: {str(e)}"

        if len(statements) != 1 or statements[0] is None:
            return "Error: Exactly one SQL query is required."

        parsed = statements[0]
        forbidden_nodes = (
            exp.Insert,
            exp.Update,
            exp.Delete,
            exp.Drop,
            exp.Alter,
            exp.Create,
            *_TRUNCATE_NODE_TYPES,
            exp.Command,
        )
        if not isinstance(parsed, exp.Select) or any(
            isinstance(node, forbidden_nodes) for node in parsed.walk()
        ):
            return "Error: Only SELECT queries are permitted for performance analysis."

        conn = await get_readonly_connection(database_url)
        try:
            async with conn.transaction():
                async with conn.cursor() as cur:
                    await cur.execute("SET LOCAL transaction_read_only = on;")
                    await cur.execute(
                        f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {sql_query}"
                    )
                    plan = (await cur.fetchone())[0]
            return json.dumps(plan, indent=2)
        except Exception as e:
            await conn.rollback()
            return f"Execution failed: {str(e)}"
        finally:
            await conn.close()

    @mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)
    async def simulate_hypothetical_index(
        sql_query: Annotated[
            str, Field(description="One PostgreSQL SELECT statement to compare.")
        ],
        index_ddl: Annotated[
            str, Field(description="One CREATE INDEX statement to test with HypoPG.")
        ],
        database_url: Annotated[
            str | None, Field(description=_DATABASE_URL_DESCRIPTION)
        ] = None,
    ) -> dict:
        """Compare query plan costs before and after a temporary HypoPG index."""
        try:
            statements = sqlglot.parse(sql_query, read="postgres")
        except Exception as e:
            return {"error": f"Invalid SQL syntax: {str(e)}"}

        if len(statements) != 1 or statements[0] is None:
            return {"error": "Exactly one SQL query is required."}

        parsed_query = statements[0]
        forbidden_nodes = (
            exp.Insert,
            exp.Update,
            exp.Delete,
            exp.Drop,
            exp.Alter,
            exp.Create,
            *_TRUNCATE_NODE_TYPES,
            exp.Command,
        )
        if not isinstance(parsed_query, exp.Select) or any(
            isinstance(node, forbidden_nodes) for node in parsed_query.walk()
        ):
            return {"error": "Only SELECT queries are permitted for performance analysis."}

        try:
            index_statements = sqlglot.parse(index_ddl, read="postgres")
        except Exception as e:
            return {"error": f"Invalid index SQL syntax: {str(e)}"}

        if (
            len(index_statements) != 1
            or index_statements[0] is None
            or not isinstance(index_statements[0], exp.Create)
            or (index_statements[0].kind or "").upper() != "INDEX"
        ):
            return {"error": "Exactly one CREATE INDEX statement is required."}

        parsed_index = index_statements[0]
        parsed_index.set("concurrently", False)
        cleaned_index_ddl = parsed_index.sql(dialect="postgres")

        conn = await get_readonly_connection(database_url)
        try:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'hypopg');"
                )
                if not (await cur.fetchone())[0]:
                    return {
                        "error": "HypoPG extension is not installed on this database.",
                        "setup_hint": (
                            "Run 'CREATE EXTENSION IF NOT EXISTS hypopg;' as a "
                            "superuser/admin on the target database."
                        ),
                    }

                try:
                    await cur.execute(f"EXPLAIN (FORMAT JSON) {sql_query}")
                    baseline_plan = (await cur.fetchone())[0]
                    baseline_root = baseline_plan[0]["Plan"]
                    baseline_total_cost = float(baseline_root["Total Cost"])
                    baseline_node_type = baseline_root["Node Type"]

                    await cur.execute(
                        "SELECT indexrelid, indexname FROM hypopg_create_index(%s);",
                        (cleaned_index_ddl,),
                    )
                    index_row = await cur.fetchone()
                    if index_row is None:
                        raise RuntimeError("HypoPG did not return the hypothetical index.")
                    hypo_index_name = str(index_row[1])

                    await cur.execute(f"EXPLAIN (FORMAT JSON) {sql_query}")
                    projected_plan = (await cur.fetchone())[0]
                    projected_root = projected_plan[0]["Plan"]
                    projected_total_cost = float(projected_root["Total Cost"])
                    projected_node_type = projected_root["Node Type"]

                    cost_reduction_pct = (
                        round(
                            (
                                (baseline_total_cost - projected_total_cost)
                                / baseline_total_cost
                            )
                            * 100,
                            2,
                        )
                        if baseline_total_cost > 0
                        else 0.0
                    )
                    index_utilized = (
                        hypo_index_name in json.dumps(projected_plan)
                        and projected_total_cost < baseline_total_cost
                    )

                    return {
                        "index_utilized": index_utilized,
                        "hypothetical_index_name": hypo_index_name,
                        "baseline_plan_root": baseline_node_type,
                        "projected_plan_root": projected_node_type,
                        "baseline_total_cost": baseline_total_cost,
                        "projected_total_cost": projected_total_cost,
                        "cost_reduction_percentage": cost_reduction_pct,
                        "verdict": (
                            "Index is expected to improve the query plan."
                            if index_utilized
                            else "Index is not expected to improve the query plan."
                        ),
                        "projected_plan": projected_plan,
                    }
                finally:
                    await cur.execute("SELECT hypopg_reset();")
        except Exception as e:
            return {"error": f"Execution failed: {str(e)}"}
        finally:
            await conn.close()

    @mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)
    async def check_migration_safety(
        ddl_statement: Annotated[
            str, Field(description="One or more PostgreSQL DDL statements to review.")
        ],
        database_url: Annotated[
            str | None,
            Field(
                description=(
                    f"{_DATABASE_URL_DESCRIPTION} This static analysis does not open "
                    "a database connection, so the value is not used."
                )
            ),
        ] = None,
    ) -> dict:
        """
        Find migration patterns that may block writes, fail, or cause downtime.
        """
        try:
            statements = sqlglot.parse(ddl_statement, read="postgres")
        except Exception as e:
            return {
                "safe_for_zero_downtime": False,
                "detected_risks": [f"Invalid SQL syntax: {str(e)}"],
                "recommendations": [],
            }

        if not any(statement is not None for statement in statements):
            return {
                "safe_for_zero_downtime": False,
                "detected_risks": ["No SQL statement provided."],
                "recommendations": [],
            }

        risks = []
        recommendations = []

        for statement in statements:
            if statement is None:
                continue

            for create in statement.find_all(exp.Create):
                if (
                    str(create.args.get("kind", "")).upper() == "INDEX"
                    and not create.args.get("concurrently")
                ):
                    risks.append("CREATE INDEX without CONCURRENTLY blocks all writes (INSERT/UPDATE/DELETE) on the table.")
                    recommendations.append("Use 'CREATE INDEX CONCURRENTLY ...' instead to avoid locking the table.")

            for alter in statement.find_all(exp.Alter):
                for action in alter.args.get("actions") or []:
                    if isinstance(action, exp.ColumnDef):
                        constraints = action.args.get("constraints") or []
                        constraint_kinds = [constraint.args.get("kind") for constraint in constraints]
                        has_not_null = any(
                            isinstance(kind, exp.NotNullColumnConstraint)
                            for kind in constraint_kinds
                        )
                        has_default = any(
                            isinstance(kind, exp.DefaultColumnConstraint)
                            for kind in constraint_kinds
                        )
                        if has_not_null and not has_default:
                            risks.append("Adding a NOT NULL column without a DEFAULT will fail on tables with existing rows.")
                            recommendations.append("Add the column as nullable first, backfill data in batches, then add NOT NULL constraint.")

                if any(
                    isinstance(node, (exp.RenameColumn, exp.AlterRename))
                    for node in alter.walk()
                ):
                    risks.append("Renaming objects immediately breaks active application queries and running microservices.")
                    recommendations.append("Use the Expand-Contract pattern (add new column, sync data, then drop old column later).")

            for drop in statement.find_all(exp.Drop):
                if str(drop.args.get("kind", "")).upper() == "TABLE":
                    risks.append("Irreversible data deletion with ACCESS EXCLUSIVE lock.")
                    recommendations.append("Confirm backup exists and consider renaming table to '_deprecated' first.")

        is_safe = len(risks) == 0
        return {
            "safe_for_zero_downtime": is_safe,
            "detected_risks": risks if risks else ["No obvious blocking anti-patterns detected."],
            "recommendations": recommendations,
        }

    @mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)
    async def find_missing_foreign_key_indexes(
        database_url: Annotated[
            str | None, Field(description=_DATABASE_URL_DESCRIPTION)
        ] = None,
    ) -> list[dict]:
        """
        List foreign-key columns without an index whose leading column matches.
        """
        conn = await get_readonly_connection(database_url)
        try:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT
                        c.conrelid::regclass AS child_table,
                        child_ns.nspname AS child_schema,
                        child_rel.relname AS child_table_name,
                        a.attname AS fk_column,
                        c.confrelid::regclass AS referenced_parent_table
                    FROM pg_constraint c
                    JOIN pg_class child_rel ON child_rel.oid = c.conrelid
                    JOIN pg_namespace child_ns ON child_ns.oid = child_rel.relnamespace
                    JOIN pg_attribute a
                      ON a.attrelid = c.conrelid
                     AND a.attnum = ANY(c.conkey)
                    WHERE c.contype = 'f'
                      AND NOT EXISTS (
                          SELECT 1
                          FROM pg_index i
                          WHERE i.indrelid = c.conrelid
                            AND i.indkey[0] = a.attnum
                      )
                    ORDER BY child_ns.nspname, child_rel.relname;
                    """
                )
                unindexed_fks = []
                for row in await cur.fetchall():
                    child = str(row[0])
                    child_schema = str(row[1])
                    child_name = str(row[2])
                    col = str(row[3])
                    parent = str(row[4])
                    index_name = _quote_identifier(f"idx_{child_name}_{col}")
                    quoted_table = (
                        f"{_quote_identifier(child_schema)}."
                        f"{_quote_identifier(child_name)}"
                    )
                    unindexed_fks.append(
                        {
                            "child_table": child,
                            "foreign_key_column": col,
                            "parent_table": parent,
                            "suggested_sql": (
                                f"CREATE INDEX CONCURRENTLY {index_name} ON "
                                f"{quoted_table} ({_quote_identifier(col)});"
                            ),
                        }
                    )
                return unindexed_fks
        finally:
            await conn.close()

    @mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)
    async def auto_recommend_indexes(
        table_name: Annotated[
            str | None,
            Field(
                description=(
                    "Optional public table name to inspect. If omitted, inspect up to "
                    "five public tables with sequential scans."
                )
            ),
        ] = None,
        database_url: Annotated[
            str | None, Field(description=_DATABASE_URL_DESCRIPTION)
        ] = None,
    ) -> list[dict]:
        """
        Summarize sequential-scan activity and suggest indexes for missing foreign-key indexes.
        """
        conn = await get_readonly_connection(database_url)
        recommendations = []
        try:
            async with conn.cursor() as cur:
                if table_name:
                    await cur.execute(
                        """
                        SELECT relname, seq_scan, seq_tup_read, idx_scan, n_live_tup
                        FROM pg_stat_user_tables
                        WHERE schemaname = 'public' AND relname = %s;
                        """,
                        (table_name,),
                    )
                else:
                    await cur.execute(
                        """
                        SELECT relname, seq_scan, seq_tup_read, idx_scan, n_live_tup
                        FROM pg_stat_user_tables
                        WHERE schemaname = 'public' AND seq_scan > 0
                        ORDER BY seq_tup_read DESC
                        LIMIT 5;
                        """
                    )

                problem_tables = await cur.fetchall()

                for t_row in problem_tables:
                    t_name, seq_scan, seq_read, idx_scan, total_rows = t_row

                    await cur.execute(
                        """
                        SELECT indexname, indexdef
                        FROM pg_indexes
                        WHERE schemaname = 'public' AND tablename = %s;
                        """,
                        (t_name,),
                    )
                    existing_indexes = [{"name": r[0], "def": r[1]} for r in await cur.fetchall()]

                    await cur.execute(
                        """
                        SELECT a.attname
                        FROM pg_constraint c
                        JOIN pg_attribute a
                          ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey)
                        WHERE c.contype = 'f'
                          AND c.conrelid = %s::regclass
                          AND NOT EXISTS (
                              SELECT 1 FROM pg_index i
                              WHERE i.indrelid = c.conrelid AND i.indkey[0] = a.attnum
                          );
                        """,
                        (f"public.{t_name}",),
                    )
                    missing_fk_cols = [r[0] for r in await cur.fetchall()]

                    recommendations.append(
                        {
                            "table": t_name,
                            "total_rows": total_rows,
                            "sequential_scans": seq_scan,
                            "rows_read_via_seq_scan": seq_read,
                            "existing_indexes": existing_indexes,
                            "unindexed_foreign_key_columns": missing_fk_cols,
                            "diagnosis": (
                                "High sequential scan activity detected."
                                if seq_scan > idx_scan
                                else "Balanced index usage."
                            ),
                            "actionable_fix": [
                                (
                                    f"CREATE INDEX CONCURRENTLY "
                                    f"{_quote_identifier(f'idx_{t_name}_{col}')} ON "
                                    f"{_quote_identifier('public')}.{_quote_identifier(t_name)} "
                                    f"({_quote_identifier(col)});"
                                )
                                for col in missing_fk_cols
                            ],
                        }
                    )

                return recommendations
        finally:
            await conn.close()

    @mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)
    async def analyze_and_rewrite_query(
        sql_query: Annotated[
            str, Field(description="A PostgreSQL query to inspect for common anti-patterns.")
        ],
        database_url: Annotated[
            str | None,
            Field(
                description=(
                    f"{_DATABASE_URL_DESCRIPTION} This static analysis does not open "
                    "a database connection, so the value is not used."
                )
            ),
        ] = None,
    ) -> dict:
        """
        Detect common SQL anti-patterns and return optimization suggestions.
        """
        issues = []
        suggestions = []

        try:
            parsed = sqlglot.parse_one(sql_query, read="postgres")
        except Exception as e:
            return {"error": f"Invalid SQL syntax: {str(e)}"}

        has_select_star = any(isinstance(expression, exp.Star) for expression in parsed.find_all(exp.Star))
        if has_select_star:
            issues.append("Query uses 'SELECT *' which fetches unnecessary columns, increasing network I/O and preventing index-only scans.")
            suggestions.append("Explicitly specify only required columns (e.g. SELECT id, title).")

        for like_node in parsed.find_all(exp.Like):
            pattern = like_node.expression.sql()
            if pattern.startswith("'%"):
                issues.append(f"Leading wildcard detected in {like_node.sql()}. Standard B-Tree indexes cannot be used.")
                suggestions.append("Use a Trigram GIN index (pg_trgm) or Full-Text Search (to_tsvector) instead.")

        for in_node in parsed.find_all(exp.In):
            if isinstance(in_node.args.get("query"), exp.Select):
                issues.append("Using 'WHERE ... IN (SELECT ...)' can cause repeated subquery evaluation on large datasets.")
                suggestions.append("Rewrite the subquery using an INNER JOIN or WHERE EXISTS.")

        return {
            "original_query": sql_query,
            "anti_patterns_found": issues if issues else ["No common anti-patterns detected."],
            "recommended_optimizations": suggestions,
            "ast_representation": parsed.sql(pretty=True),
        }

    @mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)
    async def get_database_health_metrics(
        database_url: Annotated[
            str | None, Field(description=_DATABASE_URL_DESCRIPTION)
        ] = None,
    ) -> dict:
        """
        Report active and idle connections and the user-table cache hit ratio.
        """
        conn = await get_readonly_connection(database_url)
        try:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT
                        count(*) FILTER (WHERE state = 'active') AS active_connections,
                        count(*) FILTER (WHERE state = 'idle') AS idle_connections,
                        count(*) AS total_connections
                    FROM pg_stat_activity
                    WHERE pid <> pg_backend_pid();
                    """
                )
                conn_row = await cur.fetchone()

                await cur.execute(
                    """
                    SELECT
                        ROUND(sum(heap_blks_hit) / (sum(heap_blks_hit) + sum(heap_blks_read) + 0.0001) * 100, 2) AS cache_hit_ratio
                    FROM pg_statio_user_tables;
                    """
                )
                cache_hit = (await cur.fetchone())[0]

                return {
                    "active_connections": conn_row[0],
                    "idle_connections": conn_row[1],
                    "total_connections": conn_row[2],
                    "cache_hit_ratio_percentage": float(cache_hit) if cache_hit else 100.0,
                    "status": "Healthy" if cache_hit and cache_hit > 95 else "Degraded - High disk read ratio",
                }
        finally:
            await conn.close()