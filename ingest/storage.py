"""Append-only raw storage: every pull is a new parquet file, never overwritten.

Layout: data/raw/<table>/load_date=YYYY-MM-DD/<HHMMSS>.parquet
Every row carries _loaded_at (UTC) so staging can pick the latest load.
"""
from datetime import datetime, timezone

import pandas as pd

from ingest.config import RAW_DIR


def write_raw(table: str, df: pd.DataFrame, loaded_at: datetime) -> str:
    if df.empty:
        raise ValueError(f"Refusing to write an empty batch for {table}")
    df = df.copy()
    df["_loaded_at"] = pd.Timestamp(loaded_at).tz_convert("UTC").tz_localize(None)
    out_dir = RAW_DIR / table / f"load_date={loaded_at:%Y-%m-%d}"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{loaded_at:%H%M%S}.parquet"
    if path.exists():
        raise FileExistsError(path)
    df.to_parquet(path, index=False)
    print(f"  wrote {len(df):>5} rows -> {path.relative_to(RAW_DIR.parent.parent)}")
    return str(path)


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)
