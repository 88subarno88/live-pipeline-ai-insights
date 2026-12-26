# Architecture

```mermaid
flowchart LR
    subgraph GA["GitHub Actions (daily 01:17 UTC)"]
        A[CoinGecko public API<br/>/coins/markets top 250<br/>/global<br/>category lists] -->|ingest/pull_daily.py| B[(data/raw/*.parquet<br/>append-only, _loaded_at)]
        H[One-off backfill<br/>180 days x top 100] -->|ingest/backfill_history.py| B
        B -->|ingest/load_raw.py| C[(DuckDB raw schema)]
        C -->|dbt build| D[staging<br/>stg_coingecko__*<br/>dedupe, rename, UTC dates]
        D --> E[intermediate<br/>int_coin_daily__unioned<br/>snapshot + history]
        E --> F[marts: star schema<br/>dim_coin, dim_date<br/>fct_coin_daily, fct_market_daily<br/>fct_volume_anomalies]
        F -->|54 dbt tests + freshness| G{alerts/check_alerts.py}
        G -->|stale data / failed test / volume spike| I[GitHub Issue<br/>label data-alert]
        F -->|dashboard/export_marts.py| J[(data/marts/*.parquet)]
    end
    J --> K[Streamlit dashboard<br/>KPIs, trends, drill-down,<br/>anomalies, data quality]
    J --> L[AI layer: question -> SQL]
    L --> M[sqlglot guardrail<br/>1 SELECT, marts only,<br/>no file/URL funcs, LIMIT]
    M --> N[DuckDB read-only<br/>external access off]
    N --> K
    O[Local LLM<br/>Ollama qwen2.5-coder:7b] <--> L
```

| Layer | Where | Materialized | Why |
|---|---|---|---|
| raw | `data/raw/<table>/load_date=YYYY-MM-DD/HHMMSS.parquet` | files, append-only | Never overwritten: any bad day can be replayed; full audit trail |
| raw schema | DuckDB `raw.*` | table, rebuilt every run | The DuckDB file is a disposable artifact; parquet is the source of truth |
| staging | `staging.stg_*` | view | One-to-one with sources: rename, type, dedupe (latest load per day) |
| intermediate | `intermediate.int_*` | view | Business rule for stitching two sources into one daily series |
| marts | `marts.*` | table | What the dashboard and the LLM see. The LLM can read nothing else |
