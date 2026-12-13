# Runbooks

Short, step-by-step procedures for the incidents and requests this platform role owns.
Each one follows the same shape: **Detect → Triage → Fix → Verify → Follow-up**.

| ID | Runbook | Typical trigger |
|----|---------|-----------------|
| RB-01 | [Fivetran connector failure](RB-01-fivetran-connector-failure.md) | monitor `fivetran` CRITICAL, Fivetran email |
| RB-02 | [Freshness breach](RB-02-freshness-breach.md) | monitor `freshness` CRITICAL, `dbt source freshness` error |
| RB-03 | [Schema drift](RB-03-schema-drift.md) | monitor `schema_drift`, dbt model failure |
| RB-04 | [Untagged PII detected](RB-04-untagged-pii.md) | monitor `untagged_pii` CRITICAL |
| RB-05 | [Volume anomaly / duplicates](RB-05-volume-anomaly.md) | monitor `volume`, dbt `unique` test failure |
| RB-06 | [Cost spike / runaway query](RB-06-cost-spike.md) | monitor `cost`, budget email |
| RB-07 | [Access request (joiner / mover)](RB-07-access-request.md) | access ticket |
| RB-08 | [Offboarding and access review](RB-08-offboarding-and-review.md) | HR leaver ticket, quarterly review |
| - | [Escalation matrix](escalation.md) | who owns what |
