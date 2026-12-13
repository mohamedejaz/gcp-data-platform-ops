#!/usr/bin/env bash
# STEP 8 - Run the monitor automatically every hour: Cloud Run job + Cloud Scheduler.
# Fivetran API credentials go into Secret Manager (never into code or env files on the server).
source "$(dirname "$0")/_common.sh"
JOB=platform-monitor

SECRETS_FLAG=()
if [[ -n "${FIVETRAN_API_KEY}" && -n "${FIVETRAN_API_SECRET}" ]]; then
  step "Storing Fivetran API credentials in Secret Manager"
  for pair in "fivetran-api-key:${FIVETRAN_API_KEY}" "fivetran-api-secret:${FIVETRAN_API_SECRET}"; do
    name="${pair%%:*}"; value="${pair#*:}"
    if ! gcloud secrets describe "$name" >/dev/null 2>&1; then
      gcloud secrets create "$name" --replication-policy=automatic --quiet
    fi
    printf '%s' "$value" | gcloud secrets versions add "$name" --data-file=- --quiet >/dev/null
    gcloud secrets add-iam-policy-binding "$name" --member="serviceAccount:${SA_MONITOR}" \
      --role=roles/secretmanager.secretAccessor --quiet --format=none
    echo "    $name stored"
  done
  SECRETS_FLAG=(--set-secrets "FIVETRAN_API_KEY=fivetran-api-key:latest,FIVETRAN_API_SECRET=fivetran-api-secret:latest")
fi

step "Allowing Cloud Build to build the container from source"
project_role "serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" roles/run.builder || true

step "Building and deploying Cloud Run job '${JOB}' (first time takes 3-5 minutes)"
gcloud run jobs deploy "$JOB" --source . --region "$REGION" \
  --service-account "$SA_MONITOR" \
  --set-env-vars "PROJECT_ID=${PROJECT_ID},BQ_LOCATION=${BQ_LOCATION},RAW_DATASET=${RAW_DATASET},RUN_AS=${SA_MONITOR},SLACK_WEBHOOK_URL=${SLACK_WEBHOOK_URL}" \
  "${SECRETS_FLAG[@]}" \
  --max-retries 0 --task-timeout 900 --quiet

gcloud run jobs add-iam-policy-binding "$JOB" --region "$REGION" \
  --member "serviceAccount:${SA_MONITOR}" --role roles/run.invoker --quiet --format=none

step "Scheduling it every hour"
URI="https://run.googleapis.com/v2/projects/${PROJECT_ID}/locations/${REGION}/jobs/${JOB}:run"
if gcloud scheduler jobs describe "${JOB}-hourly" --location "$REGION" >/dev/null 2>&1; then
  gcloud scheduler jobs update http "${JOB}-hourly" --location "$REGION" --schedule "5 * * * *" \
    --time-zone "Europe/Dublin" --uri "$URI" --http-method POST \
    --oauth-service-account-email "$SA_MONITOR" --quiet >/dev/null
else
  gcloud scheduler jobs create http "${JOB}-hourly" --location "$REGION" --schedule "5 * * * *" \
    --time-zone "Europe/Dublin" --uri "$URI" --http-method POST \
    --oauth-service-account-email "$SA_MONITOR" --quiet >/dev/null
fi

step "Running it once now"
gcloud run jobs execute "$JOB" --region "$REGION" --wait --quiet || \
  echo "    The run reported a problem - check: Cloud Run > Jobs > ${JOB} > Logs"

echo; echo "STEP 8 COMPLETE. Next: create the email alert on ERROR logs (guide, Part 8)."
