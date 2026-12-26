"""Daily pull: market snapshot (top 250), global totals, category membership.

Run: python -m ingest.pull_daily
"""
import pandas as pd

from ingest import coingecko
from ingest.config import CATEGORIES, TOP_N, VS_CURRENCY
from ingest.storage import utc_now, write_raw

MARKET_NUMERIC = [
    "current_price", "market_cap", "market_cap_rank", "fully_diluted_valuation",
    "total_volume", "high_24h", "low_24h", "price_change_24h",
    "price_change_percentage_24h", "market_cap_change_24h",
    "market_cap_change_percentage_24h", "circulating_supply", "total_supply",
    "max_supply", "ath", "ath_change_percentage", "atl", "atl_change_percentage",
]
MARKET_TEXT = ["id", "symbol", "name", "ath_date", "atl_date", "last_updated"]


def _typed_markets(rows: list[dict]) -> pd.DataFrame:
    # Fix the schema so every daily file has identical column types,
    # even on a day when a field is missing or all-null.
    df = pd.DataFrame(rows).reindex(columns=MARKET_TEXT + MARKET_NUMERIC)
    for col in MARKET_NUMERIC:
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("float64")
    for col in MARKET_TEXT:
        df[col] = df[col].astype("string")
    return df


def pull_markets(loaded_at) -> None:
    rows = coingecko.get(
        "/coins/markets",
        {"vs_currency": VS_CURRENCY, "order": "market_cap_desc",
         "per_page": TOP_N, "page": 1, "sparkline": "false"},
    )
    write_raw("coin_markets", _typed_markets(rows), loaded_at)


def pull_global(loaded_at) -> None:
    g = coingecko.get("/global")["data"]
    df = pd.DataFrame([{
        "active_cryptocurrencies": float(g.get("active_cryptocurrencies") or 0),
        "markets": float(g.get("markets") or 0),
        "total_market_cap_usd": float(g["total_market_cap"]["usd"]),
        "total_volume_usd": float(g["total_volume"]["usd"]),
        "btc_dominance_pct": float(g["market_cap_percentage"].get("btc", 0)),
        "eth_dominance_pct": float(g["market_cap_percentage"].get("eth", 0)),
        "market_cap_change_percentage_24h_usd":
            float(g.get("market_cap_change_percentage_24h_usd") or 0),
        "updated_at": int(g.get("updated_at") or 0),
    }])
    write_raw("global_market", df, loaded_at)


def pull_categories(loaded_at) -> None:
    frames = []
    for cat in CATEGORIES:
        try:
            rows = coingecko.get(
                "/coins/markets",
                {"vs_currency": VS_CURRENCY, "category": cat, "order": "market_cap_desc",
                 "per_page": 250, "page": 1, "sparkline": "false"},
            )
        except Exception as exc:
            # Tags are nice-to-have: a renamed category must not stop the
            # daily load. The missing tag shows up as sector = 'other'.
            print(f"  category {cat}: FAILED ({exc}), skipped")
            continue
        frames.append(pd.DataFrame({
            "category_id": pd.Series([cat] * len(rows), dtype="string"),
            "coin_id": pd.Series([r["id"] for r in rows], dtype="string"),
        }))
        print(f"  category {cat}: {len(rows)} coins")
    write_raw("coin_categories", pd.concat(frames, ignore_index=True), loaded_at)


def main() -> None:
    loaded_at = utc_now()
    print(f"Daily pull at {loaded_at.isoformat()}")
    pull_markets(loaded_at)
    pull_global(loaded_at)
    pull_categories(loaded_at)


if __name__ == "__main__":
    main()
