-- One row per snapshot day (latest load wins).
with source as (
    select * from {{ source('coingecko', 'global_market') }}
)

select
    cast(_loaded_at as date)              as obs_date,
    _loaded_at                            as loaded_at,
    total_market_cap_usd,
    total_volume_usd,
    btc_dominance_pct,
    eth_dominance_pct,
    market_cap_change_percentage_24h_usd  as market_cap_change_pct_24h,
    cast(active_cryptocurrencies as integer) as active_cryptocurrencies
from source
qualify row_number() over (partition by cast(_loaded_at as date) order by _loaded_at desc) = 1
