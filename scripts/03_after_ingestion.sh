#!/usr/bin/env bash
# STEP 3 - Run once the raw Salesforce data has landed in BigQuery (via Fivetran or the seed script).
# Grants pipeline access to the raw dataset, applies PII governance, creates platform tables/views,
# and gives you (the admin) the platform_admin persona.
source "$(dirname "$0")/_common.sh"

if ! bq --project_id="$PROJECT_ID" show --dataset "${PROJECT_ID}:${RAW_DATASET}" >/dev/null 2>&1; then
  echo "Dataset ${RAW_DATASET} not found yet. Wait for the first Fivetran sync (or run the seed script)." >&2
  exit 1
fi

step "Pipelines that read the raw dataset"
dataset_role "$RAW_DATASET" READER "serviceAccount:${SA_DBT}"
dataset_role "$RAW_DATASET" READER "serviceAccount:${SA_MONITOR}"
dataset_role "$RAW_DATASET" READER "serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-dataplex.iam.gserviceaccount.com"

step "PII governance: taxonomy, policy tags, masking rules, column tags"
python governance/setup_policy_tags.py

step "Platform tables and cost/health views"
bq --project_id="$PROJECT_ID" --location="$BQ_LOCATION" query --nouse_legacy_sql \
  "$(render_sql sql/01_platform_tables.sql)" 2>&1 | grep -v -i warning | tail -3
bq --project_id="$PROJECT_ID" --location="$BQ_LOCATION" query --nouse_legacy_sql \
  "$(render_sql sql/02_platform_views.sql)" 2>&1 | grep -v -i warning | tail -3
echo "    platform_ops tables and views created"

step "Your own access: platform_admin persona (you see PII MASKED, like everyone else)"
python access/bqaccess.py grant "$ADMIN_EMAIL" --persona platform_admin \
  --approver "$ADMIN_EMAIL" --ticket SETUP-001 --days 365

echo; echo "STEP 3 COMPLETE. Next: grant the demo personas (see the guide, Part 5)."
