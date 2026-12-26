-- Calendar spine covering every observed day.
with bounds as (
    select min(obs_date) as d0, max(obs_date) as d1
    from {{ ref('int_coin_daily__unioned') }}
),

days as (
    select cast(unnest(generate_series(d0, d1, interval 1 day)) as date) as date_day
    from bounds
)

select
    date_day,
    extract(year from date_day)::integer       as year,
    extract(month from date_day)::integer      as month,
    strftime(date_day, '%Y-%m')                as year_month,
    date_trunc('week', date_day)::date         as week_start,
    extract(isodow from date_day)::integer     as iso_day_of_week,
    dayname(date_day)                          as day_name,
    extract(isodow from date_day) in (6, 7)    as is_weekend
from days
