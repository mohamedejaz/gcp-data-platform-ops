# GCP Data Platform: Operations & PII Governance

A working enterprise data platform for a fictional SaaS company. It covers the platform engineer's
side of the stack: **BigQuery administration, Dataplex policy tags and PII masking, Fivetran ingestion
reliability, access lifecycle automation, monitoring, incident response and runbooks.**

> Salesforce -> **Fivetran** -> **BigQuery** (raw -> staging -> marts with **dbt**) -> **Tableau**,
> governed by **Dataplex / Knowledge Catalog** policy tags, watched by an hourly **Cloud Run** monitor,
> with every access change automated through `gcloud`/Python and logged.

Architecture diagram and design decisions: [docs/architecture.md](docs/architecture.md)

## Demo: same query, three people

`python scripts/masking_demo.py` impersonates each demo identity and runs the same query on raw Salesforce data.
Real output from this project:

```text
=== ANALYST    - no PII grants on raw data
  ACCESS DENIED -> User has neither fine-grained reader nor masked get permission to get data
                   protected by policy tag "Data Sensitivity : Financial"

=== FINANCE    - Fine-Grained Reader on Email + Financial
  id                 | email                     | company           | annual_revenue
  003000000000000000 | liam.tanaka0@example.com  | Nova Retail 30    | 305916547.31
  003000000000000001 | mia.jensen1@example.com   | Iron Logistics 79 | 219688893.65

=== CONTRACTOR - no PII grants
  ACCESS DENIED -> ... protected by policy tag "Data Sensitivity : Financial"

=== ANALYST reads the pseudonymised table instead (built by dbt as sa-dbt)
  contact_id         | email_hash                               | phone_last4    | birth_year
  003000000000000000 | 6d391e2be9619098ccfbb913cc9ea9bb3221da08 | XXXXXXXXXXX7520 | 1994-01-01
```

> BigQuery dynamic data masking requires a Google Cloud Organization; this project has none, so analysts get
> pseudonymised data from the pipeline instead (see [docs/access-matrix.md](docs/access-matrix.md)). With an
> Organization, `setup_policy_tags.py` creates query-time masking policies automatically.

## Results so far

| Area | Outcome |
|------|---------|
| Ingestion | Currently running on Fivetran-shaped seed data (`scripts/02_seed_fake_data.py`) while the Fivetran account is under review; Salesforce Developer org with sample data is ready to connect |
| PII governance | Taxonomy with 8 policy tags; 11 PII columns protected; even the platform admin is denied raw PII |
| Access lifecycle | Persona grants with approver, ticket and expiry; policy refusals (contractor > 30 days); offboarding with automatic re-scan proof; audit trail in `platform_ops.access_changes` |
| Access review | First review found the default Compute service account holding project **Editor**; replaced with `roles/run.builder`, redeploy verified, finding closed |
| dbt | 27 models and tests passing in prod, run as `sa-dbt` via impersonation (no keys) |
| Data quality | 5 Dataplex scans (3 quality, 2 profile), PII columns excluded from scanning |
| Monitoring | Hourly Cloud Run job + Cloud Scheduler; CRITICAL alerts emailed through Cloud Logging |
| Incidents | 3 drills, each detected, fixed and written up: [untagged PII column](docs/postmortems/2026-12-13-untagged-pii-column.md), [duplicate load](docs/postmortems/2026-12-13-duplicate-opportunity-load.md), [lost pipeline access](docs/postmortems/2026-12-13-dbt-lost-raw-access.md) |

## Platform Health dashboard (Tableau)

![Platform Health dashboard](docs/platform-health.png)

Freshness vs SLA, alerts by check, Dataplex data quality (the red bar is the duplicate-load drill being caught), query cost per identity, and the full access audit trail.

## What's in here

| Folder | What it does |
|--------|-------------|
| `scripts/` | Numbered setup scripts (`gcloud`, `bq`, Bash). Idempotent: safe to re-run |
| `governance/` | PII classification (`pii_columns.yaml`) and the script that creates the taxonomy, masking policies and column tags |
| `access/` | `bqaccess.py`: joiner / mover / leaver, expiry, quarterly access review. Persona-based access matrix |
| `monitoring/` | `monitor.py`: Fivetran health, freshness SLAs, volume anomalies, schema drift, untagged PII, cost guardrails |
| `sql/` | Ops tables and cost/performance views over `INFORMATION_SCHEMA` |
| `dataplex/` | Data quality and data profile scan specs |
| `dbt/` | Staging views + partitioned/clustered marts, tests, source freshness, dev/prod targets with SA impersonation |
| `drills/` | Six break-it-on-purpose incident drills |
| `runbooks/` | Eight runbooks + escalation matrix |
| `docs/` | Architecture, access matrix, BigQuery standards, feature evaluations, postmortems |

## Mapping to a Data Platform Engineer role

| Responsibility | Where it's demonstrated |
|----------------|------------------------|
| Fivetran monitoring, triage, troubleshooting | `monitoring/monitor.py` (REST API checks), RB-01, drills 3-4 |
| BigQuery IAM, service accounts, project/dataset structure | `scripts/01_bootstrap.sh`, `docs/architecture.md` identities table |
| Cost and performance management | `sql/02_platform_views.sql`, dbt partitioning/clustering, bytes-billed caps, RB-06, drill 5 |
| Best-practice guidance and feature adoption | `docs/bigquery-standards.md`, `docs/feature-evaluations/` |
| Dataplex policy tags, taxonomies, PII masking | `governance/`, masking demo above |
| Fine-Grained Reader / Masked Reader, least privilege | `access/personas.yaml`, `docs/access-matrix.md` |
| User lifecycle (onboarding, role change, offboarding) | `access/bqaccess.py` grant / change / offboard / expire |
| Auditable access administration | `platform_ops.access_changes`, audit log sink, `bqaccess review` |
| Completeness and freshness before consumers notice | freshness SLAs, volume checks, Dataplex DQ, `dbt source freshness` |
| Incident response, RCA, runbooks | `runbooks/`, `drills/`, `docs/postmortems/` |
| gcloud CLI + Python/Bash automation | everything in `scripts/`, `access/`, `monitoring/` |
| dbt environments and access (nice-to-have) | `dbt/profiles.yml` dev vs prod, impersonation |
| Tableau (nice-to-have) | Platform Health + Sales dashboards, masking carried through to BI |
| Salesforce pipelines (nice-to-have) | Fivetran Salesforce connector |

## Quick start
Short version (Google Cloud Shell):

```bash
cp config.example.env config.env      # fill it in
bash scripts/setup_python.sh && source ~/venv/bin/activate && source config.env
bash scripts/01_bootstrap.sh          # platform foundations
# connect Fivetran (or: python scripts/02_seed_fake_data.py)
bash scripts/03_after_ingestion.sh    # governance, ops tables, your access
python access/bqaccess.py grant $ANALYST_EMAIL --persona analyst --approver $ADMIN_EMAIL --ticket ACC-1
python scripts/masking_demo.py
cd dbt && dbt build --target prod --profiles-dir . && cd ..
python monitoring/monitor.py
bash scripts/04_dataplex_scans.sh
bash scripts/05_deploy_monitor.sh
```

Tear down: `bash scripts/99_teardown.sh`
