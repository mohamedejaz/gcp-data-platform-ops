# RB-08 Offboarding (leaver) and periodic access review

## Leaver (same day as HR notice)
1. `python access/bqaccess.py --dry-run offboard <email> --ticket <HR ticket>` - see everything they hold.
2. `python access/bqaccess.py offboard <email> --ticket <HR ticket>` - removes project roles, dataset access, policy-tag and masking grants, then **re-scans and prints VERIFIED**.
3. Check for things they *own*: scheduled queries (BigQuery > Scheduled queries), saved queries, service-account keys they created. Transfer ownership.
4. Paste the VERIFIED line into the HR ticket as evidence.

## Expiry sweep (weekly)
- `python access/bqaccess.py expire` revokes every persona grant whose expiry has passed.
  (Project-level roles also expire on their own through the IAM condition set at grant time.)

## Quarterly access review
1. `python access/bqaccess.py review` -> `reports/access_review_<date>.csv` + `platform_ops.access_review`.
2. Focus on flags:
   - `UNMASKED_PII` + `PII_ACCESS_UNUSED_90D` -> revoke unless the owner re-justifies.
   - `INDIVIDUAL_GRANT` -> move to a group.
   - `BROAD_ROLE` (Owner/Editor) -> should be break-glass only.
3. Send each data owner their list to confirm or revoke; record decisions in the ticket.
