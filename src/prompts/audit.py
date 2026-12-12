from typing import Annotated

from fastmcp import FastMCP
from pydantic import Field


def register_prompts(mcp):
  @mcp.prompt()
  def audit_query_performance(
      sql_query: Annotated[
          str, Field(description="PostgreSQL SELECT query to audit for performance.")
      ],
  ) -> str:
      """Guide a performance audit using query plans, schema inspection, and index testing."""
      return f"""
      Please perform a deep PostgreSQL performance audit for this query:
      ```sql
      {sql_query}
      ```
      
      Instructions:
      1. Call the 'explain_query_plan' tool with this query.
      2. Identify the tables referenced in the query and inspect each via 'postgres://schema/{{table_name}}'.
      3. Identify whether it uses Sequential Scans or expensive in-memory Sorts, then derive candidate indexes for the bottlenecks.
      4. Test every proposed CREATE INDEX statement by calling 'simulate_hypothetical_index' with this SELECT query and the candidate DDL.
      5. Recommend only indexes whose simulation returns index_utilized: true. Do not recommend candidates that are not verified as utilized.
      """
  @mcp.prompt()
  def full_database_performance_checkup() -> str:
      """Guide a full database health and index review using the available tools."""
      return """
      You are an expert PostgreSQL Database Reliability Engineer.
      Please execute a full database health and performance checkup:
      
      1. First, call 'get_database_health_metrics' to assess connection saturation and cache hit rates.
      2. Next, call 'auto_recommend_indexes' to automatically inspect sequential scans, existing indexes, and unindexed foreign keys.
      3. If any tables have sequential scans or missing indexes, inspect them via 'postgres://schema/{table_name}' to examine data types.
      4. For every candidate CREATE INDEX statement, call 'simulate_hypothetical_index' with a relevant read-only SELECT query and that candidate DDL. Only include indexes whose simulation returns index_utilized: true; if no relevant SELECT can be identified or verification fails, do not recommend that index.
      5. Provide an executive summary with:
        - System Health Grade (A/B/C/F)
        - The top 3 performance bottlenecks
        - Only verified, copy-paste ready 'CREATE INDEX CONCURRENTLY' SQL commands to resolve them.
      """