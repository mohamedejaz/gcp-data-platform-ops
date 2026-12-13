# Access matrix (human personas)

Source of truth: `access/personas.yaml`.

> **This project has no Google Cloud Organization**, and BigQuery dynamic data masking (Masked Reader) requires one.
> So "Masked" below is delivered by the pipeline instead: raw PII columns are **denied** to analysts, who read the
> pseudonymised table `marts.contacts_masked` (hashed email, last-4 phone, birth year, no names) built by `sa-dbt`.
> In an Organization, the same personas switch to query-time masking with no other change (`setup_policy_tags.py`
> creates the masking policies automatically when allowed).
 "Unmasked" = Fine-Grained Reader; "Masked" = Masked Reader; "Denied" = neither.

| Persona | Raw / staging / marts | Email | Phone | Name | Date of birth | Address | Financial | Max duration |
|---------|----------------------|-------|-------|------|---------------|---------|-----------|--------------|
| analyst | R / R / R | Masked (SHA-256) | Masked (last 4) | Masked | Masked (year) | Masked | Masked (NULL) | 365 d |
| finance | R / R / R | **Unmasked** | Masked | Masked | Masked | Masked | **Unmasked** | 365 d |
| contractor | R / - / R | Denied | Denied | Denied | Denied | Denied | Denied | 30 d |
| platform_admin | R / R / R (+W platform_ops) | Masked | Masked | Masked | Masked | Masked | Masked | 365 d |

Principles: least privilege, every grant approved + ticketed + time-boxed, platform admins do **not** see PII by default,
PII classification is owned by Data Governance, IAM standards by Cloud Security.
