-- Grain: one row per day.
-- core_* metrics sum a FIXED set of coins (the backfilled top 100, see
-- dim_coin.is_core_universe) so the series stays comparable over time.
-- Summing "whatever coins we have that day" would jump from 100 to 250 coins
-- the day the daily snapshot started.
-- global_* metrics come from CoinGecko /global and exist only from the first
-- daily snapshot onward.
with core_daily as (
    select
        f.obs_date,
        count(*)                                                   as n_core_coins_reporting,
        sum(f.market_cap_usd)                                      as core_market_cap_usd,
        sum(f.volume_24h_usd)                                      as core_volume_24h_usd,
        sum(case when d.is_stablecoin then f.volume_24h_usd end)   as core_stablecoin_volume_usd,
        count(*) filter (where f.return_1d > 0)                    as n_gainers,
        count(*) filter (where f.return_1d < 0)                    as n_losers,
        median(f.return_1d)                                        as median_return_1d
    from {{ ref('fct_coin_daily') }} f
    join {{ ref('dim_coin') }} d on d.coin_id = f.coin_id
    where d.is_core_universe
    group by f.obs_date
)

select
    c.obs_date,
    c.n_core_coins_reporting,
    c.n_core_coins_reporting >= 0.9 * max(c.n_core_coins_reporting) over ()
                                                                   as is_complete_day,
    c.core_market_cap_usd,
    c.core_volume_24h_usd,
    c.core_stablecoin_volume_usd / nullif(c.core_volume_24h_usd, 0) as stablecoin_volume_share,
    c.n_gainers,
    c.n_losers,
    c.n_gainers / nullif(c.n_gainers + c.n_losers, 0)               as pct_gainers,
    c.median_return_1d,
    g.total_market_cap_usd                                          as global_market_cap_usd,
    g.total_volume_usd                                              as global_volume_24h_usd,
    g.btc_dominance_pct,
    g.eth_dominance_pct,
    g.active_cryptocurrencies
from core_daily c
left join {{ ref('stg_coingecko__global_market') }} g on g.obs_date = c.obs_date
