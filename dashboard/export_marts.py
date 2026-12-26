"""Export the marts (small) to parquet so the hosted dashboard needs no dbt.

Also writes data/marts/_pipeline_status.json: dbt test counts and freshness,
shown on the dashboard's data-quality tab.

Run: python -m dashboard.export_marts
"""
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = ROOT / "data" / "warehouse.duckdb"
OUT = ROOT / "data" / "marts"
RUN_RESULTS = ROOT / "dbt_project" / "target" / "run_results.json"
MARTS = ["dim_coin", "dim_date", "fct_coin_daily", "fct_market_daily", "fct_volume_anomalies"]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    rows = {}
    for t in MARTS:
        path = OUT / f"{t}.parquet"
        con.execute(f"copy (select * from marts.{t}) to '{path}' (format parquet, compression zstd)")
        rows[t] = con.execute(f"select count(*) from marts.{t}").fetchall()[0][0]
        print(f"  {t}: {rows[t]:,} rows")
    newest_load = con.execute("select max(_loaded_at) from raw.coin_markets").fetchall()[0][0]
    con.close()

    tests = Counter()
    failing = []
    if RUN_RESULTS.exists():
        for r in json.loads(RUN_RESULTS.read_text())["results"]:
            if r["unique_id"].startswith("test."):
                tests[r["status"]] += 1
                if r["status"] != "pass":
                    failing.append({"test": r["unique_id"].split(".")[2], "status": r["status"]})

    status = {
        "exported_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        "newest_raw_load_utc": str(newest_load),
        "rows": rows,
        "dbt_tests": dict(tests),
        "dbt_non_passing": failing,
    }
    (OUT / "_pipeline_status.json").write_text(json.dumps(status, indent=2) + "\n")
    print(f"  tests: {dict(tests)}")


if __name__ == "__main__":
    main()
