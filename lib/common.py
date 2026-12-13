"""Shared helpers: settings, BigQuery client, logging, safe appends."""
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
ON_CLOUD_RUN = bool(os.environ.get("CLOUD_RUN_JOB") or os.environ.get("K_SERVICE"))


def env(name, default=None, required=True):
    value = os.environ.get(name, default)
    if required and not value:
        sys.exit(f"Missing setting {name}. Did you run:  source config.env  ?")
    return value


def project():
    return env("PROJECT_ID")


def location():
    return env("BQ_LOCATION", "europe-west1")


def raw_dataset():
    return env("RAW_DATASET", "salesforce")


def load_yaml(relative_path):
    with open(ROOT / relative_path) as f:
        text = f.read()
    # allow ${RAW_DATASET}-style placeholders in config files
    text = os.path.expandvars(text)
    return yaml.safe_load(text)


def bq_client():
    from google.cloud import bigquery
    return bigquery.Client(project=project(), location=location())


def now_utc():
    return datetime.datetime.now(datetime.timezone.utc)


def iso(ts):
    return ts.isoformat() if ts else None


def current_account():
    """Who is running this script (for the audit trail)."""
    if os.environ.get("RUN_AS"):
        return os.environ["RUN_AS"]
    try:
        out = subprocess.run(["gcloud", "config", "get-value", "account"],
                             capture_output=True, text=True, check=True)
        return out.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def log(severity, message, **fields):
    """Pretty output in Cloud Shell; structured JSON on Cloud Run (so alerts can key off severity)."""
    if ON_CLOUD_RUN:
        print(json.dumps({"severity": severity, "message": message, **fields}, default=str), flush=True)
    else:
        icon = {"INFO": "  ", "WARNING": "! ", "ERROR": "X ", "CRITICAL": "X "}.get(severity, "  ")
        extra = "  " + json.dumps(fields, default=str) if fields else ""
        print(f"{icon}[{severity}] {message}{extra}", flush=True)


def append_rows(client, table_id, rows, schema, partition_field=None):
    """Append rows with a (free) load job instead of streaming inserts. Creates the table if needed."""
    from google.cloud import bigquery
    if not rows:
        return
    cfg = bigquery.LoadJobConfig(
        schema=schema,
        write_disposition="WRITE_APPEND",
        create_disposition="CREATE_IF_NEEDED",
        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
    )
    if partition_field:
        cfg.time_partitioning = bigquery.TimePartitioning(field=partition_field)
    client.load_table_from_json(rows, table_id, job_config=cfg).result()


def run(cmd, check=True):
    """Run a shell command (list form) and return stdout."""
    result = subprocess.run(cmd, capture_output=True, text=True)
    if check and result.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\n{result.stderr.strip()}")
    return result.stdout
