select
    id                  as account_id,
    name                as account_name,
    industry,
    type                as account_type,
    billing_country,
    annual_revenue,          -- policy tag: Financial (masked/denied by BigQuery, not by dbt)
    number_of_employees,
    created_date        as created_at,
    _fivetran_synced
from {{ source('salesforce', 'account') }}
where not coalesce(is_deleted, false)
