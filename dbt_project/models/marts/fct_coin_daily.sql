-- Grain: one row per coin per day.
with base as (
    select * from {{ ref('int_coin_daily__unioned') }}
),

with_windows as (
    select
        b.*,
        lag(obs_date)  over w as prev_obs_date,
        lag(price_usd) over w as prev_price_usd,
        avg(volume_24h_usd) over (
            partition by coin_id order by obs_date
            range between interval 6 days preceding and current row
        ) as volume_7d_avg_usd
    from base b
    window w as (partition by coin_id order by obs_date)
)

select
    c.coin_id,
    c.obs_date,
    c.price_usd,
    c.market_cap_usd,
    c.volume_24h_usd,
    c.market_cap_rank,
    -- Day-over-day return only when yesterday actually exists (no gap).
    case when c.prev_obs_date = c.obs_date - 1 and c.prev_price_usd > 0
         then c.price_usd / c.prev_price_usd - 1 end              as return_1d,
    case when w7.price_usd > 0
         then c.price_usd / w7.price_usd - 1 end                  as return_7d,
    c.volume_7d_avg_usd,
    case when c.market_cap_usd > 0
         then c.volume_24h_usd / c.market_cap_usd end             as volume_to_mcap,
    c.data_source
from with_windows c
left join base w7
    on w7.coin_id = c.coin_id and w7.obs_date = c.obs_date - 7
