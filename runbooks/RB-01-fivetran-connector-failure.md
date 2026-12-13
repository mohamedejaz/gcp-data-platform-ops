# RB-01 Fivetran connector failure

**Detect:** monitor alert `fivetran` (BROKEN / FAILED / DELAYED / PAUSED), Fivetran email, or `platform_ops.v_connector_status_latest`.

## Triage (10 min)
1. Fivetran UI > Connections > the connector > **Status** tab. Read the red sync in the Sync History chart and the error text.
2. Classify the error:
   | Error says | Cause | Go to |
   |-----------|-------|-------|
   | `Access Denied` / `permission` / `bigquery.tables.updateData` | Destination IAM changed | Fix A |
   | `Access Denied ... policy tag` / column-level security | Fivetran SA lacks Fine-Grained Reader on a new tag | Fix B |
   | `invalid credentials` / `password expired` / `INVALID_SESSION_ID` | Source login | Fix C |
   | `REQUEST_LIMIT_EXCEEDED` / rescheduled | Salesforce API quota | Fix D |
   | Schema / type errors | Source change | RB-03 |
3. Check scope: is it one connector or all? All = destination/IAM problem (Fix A). One = source problem.
4. Check impact: `SELECT * FROM platform_ops.v_freshness_latest` - how stale are we vs SLA?

## Fix
- **A. Destination IAM:** `gcloud projects get-iam-policy $PROJECT_ID --flatten=bindings --filter="bindings.members:$FIVETRAN_SA"` - must include `roles/bigquery.user`. Re-run `bash scripts/01_bootstrap.sh` (idempotent). Check `audit_logs` for who removed it (see query below).
- **B. Policy tags:** `python governance/setup_policy_tags.py` (grants system readers on every tag, including new ones).
- **C. Source credentials:** ask the Salesforce admin to re-authorise; in Fivetran > connector > Setup > *Re-authorize*.
- **D. API limits:** lower sync frequency or move syncs off-peak; ask Salesforce admin about the daily API allocation.

## Verify
- Fivetran: trigger **Sync now**, wait for green.
- `python monitoring/monitor.py --only fivetran,freshness` shows no alerts.

## Follow-up
- Who changed IAM? `SELECT timestamp, protopayload_auditlog.authenticationInfo.principalEmail, protopayload_auditlog.methodName FROM audit_logs.cloudaudit_googleapis_com_activity WHERE DATE(timestamp) >= CURRENT_DATE() - 7 AND protopayload_auditlog.methodName LIKE '%SetIamPolicy%' ORDER BY timestamp DESC`
- Postmortem if SLA was breached.
