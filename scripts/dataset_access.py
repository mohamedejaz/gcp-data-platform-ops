"""Small helper used by the setup scripts: grant a dataset role to a member (idempotent).

    python scripts/dataset_access.py --dataset staging --role WRITER --member serviceAccount:x@y.iam.gserviceaccount.com
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from google.cloud import bigquery  # noqa: E402

from lib.common import bq_client, log, project  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--role", required=True, choices=["READER", "WRITER", "OWNER"])
    ap.add_argument("--member", required=True, help="user:, group: or serviceAccount: prefix")
    a = ap.parse_args()
    kind, email = a.member.split(":", 1)
    entity = "groupByEmail" if kind == "group" else "userByEmail"
    client = bq_client()
    ds = client.get_dataset(f"{project()}.{a.dataset}")
    if any(e.entity_id == email and e.role == a.role for e in ds.access_entries):
        log("INFO", f"{a.dataset}: {email} already has {a.role}")
        return
    entries = list(ds.access_entries)
    entries.append(bigquery.AccessEntry(role=a.role, entity_type=entity, entity_id=email))
    ds.access_entries = entries
    client.update_dataset(ds, ["access_entries"])
    log("INFO", f"{a.dataset}: granted {a.role} to {email}")


if __name__ == "__main__":
    main()
