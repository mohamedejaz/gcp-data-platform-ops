select
    date_trunc(close_date, month)            as close_month,
    billing_country,
    industry,
    count(*)                                 as opportunities,
    countif(is_won)                          as won,
    countif(is_closed and not is_won)        as lost,
    round(sum(amount), 2)                    as pipeline_amount,
    round(sum(if(is_won, amount, 0)), 2)     as won_amount,
    safe_divide(countif(is_won), countif(is_closed)) as win_rate
from {{ ref('fct_opportunities') }}
group by 1, 2, 3
