# Postmortem: dbt production run failed after its read access was removed

| | |
|---|---|
| Date | 2026-12-13 |
| Severity | SEV3 - one pipeline run failed, data stayed at last good state |
| Duration | failure 19:05 -> resolved 19:08 UTC (about 3 minutes) |
| Author | Mohamed Ejaz |
| Runbook used | RB-01 triage pattern (permissions), escalation matrix |
| Type | Planned incident drill |

## Summary
The `sa-dbt` service account lost BigQuery Data Viewer on the raw `salesforce` dataset through a manual IAM change.
The next production dbt run failed on every source test with access errors. The change was traced through the audit
logs, the grant was restored from the platform's code-defined permissions, and dbt returned to 27/27 passing.

## Impact
- One production dbt run failed; marts were not refreshed for that run (stale, not wrong).
- No data loss; no exposure (access was removed, not added).

## Timeline (UTC)
| Time | Event |
|------|-------|
| ~19:04 | `sa-dbt` removed from the `salesforce` dataset access list (simulated "IAM tidy-up") |
| 19:05 | `dbt build --target prod`: source tests ERROR (access denied for `sa-dbt` on `salesforce.*`) |
| ~19:06 | Triage: failed jobs in `platform_ops.v_failed_jobs_7d` showed `accessDenied` for `sa-dbt`; dataset access list confirmed the grant was missing; Cloud Audit Logs (`audit_logs.cloudaudit_googleapis_com_activity`) show who changed the dataset and when (query in the runbook) |
| ~19:07 | Restored READER for `sa-dbt` on `salesforce` (same grant as defined in `scripts/03_after_ingestion.sh`) |
| 19:08 | `dbt build --target prod`: PASS=27 ERROR=0 |

## Root cause
Pipeline permissions were changed manually, outside the code that defines them, with no check that would flag the
change before the next pipeline run.

## What went well
- The audit log sink set up on day one made "who changed it" a single SQL query.
- Permissions are defined in idempotent scripts, so the correct state was known and quick to restore.
- Least privilege meant the failure was contained: dbt could not fall back to broader access.

## What didn't go well
- The problem was only visible when dbt ran; nothing alerted on the IAM change itself.
- dbt failures are not yet wired to alerting.

## Action items
| Action | Type | Owner | Status |
|--------|------|-------|--------|
| Manage IAM and dataset access in Terraform so drift is detected and reverted | Prevent | Data Platform | Open |
| Add an "access drift" check to the monitor: required service-account grants on each dataset | Detect | Data Platform | Open |
| Log-based alert on dataset access changes (`SetIamPolicy` / dataset update) on raw datasets | Detect | Data Platform | Open |
| Restrict who can change dataset IAM (no ad-hoc Owner/Data Owner for humans) | Prevent | Cloud Security | Open |
