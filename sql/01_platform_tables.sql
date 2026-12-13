-- Operational tables written by the monitor and bqaccess.
-- Partitioned by day so dashboards only scan recent data (cost best practice).
-- Placeholders {{PROJECT_ID}} are replaced by scripts/03_after_ingestion.sh

CREATE TABLE IF NOT EXISTS `{{PROJECT_ID}}.platform_ops.alerts` (
  alert_ts TIMESTAMP, check_name STRING, severity STRING, object STRING, message STRING, details STRING)
PARTITION BY DATE(alert_ts)
OPTIONS (description = 'Every alert raised by monitoring/monitor.py', partition_expiration_days = 400);

CREATE TABLE IF NOT EXISTS `{{PROJECT_ID}}.platform_ops.freshness_checks` (
  check_ts TIMESTAMP, table_ref STRING, last_loaded_at TIMESTAMP, lag_hours FLOAT64,
  max_lag_hours FLOAT64, status STRING)
PARTITION BY DATE(check_ts)
OPTIONS (description = 'Freshness SLA results per raw table', partition_expiration_days = 400);

CREATE TABLE IF NOT EXISTS `{{PROJECT_ID}}.platform_ops.table_volume` (
  snapshot_ts TIMESTAMP, dataset STRING, table_name STRING, row_count INT64)
PARTITION BY DATE(snapshot_ts)
OPTIONS (description = 'Row counts per raw table per monitor run', partition_expiration_days = 400);

CREATE TABLE IF NOT EXISTS `{{PROJECT_ID}}.platform_ops.schema_snapshots` (
  snapshot_ts TIMESTAMP, dataset STRING, table_name STRING, column_name STRING, data_type STRING,
  policy_tags ARRAY<STRING>)
PARTITION BY DATE(snapshot_ts)
OPTIONS (description = 'Column-level schema history, used for drift detection', partition_expiration_days = 400);

CREATE TABLE IF NOT EXISTS `{{PROJECT_ID}}.platform_ops.fivetran_connector_status` (
  check_ts TIMESTAMP, connection_id STRING, schema_name STRING, service STRING, setup_state STRING,
  sync_state STRING, update_state STRING, paused BOOL, succeeded_at TIMESTAMP, failed_at TIMESTAMP,
  warnings INT64, tasks INT64)
PARTITION BY DATE(check_ts)
OPTIONS (description = 'Fivetran connector status from the REST API', partition_expiration_days = 400);

CREATE TABLE IF NOT EXISTS `{{PROJECT_ID}}.platform_ops.access_changes` (
  changed_at TIMESTAMP, action STRING, principal STRING, persona STRING, resource STRING, role STRING,
  approver STRING, ticket STRING, expires_at TIMESTAMP, performed_by STRING)
PARTITION BY DATE(changed_at)
OPTIONS (description = 'Audit trail of every access change made by access/bqaccess.py');

CREATE TABLE IF NOT EXISTS `{{PROJECT_ID}}.platform_ops.access_review` (
  review_ts TIMESTAMP, principal STRING, principal_type STRING, resource_type STRING, resource STRING,
  role STRING, last_query_at TIMESTAMP, days_inactive INT64, flags STRING)
PARTITION BY DATE(review_ts)
OPTIONS (description = 'Periodic access review snapshots (bqaccess.py review)');
