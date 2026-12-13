# Postmortem: New personal-data column arrived without a policy tag

| | |
|---|---|
| Date | 2026-12-13 |
| Severity | SEV3 (actual) - potential SEV1 (unprotected PII) |
| Duration | detected 17:42 -> resolved 17:43 UTC (about 1 minute after detection) |
| Author | Mohamed Ejaz |
| Runbooks used | RB-03 Schema drift, RB-04 Untagged PII |
| Type | Planned incident drill |

## Summary
A new column `personal_email` was added to `salesforce.contact` without any classification. The platform
monitor flagged it as schema drift (WARNING) and as untagged PII (CRITICAL) on its next run. The column was
classified as `Email`, tagged with the policy tag, and the monitor confirmed the gap was closed.

## Impact
- One personal-data column was unprotected by column-level security for about 2 minutes.
- **No exposure:** the column contained no values during the window.
  (To confirm nobody queried it, check the Data Access audit logs in `audit_logs`; see the query in RB-04.)
- No dashboards or downstream models were affected (dbt models select explicit columns, so a new column does not flow downstream automatically).

## Timeline (UTC)
| Time | Event |
|------|-------|
| ~17:41 | `ALTER TABLE salesforce.contact ADD COLUMN personal_email STRING` (simulates a new Salesforce field synced by Fivetran) |
| 17:42 | Monitor raised `schema_drift` WARNING (39 -> 40 columns) and `untagged_pii` CRITICAL for `salesforce.contact.personal_email` |
| 17:42 | Triage: confirmed it was a new STRING column, named like an email, with no policy tag; treated as PII until classified |
| 17:43 | Classified as `Email` (Data Governance standard); added to `governance/pii_columns.yaml`; `setup_policy_tags.py` tagged the column |
| 17:43 | Verified: monitor `--only schema` returned 0 alerts; the column is now denied to users without Fine-Grained Reader on `Email` |

## Root cause
Policy tags are applied from an explicit list of columns. Any column added at the source after the list was
written arrives **untagged by default**, so protection depends on someone noticing.

## What went well
- Detection was automatic and specific: the alert named the exact column and the fix.
- The fix was code-driven and repeatable: one config line plus an idempotent script.
- dbt's explicit column selection meant the new field could not leak into marts.

## What didn't go well
- Locally the check ran on demand; on the hourly schedule, worst-case detection would be up to 60 minutes.
- The Dataplex profile scan of `contact` also had to be updated to exclude the new column, which is a second place to remember.

## Action items
| Action | Type | Owner | Status |
|--------|------|-------|--------|
| Set the Fivetran schema-change policy for Salesforce to block new columns pending review (PII-heavy source) | Prevent | Data Platform | Open (when Fivetran is connected) |
| Run the schema/untagged-PII check every 15 minutes instead of hourly | Detect | Data Platform | Open |
| Generate Dataplex profile exclusions from `pii_columns.yaml` instead of maintaining a second list | Prevent | Data Platform | Open |
| CRITICAL alerts email the platform engineer (Cloud Logging alert policy) | Respond | Data Platform | Done |
