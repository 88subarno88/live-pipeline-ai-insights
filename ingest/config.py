"""Paths and settings shared by the ingestion scripts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
WAREHOUSE = ROOT / "data" / "warehouse.duckdb"

API_BASE = "https://api.coingecko.com/api/v3"
VS_CURRENCY = "usd"

# Daily snapshot: top N coins by market cap (one page of 250).
TOP_N = 250

# Category membership is used to tag coins (stablecoin, L1, meme, ...).
# Order = priority when a coin belongs to more than one tracked category.
CATEGORIES = [
    "stablecoins",
    "real-world-assets-rwa",
    "meme-token",
    "artificial-intelligence",
    "decentralized-finance-defi",
    "layer-1",
]

# One-off history backfill so trends and anomaly baselines exist from day one.
BACKFILL_TOP_N = 100
BACKFILL_DAYS = 180

# Public API allows a handful of calls per minute: stay well under it.
SECONDS_BETWEEN_CALLS = 7
