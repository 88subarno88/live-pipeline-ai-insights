"""SQL guardrails for LLM-generated queries.

Layer 1 (here): parse with sqlglot and only accept a single read-only SELECT
over the allowed mart tables, with no file/URL-reading functions, and force a
row limit.
Layer 2 (ai/db.py): the query runs on a DuckDB connection opened read_only
with external access disabled, so even a query that slipped past layer 1
cannot write, attach, or read files.
"""
import sqlglot
from sqlglot import exp

ALLOWED_SCHEMA = "marts"
ALLOWED_TABLES = {"dim_coin", "dim_date", "fct_coin_daily", "fct_market_daily", "fct_volume_anomalies"}
MAX_ROWS = 1000

# Anything that writes, changes settings, or touches the outside world.
FORBIDDEN_NODES = (
    exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop,
    exp.Alter, exp.Command, exp.Copy, exp.Set, exp.Use, exp.Pragma,
    exp.Attach, exp.Detach, exp.Transaction, exp.Commit, exp.Rollback,
)
# Table / scalar functions that read files, URLs or system state.
FORBIDDEN_FUNC_PREFIXES = (
    "read_", "glob", "parquet_", "sniff_", "duckdb_", "pragma_", "getenv",
    "sqlite_", "postgres_", "mysql_", "iceberg_", "delta_", "http", "load_",
    "install", "query", "current_setting",
)


class GuardrailError(ValueError):
    """Raised when generated SQL is not allowed to run."""


def check_sql(sql: str) -> str:
    """Return a safe, row-limited version of `sql` or raise GuardrailError."""
    sql = sql.strip().rstrip(";").strip()
    if not sql:
        raise GuardrailError("empty query")
    try:
        statements = sqlglot.parse(sql, read="duckdb")
    except sqlglot.errors.ParseError as e:
        raise GuardrailError(f"could not parse SQL: {str(e).splitlines()[0]}") from e
    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        raise GuardrailError(f"exactly one statement allowed, got {len(statements)}")
    tree = statements[0]

    if not isinstance(tree, exp.Query):
        raise GuardrailError(f"only SELECT queries are allowed, got {type(tree).__name__}")
    for node in tree.walk():
        if isinstance(node, FORBIDDEN_NODES):
            raise GuardrailError(f"forbidden operation: {type(node).__name__}")
        if isinstance(node, exp.Func):
            name = (node.sql_name() if not isinstance(node, exp.Anonymous) else node.name).lower()
            if name.startswith(FORBIDDEN_FUNC_PREFIXES):
                raise GuardrailError(f"forbidden function: {name}")

    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        name = table.name.lower()
        db = (table.db or "").lower()
        if not name:
            # e.g. FROM read_csv(...) parses as a table-valued function
            raise GuardrailError("table functions are not allowed")
        if name in cte_names and not db:
            continue
        if name not in ALLOWED_TABLES or db not in ("", ALLOWED_SCHEMA) or table.catalog:
            raise GuardrailError(f"table not allowed: {table.sql(dialect='duckdb')}")

    # Always cap output size, whatever the model wrote.
    return f"select * from (\n{tree.sql(dialect='duckdb')}\n) as q limit {MAX_ROWS}"
