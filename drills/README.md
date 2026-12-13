# Incident drills: break the platform on purpose, then fix it like a pro

Every drill follows the same loop:

1. **Break it** (commands below)
2. **Detect it**: run `python monitoring/monitor.py` (or wait for the hourly job) and note what fired
3. **Respond** using the matching runbook in `runbooks/`
4. **Fix and verify**
5. **Write a postmortem** in `docs/postmortems/` using `TEMPLATE.md` (timeline, root cause, fix, prevention)

> Drills 1-3 change the raw tables. With **real Fivetran data**, use the "Fivetran version" of each step.
> With **seed data**, use the SQL files here. Run SQL with:
> `bq query --nouse_legacy_sql "$(sed "s/{{RAW}}/$RAW_DATASET/g" drills/<file>.sql)"`

| # | Incident | Break it | Should be caught by | Runbook |
|---|----------|----------|---------------------|---------|
| 1 | Schema drift + new PII column | Seed: `01_new_pii_column.sql`. Fivetran: in Salesforce Setup > Object Manager > Contact > Fields, add a custom text field "Personal Email", fill it on one contact, then sync | monitor `schema_drift` WARNING + `untagged_pii` CRITICAL | RB-03, RB-04 |
| 2 | Duplicate load / volume spike | Seed: `02_duplicate_rows.sql`. Fivetran: Re-sync is safe (Fivetran de-duplicates), so use the seed version on a copy table | monitor `volume` WARNING, dbt `unique` test fails, Dataplex `id-unique` fails | RB-05 |
| 3 | Stale data / freshness breach | Seed: `03_stale_data.sql`. Fivetran: Pause the connector in the Fivetran UI, then lower `max_lag_hours` in `monitoring/checks.yaml` to `0.1` | monitor `freshness` CRITICAL, `dbt source freshness` ERROR, Fivetran `paused` WARNING | RB-02 |
| 4 | Pipeline permission failure | `bash drills/04_break_dbt_permission.sh` (removes sa-dbt's read access on raw) then `dbt run --target prod` | dbt run fails with "Access Denied"; `v_failed_jobs_7d` shows it | RB-01 (same triage pattern) |
| 5 | Runaway / expensive query | `bash drills/05_expensive_query.sh` | blocked by `maximum_bytes_billed`; second query shows in `v_top_queries_7d` + monitor `cost` | RB-06 |
| 6 | Leaver still has access | Grant contractor, then `python access/bqaccess.py offboard <contractor email> --ticket HR-77` | offboard verifies zero access; `review` report proves it | RB-08 |

## Undo
- Drill 1: `ALTER TABLE ... DROP COLUMN personal_email` (seed), or tag it properly (better!).
- Drill 2/3: re-run `python scripts/02_seed_fake_data.py` then `bash scripts/03_after_ingestion.sh` (re-applies tags).
- Drill 4: `bash scripts/03_after_ingestion.sh` restores the grant.

> **If a drill's UPDATE/INSERT fails with "Access Denied" on a protected column:** that is column-level
> security doing its job. Either run that drill before applying governance, or grant yourself
> Fine-Grained Reader temporarily and log it as a *break-glass* action:
> `python access/bqaccess.py grant $ADMIN_EMAIL --persona finance --approver <you> --ticket BREAKGLASS-1 --days 1`
> then `revoke` it straight after. Mention this in the postmortem; interviewers like it.
