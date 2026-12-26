-- Current category membership = the most recent pull only.
with source as (
    select * from {{ source('coingecko', 'coin_categories') }}
),

latest as (
    select max(_loaded_at) as loaded_at from source
)

select distinct
    s.category_id,
    s.coin_id,
    s._loaded_at as loaded_at
from source s
join latest l on s._loaded_at = l.loaded_at
