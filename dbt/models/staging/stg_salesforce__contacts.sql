-- PII columns stay here as a VIEW: BigQuery applies the raw table's
-- policy tags to whoever queries this view (masked / unmasked / denied).
select
    id                  as contact_id,
    account_id,
    first_name,
    last_name,
    email,
    phone,
    birthdate,
    mailing_city,
    mailing_country,
    title,
    lead_source,
    created_date        as created_at,
    _fivetran_synced
from {{ source('salesforce', 'contact') }}
where not coalesce(is_deleted, false)
