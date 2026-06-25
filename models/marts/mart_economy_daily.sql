-- Daily soft-currency economy KPIs: coins sourced vs sunk, net flow, the
-- cumulative circulating float, and a "house edge" (share of sourced currency
-- that the economy reclaims via sinks).
with flows as (
    select * from {{ ref('stg_currency_flows') }}
),

daily as (
    select
        flow_date,
        sum(case when direction = 'source' then coins else 0 end) as coins_sourced,
        sum(case when direction = 'sink'   then coins else 0 end) as coins_sunk,
        sum(signed_coins)                                         as net_coins,
        count(distinct user_id)                                  as active_wallets
    from flows
    group by 1
)

select
    flow_date,
    coins_sourced,
    coins_sunk,
    net_coins,
    sum(net_coins) over (order by flow_date)                          as circulating_float,
    active_wallets,
    round(coins_sunk * 1.0 / nullif(coins_sourced, 0), 4)             as sink_ratio,
    round(net_coins * 1.0 / nullif(coins_sourced, 0), 4)             as house_edge
from daily
order by flow_date
