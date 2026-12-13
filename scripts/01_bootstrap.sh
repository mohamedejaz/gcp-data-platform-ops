#!/usr/bin/env bash
# STEP 1 - Build the empty platform: APIs, datasets, service accounts, IAM, audit logs, budget.
# Safe to re-run.
source "$(dirname "$0")/_common.sh"

step "Enabling Google Cloud APIs (takes ~1 minute)"
gcloud services enable \
  bigquery.googleapis.com bigquerydatapolicy.googleapis.com datacatalog.googleapis.com \
  dataplex.googleapis.com datalineage.googleapis.com \
  run.googleapis.com cloudscheduler.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com secretmanager.googleapis.com \
  logging.googleapis.com monitoring.googleapis.com billingbudgets.googleapis.com \
  cloudresourcemanager.googleapis.com iam.googleapis.com recommender.googleapis.com

step "Creating BigQuery datasets in ${BQ_LOCATION}"
make_ds() {  # make_ds <name> <description> [extra bq flags...]
  local name="$1" desc="$2"; shift 2
  if bq --project_id="$PROJECT_ID" show --dataset "${PROJECT_ID}:${name}" >/dev/null 2>&1; then
    echo "    ${name} exists"
  else
    bq --project_id="$PROJECT_ID" --location="$BQ_LOCATION" mk --dataset \
      --description "$desc" --label "owner:data-platform" --label "env:prod" "$@" "${PROJECT_ID}:${name}"
  fi
}
make_ds staging       "dbt staging layer: cleaned views over raw Fivetran data"
make_ds marts         "dbt marts: business-ready, PII-free tables for BI"
make_ds platform_ops  "Platform operations: monitoring, alerts, access audit, cost views"
make_ds audit_logs    "Cloud Audit Logs for BigQuery / Data Catalog (90-day retention)" \
  --default_partition_expiration 7776000

step "Creating service accounts (one per tool = least privilege + clear audit trail)"
make_sa() {
  if gcloud iam service-accounts describe "$1@${PROJECT_ID}.iam.gserviceaccount.com" >/dev/null 2>&1; then
    echo "    $1 exists"
  else
    gcloud iam service-accounts create "$1" --display-name "$2" --quiet
  fi
}
make_sa sa-dbt     "dbt transformations (prod)"
make_sa sa-monitor "Platform monitor (Cloud Run job)"
make_sa sa-tableau "Tableau published data sources"
# Demo "employees": if the persona emails are service accounts in this project, create them
DEMO_SAS=()
for email in "$ANALYST_EMAIL" "$FINANCE_EMAIL" "$CONTRACTOR_EMAIL"; do
  if [[ "$email" == *"@${PROJECT_ID}.iam.gserviceaccount.com" ]]; then
    make_sa "${email%%@*}" "Demo employee for the masking demo"
    DEMO_SAS+=("$email")
  fi
done
sleep 10  # new service accounts take a few seconds to become usable in IAM

step "Project-level roles (only what each tool needs)"
project_role "serviceAccount:${SA_DBT}"     roles/bigquery.jobUser
project_role "serviceAccount:${SA_MONITOR}" roles/bigquery.jobUser
project_role "serviceAccount:${SA_MONITOR}" roles/bigquery.resourceViewer   # read INFORMATION_SCHEMA.JOBS
project_role "serviceAccount:${SA_MONITOR}" roles/bigquery.metadataViewer   # read schemas / row counts
project_role "serviceAccount:${SA_TABLEAU}" roles/bigquery.jobUser

step "Dataset-level roles"
dataset_role staging      WRITER "serviceAccount:${SA_DBT}"
dataset_role marts        WRITER "serviceAccount:${SA_DBT}"
dataset_role platform_ops WRITER "serviceAccount:${SA_MONITOR}"
dataset_role marts        READER "serviceAccount:${SA_TABLEAU}"
dataset_role platform_ops READER "serviceAccount:${SA_TABLEAU}"

step "Let you (the admin) impersonate the service accounts - no key files needed"
for sa in "$SA_DBT" "$SA_MONITOR" "${DEMO_SAS[@]}"; do
  gcloud iam service-accounts add-iam-policy-binding "$sa" \
    --member="user:${ADMIN_EMAIL}" --role=roles/iam.serviceAccountTokenCreator --quiet --format=none
  echo "    tokenCreator on ${sa} -> ${ADMIN_EMAIL}"
done

step "Dataplex service agent (runs the data quality / profile scans)"
gcloud beta services identity create --service=dataplex.googleapis.com --quiet >/dev/null 2>&1 || true
DATAPLEX_SA="service-${PROJECT_NUMBER}@gcp-sa-dataplex.iam.gserviceaccount.com"
dataset_role platform_ops WRITER "serviceAccount:${DATAPLEX_SA}" || \
  echo "    (Dataplex agent not ready yet - re-run this script in a minute)"

step "Sending BigQuery + Data Catalog audit logs to BigQuery (who accessed what)"
SINK=bq-audit-to-bigquery
FILTER='protoPayload.serviceName="bigquery.googleapis.com" OR protoPayload.serviceName="datacatalog.googleapis.com" OR protoPayload.serviceName="bigquerydatapolicy.googleapis.com"'
if ! gcloud logging sinks describe "$SINK" >/dev/null 2>&1; then
  gcloud logging sinks create "$SINK" \
    "bigquery.googleapis.com/projects/${PROJECT_ID}/datasets/audit_logs" \
    --log-filter="$FILTER" --use-partitioned-tables --quiet
fi
WRITER="$(gcloud logging sinks describe "$SINK" --format='value(writerIdentity)')"
dataset_role audit_logs WRITER "$WRITER"

step "Budget alert (${BUDGET_AMOUNT} ${BUDGET_CURRENCY}/month at 50/90/100%)"
BILLING="$(gcloud billing projects describe "$PROJECT_ID" --format='value(billingAccountName)' | sed 's#billingAccounts/##')"
if [[ -n "$BILLING" ]] && ! gcloud billing budgets list --billing-account="$BILLING" \
     --format='value(displayName)' 2>/dev/null | grep -q "^data-platform-budget$"; then
  gcloud billing budgets create --billing-account="$BILLING" --display-name="data-platform-budget" \
    --budget-amount="${BUDGET_AMOUNT}${BUDGET_CURRENCY}" --filter-projects="projects/${PROJECT_ID}" \
    --threshold-rule=percent=0.5 --threshold-rule=percent=0.9 --threshold-rule=percent=1.0 --quiet \
    || echo "    Could not create the budget automatically - create it in Billing > Budgets & alerts."
else
  echo "    Budget exists (or no billing account found)."
fi

if [[ -n "${FIVETRAN_SA}" ]]; then
  step "Fivetran service account: BigQuery User on the project"
  project_role "serviceAccount:${FIVETRAN_SA}" roles/bigquery.user
else
  echo; echo "NOTE: FIVETRAN_SA is empty. After you set up the Fivetran destination, put its"
  echo "      service account email in config.env and run this script again."
fi

echo; echo "STEP 1 COMPLETE."
