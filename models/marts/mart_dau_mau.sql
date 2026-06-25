-- Daily active users, trailing-30-day monthly active users, and stickiness.
with daily as (
    select
        session_date as activity_date,
        count(distinct user_id) as dau
    from {{ ref('stg_sessions') }}
    group by 1
),

active as (
    select distinct session_date, user_id
    from {{ ref('stg_sessions') }}
),

mau as (
    select
        d.activity_date,
        count(distinct a.user_id) as mau
    from daily d
    join active a
        on a.session_date between d.activity_date - interval 29 day and d.activity_date
    group by 1
)

select
    d.activity_date,
    d.dau,
    m.mau,
    round(d.dau * 1.0 / nullif(m.mau, 0), 4) as stickiness
from daily d
join mau m on m.activity_date = d.activity_date
order by d.activity_date
