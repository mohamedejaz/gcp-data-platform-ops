"""
STEP 2 (BACKUP PLAN ONLY) - create fake Salesforce-shaped data, in the same shape Fivetran produces.

Use this ONLY if you can't use Fivetran yet (trial expired, Salesforce signup problems)
or want to rehearse before connecting the real thing. With Fivetran working, skip it.
All names/emails are fake. Run BEFORE governance (it overwrites the tables).

    python scripts/02_seed_fake_data.py
"""
import datetime
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from google.cloud import bigquery  # noqa: E402

from lib.common import bq_client, location, log, project, raw_dataset  # noqa: E402

random.seed(42)
S = bigquery.SchemaField
FIRST = ["Aoife", "Liam", "Sofia", "Noah", "Emma", "Oisin", "Mia", "Jack", "Ava", "Conor", "Zara", "Ethan",
         "Grace", "Lucas", "Chloe", "Ravi", "Priya", "Tomas", "Elena", "Yusuf"]
LAST = ["Murphy", "Kelly", "Byrne", "Walsh", "Smith", "Garcia", "Nowak", "Rossi", "Khan", "Dubois", "Muller",
        "Silva", "Jensen", "OBrien", "Tanaka"]
INDUSTRIES = ["Technology", "Finance", "Healthcare", "Retail", "Manufacturing", "Energy", "Education"]
COUNTRIES = ["Ireland", "United Kingdom", "Germany", "France", "Netherlands", "Spain", "United States"]
STAGES = ["Prospecting", "Qualification", "Needs Analysis", "Proposal/Price Quote", "Negotiation/Review",
          "Closed Won", "Closed Lost"]
NOW = datetime.datetime.now(datetime.timezone.utc)


def sfid(prefix, n):
    return f"{prefix}{n:015d}"


def ts(days_ago_max):
    return (NOW - datetime.timedelta(days=random.randint(0, days_ago_max), minutes=random.randint(0, 1440))).isoformat()


def synced():
    return (NOW - datetime.timedelta(minutes=random.randint(5, 180))).isoformat()


def build():
    accounts, contacts, opps = [], [], []
    for i in range(300):
        name = f"{random.choice(['Blue', 'North', 'Green', 'Bright', 'Iron', 'Silver', 'Atlas', 'Nova'])} " \
               f"{random.choice(['Labs', 'Systems', 'Holdings', 'Analytics', 'Logistics', 'Health', 'Retail'])} {i}"
        accounts.append({
            "id": sfid("001", i), "name": name, "industry": random.choice(INDUSTRIES),
            "type": random.choice(["Customer", "Prospect", "Partner"]),
            "billing_country": random.choice(COUNTRIES),
            "annual_revenue": round(random.uniform(2e5, 5e8), 2),
            "number_of_employees": random.randint(5, 20000),
            "phone": f"+353 1 {random.randint(100, 999)} {random.randint(1000, 9999)}",
            "created_date": ts(1500), "is_deleted": False, "_fivetran_synced": synced()})
    for i in range(1500):
        fn, ln = random.choice(FIRST), random.choice(LAST)
        contacts.append({
            "id": sfid("003", i), "account_id": random.choice(accounts)["id"], "first_name": fn, "last_name": ln,
            "name": f"{fn} {ln}", "email": f"{fn}.{ln}{i}@example.com".lower(),
            "phone": f"+353 1 {random.randint(100, 999)} {random.randint(1000, 9999)}",
            "mobile_phone": f"+353 8{random.randint(3, 9)} {random.randint(100, 999)} {random.randint(1000, 9999)}",
            "birthdate": (datetime.date(1960, 1, 1) + datetime.timedelta(days=random.randint(0, 15000))).isoformat(),
            "mailing_street": f"{random.randint(1, 200)} {random.choice(['Main', 'High', 'Church', 'Mill'])} Street",
            "mailing_city": random.choice(["Dublin", "Cork", "London", "Berlin", "Paris", "Madrid"]),
            "mailing_country": random.choice(COUNTRIES),
            "title": random.choice(["CTO", "Head of Data", "Analyst", "VP Sales", "Engineer", "CFO"]),
            "lead_source": random.choice(["Web", "Partner", "Event", "Referral"]),
            "created_date": ts(1200), "is_deleted": random.random() < 0.02, "_fivetran_synced": synced()})
    for i in range(1200):
        stage = random.choice(STAGES)
        close = (NOW.date() + datetime.timedelta(days=random.randint(-540, 180))).isoformat()
        opps.append({
            "id": sfid("006", i), "account_id": random.choice(accounts)["id"],
            "name": f"Deal {i}", "stage_name": stage, "amount": round(random.uniform(1e3, 4e5), 2),
            "close_date": close, "is_won": stage == "Closed Won", "is_closed": stage.startswith("Closed"),
            "created_date": ts(900), "is_deleted": False, "_fivetran_synced": synced()})
    return accounts, contacts, opps


SCHEMAS = {
    "account": [S("id", "STRING"), S("name", "STRING"), S("industry", "STRING"), S("type", "STRING"),
                S("billing_country", "STRING"), S("annual_revenue", "FLOAT"), S("number_of_employees", "INTEGER"),
                S("phone", "STRING"), S("created_date", "TIMESTAMP"), S("is_deleted", "BOOLEAN"),
                S("_fivetran_synced", "TIMESTAMP")],
    "contact": [S("id", "STRING"), S("account_id", "STRING"), S("first_name", "STRING"), S("last_name", "STRING"),
                S("name", "STRING"), S("email", "STRING"), S("phone", "STRING"), S("mobile_phone", "STRING"),
                S("birthdate", "DATE"), S("mailing_street", "STRING"), S("mailing_city", "STRING"),
                S("mailing_country", "STRING"), S("title", "STRING"), S("lead_source", "STRING"),
                S("created_date", "TIMESTAMP"), S("is_deleted", "BOOLEAN"), S("_fivetran_synced", "TIMESTAMP")],
    "opportunity": [S("id", "STRING"), S("account_id", "STRING"), S("name", "STRING"), S("stage_name", "STRING"),
                    S("amount", "FLOAT"), S("close_date", "DATE"), S("is_won", "BOOLEAN"), S("is_closed", "BOOLEAN"),
                    S("created_date", "TIMESTAMP"), S("is_deleted", "BOOLEAN"), S("_fivetran_synced", "TIMESTAMP")],
}


def main():
    client = bq_client()
    ds_id = f"{project()}.{raw_dataset()}"
    ds = bigquery.Dataset(ds_id)
    ds.location = location()
    ds.description = "Raw Salesforce data (FAKE seed data, Fivetran-shaped)"
    client.create_dataset(ds, exists_ok=True)
    data = dict(zip(["account", "contact", "opportunity"], build()))
    for table, rows in data.items():
        cfg = bigquery.LoadJobConfig(schema=SCHEMAS[table], write_disposition="WRITE_TRUNCATE",
                                     source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON)
        client.load_table_from_json(rows, f"{ds_id}.{table}", job_config=cfg).result()
        log("INFO", f"Loaded {len(rows)} rows into {ds_id}.{table}")
    log("INFO", "Seed data ready. Next: bash scripts/03_after_ingestion.sh")


if __name__ == "__main__":
    main()
