-- Catches timezone / epoch-unit bugs (e.g. reading milliseconds as seconds).
select coin_id, obs_date
from {{ ref('fct_coin_daily') }}
where obs_date > current_date + 1
   or obs_date < date '2009-01-03'
