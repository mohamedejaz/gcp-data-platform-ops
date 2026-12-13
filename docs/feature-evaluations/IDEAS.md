# Features worth evaluating (pick two, write them up with TEMPLATE.md)

1. **Partitioning & clustering recommender** - BigQuery suggests partition/cluster keys from your real query history (Recommender API, `recommender.googleapis.com` is already enabled). Compare a table before/after applying a recommendation.
2. **Materialized views** - put `mart_pipeline_monthly`-style aggregations in a materialized view; compare bytes/latency of the Tableau query.
3. **Editions + autoscaling reservations vs on-demand** - use `v_query_cost_daily.slot_hours` to estimate what the workload would cost on a reservation.
4. **Search indexes** - for needle-in-haystack lookups on large text columns (e.g. find a contact id in logs).
5. **Data policies directly on columns** - masking without a policy tag taxonomy; compare with the taxonomy approach used here.
6. **Dataplex dbt metadata import** - `gcloud alpha dataplex dbt metadata-jobs` imports dbt lineage, tests and metrics into the catalog.

Always check the current BigQuery release notes before writing one up; features and names change often.
