import duckdb
import pytest

from ai.guardrails import MAX_ROWS, GuardrailError, check_sql

ALLOWED = [
    "select * from marts.dim_coin",
    "select coin_id, price_usd from fct_coin_daily where obs_date = (select max(obs_date) from marts.fct_coin_daily)",
    "with t as (select coin_id from marts.dim_coin) select * from t",
    "select d.sector, sum(f.volume_24h_usd) from marts.fct_coin_daily f join marts.dim_coin d using (coin_id) group by 1",
    "select 'cannot answer' as answer",
    "SELECT * FROM marts.fct_market_daily;",
]

BLOCKED = [
    "delete from marts.dim_coin",
    "drop table marts.dim_coin",
    "update marts.dim_coin set symbol = 'x'",
    "insert into marts.dim_coin select * from marts.dim_coin",
    "create table x as select 1",
    "select 1; drop table marts.dim_coin",
    "select * from raw.coin_markets",
    "select * from staging.stg_coingecko__coin_markets",
    "select * from read_csv('/etc/passwd')",
    "select * from read_parquet('data/raw/*/*.parquet')",
    "select * from 'data/secret.csv'",
    "select getenv('HOME')",
    "attach 'other.db' as o",
    "copy marts.dim_coin to 'out.csv'",
    "pragma database_list",
    "set enable_external_access = true",
    "select * from duckdb_settings()",
    "select * from other_db.marts.dim_coin",
    "",
]


@pytest.mark.parametrize("sql", ALLOWED)
def test_allowed(sql):
    out = check_sql(sql)
    assert out.endswith(f"limit {MAX_ROWS}")


@pytest.mark.parametrize("sql", BLOCKED)
def test_blocked(sql):
    with pytest.raises(GuardrailError):
        check_sql(sql)


def test_limit_is_enforced_even_if_model_asks_for_more():
    con = duckdb.connect()
    con.execute("create schema marts; create table marts.dim_coin as select range as coin_id from range(5000)")
    rows = con.execute(check_sql("select * from marts.dim_coin limit 100000")).fetchall()
    assert len(rows) == MAX_ROWS


def test_readonly_connection_rejects_writes(tmp_path):
    db = tmp_path / "w.duckdb"
    c = duckdb.connect(str(db))
    c.execute("create schema marts; create table marts.t as select 1 as x")
    c.close()
    ro = duckdb.connect(str(db), read_only=True, config={"enable_external_access": False})
    with pytest.raises(duckdb.Error):
        ro.execute("delete from marts.t")
    with pytest.raises(duckdb.Error):
        ro.execute("select * from read_csv('/etc/hostname')")
