-- Player lifecycle funnel from signup to repeat purchase.
-- Each stage is a strict superset filter, so counts are monotonically decreasing.
with users as (
    select * from {{ ref('stg_users') }}
),

session_stats as (
    select
        u.user_id,
        count(s.session_id)                                            as session_count,
        max(date_diff('day', u.signup_date, s.session_date))           as max_day_offset
    from users u
    left join {{ ref('stg_sessions') }} s on s.user_id = u.user_id
    group by 1
),

purchase_stats as (
    select user_id, count(*) as purchase_count
    from {{ ref('stg_purchases') }}
    group by 1
),

per_user as (
    select
        u.user_id,
        coalesce(ss.session_count, 0)  as session_count,
        coalesce(ss.max_day_offset, 0) as max_day_offset,
        coalesce(ps.purchase_count, 0) as purchase_count
    from users u
    left join session_stats ss on ss.user_id = u.user_id
    left join purchase_stats ps on ps.user_id = u.user_id
),

stage_counts as (
    select
        count(*)                                                  as signed_up,
        sum(case when max_day_offset >= 1 then 1 else 0 end)      as returned_d1plus,
        sum(case when purchase_count >= 1 then 1 else 0 end)      as first_purchase,
        sum(case when purchase_count >= 2 then 1 else 0 end)      as repeat_purchase
    from per_user
),

unpivoted as (
    select 1 as stage_order, 'signed_up'        as stage, signed_up        as users from stage_counts
    union all
    select 2, 'returned_d1plus', returned_d1plus from stage_counts
    union all
    select 3, 'first_purchase',  first_purchase  from stage_counts
    union all
    select 4, 'repeat_purchase', repeat_purchase from stage_counts
)

select
    stage_order,
    stage,
    users,
    round(
        users * 1.0 / first_value(users) over (order by stage_order), 4
    ) as conversion_from_top,
    round(
        users * 1.0 / nullif(lag(users) over (order by stage_order), 0), 4
    ) as conversion_from_prev
from unpivoted
order by stage_order
