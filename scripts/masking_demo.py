"""
THE DEMO: runs the same query as each demo employee and shows what each one sees.

Uses service-account impersonation: you (the admin) briefly act as each demo
employee, exactly as BigQuery would see them. No passwords, no key files.

    python scripts/masking_demo.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import google.auth  # noqa: E402
from google.auth import impersonated_credentials  # noqa: E402
from google.cloud import bigquery  # noqa: E402

from lib.common import location, project, raw_dataset  # noqa: E402

SCOPES = ["https://www.googleapis.com/auth/cloud-platform"]

PII_QUERY = """
SELECT c.id, c.email, a.name AS company, a.annual_revenue
FROM `{p}.{d}.contact` c
JOIN `{p}.{d}.account` a ON a.id = c.account_id
WHERE c.email IS NOT NULL
ORDER BY c.id
LIMIT 3"""

MASKED_QUERY = """
SELECT contact_id, email_hash, phone_last4, birth_year, mailing_city
FROM `{p}.marts.contacts_masked`
ORDER BY contact_id
LIMIT 3"""

SAFE_QUERY = """
SELECT id, title, mailing_city
FROM `{p}.{d}.contact`
ORDER BY id
LIMIT 3"""


def client_as(email):
    source, _ = google.auth.default(scopes=SCOPES)
    if email.endswith(".gserviceaccount.com"):
        creds = impersonated_credentials.Credentials(
            source_credentials=source, target_principal=email, target_scopes=SCOPES, lifetime=600)
    else:  # a real person's account can't be impersonated; fall back to yourself
        print(f"  (note: {email} is not a service account - running as yourself instead)")
        creds = source
    return bigquery.Client(project=project(), location=location(), credentials=creds)


def show(title, email, sql):
    print(f"\n=== {title}  ({email})")
    try:
        rows = list(client_as(email).query(sql.format(p=project(), d=raw_dataset())).result())
    except Exception as e:  # access denied is an expected, demo-worthy outcome
        msg = getattr(e, "message", None) or str(e)
        print(f"  ACCESS DENIED -> {msg.splitlines()[0][:160]}")
        return
    if not rows:
        print("  (no rows)")
        return
    cols = list(rows[0].keys())
    widths = {c: max([len(c)] + [min(len(str(r[c])), 40) for r in rows]) for c in cols}
    print("  " + " | ".join(c.ljust(widths[c]) for c in cols))
    print("  " + "-+-".join("-" * widths[c] for c in cols))
    for r in rows:
        print("  " + " | ".join(str(r[c])[:40].ljust(widths[c]) for c in cols))


def main():
    people = [("ANALYST    - no PII grants on raw data", os.environ["ANALYST_EMAIL"]),
              ("FINANCE    - Fine-Grained Reader on Email + Financial", os.environ["FINANCE_EMAIL"]),
              ("CONTRACTOR - no PII grants", os.environ["CONTRACTOR_EMAIL"])]
    print("1) SAME QUERY ON RAW PII, THREE PEOPLE:" + PII_QUERY.format(p=project(), d=raw_dataset()))
    for title, email in people:
        show(title, email, PII_QUERY)
    print("\n\n2) ANALYST uses the PSEUDONYMISED table instead (built by dbt):" + MASKED_QUERY.format(p=project()))
    show(people[0][0], people[0][1], MASKED_QUERY)
    print("\n\n3) CONTRACTOR, querying only non-PII columns (should work):")
    show(people[2][0], people[2][1], SAFE_QUERY)


if __name__ == "__main__":
    main()
