-- A partial API response would silently shrink every total.
-- The latest snapshot must have at least 200 of the requested 250 coins.
with latest as (
    select obs_date, count(*) as n_coins
    from {{ ref('stg_coingecko__coin_markets') }}
    group by obs_date
    order by obs_date desc
    limit 1
)
select * from latest where n_coins < 200
