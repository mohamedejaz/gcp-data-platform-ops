# RB-02 Freshness breach

**Detect:** monitor `freshness` CRITICAL, `dbt source freshness` ERROR, or a stakeholder says "the dashboard is old".

## Triage
1. Which tables? `SELECT * FROM platform_ops.v_freshness_latest WHERE status = 'BREACH'`
2. Is the connector running? `SELECT * FROM platform_ops.v_connector_status_latest` (paused? failed? delayed?)
   - Failed/broken -> **RB-01**.
   - Paused -> who paused it and why (Fivetran > Account > Activity log). Unpause if unintended.
   - Delayed / syncing for a long time -> big historical re-sync or source API throttling. Check sync history.
   - All green but data old -> the *source* has no new records (weekend? source outage?). Confirm with the source owner before calling it an incident.
3. Downstream: which dashboards read these tables? Tell BI owners the data is stale and the expected fix time.

## Fix
- Restart / unpause sync, fix root cause via RB-01.
- After the load: `cd dbt && dbt build --target prod --profiles-dir .` to refresh marts.

## Verify
- `dbt source freshness --target prod --profiles-dir .` passes.
- monitor `--only freshness` is clean.

## Follow-up
- If the SLA itself was wrong (e.g. source only updates daily), change `monitoring/checks.yaml` and record the decision.
