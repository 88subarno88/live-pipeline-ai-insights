"""Build the schema prompt: real column types from DuckDB + meanings from dbt docs."""
from functools import lru_cache
from pathlib import Path

import yaml

from ai.db import TABLES

MARTS_YML = Path(__file__).resolve().parents[1] / "dbt_project" / "models" / "marts" / "_marts.yml"


@lru_cache(maxsize=1)
def _dbt_docs() -> dict:
    models = yaml.safe_load(MARTS_YML.read_text())["models"]
    return {
        m["name"]: {
            "description": " ".join(m.get("description", "").split()),
            "columns": {c["name"]: " ".join(c.get("description", "").split())
                        for c in m.get("columns", [])},
        }
        for m in models
    }


def build_schema_context(con) -> str:
    docs = _dbt_docs()
    blocks = []
    for t in TABLES:
        cols = con.execute(
            "select column_name, data_type from information_schema.columns "
            "where table_schema = 'marts' and table_name = ? order by ordinal_position", [t]
        ).fetchall()
        d = docs.get(t, {"description": "", "columns": {}})
        lines = [f"TABLE marts.{t}  -- {d['description']}"]
        for name, dtype in cols:
            desc = d["columns"].get(name, "")
            lines.append(f"  {name} {dtype}" + (f"  -- {desc}" if desc else ""))
        blocks.append("\n".join(lines))
    dates = con.execute("select min(obs_date), max(obs_date) from marts.fct_coin_daily").fetchall()[0]
    blocks.append(f"Data covers obs_date {dates[0]} to {dates[1]}. "
                  f"'Today' / 'latest' means obs_date = (select max(obs_date) from marts.fct_coin_daily).")
    return "\n\n".join(blocks)
