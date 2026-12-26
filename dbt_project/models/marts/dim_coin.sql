-- One row per coin ever seen. Attributes come from the most recent snapshot.
with latest_snapshot as (
    select *
    from {{ ref('stg_coingecko__coin_markets') }}
    qualify row_number() over (partition by coin_id order by obs_date desc) = 1
),

seen as (
    select coin_id, min(obs_date) as first_seen_date, max(obs_date) as last_seen_date
    from {{ ref('int_coin_daily__unioned') }}
    group by coin_id
),

core as (
    select distinct coin_id from {{ ref('stg_coingecko__coin_history') }}
),

-- A coin can be in several categories: pick one primary sector by priority.
sector as (
    select
        coin_id,
        case category_id
            when 'stablecoins'                then 'stablecoin'
            when 'real-world-assets-rwa'      then 'rwa'
            when 'meme-token'                 then 'meme'
            when 'artificial-intelligence'    then 'ai'
            when 'decentralized-finance-defi' then 'defi'
            when 'layer-1'                    then 'layer-1'
        end as sector
    from {{ ref('stg_coingecko__coin_categories') }}
    qualify row_number() over (
        partition by coin_id
        order by case category_id
            when 'stablecoins' then 1
            when 'real-world-assets-rwa' then 2
            when 'meme-token' then 3
            when 'artificial-intelligence' then 4
            when 'decentralized-finance-defi' then 5
            when 'layer-1' then 6
        end
    ) = 1
)

select
    s.coin_id,
    l.symbol,
    l.coin_name,
    coalesce(sec.sector, 'other')            as sector,
    coalesce(sec.sector = 'stablecoin', false) as is_stablecoin,
    core.coin_id is not null                 as is_core_universe,
    l.market_cap_rank                        as latest_market_cap_rank,
    l.market_cap_usd                         as latest_market_cap_usd,
    l.price_usd                              as latest_price_usd,
    l.circulating_supply,
    l.max_supply,
    l.ath_usd,
    l.ath_at,
    l.pct_from_ath,
    s.first_seen_date,
    s.last_seen_date
from seen s
left join latest_snapshot l on l.coin_id = s.coin_id
left join sector sec        on sec.coin_id = s.coin_id
left join core              on core.coin_id = s.coin_id
