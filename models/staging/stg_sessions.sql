with source as (
    select * from {{ source('raw', 'sessions') }}
)

select
    session_id,
    user_id,
    cast(session_start_ts as timestamp) as session_start_ts,
    cast(session_date as date)          as session_date,
    cast(duration_minutes as double)    as duration_minutes
from source
