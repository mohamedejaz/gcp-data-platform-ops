# BigQuery standards and best practices (team guide)

## Structure
- Datasets by layer: `salesforce` (raw, Fivetran-owned) -> `staging` (views) -> `marts` (tables) ; `platform_ops`, `audit_logs` for operations.
- Every dataset has a description and labels `owner`, `env`. Every table built by dbt carries labels `owner`, `managed_by`.
- Dev work goes to `dbt_dev_*` datasets, never to shared ones.

## Cost
- **Never `SELECT *`** on wide tables. BigQuery bills per column read.
- **Preview data for free** with the table *Preview* tab, not `SELECT * LIMIT 10` (LIMIT does not reduce bytes scanned).
- **Dry run first** for anything big: `bq query --dry_run ...` or the console's "This query will process X" hint.
- Use `maximum_bytes_billed` in tools that support it (dbt profiles have 1-5 GB caps).
- Custom quotas cap daily bytes per user (IAM & Admin > Quotas).

## Partitioning and clustering
- Partition tables > ~1 GB that are filtered by date; use `DATE`/`TIMESTAMP` column partitioning (monthly granularity for small tables, to avoid too many tiny partitions).
- Set `require_partition_filter = TRUE` on large event tables.
- Cluster on the 1-4 columns most used in `WHERE` / `JOIN` after the partition filter (example: `fct_opportunities` partitioned by `close_date` month, clustered by `account_id, stage_name`).
- Check impact with the *Execution details* tab: bytes read before vs after.

## Query patterns
- Filter early, aggregate before joining big tables, avoid `ORDER BY` without `LIMIT` on large results.
- Prefer `APPROX_COUNT_DISTINCT` for exploration.
- Use `QUALIFY` instead of a subquery for "latest row per key".
- Materialise expensive, frequently reused logic as a mart (or a materialized view) instead of recomputing it in every dashboard.

## Security
- Grant on datasets (or groups), never project-wide data roles for humans.
- PII is protected by policy tags (`governance/pii_columns.yaml`). Derived tables do **not** inherit tags: keep PII in views, or re-tag.
- No service-account keys. Use impersonation / attached service accounts.

## Feature adoption process
New BigQuery/GCP features are evaluated with `docs/feature-evaluations/TEMPLATE.md`: test on our data, measure before/after (bytes, slot-ms, duration, cost), decide adopt / pilot / skip.
