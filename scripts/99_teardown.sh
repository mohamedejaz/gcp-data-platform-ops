#!/usr/bin/env bash
# Stop ALL costs: deletes the whole Google Cloud project (after a 30-day grace period
# during which you can restore it). Pause/delete the Fivetran connector in Fivetran yourself.
source "$(dirname "$0")/_common.sh"
echo "This will DELETE project ${PROJECT_ID} and everything in it."
read -r -p "Type the project ID to confirm: " answer
if [[ "$answer" == "$PROJECT_ID" ]]; then
  gcloud projects delete "$PROJECT_ID"
else
  echo "Cancelled."
fi
