# RB-06 Cost spike / runaway query

**Detect:** monitor `cost`, budget alert email, `platform_ops.v_query_cost_daily` trending up.

## Triage
1. Who and what? `SELECT * FROM platform_ops.v_top_queries_7d LIMIT 20`
2. Common causes:
   | Pattern | Fix |
   |---------|-----|
   | `SELECT *` on a wide table | select only needed columns (columnar storage = you pay per column read) |
   | No partition filter on a partitioned table | add a `WHERE` on the partition column; set `require_partition_filter = TRUE` |
   | Dashboard refreshing a huge live query every few minutes | extract / materialise a smaller mart, raise refresh interval |
   | dbt model rebuilding full history every run | make it `incremental` |
   | Scheduled query gone wild | pause it, check owner |
3. Is it still running? `bq ls -j -a --max_results 20` then `bq cancel <job_id>` if needed.

## Fix (guardrails)
- Per-user/per-project **custom query quotas**: Console > IAM & Admin > Quotas > BigQuery API > "Query usage per day per user".
- `maximum_bytes_billed` in dbt profiles (already set) and in Tableau custom SQL where possible.
- Coach the user: share `docs/bigquery-standards.md`.
- Consider editions + reservations if spend is steady and high (see docs/feature-evaluations).

## Verify
- Next day's `v_query_cost_daily` back to baseline.
