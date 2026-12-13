#!/usr/bin/env bash
# Drill 4: someone "cleans up" IAM and removes dbt's read access to the raw dataset.
source "$(dirname "$0")/../scripts/_common.sh"
python - <<PY
import sys; sys.path.insert(0, ".")
from lib.common import bq_client, project
c = bq_client()
ds = c.get_dataset(f"{project()}.${RAW_DATASET}")
ds.access_entries = [e for e in ds.access_entries if e.entity_id != "${SA_DBT}"]
c.update_dataset(ds, ["access_entries"])
print("Removed sa-dbt from ${RAW_DATASET}. Now run:  cd dbt && dbt run --target prod --profiles-dir .")
PY
