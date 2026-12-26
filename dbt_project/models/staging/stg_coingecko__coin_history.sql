-- History points come at 00:00 UTC each day, plus one "now" point for the
-- run day. Keep the EARLIEST point per coin per UTC day so history lines up
-- with the daily snapshot, which also runs just after 00:00 UTC.
with source as (
    select * from {{ source('coingecko', 'coin_history') }}
),

points as (
    select
        coin_id,
        -- make_timestamp(microseconds) gives a plain UTC timestamp.
        -- (to_timestamp()::timestamp would shift into the machine's local
        -- timezone, so dates would differ between a laptop and CI.)
        make_timestamp(ts_ms * 1000)           as observed_at,
        price                                  as price_usd,
        market_cap                             as market_cap_usd,
        total_volume                           as volume_24h_usd,
        _loaded_at                             as loaded_at
    from source
)

select
    coin_id,
    cast(observed_at as date) as obs_date,
    observed_at,
    price_usd,
    nullif(market_cap_usd, 0) as market_cap_usd,
    volume_24h_usd,
    loaded_at
from points
qualify row_number() over (
    partition by coin_id, cast(observed_at as date)
    order by observed_at asc, loaded_at desc
) = 1
