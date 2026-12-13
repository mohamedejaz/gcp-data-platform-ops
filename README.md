# GCP Data Platform: Operations & PII Governance

A working enterprise data platform for a fictional SaaS company. It covers the platform engineer's
side of the stack: **BigQuery administration, Dataplex policy tags and PII masking, Fivetran ingestion
reliability, access lifecycle automation, monitoring, incident response and runbooks.**

> Salesforce -> **Fivetran** -> **BigQuery** (raw -> staging -> marts with **dbt**) -> **Tableau**,
> governed by **Dataplex / Knowledge Catalog** policy tags, watched by an hourly **Cloud Run** monitor,
> with every access change automated through `gcloud`/Python and logged.

Architecture diagram and design decisions: [docs/architecture.md](docs/architecture.md)

## Demo (2 minutes)
<!-- Put your Loom/YouTube link here -->
The same query, run by three people (`python scripts/masking_demo.py`, which impersonates each demo identity):

| Person | `SELECT email, annual_revenue ...` |
|--------|-------------------------------------------|
| Analyst | `Access Denied` on raw PII; reads `marts.contacts_masked` instead: `3f2a9c...` (SHA-256), `XXXXXXX4821` |
| Finance (Fine-Grained Reader on Email + Financial) | `aoife.murphy12@example.com`, `1250000.00` |
| Contractor (no PII grant) | `Access Denied: ... policy tag` |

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
Full beginner guide: see the build guide document. Short version (Google Cloud Shell):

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
