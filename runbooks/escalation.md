# Escalation matrix

Coverage: business hours, primary contact = Data Platform Engineer (no formal on-call).

| Symptom | Likely layer | Owner | Platform engineer does |
|---------|-------------|-------|------------------------|
| Connector broken / failed / delayed | Ingestion | **Data Platform** | Triage + fix (RB-01) |
| Source system change (renamed field, API limits, expired password) | Source system | Salesforce admin / app owner | Diagnose, open ticket with evidence, apply Fivetran-side fix |
| BigQuery permission, quota, slot or cost problem | Platform | **Data Platform** | Fix (RB-06, RB-07) |
| PII classification question ("is this column PII?") | Governance | **Data Governance** (sets standard) | Apply the decided tag (RB-04) |
| IAM standard / exception request | Security | **Cloud Security** (sets policy) | Implement once approved |
| dbt model logic wrong, test failing on business rule | Transformation | **Data Engineering** | Confirm raw data is correct, hand over with query evidence |
| Dashboard number wrong but marts are right | BI | **Business Intelligence** | Show the mart query result that proves the data is correct |

**Rule of thumb:** prove which layer is wrong with one SQL query before escalating.
Raw correct + mart wrong = Data Engineering. Raw wrong = ingestion (us). Mart correct + dashboard wrong = BI.

**Comms:** post in #data-incidents at start ("investigating"), on each change of status, and at resolution.
Anything touching PII exposure: tell Data Governance + Cloud Security **immediately**, before fixing.
