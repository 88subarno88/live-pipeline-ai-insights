-- One continuous daily series per coin. A day's value means "as of just
-- after 00:00 UTC" (volume = trailing 24h).
--   * Backfilled history points are at exactly 00:00 UTC.
--   * The scheduled snapshot runs at ~01:17 UTC, so it is "on time".
--   * A snapshot taken late in the day (e.g. a manual run at 19:00) is ~19h
--     off; it is used only when there is no history point for that day.
with snapshot as (
    select coin_id, obs_date, price_usd, market_cap_usd, volume_24h_usd,
           market_cap_rank, loaded_at,
           hour(loaded_at) < 6 as is_on_time
    from {{ ref('stg_coingecko__coin_markets') }}
),

history as (
    select coin_id, obs_date, price_usd, market_cap_usd, volume_24h_usd
    from {{ ref('stg_coingecko__coin_history') }}
),

snapshot_rows as (
    select s.coin_id, s.obs_date, s.price_usd, s.market_cap_usd, s.volume_24h_usd,
           s.market_cap_rank, 'snapshot' as data_source
    from snapshot s
    left join history h on h.coin_id = s.coin_id and h.obs_date = s.obs_date
    where s.is_on_time or h.coin_id is null
),

history_rows as (
    select h.coin_id, h.obs_date, h.price_usd, h.market_cap_usd, h.volume_24h_usd,
           s.market_cap_rank,  -- rank is still informative from a late snapshot
           'history' as data_source
    from history h
    left join snapshot s on s.coin_id = h.coin_id and s.obs_date = h.obs_date
    where s.coin_id is null or not s.is_on_time
)

select * from snapshot_rows
union all
select * from history_rows
