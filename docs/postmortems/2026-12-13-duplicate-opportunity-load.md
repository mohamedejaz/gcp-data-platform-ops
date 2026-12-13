# Postmortem: Duplicate load doubled the opportunity table

| | |
|---|---|
| Date | 2026-12-13 |
| Severity | SEV3 - caught before reaching dashboards |
| Duration | detected 18:55 -> resolved 19:01 UTC (about 6 minutes) |
| Author | Mohamed Ejaz |
| Runbook used | RB-05 Volume anomaly / duplicates |
| Type | Planned incident drill |

## Summary
A bad load inserted all 1,200 opportunity rows a second time, doubling `salesforce.opportunity` to 2,400 rows.
Three independent controls caught it: the platform monitor's volume check, dbt source tests and the Dataplex
uniqueness rule. dbt skipped every downstream model, so **no duplicated revenue reached the marts or dashboards**.
The duplicates were removed and all checks returned to green.

## Impact
- Raw table `salesforce.opportunity` held 1,200 duplicate rows for about 6 minutes.
- Marts were **not** updated with bad data: dbt skipped 12 downstream models after the failed test. Marts kept the
  last good data (slightly stale, never wrong).
- No user-facing impact.

## Timeline (UTC)
| Time | Event |
|------|-------|
| ~18:54 | `INSERT INTO salesforce.opportunity SELECT * FROM salesforce.opportunity` - 1,200 rows affected (simulated bad load) |
| 18:55 | Monitor `volume` WARNING: row count changed +100% (1,200 -> 2,400) |
| 18:57 | `dbt build --target prod`: `source_unique_salesforce_opportunity_id` FAIL (1,200 duplicate ids); result PASS=14 ERROR=1 **SKIP=12** |
| ~18:58 | Dataplex `dq-opportunity` scan started to confirm with the `id-unique` rule |
| ~18:59 | Fix: table rebuilt with `SELECT DISTINCT`; row count verified back at 1,200 |
| 19:01 | `dbt build --target prod`: PASS=27 ERROR=0 SKIP=0; monitor volume check: 0 alerts |

## Root cause
A process wrote directly into a Fivetran-managed raw table, outside Fivetran. (Fivetran itself merges on primary key
and would not create duplicates.) Raw tables were writable by more identities than necessary.

## What went well
- Defence in depth: three separate checks caught it, and dbt tests acted as a **circuit breaker** that stopped bad data
  from propagating.
- Clear diagnosis: the volume alert gave before/after counts, the dbt test gave the duplicate count.

## What didn't go well
- The volume alert is a WARNING, so it does not trigger the email alert (CRITICAL only). Detection relied on someone running dbt or reading logs.
- Open question: the monitor re-run straight after the fix showed 0 alerts instead of the expected -50% "recovery"
  change. Possibly table metadata row counts lag briefly after `CREATE OR REPLACE`; to confirm on the next hourly run.

## Action items
| Action | Type | Owner | Status |
|--------|------|-------|--------|
| Only the Fivetran service account may write to raw datasets; remove other writers | Prevent | Data Platform | Open |
| Add a primary-key duplicate check to the monitor and raise it as CRITICAL (emails) | Detect | Data Platform | Open |
| Alert on dbt prod test failures (not just monitor alerts) | Detect | Data Platform / Data Eng | Open |
| For real Fivetran tables, recover with a table re-sync or BigQuery time travel (`FOR SYSTEM_TIME AS OF`), not manual dedupe | Respond | Data Platform | Documented in RB-05 |
