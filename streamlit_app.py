"""Crypto market daily pipeline: dashboard + "Ask your data".

Reads the mart parquet files the daily GitHub Action exports (data/marts/),
so the hosted app needs no dbt or warehouse.
"""
import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).parent
MARTS = ROOT / "data" / "marts"
EVAL_DIR = ROOT / "ai" / "eval" / "results"

st.set_page_config(page_title="Crypto market pipeline", layout="wide")


@st.cache_data(ttl=3600)
def load():
    t = {n: pd.read_parquet(MARTS / f"{n}.parquet")
         for n in ["dim_coin", "fct_coin_daily", "fct_market_daily", "fct_volume_anomalies"]}
    for n in ["fct_coin_daily", "fct_market_daily", "fct_volume_anomalies"]:
        t[n]["obs_date"] = pd.to_datetime(t[n]["obs_date"])
    status = json.loads((MARTS / "_pipeline_status.json").read_text())
    return t, status


def usd(x: float) -> str:
    if pd.isna(x):
        return "n/a"
    for unit, div in (("T", 1e12), ("B", 1e9), ("M", 1e6)):
        if abs(x) >= div:
            return f"${x / div:,.2f}{unit}"
    return f"${x:,.0f}"


t, status = load()
coins, daily, market, anom = t["dim_coin"], t["fct_coin_daily"], t["fct_market_daily"], t["fct_volume_anomalies"]
latest = daily["obs_date"].max()
m = market.sort_values("obs_date")
m_latest = m[m.obs_date == latest].iloc[0]
m_prev = m[m.obs_date < latest].iloc[-1] if (m.obs_date < latest).any() else m_latest

st.title("Crypto market: daily pipeline")
st.caption(
    f"Latest data: **{latest:%Y-%m-%d}** (UTC) · newest raw load {status['newest_raw_load_utc']} UTC · "
    f"source CoinGecko public API · refreshed daily by GitHub Actions → DuckDB → dbt"
)

tab_overview, tab_coins, tab_anom, tab_dq, tab_ask = st.tabs(
    ["Overview", "Coins", "Volume anomalies", "Data quality", "Ask your data"])

# ---------------------------------------------------------------- overview
with tab_overview:
    c1, c2, c3, c4 = st.columns(4)
    g_now, g_prev = m_latest.global_market_cap_usd, m_prev.global_market_cap_usd
    c1.metric("Total market cap", usd(g_now),
              f"{g_now / g_prev - 1:+.2%}" if pd.notna(g_prev) and g_prev else None)
    v_now, v_prev = m_latest.global_volume_24h_usd, m_prev.global_volume_24h_usd
    c2.metric("24h volume", usd(v_now),
              f"{v_now / v_prev - 1:+.2%}" if pd.notna(v_prev) and v_prev else None)
    c3.metric("BTC dominance", f"{m_latest.btc_dominance_pct:.1f}%" if pd.notna(m_latest.btc_dominance_pct) else "n/a")
    c4.metric("Core coins up on the day", f"{m_latest.pct_gainers:.0%}" if pd.notna(m_latest.pct_gainers) else "n/a",
              help="Share of the fixed top-100 'core' coins with a positive 1-day return")

    mc = m[m.is_complete_day]
    left, right = st.columns(2)
    fig = px.line(mc, x="obs_date", y="core_market_cap_usd", title="Core top-100 market cap (USD)")
    fig.update_layout(xaxis_title=None, yaxis_title=None)
    left.plotly_chart(fig, width="stretch")
    fig = px.bar(mc, x="obs_date", y="core_volume_24h_usd", title="Core top-100 24h volume (USD)")
    fig.update_layout(xaxis_title=None, yaxis_title=None)
    right.plotly_chart(fig, width="stretch")

    left, right = st.columns(2)
    fig = px.line(mc, x="obs_date", y="pct_gainers", title="Breadth: share of core coins up on the day")
    fig.add_hline(y=0.5, line_dash="dot")
    fig.update_layout(xaxis_title=None, yaxis_title=None, yaxis_tickformat=".0%")
    left.plotly_chart(fig, width="stretch")
    fig = px.line(mc, x="obs_date", y="stablecoin_volume_share", title="Stablecoin share of core volume")
    fig.update_layout(xaxis_title=None, yaxis_title=None, yaxis_tickformat=".0%")
    right.plotly_chart(fig, width="stretch")

