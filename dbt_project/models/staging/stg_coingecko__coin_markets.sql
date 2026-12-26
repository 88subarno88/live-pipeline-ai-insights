-- One row per coin per snapshot day. If the job ran twice in a day,
-- keep the latest load (raw stays append-only; dedup happens here).
with source as (
    select * from {{ source('coingecko', 'coin_markets') }}
),

renamed as (
    select
        id                                   as coin_id,
        lower(symbol)                        as symbol,
        name                                 as coin_name,
        cast(_loaded_at as date)             as obs_date,
        _loaded_at                           as loaded_at,
        current_price                        as price_usd,
        market_cap                           as market_cap_usd,
        cast(market_cap_rank as integer)     as market_cap_rank,
        fully_diluted_valuation              as fdv_usd,
        total_volume                         as volume_24h_usd,
        price_change_percentage_24h          as price_change_pct_24h,
        circulating_supply,
        total_supply,
        max_supply,
        ath                                  as ath_usd,
        ath_change_percentage                as pct_from_ath,
        try_cast(ath_date as timestamp)      as ath_at
    from source
)

select *
from renamed
qualify row_number() over (partition by coin_id, obs_date order by loaded_at desc) = 1
