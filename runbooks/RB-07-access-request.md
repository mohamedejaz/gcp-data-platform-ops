# RB-07 Access request (joiner / mover)

## Rules
- Access is granted by **persona** (`access/personas.yaml`), never ad-hoc.
- Every grant needs an **approver** (line manager / data owner) and a **ticket**.
- Every grant **expires** (persona `max_days`). Unmasked PII (Fine-Grained Reader) needs the data owner's approval, not just the manager's.
- In a real company grant to **Google Groups**, not individuals (`--group`).

## Steps
1. Check the request names a persona. If it asks for "everything" or "admin", ask what task they need to do and map it to a persona.
2. Preview: `python access/bqaccess.py --dry-run grant <email> --persona <p> --approver <a> --ticket <t> --days <n>`
3. Apply: same command without `--dry-run`.
4. Mover: `python access/bqaccess.py change <email> --from <old> --to <new> --approver <a> --ticket <t>` (removes old access first: no privilege creep).
5. Reply on the ticket with what was granted and the expiry date.

## Verify
- Ask the user to run a test query, or check: `python access/bqaccess.py review` and find their rows.
- Audit trail: `SELECT * FROM platform_ops.access_changes WHERE principal LIKE '%<email>%' ORDER BY changed_at DESC`