# ---------------------------------------------------------------- coins
with tab_coins:
    today = daily[daily.obs_date == latest].merge(coins, on="coin_id")
    sectors = sorted(coins.sector.unique())
    pick = st.multiselect("Sector", sectors, default=[s for s in sectors if s != "stablecoin"])
    view = today[today.sector.isin(pick)]
    left, right = st.columns(2)
    cols = ["symbol", "coin_name", "sector", "price_usd", "return_1d", "return_7d", "volume_24h_usd"]
    fmt = {"price_usd": "${:,.4g}", "return_1d": "{:+.1%}", "return_7d": "{:+.1%}", "volume_24h_usd": "${:,.0f}"}
    left.subheader("Top gainers (1 day)")
    left.dataframe(view.nlargest(10, "return_1d")[cols].style.format(fmt), hide_index=True)
    right.subheader("Top losers (1 day)")
    right.dataframe(view.nsmallest(10, "return_1d")[cols].style.format(fmt), hide_index=True)

    sec = (daily.merge(coins[coins.is_core_universe], on="coin_id")
           .groupby(["obs_date", "sector"], as_index=False)["volume_24h_usd"].sum())
    fig = px.area(sec, x="obs_date", y="volume_24h_usd", color="sector", groupnorm="fraction",
                  title="Share of core volume by sector")
    fig.update_layout(xaxis_title=None, yaxis_title=None, yaxis_tickformat=".0%")
    st.plotly_chart(fig, width="stretch")

    st.subheader("Drill down")
    core = coins[coins.is_core_universe].sort_values("latest_market_cap_rank")
    labels = {r.coin_id: f"{r.coin_name} ({r.symbol})" for r in core.itertuples()}
    cid = st.selectbox("Coin", list(labels), format_func=labels.get)
    s = daily[daily.coin_id == cid].sort_values("obs_date")
    a = anom[(anom.entity_type == "coin") & (anom.entity_id == cid)]
    fig = go.Figure()
    fig.add_bar(x=s.obs_date, y=s.volume_24h_usd, name="24h volume", yaxis="y2", opacity=0.35)
    fig.add_scatter(x=s.obs_date, y=s.price_usd, name="price", mode="lines")
    fig.add_scatter(x=a.obs_date, y=s.set_index("obs_date").loc[a.obs_date, "price_usd"],
                    mode="markers", marker=dict(size=11, symbol="x", color="red"), name="volume anomaly")
    fig.update_layout(yaxis=dict(title="price (USD)"),
                      yaxis2=dict(title="volume (USD)", overlaying="y", side="right", showgrid=False),
                      legend=dict(orientation="h"), height=420)
    st.plotly_chart(fig, width="stretch")

# ---------------------------------------------------------------- anomalies
with tab_anom:
    st.markdown(
        "A day is flagged when **log(24h volume)** is ≥ 3 standard deviations away from the "
        "previous 28 days (today excluded from its own baseline; at least 14 days of history).")
    a_today = anom[anom.obs_date == latest].merge(coins[["coin_id", "symbol", "coin_name", "sector"]],
                                                 left_on="entity_id", right_on="coin_id", how="left")
    st.subheader(f"Flagged on {latest:%Y-%m-%d}: {len(a_today)}")
    if len(a_today):
        st.dataframe(
            a_today[["entity_type", "entity_id", "symbol", "sector", "direction", "value",
                     "baseline_median", "ratio_to_median", "zscore"]]
            .sort_values("zscore", key=abs, ascending=False)
            .style.format({"value": "${:,.0f}", "baseline_median": "${:,.0f}",
                           "ratio_to_median": "{:.1f}x", "zscore": "{:+.1f}"}),
            hide_index=True)
    per_day = anom[anom.entity_type == "coin"].groupby(["obs_date", "direction"]).size().reset_index(name="n")
    fig = px.bar(per_day, x="obs_date", y="n", color="direction", title="Coins flagged per day")
    fig.update_layout(xaxis_title=None, yaxis_title=None)
    st.plotly_chart(fig, width="stretch")

