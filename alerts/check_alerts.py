"""Data-quality + anomaly alerts after each pipeline run.

Checks:
  1. Staleness: newest raw snapshot older than STALE_HOURS.
  2. dbt test failures / warnings (from dbt_project/target/run_results.json).
  3. Volume anomalies on the latest day (marts.fct_volume_anomalies).

Writes data/alerts/alerts_log.csv (append-only history) and, if anything
fired, data/alerts/latest_alert.md for the GitHub Issue body. Sets
has_alerts=true in $GITHUB_OUTPUT so the workflow knows to open an issue.

Run: python -m alerts.check_alerts
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = ROOT / "data" / "warehouse.duckdb"
RUN_RESULTS = ROOT / "dbt_project" / "target" / "run_results.json"
ALERT_DIR = ROOT / "data" / "alerts"
STALE_HOURS = 26
MAX_COIN_ALERTS = 10


def check_staleness(con) -> list[dict]:
    newest = con.execute("select max(_loaded_at) from raw.coin_markets").fetchall()[0][0]
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    age_h = (now - newest).total_seconds() / 3600
    if age_h > STALE_HOURS:
        return [{"type": "stale_data", "entity": "raw.coin_markets",
                 "detail": f"newest snapshot is {age_h:.1f}h old (limit {STALE_HOURS}h)"}]
    return []


def check_dbt_results() -> list[dict]:
    if not RUN_RESULTS.exists():
        return [{"type": "dbt", "entity": "run_results.json", "detail": "missing: did dbt build run?"}]
    results = json.loads(RUN_RESULTS.read_text())["results"]
    alerts = []
    for r in results:
        if r["status"] in ("fail", "error", "warn"):
            alerts.append({"type": f"dbt_{r['status']}",
                           "entity": r["unique_id"].split(".")[-1],
                           "detail": (r.get("message") or "")[:200]})
    return alerts


def check_anomalies(con) -> list[dict]:
    df = con.execute("""
        with latest as (select max(obs_date) as d from marts.fct_coin_daily)
        select a.entity_type, a.entity_id, coalesce(c.symbol, a.entity_id) as label,
               a.direction, a.zscore, a.ratio_to_median, a.value
        from marts.fct_volume_anomalies a
        join latest on a.obs_date = latest.d
        left join marts.dim_coin c on c.coin_id = a.entity_id
        order by a.entity_type desc, abs(a.zscore) desc
    """).df()
    alerts, n_coin = [], 0
    for r in df.itertuples():
        if r.entity_type == "coin":
            n_coin += 1
            if n_coin > MAX_COIN_ALERTS:
                break
        alerts.append({
            "type": f"volume_{r.direction}",
            "entity": f"{r.entity_type}:{r.label}",
            "detail": f"24h volume ${r.value:,.0f} = {r.ratio_to_median:.1f}x its 28-day median (z={r.zscore:+.1f})",
        })
    return alerts


def main() -> None:
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    run_date = con.execute("select max(obs_date) from marts.fct_coin_daily").fetchall()[0][0]
    alerts = check_staleness(con) + check_dbt_results() + check_anomalies(con)
    con.close()

    ALERT_DIR.mkdir(parents=True, exist_ok=True)
    log_path = ALERT_DIR / "alerts_log.csv"
    checked_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    if alerts:
        df = pd.DataFrame(alerts)
        df.insert(0, "obs_date", str(run_date))
        df.insert(0, "checked_at", checked_at)
        df.to_csv(log_path, mode="a", header=not log_path.exists(), index=False)

    print(f"{len(alerts)} alert(s) for {run_date}")
    for a in alerts:
        print(f"  [{a['type']}] {a['entity']}: {a['detail']}")

    body = ALERT_DIR / "latest_alert.md"
    if alerts:
        lines = [f"Pipeline check for **{run_date}** found {len(alerts)} alert(s).", "",
                 "| type | entity | detail |", "|---|---|---|"]
        lines += [f"| {a['type']} | {a['entity']} | {a['detail']} |" for a in alerts]
        body.write_text("\n".join(lines) + "\n")
    elif body.exists():
        body.unlink()

    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a") as fh:
            fh.write(f"has_alerts={'true' if alerts else 'false'}\n")
            fh.write(f"run_date={run_date}\n")


if __name__ == "__main__":
    main()
