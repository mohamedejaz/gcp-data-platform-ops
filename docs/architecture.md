# Architecture

```mermaid
flowchart LR
  subgraph Sources
    SF[Salesforce<br/>Developer org]
  end
  subgraph Ingestion
    FT[Fivetran<br/>Salesforce connector]
  end
  subgraph GCP["Google Cloud project (europe-west1)"]
    RAW[(BigQuery<br/>raw: salesforce)]
    STG[(staging<br/>dbt views)]
    MART[(marts<br/>dbt tables, PII-free)]
    OPS[(platform_ops<br/>alerts, freshness,<br/>access audit, cost views)]
    AUD[(audit_logs<br/>Cloud Audit Logs sink)]
    DPX[Dataplex / Knowledge Catalog<br/>policy tags + masking,<br/>DQ + profile scans, lineage]
    MON[Cloud Run job<br/>platform-monitor<br/>hourly via Scheduler]
    SM[Secret Manager<br/>Fivetran API key]
  end
  TB[Tableau<br/>Sales + Platform Health]

  SF --> FT --> RAW --> STG --> MART --> TB
  DPX -. governs .-> RAW
  DPX -. DQ results .-> OPS
  MON -- checks --> RAW
  MON -- Fivetran REST API --> FT
  SM --> MON
  MON --> OPS --> TB
  RAW -. audit events .-> AUD
```

## Identities (who runs what)

| Identity | Used by | Key permissions | Why |
|----------|---------|-----------------|-----|
| Fivetran SA (Fivetran-owned) | Fivetran | BigQuery User (project), Fine-Grained Reader on all tags | Creates/loads raw datasets; MERGE must read tagged columns |
| `sa-dbt` | dbt prod (impersonated, no key) | jobUser; READER raw; WRITER staging + marts | Builds models only |
| `sa-monitor` | Cloud Run monitor | jobUser, resourceViewer, metadataViewer; READER raw; WRITER platform_ops; secret accessor | Reads metadata + job history, writes results |
| `sa-tableau` | Tableau published sources (optional) | jobUser; READER marts + platform_ops | BI reads marts only, never raw |
| Dataplex service agent | DQ / profile scans | READER raw; WRITER platform_ops | Scans run without PII access (PII columns excluded) |
| Log sink writer | Audit log export | WRITER audit_logs | Writes audit logs |
| Humans | via personas | see `access/personas.yaml` | Granted, changed, expired, revoked by `bqaccess` |

## Design decisions (short ADRs)

1. **Single region `europe-west1`** - GDPR data residency; taxonomies, data policies and datasets must share a location.
2. **Policy tags + masking instead of separate "PII" datasets** - one copy of the data, access decided per column per person, enforced through views too.
3. **Marts are PII-free** - data minimisation; BI never needs raw PII, and tags do not propagate to derived tables.
4. **No service-account keys** - impersonation for dbt, attached SA for Cloud Run, OAuth for Tableau Desktop.
5. **Access by persona, with expiry** - prevents privilege creep, makes reviews possible.
6. **Monitor writes to BigQuery, not just logs** - history for trends, SLAs and the Platform Health dashboard.
7. **Load jobs, not streaming inserts, for ops tables** - free and immediately consistent for this volume.
