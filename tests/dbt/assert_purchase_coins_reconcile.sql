-- Singular test: coins granted by USD purchases must reconcile exactly with the
-- 'purchase' source rows in the currency ledger. Returns offending (empty) rows.
with from_purchases as (
    select coalesce(sum(coins_granted), 0) as coins from {{ ref('stg_purchases') }}
),

from_flows as (
    select coalesce(sum(coins), 0) as coins
    from {{ ref('stg_currency_flows') }}
    where category = 'purchase'
)

select p.coins as purchase_coins, f.coins as flow_coins
from from_purchases p
cross join from_flows f
where p.coins <> f.coins
