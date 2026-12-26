-- Reconciliation between the two endpoints: for each snapshot price, take
-- the raw history point nearest in time (before or after) and require it
-- within 1 hour. Prices from the two endpoints must then agree within 3%.
-- A bigger gap means they are not measuring the same thing, and stitching
-- them together in int_coin_daily__unioned would be wrong.
with snap as (
    select coin_id, loaded_at as ts, price_usd
    from {{ ref('stg_coingecko__coin_markets') }}
),

hist as (
    select coin_id, make_timestamp(ts_ms * 1000) as ts, price as price_usd
    from {{ source('coingecko', 'coin_history') }}
),

paired as (
    select s.coin_id, s.ts as snapshot_ts, h.ts as history_ts,
           s.price_usd as snapshot_price, h.price_usd as history_price
    from snap s
    join hist h
      on h.coin_id = s.coin_id
     and h.ts between s.ts - interval 1 hour and s.ts + interval 1 hour
    qualify row_number() over (
        partition by s.coin_id, s.ts
        order by abs(epoch(h.ts) - epoch(s.ts))
    ) = 1
)

select *
from paired
where snapshot_price > 0 and history_price > 0
  and abs(snapshot_price / history_price - 1) > 0.03
