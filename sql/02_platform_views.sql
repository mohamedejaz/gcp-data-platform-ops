-- Cost, performance and health views for the Tableau "Platform Health" dashboard.
-- NOTE: on-demand price per TiB varies by region and changes over time.
-- Check https://cloud.google.com/bigquery/pricing and update 6.25 below if needed.

-- Daily query cost per user / service account
CREATE OR REPLACE VIEW `{{PROJECT_ID}}.platform_ops.v_query_cost_daily` AS
SELECT
  DATE(creation_time) AS usage_date,
  user_email,
  COUNT(*) AS queries,
  ROUND(SUM(total_bytes_billed) / POW(1024, 3), 3) AS gb_billed,
  ROUND(SUM(total_bytes_billed) / POW(1024, 4) * 6.25, 4) AS est_cost_usd_on_demand,
  ROUND(SUM(total_slot_ms) / 1000 / 3600, 3) AS slot_hours
FROM `{{PROJECT_ID}}`.`region-{{REGION}}`.INFORMATION_SCHEMA.JOBS_BY_PROJECT
WHERE job_type = 'QUERY'
  AND (statement_type IS NULL OR statement_type != 'SCRIPT')   -- avoid double counting scripts
  AND creation_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 90 DAY)
GROUP BY 1, 2;

-- Most expensive queries of the last 7 days (who to coach on best practice)
CREATE OR REPLACE VIEW `{{PROJECT_ID}}.platform_ops.v_top_queries_7d` AS
SELECT
  creation_time, user_email, job_id, statement_type,
  ROUND(total_bytes_billed / POW(1024, 3), 3) AS gb_billed,
  ROUND(total_slot_ms / 1000, 1) AS slot_seconds,
  TIMESTAMP_DIFF(end_time, start_time, SECOND) AS duration_s,
  cache_hit,
  ARRAY_TO_STRING(ARRAY(SELECT CONCAT(t.dataset_id, '.', t.table_id) FROM UNNEST(referenced_tables) t), ', ')
    AS tables_read,
  LEFT(query, 500) AS query_preview
FROM `{{PROJECT_ID}}`.`region-{{REGION}}`.INFORMATION_SCHEMA.JOBS_BY_PROJECT
WHERE job_type = 'QUERY'
  AND (statement_type IS NULL OR statement_type != 'SCRIPT')
  AND creation_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 7 DAY)
ORDER BY total_bytes_billed DESC
LIMIT 100;

-- Failed jobs (permissions, quota, bad SQL) - often the first sign of an incident
CREATE OR REPLACE VIEW `{{PROJECT_ID}}.platform_ops.v_failed_jobs_7d` AS
SELECT creation_time, user_email, job_type, job_id, error_result.reason AS reason,
       error_result.message AS message
FROM `{{PROJECT_ID}}`.`region-{{REGION}}`.INFORMATION_SCHEMA.JOBS_BY_PROJECT
WHERE error_result IS NOT NULL
  AND creation_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 7 DAY);


-- Latest freshness status per table
CREATE OR REPLACE VIEW `{{PROJECT_ID}}.platform_ops.v_freshness_latest` AS
SELECT * FROM `{{PROJECT_ID}}.platform_ops.freshness_checks`
WHERE check_ts >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 7 DAY)
QUALIFY ROW_NUMBER() OVER (PARTITION BY table_ref ORDER BY check_ts DESC) = 1;

-- Latest Fivetran connector status
CREATE OR REPLACE VIEW `{{PROJECT_ID}}.platform_ops.v_connector_status_latest` AS
SELECT * FROM `{{PROJECT_ID}}.platform_ops.fivetran_connector_status`
WHERE check_ts >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 7 DAY)
QUALIFY ROW_NUMBER() OVER (PARTITION BY connection_id ORDER BY check_ts DESC) = 1;

-- Alerts in the last 24 hours
CREATE OR REPLACE VIEW `{{PROJECT_ID}}.platform_ops.v_alerts_24h` AS
SELECT * FROM `{{PROJECT_ID}}.platform_ops.alerts`
WHERE alert_ts >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 24 HOUR);

-- Which columns are protected, and by which policy tag (governance coverage)
CREATE OR REPLACE VIEW `{{PROJECT_ID}}.platform_ops.v_policy_tag_coverage` AS
SELECT dataset, table_name, column_name, data_type,
       ARRAY_LENGTH(policy_tags) > 0 AS is_tagged, ARRAY_TO_STRING(policy_tags, ',') AS policy_tags
FROM `{{PROJECT_ID}}.platform_ops.schema_snapshots`
WHERE snapshot_ts = (SELECT MAX(snapshot_ts) FROM `{{PROJECT_ID}}.platform_ops.schema_snapshots`);
