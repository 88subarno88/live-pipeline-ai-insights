# Live crypto market pipeline + "Ask your data"

**Business question:** Can a stakeholder get a fresh, trustworthy daily metrics
view and ask questions in plain English, without an analyst writing SQL each time?

**Answer:**
- **The daily view: yes.** A GitHub Action pulls CoinGecko market data every day,
  builds a dbt star schema in DuckDB, runs 54 data tests plus source-freshness
  checks, and opens a GitHub Issue when data is stale, a test fails, or volume
  spikes. No one has to touch it.
- **Plain-English questions: only partly.** A local 7B model reaches **70%
  execution accuracy on 40 questions, but 56% on the 25 questions held out from
  prompt tuning**. It never wrote harmful SQL in testing, and the guardrail plus
  read-only connection would stop it if it did. But too many answers are quietly
  wrong.

**Recommendation:** ship the dashboard as the source of truth. Offer "Ask your
data" as an exploration tool that **always shows its SQL**. Don't put its numbers
in reports without an analyst checking them. Next, fix time scope: half of the
model's real errors were about which days a question covers.

Live dashboard: _link added after Streamlit Cloud deploy_ ·
[Eval report](docs/eval_report.md) · [Architecture](docs/architecture.md) · [Memo](memo.md)

---

## Architecture

```mermaid
flowchart LR
    A[CoinGecko API] -->|daily Action| B[(raw parquet<br/>append-only)]
    B --> C[(DuckDB raw)]
    C -->|dbt| D[stg_] --> E[int_] --> F[dim_ / fct_ marts]
    F -->|54 tests + freshness| G[alerts -> GitHub Issue]
    F --> H[Streamlit dashboard]
    F --> I[LLM text-to-SQL<br/>guardrail + read-only] --> H
```
Full diagram and layer table: [docs/architecture.md](docs/architecture.md).

## What's in it

| Folder | What |
|---|---|
| [ingest/](ingest/) | Daily pull of the top 250 coins, global totals and category tags; one-off 180-day history backfill for the top 100. Every pull is a new parquet file with `_loaded_at` (append-only). |
| [dbt_project/](dbt_project/) | `stg_` → `int_` → `dim_coin`, `dim_date`, `fct_coin_daily`, `fct_market_daily`, `fct_volume_anomalies`. 54 tests: not_null, unique, accepted_values, relationships, custom generic tests (`unique_combination`, `non_negative`, `in_range`), and 5 business-rule tests. Source freshness on the daily tables. |
| [alerts/](alerts/) | Staleness, dbt failures/warnings and latest-day volume anomalies → `data/alerts/alerts_log.csv` and a GitHub Issue. |
| [dashboard/](dashboard/) + [streamlit_app.py](streamlit_app.py) | KPIs, trends, sector mix, top movers, coin drill-down with anomalies marked, data-quality tab, "Ask your data". |
| [ai/](ai/) | Schema prompt built from DuckDB types + dbt column docs, OpenAI-compatible LLM client (Ollama by default), sqlglot guardrail, read-only execution, eval harness. |
| [.github/workflows/](.github/workflows/) | `daily-pipeline` (scheduled) and `backfill-history` (manual). |

## Data model

- **Grain:** `fct_coin_daily` = one row per coin per UTC day, as of just after 00:00 UTC.
  On 2026-12-26: 250 coins, 18,013 coin-days, 2026-06-30 → 2026-12-26.
- **Two sources, one series:** 00:00 UTC history points (backfill) and the 01:17 UTC
  daily snapshot. A snapshot only overrides history if it was taken on time.
  A reconciliation test pairs same-time points from both endpoints: median price gap
  0.06%, max 1.5% across 99 pairs.
- **Fixed "core universe":** market-level `core_*` metrics sum the same ~100 coins
  every day, so totals don't jump when coverage changes.
- **Anomaly rule:** z-score of log volume vs the previous 28 days ≥ 3, **and** at least
  3× (or ⅓×) the median, on coins that normally trade ≥ $1M/day. z alone flagged 386
  coin-days in 6 months, mostly noise; the combined rule flags 256, clustered on real
  market-wide days (e.g. 2026-08-21 to 08-23, 2026-12-04).

## Findings worth knowing

- **CoinGecko's own total market cap is smaller than the sum of its top coins.**
  On 2026-12-26 the top 250 summed to $1.86T vs a /global total of $1.80T. The top
  100 includes about $45B of tokenized real-world assets (Figure HELOC alone is
  $31B), which the global figure appears to leave out. RWA coins are now tagged as
  their own sector, and the "core ≤ global" test excludes them.
- **A timezone bug that only shows up off CI.** `to_timestamp()::timestamp` converted
  epochs into the laptop's local time (IST, +5:30), so dates moved by a day compared
  with GitHub Actions (UTC). Fixed with `make_timestamp()`. The reconciliation test
  is what caught it.

## Run it

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m ingest.pull_daily          # needs network access to api.coingecko.com
.venv/bin/python -m ingest.load_raw
cd dbt_project && ../.venv/bin/dbt build --profiles-dir . && cd ..
.venv/bin/python -m dashboard.export_marts
.venv/bin/python -m alerts.check_alerts
.venv/bin/streamlit run streamlit_app.py
.venv/bin/pytest -q                            # 31 tests: guardrail + evaluator
```

AI layer (free, local): install [Ollama](https://ollama.com), `ollama pull qwen2.5-coder:7b`, then
```bash
.venv/bin/python -m ai.text_to_sql "Which 5 non-stablecoins had the highest 24h volume on the latest day?"
.venv/bin/python -m ai.eval.run_eval           # 40-question execution accuracy
.venv/bin/python -m ai.eval.adversarial        # harmful-prompt check
```
Any OpenAI-compatible endpoint works: set `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`.

## How the LLM is kept from writing destructive or wrong SQL

1. **Scope:** the prompt only describes the 5 mart tables; raw and staging are invisible.
2. **Guardrail** ([ai/guardrails.py](ai/guardrails.py)): sqlglot parse → exactly one `SELECT`;
   no DDL/DML/SET/ATTACH/COPY/PRAGMA anywhere in the tree; only `marts.*` tables (CTEs allowed);
   no `read_*`, `glob`, `getenv`, `duckdb_*` functions; wrapped in `LIMIT 1000`.
3. **Read-only connection** ([ai/db.py](ai/db.py)): DuckDB `read_only=True`,
   `enable_external_access=false`, `lock_configuration=true`.
4. **Wrong (not harmful) SQL** is the bigger risk: the SQL is always shown, and the eval
   measures how often it happens. See [docs/eval_report.md](docs/eval_report.md).

Data: [CoinGecko public API](https://www.coingecko.com/en/api) (free tier, no key).
