{{ config(severity = 'warn') }}
-- The core top-100 can't be worth more than the whole market.
-- Found on the first run: CoinGecko's /global total is SMALLER than the sum
-- of its own top coins, because it leaves out tokenized real-world assets
-- (funds, loans, gold tokens: ~$45B on 2026-12-26). So RWA coins are
-- excluded here. 2% tolerance: different endpoints, seconds apart.
-- Warn, not fail: category tags are vendor-defined and can lag.
with core_ex_rwa as (
    select f.obs_date, sum(f.market_cap_usd) as core_mcap_ex_rwa
    from {{ ref('fct_coin_daily') }} f
    join {{ ref('dim_coin') }} d on d.coin_id = f.coin_id
    where d.is_core_universe and d.sector <> 'rwa'
    group by f.obs_date
)

select m.obs_date, c.core_mcap_ex_rwa, m.global_market_cap_usd
from {{ ref('fct_market_daily') }} m
join core_ex_rwa c on c.obs_date = m.obs_date
where m.global_market_cap_usd is not null
  and c.core_mcap_ex_rwa > m.global_market_cap_usd * 1.02
