"""One-off backfill: daily price / market cap / volume history for the top coins.

Gives trends and anomaly baselines from day one instead of waiting weeks of
daily snapshots. Coins are taken from the latest raw market snapshot, so run
pull_daily first.

Run: python -m ingest.backfill_history [--top 100] [--days 180]
"""
import argparse

import duckdb
import pandas as pd

from ingest import coingecko
from ingest.config import BACKFILL_DAYS, BACKFILL_TOP_N, RAW_DIR, VS_CURRENCY
from ingest.storage import utc_now, write_raw


def top_coin_ids(n: int) -> list[str]:
    glob = str(RAW_DIR / "coin_markets" / "*" / "*.parquet")
    rows = duckdb.sql(f"""
        with latest as (select max(_loaded_at) as t from read_parquet('{glob}'))
        select id from read_parquet('{glob}'), latest
        where _loaded_at = latest.t
        order by market_cap_rank nulls last
        limit {n}
    """).fetchall()
    if not rows:
        raise SystemExit("No raw coin_markets snapshot found: run ingest.pull_daily first")
    return [r[0] for r in rows]


def fetch_history(coin_id: str, days: int) -> pd.DataFrame:
    data = coingecko.get(
        f"/coins/{coin_id}/market_chart",
        {"vs_currency": VS_CURRENCY, "days": days, "interval": "daily"},
    )
    prices = pd.DataFrame(data["prices"], columns=["ts_ms", "price"])
    caps = pd.DataFrame(data["market_caps"], columns=["ts_ms", "market_cap"])
    vols = pd.DataFrame(data["total_volumes"], columns=["ts_ms", "total_volume"])
    df = prices.merge(caps, on="ts_ms", how="outer").merge(vols, on="ts_ms", how="outer")
    df.insert(0, "coin_id", pd.Series([coin_id] * len(df), dtype="string"))
    df["ts_ms"] = df["ts_ms"].astype("int64")
    for col in ["price", "market_cap", "total_volume"]:
        df[col] = df[col].astype("float64")
    return df


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=BACKFILL_TOP_N)
    ap.add_argument("--days", type=int, default=BACKFILL_DAYS)
    args = ap.parse_args()

    loaded_at = utc_now()
    ids = top_coin_ids(args.top)
    print(f"Backfilling {len(ids)} coins x {args.days} days")
    frames, failed = [], []
    for i, coin_id in enumerate(ids, 1):
        try:
            frames.append(fetch_history(coin_id, args.days))
            print(f"  [{i}/{len(ids)}] {coin_id}")
        except Exception as exc:  # keep going: one delisted coin shouldn't kill the run
            failed.append(coin_id)
            print(f"  [{i}/{len(ids)}] {coin_id} FAILED: {exc}")
    write_raw("coin_history", pd.concat(frames, ignore_index=True), loaded_at)
    if failed:
        print(f"Failed coins ({len(failed)}): {', '.join(failed)}")


if __name__ == "__main__":
    main()
