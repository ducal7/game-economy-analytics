-- Pooled retention curve: for each day-offset 0..30, the share of *eligible*
-- users (those whose signup is far enough in the past to be observable at that
-- offset) who were active on that day. Day 0 is the install day (retention 1.0).
with bounds as (
    select max(session_date) as max_date from {{ ref('stg_sessions') }}
),

active as (
    select distinct
        u.user_id,
        date_diff('day', u.signup_date, s.session_date) as day_offset
    from {{ ref('stg_users') }} u
    join {{ ref('stg_sessions') }} s on s.user_id = u.user_id
),

offsets as (
    select cast(unnest(generate_series(0, 30)) as integer) as day_offset
),

eligible as (
    select
        o.day_offset,
        u.user_id
    from offsets o
    cross join {{ ref('stg_users') }} u
    cross join bounds b
    where u.signup_date + o.day_offset <= b.max_date
)

select
    e.day_offset,
    count(distinct e.user_id)                                          as eligible_users,
    count(distinct a.user_id)                                          as active_users,
    round(count(distinct a.user_id) * 1.0 / count(distinct e.user_id), 4) as retention
from eligible e
left join active a
    on a.user_id = e.user_id
    and a.day_offset = e.day_offset
group by 1
order by 1
