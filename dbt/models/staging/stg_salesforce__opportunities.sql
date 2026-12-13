select
    id                  as opportunity_id,
    account_id,
    name                as opportunity_name,
    stage_name,
    amount,
    close_date,
    is_won,
    is_closed,
    created_date        as created_at,
    _fivetran_synced
from {{ source('salesforce', 'opportunity') }}
where not coalesce(is_deleted, false)
