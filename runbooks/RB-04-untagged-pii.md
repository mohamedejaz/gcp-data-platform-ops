# RB-04 Untagged PII detected

**Severity: treat as a potential data-protection incident until proven otherwise.**

**Detect:** monitor `untagged_pii` CRITICAL (a column whose name looks like personal data has no policy tag).

## Triage (do this first, fast)
1. Confirm the column: `SELECT column_name, data_type FROM <raw>.INFORMATION_SCHEMA.COLUMNS WHERE column_name = '<col>'`
2. Look at a **count** of non-null values, not the values themselves:
   `SELECT COUNTIF(<col> IS NOT NULL) FROM <raw>.<table>`
3. Exposure window: when did it appear? `SELECT MIN(snapshot_ts) FROM platform_ops.schema_snapshots WHERE column_name = '<col>'`
4. Was it read while unprotected? Search Data Access audit logs:
   `SELECT timestamp, protopayload_auditlog.authenticationInfo.principalEmail FROM audit_logs.cloudaudit_googleapis_com_data_access WHERE timestamp > '<first seen>' AND TO_JSON_STRING(protopayload_auditlog.metadataJson) LIKE '%<table>%' ORDER BY timestamp`
5. Notify **Data Governance** (classification decision) and, if anyone read it, **Cloud Security / DPO**.

## Fix
1. Governance decides the classification (e.g. `Email`).
2. Add a line to `governance/pii_columns.yaml`, e.g. `- {table: contact, column: personal_email, tag: Email}`
3. `python governance/setup_policy_tags.py` (idempotent: tags the new column).
4. If it is **not** PII (false positive), add it to `pii_allowlist` in `monitoring/checks.yaml` with a comment saying who decided.

## Verify
- Query the column as the **analyst** persona: value is masked.
- `python monitoring/monitor.py --only schema` no longer reports it.

## Follow-up
- Postmortem: how long was it exposed, who read it, how do we prevent it (e.g. Fivetran "block new columns" for this source).
