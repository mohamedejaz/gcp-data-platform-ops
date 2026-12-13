-- Pseudonymised contacts for analysts (static masking in the pipeline).
-- Built ONLY in prod by sa-dbt, which holds Fine-Grained Reader on the PII tags.
-- Analysts read this table; they are denied on the raw PII columns.
-- (On projects inside an Organization, BigQuery dynamic data masking can do this at query time instead.)
{{ config(enabled=(target.name == 'prod')) }}
select
    contact_id,
    account_id,
    to_hex(sha256(lower(trim(email))))                        as email_hash,       -- joinable, not reversible
    concat(repeat('X', greatest(length(phone) - 4, 0)), right(phone, 4)) as phone_last4,
    date_trunc(birthdate, year)                               as birth_year,
    cast(null as string)                                      as first_name,      -- names removed
    mailing_city,
    mailing_country,
    title,
    lead_source,
    created_at
from {{ ref('stg_salesforce__contacts') }}
