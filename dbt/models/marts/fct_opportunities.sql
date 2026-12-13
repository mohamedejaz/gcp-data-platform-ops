-- BigQuery best practice: partition by the date people filter on,
-- cluster by the column people join / filter on next.
{{ config(
    partition_by={'field': 'close_date', 'data_type': 'date', 'granularity': 'month'},
    cluster_by=['account_id', 'stage_name']
) }}
select
    o.opportunity_id,
    o.account_id,
    a.industry,
    a.billing_country,
    o.stage_name,
    o.amount,
    o.close_date,
    o.is_won,
    o.is_closed,
    o.created_at
from {{ ref('stg_salesforce__opportunities') }} o
left join {{ ref('stg_salesforce__accounts') }} a using (account_id)
