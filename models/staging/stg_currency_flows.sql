with source as (
    select * from {{ source('raw', 'currency_flows') }}
)

select
    flow_id,
    user_id,
    cast(flow_ts as timestamp) as flow_ts,
    cast(flow_date as date)    as flow_date,
    direction,
    category,
    cast(coins as bigint)      as coins,
    -- signed convention: sources add to circulating supply, sinks remove it
    case when direction = 'sink' then -cast(coins as bigint) else cast(coins as bigint) end
        as signed_coins
from source
