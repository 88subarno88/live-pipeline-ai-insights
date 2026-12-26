"""Load every raw parquet file into the DuckDB `raw` schema.

The parquet folder is the append-only source of truth; the DuckDB file is a
rebuildable artifact, so tables are recreated from all files on every run.

Run: python -m ingest.load_raw
"""
import duckdb

from ingest.config import RAW_DIR, WAREHOUSE

TABLES = ["coin_markets", "global_market", "coin_categories", "coin_history"]


def main() -> None:
    WAREHOUSE.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(WAREHOUSE))
    con.execute("create schema if not exists raw")
    for table in TABLES:
        files = sorted((RAW_DIR / table).glob("*/*.parquet"))
        if not files:
            print(f"  raw.{table}: no files yet, skipped")
            continue
        file_list = ", ".join(f"'{f}'" for f in files)
        con.execute(f"""
            create or replace table raw.{table} as
            select * exclude (filename),
                   regexp_extract(filename, 'data/raw/.*') as _source_file
            from read_parquet([{file_list}], union_by_name = true, filename = true)
        """)
        n = con.execute(f"select count(*) from raw.{table}").fetchall()[0][0]
        print(f"  raw.{table}: {n:,} rows from {len(files)} files")
    con.close()


if __name__ == "__main__":
    main()
