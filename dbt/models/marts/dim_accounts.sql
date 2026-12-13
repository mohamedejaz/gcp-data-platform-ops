-- PII-free account dimension. annual_revenue deliberately left out (data minimisation):
-- finance reads it from staging, where the Financial policy tag protects it.
with opps as (
    select
        account_id,
        count(*)                                   as opportunity_count,
        countif(is_won)                            as won_count,
        sum(if(is_won, amount, 0))                 as won_amount
    from {{ ref('stg_salesforce__opportunities') }}
    group by account_id
)
select
    a.account_id,
    a.account_name,
    a.industry,
    a.account_type,
    a.billing_country,
    a.number_of_employees,
    a.created_at,
    coalesce(o.opportunity_count, 0)  as opportunity_count,
    coalesce(o.won_count, 0)          as won_count,
    coalesce(o.won_amount, 0)         as won_amount
from {{ ref('stg_salesforce__accounts') }} a
left join opps o using (account_id)
