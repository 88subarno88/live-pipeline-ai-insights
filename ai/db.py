"""Read-only database access for the AI layer.

Locally: the dbt-built DuckDB file, opened read_only.
Hosted dashboard: no DuckDB file, so the exported mart parquet files are
loaded into an in-memory database under the same `marts.` names.
Either way external access is switched off and the config is locked, so
queries cannot read files, call URLs or turn the setting back on.
"""
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = ROOT / "data" / "warehouse.duckdb"
MARTS_DIR = ROOT / "data" / "marts"
TABLES = ["dim_coin", "dim_date", "fct_coin_daily", "fct_market_daily", "fct_volume_anomalies"]


def connect_readonly() -> duckdb.DuckDBPyConnection:
    if WAREHOUSE.exists():
        con = duckdb.connect(str(WAREHOUSE), read_only=True,
                             config={"enable_external_access": False})
    else:
        con = duckdb.connect(":memory:")
        con.execute("create schema marts")
        for t in TABLES:
            con.execute(f"create table marts.{t} as select * from read_parquet('{MARTS_DIR / f'{t}.parquet'}')")
        con.execute("set enable_external_access = false")
    con.execute("set search_path = 'marts'")
    con.execute("set lock_configuration = true")
    return con
