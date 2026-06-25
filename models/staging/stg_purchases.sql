with source as (
    select * from {{ source('raw', 'purchases') }}
)

select
    purchase_id,
    user_id,
    cast(purchase_ts as timestamp) as purchase_ts,
    cast(purchase_date as date)    as purchase_date,
    product_id,
    cast(usd_amount as double)     as usd_amount,
    cast(coins_granted as bigint)  as coins_granted
from source