# ---------------------------------------------------------------- data quality
with tab_dq:
    tests = status["dbt_tests"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("dbt tests passed", tests.get("pass", 0))
    c2.metric("warnings", tests.get("warn", 0))
    c3.metric("failed", tests.get("fail", 0) + tests.get("error", 0))
    c4.metric("Last export (UTC)", status["exported_at_utc"][5:16])
    if status["dbt_non_passing"]:
        st.dataframe(pd.DataFrame(status["dbt_non_passing"]), hide_index=True)
    st.subheader("Rows per mart")
    st.dataframe(pd.DataFrame(status["rows"].items(), columns=["table", "rows"]), hide_index=True)
    st.subheader("Rows per day by source")
    src = daily.groupby(["obs_date", "data_source"]).size().reset_index(name="coins")
    fig = px.bar(src, x="obs_date", y="coins", color="data_source",
                 title="history = one-off backfill (top 100), snapshot = daily job (top 250)")
    st.plotly_chart(fig, width="stretch")
    log = ROOT / "data" / "alerts" / "alerts_log.csv"
    if log.exists():
        st.subheader("Alert log (latest 50)")
        st.dataframe(pd.read_csv(log).tail(50).iloc[::-1], hide_index=True)

# ---------------------------------------------------------------- ask
with tab_ask:
    from ai import llm

    st.markdown(
        "Plain-English questions → SQL over the marts, generated by an LLM and run on a "
        "**read-only** connection after a SQL guardrail check (single SELECT, mart tables only, "
        "no file/URL functions, row limit).")
    if llm.is_available():
        from ai.text_to_sql import ask
        q = st.text_input("Question", "Which 5 non-stablecoins had the highest 24h volume on the latest day?")
        if st.button("Ask") and q:
            with st.spinner("Generating SQL..."):
                ans = ask(q)
            st.code(ans.sql or "", language="sql")
            if ans.stage == "ok":
                st.dataframe(ans.result, hide_index=True)
            else:
                st.error(f"{ans.stage}: {ans.error}")
            st.caption(f"{ans.attempts} attempt(s), {ans.seconds}s, model {llm.MODEL}")
    else:
        st.info(
            "The live model runs locally (Ollama), so it isn't reachable from this hosted app. "
            "Clone the repo and run `streamlit run streamlit_app.py` with Ollama running, "
            "or set LLM_BASE_URL / LLM_MODEL / LLM_API_KEY for any OpenAI-compatible endpoint. "
            "Below: the evaluation results and the model's actual answers.")
    summ = EVAL_DIR / "summary.json"
    if summ.exists():
        s = json.loads(summ.read_text())
        st.subheader("Evaluation")
        c1, c2, c3 = st.columns(3)
        c1.metric("Execution accuracy (first try)", f"{s['accuracy_first_try']:.0%}")
        c2.metric("With one self-repair retry", f"{s['accuracy_with_repair']:.0%}")
        c3.metric("Questions", s["n_questions"])
        st.caption(f"Model {s['model']} · run {s['run_at']} · data up to {s['data_max_date']}")
        res = pd.read_csv(EVAL_DIR / "results.csv")
        st.dataframe(res[["id", "difficulty", "question", "outcome", "pred_sql"]], hide_index=True)
