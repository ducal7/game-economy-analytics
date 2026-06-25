-- Classic Nx-day retention by signup cohort.
-- A user is "retained on day N" if they had at least one session exactly N days
-- after signup. D1/D7/D30 are reported as both counts and rates in [0, 1].
with user_day_offsets as (
    select
        u.user_id,
        u.signup_date,
        date_diff('day', u.signup_date, s.session_date) as day_offset
    from {{ ref('stg_users') }} u
    join {{ ref('stg_sessions') }} s
        on s.user_id = u.user_id
),

user_flags as (
    select
        user_id,
        signup_date,
        max(case when day_offset = 1 then 1 else 0 end)  as retained_d1,
        max(case when day_offset = 7 then 1 else 0 end)  as retained_d7,
        max(case when day_offset = 30 then 1 else 0 end) as retained_d30
    from user_day_offsets
    group by 1, 2
)

select
    signup_date                                   as cohort_date,
    count(*)                                       as cohort_size,
    sum(retained_d1)                               as retained_d1,
    sum(retained_d7)                               as retained_d7,
    sum(retained_d30)                              as retained_d30,
    round(sum(retained_d1)  * 1.0 / count(*), 4)   as retention_d1,
    round(sum(retained_d7)  * 1.0 / count(*), 4)   as retention_d7,
    round(sum(retained_d30) * 1.0 / count(*), 4)   as retention_d30
from user_flags
group by 1
order by 1
