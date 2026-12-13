# RB-03 Schema drift (column added / removed / type changed)

**Detect:** monitor `schema_drift`, a dbt model failing with `Unrecognized name`, or Fivetran schema-change notice.

## Triage
1. What changed? Latest alerts: `SELECT * FROM platform_ops.v_alerts_24h WHERE check_name = 'schema_drift'`
2. **Added column** -> low risk for the pipeline, **high risk for privacy**. Is it personal data? If unsure -> treat as PII, go to **RB-04** first.
3. **Removed / renamed column** -> find dependent dbt models: `grep -rn "<column>" dbt/models`. Expect those to fail.
4. **Type changed** -> check casts in staging models; check Tableau extracts.
5. Who changed the source? Ask the Salesforce admin (Setup > Setup Audit Trail shows field changes).

## Fix
- Added + not PII: add it to the staging model if the business needs it (Data Engineering decision).
- Added + PII: RB-04 *before* anyone uses it.
- Renamed/removed: update the staging model to the new name (`coalesce(new_name, old_name)` during transition), run `dbt build`.
- Consider Fivetran's schema-change setting for the connector (Allow all / Allow columns / Block all). For PII-heavy sources, **Block new tables** + review new columns is the safer default.

## Verify
- `dbt build --target prod` green; next monitor run shows no new drift (the new snapshot is the new baseline).
