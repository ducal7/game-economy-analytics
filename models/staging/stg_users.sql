with source as (
    select * from {{ source('raw', 'users') }}
)

select
    user_id,
    cast(signup_ts as timestamp)              as signup_ts,
    cast(signup_date as date)                 as signup_date,
    date_trunc('week', cast(signup_date as date)) as signup_week,
    country,
    platform,
    acquisition_channel
from source
