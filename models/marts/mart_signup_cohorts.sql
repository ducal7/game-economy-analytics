-- Weekly signup cohorts with monetisation: size, payers, revenue and ARPU.
with users as (
    select * from {{ ref('stg_users') }}
),

purchases as (
    select
        user_id,
        count(*)          as purchase_count,
        sum(usd_amount)   as revenue_usd
    from {{ ref('stg_purchases') }}
    group by 1
)

select
    u.signup_week                                          as cohort_week,
    count(*)                                               as cohort_size,
    count(p.user_id)                                       as payers,
    round(count(p.user_id) * 1.0 / count(*), 4)            as payer_conversion,
    coalesce(sum(p.purchase_count), 0)                     as purchases,
    round(coalesce(sum(p.revenue_usd), 0), 2)             as revenue_usd,
    round(coalesce(sum(p.revenue_usd), 0) / count(*), 4)  as arpu,
    round(
        coalesce(sum(p.revenue_usd), 0) / nullif(count(p.user_id), 0), 4
    )                                                      as arppu
from users u
left join purchases p on p.user_id = u.user_id
group by 1
order by 1
