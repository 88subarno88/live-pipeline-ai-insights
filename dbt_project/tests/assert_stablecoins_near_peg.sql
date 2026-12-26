{{ config(severity = 'warn') }}
-- Big USD stablecoins should trade near $1. A breach is either a real depeg
-- (worth knowing) or a data bug, so it warns instead of failing the build.
-- Only the top stablecoins: smaller ones include non-USD and gold-backed coins.
select f.coin_id, f.obs_date, f.price_usd
from {{ ref('fct_coin_daily') }} f
join {{ ref('dim_coin') }} d on d.coin_id = f.coin_id
where d.coin_id in ('tether', 'usd-coin', 'dai', 'first-digital-usd', 'ethena-usde')
  and abs(f.price_usd - 1) > 0.03
