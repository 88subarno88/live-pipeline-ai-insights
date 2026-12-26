-- Volume spikes / drops, per coin and for the whole core market.
-- Rule: z-score of log(volume) against the previous N observations
-- (current day excluded from its own baseline). Log scale because volume is
-- heavy-tailed: a plain z-score on raw volume is dominated by one huge day.
-- A row is kept only if it has enough history, crosses the z threshold
-- (statistically unusual) AND moves at least min_ratio x the median
-- (big enough to matter), on a coin with a meaningful normal volume.
-- z alone flagged ~2% of coin-days: very steady coins hit z=11 on a 4.7x
-- move, and $1-volume fund tokens produced "drops" that were just noise.
{% set window = var('anomaly_window') %}
{% set min_hist = var('anomaly_min_history') %}
{% set z_thr = var('anomaly_z_threshold') %}
{% set min_ratio = var('anomaly_min_ratio') %}
{% set min_base = var('anomaly_min_baseline_usd') %}

with series as (
    select 'coin' as entity_type, coin_id as entity_id, obs_date, volume_24h_usd as value
    from {{ ref('fct_coin_daily') }}
    where volume_24h_usd > 0
    union all
    select 'market', 'core_market', obs_date, core_volume_24h_usd
    from {{ ref('fct_market_daily') }}
    where is_complete_day and core_volume_24h_usd > 0
),

scored as (
    select
        *,
        count(*)            over w as n_baseline_days,
        avg(ln(value))      over w as baseline_log_mean,
        stddev_samp(ln(value)) over w as baseline_log_std,
        median(value)       over w as baseline_median
    from series
    window w as (
        partition by entity_type, entity_id order by obs_date
        rows between {{ window }} preceding and 1 preceding
    )
)

select
    entity_type,
    entity_id,
    obs_date,
    'volume_24h_usd'                                          as metric,
    value,
    baseline_median,
    value / nullif(baseline_median, 0)                        as ratio_to_median,
    (ln(value) - baseline_log_mean) / nullif(baseline_log_std, 0) as zscore,
    case when (ln(value) - baseline_log_mean) / nullif(baseline_log_std, 0) > 0
         then 'spike' else 'drop' end                         as direction,
    n_baseline_days
from scored
where n_baseline_days >= {{ min_hist }}
  and baseline_median >= {{ min_base }}
  and abs((ln(value) - baseline_log_mean) / nullif(baseline_log_std, 0)) >= {{ z_thr }}
  and (value >= {{ min_ratio }} * baseline_median or value <= baseline_median / {{ min_ratio }})
