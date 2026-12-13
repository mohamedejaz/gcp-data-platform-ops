#!/usr/bin/env bash
# Shared by every setup script: load settings and check the basics.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [[ ! -f config.env ]]; then
  echo "config.env not found. Run:  cp config.example.env config.env  and fill it in." >&2
  exit 1
fi
# shellcheck disable=SC1091
source config.env

if [[ "$PROJECT_ID" == "my-data-platform-12345" ]]; then
  echo "Please put your real PROJECT_ID in config.env first." >&2
  exit 1
fi
if [[ "$ADMIN_EMAIL" == "you@gmail.com" ]]; then
  echo "Please put your own Google login email as ADMIN_EMAIL in config.env first." >&2
  exit 1
fi

if ! python -c "import google.cloud.bigquery, yaml" 2>/dev/null; then
  echo "Python libraries missing. Run:  bash scripts/setup_python.sh  then  source ~/venv/bin/activate" >&2
  exit 1
fi

gcloud config set project "$PROJECT_ID" --quiet >/dev/null 2>&1
PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"
export PROJECT_NUMBER
SA_DBT="sa-dbt@${PROJECT_ID}.iam.gserviceaccount.com"
SA_MONITOR="sa-monitor@${PROJECT_ID}.iam.gserviceaccount.com"
SA_TABLEAU="sa-tableau@${PROJECT_ID}.iam.gserviceaccount.com"
export SA_DBT SA_MONITOR SA_TABLEAU

step() { echo; echo "==> $*"; }

project_role() {  # project_role <member> <role>
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="$1" --role="$2" \
    --condition=None --quiet --format=none
  echo "    $2 -> $1"
}

dataset_role() {  # dataset_role <dataset> <READER|WRITER> <member>
  python scripts/dataset_access.py --dataset "$1" --role "$2" --member "$3"
}

render_sql() {  # render_sql <file>  -> prints SQL with placeholders filled in
  # drop full-line comments: a query starting with "--" is mistaken for a bq flag
  sed -e '/^[[:space:]]*--/d' -e "s/{{PROJECT_ID}}/${PROJECT_ID}/g" -e "s/{{REGION}}/${BQ_LOCATION,,}/g" "$1"
}
