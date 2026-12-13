#!/usr/bin/env bash
# STEP 7 - Dataplex (Knowledge Catalog) data quality + data profile scans on the raw tables.
# Results are exported to platform_ops.dq_results for the Tableau dashboard.
source "$(dirname "$0")/_common.sh"

create_scan() {  # create_scan <type: data-quality|data-profile> <scan-id> <table> <spec-file>
  local type="$1" id="$2" table="$3" spec="$4"
  local rendered; rendered="$(mktemp --suffix=.yaml)"
  sed "s/__PROJECT_ID__/${PROJECT_ID}/g" "$spec" > "$rendered"
  if gcloud dataplex datascans describe "$id" --location="$REGION" >/dev/null 2>&1; then
    echo "    scan $id exists - updating spec"
    gcloud dataplex datascans update "$type" "$id" --location="$REGION" \
      "--${type}-spec-file=${rendered}" --quiet >/dev/null
  else
    gcloud dataplex datascans create "$type" "$id" --location="$REGION" \
      --data-source-resource="//bigquery.googleapis.com/projects/${PROJECT_ID}/datasets/${RAW_DATASET}/tables/${table}" \
      "--${type}-spec-file=${rendered}" --quiet >/dev/null
    echo "    created $type scan $id"
  fi
  gcloud dataplex datascans run "$id" --location="$REGION" --quiet >/dev/null
  echo "    started $id"
  rm -f "$rendered"
}

step "Data quality scans"
create_scan data-quality dq-opportunity opportunity dataplex/dq_opportunity.yaml
create_scan data-quality dq-account     account     dataplex/dq_account.yaml
create_scan data-quality dq-contact     contact     dataplex/dq_contact.yaml

step "Data profile scans (PII columns excluded on purpose)"
create_scan data-profile profile-account account dataplex/profile_account.yaml
create_scan data-profile profile-contact contact dataplex/profile_contact.yaml

echo
echo "Scans are running (1-5 minutes). Watch them in the console:"
echo "  BigQuery > open a table > 'Data quality' and 'Data profile' tabs"
echo "  or: gcloud dataplex datascans jobs list --datascan=dq-opportunity --location=${REGION}"
