"""
bqaccess - BigQuery + Dataplex access lifecycle tool (joiner / mover / leaver + reviews).

Every change is checked against access/personas.yaml and written to
platform_ops.access_changes, so there is always an audit trail.

EXAMPLES
  # Joiner: give someone the analyst persona for 90 days
  python access/bqaccess.py grant jane@gmail.com --persona analyst \\
        --approver manager@gmail.com --ticket ACC-101 --days 90

  # Mover: change role
  python access/bqaccess.py change jane@gmail.com --from analyst --to finance \\
        --approver cfo@gmail.com --ticket ACC-102

  # Leaver: remove ALL BigQuery/Dataplex access and prove it
  python access/bqaccess.py offboard jane@gmail.com --ticket ACC-103

  # Who has access to what? (writes reports/access_review_<date>.csv)
  python access/bqaccess.py review

  # Remove every grant whose expiry date has passed
  python access/bqaccess.py expire

  Add --group to treat the email as a Google Group, and --dry-run to preview.
"""
import argparse
import csv
import datetime
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from google.cloud import bigquery  # noqa: E402

from lib import governance as gov  # noqa: E402
from lib.common import (ROOT, append_rows, bq_client, current_account, iso, load_yaml,  # noqa: E402
                        location, log, now_utc, project, run)

LOG_TABLE = "platform_ops.access_changes"
LOG_SCHEMA = [
    bigquery.SchemaField("changed_at", "TIMESTAMP"),
    bigquery.SchemaField("action", "STRING"),
    bigquery.SchemaField("principal", "STRING"),
    bigquery.SchemaField("persona", "STRING"),
    bigquery.SchemaField("resource", "STRING"),
    bigquery.SchemaField("role", "STRING"),
    bigquery.SchemaField("approver", "STRING"),
    bigquery.SchemaField("ticket", "STRING"),
    bigquery.SchemaField("expires_at", "TIMESTAMP"),
    bigquery.SchemaField("performed_by", "STRING"),
]
REVIEW_SCHEMA = [
    bigquery.SchemaField("review_ts", "TIMESTAMP"),
    bigquery.SchemaField("principal", "STRING"),
    bigquery.SchemaField("principal_type", "STRING"),
    bigquery.SchemaField("resource_type", "STRING"),
    bigquery.SchemaField("resource", "STRING"),
    bigquery.SchemaField("role", "STRING"),
    bigquery.SchemaField("last_query_at", "TIMESTAMP"),
    bigquery.SchemaField("days_inactive", "INTEGER"),
    bigquery.SchemaField("flags", "STRING"),
]
LEGACY_TO_IAM = {"READER": "roles/bigquery.dataViewer", "WRITER": "roles/bigquery.dataEditor",
                 "OWNER": "roles/bigquery.dataOwner"}
WATCHED_PROJECT_ROLE_PREFIXES = ("roles/bigquery", "roles/datacatalog", "roles/bigquerydatapolicy",
                                 "roles/dataplex")


class Ctx:
    def __init__(self, dry_run):
        self.dry = dry_run
        self.bq = bq_client()
        self.ptm, self.dpc = gov.clients()
        self.tax = gov.find_taxonomy(self.ptm)
        if self.tax is None:
            sys.exit("Policy-tag taxonomy not found. Run governance/setup_policy_tags.py first.")
        self.tags = gov.tag_map(self.ptm, self.tax)
        self.policies = gov.data_policies_by_tag(self.dpc)
        self.personas = load_yaml("access/personas.yaml")["personas"]
        self.pending_log = []

    def record(self, action, principal, persona="", resource="", role="", approver="", ticket="",
               expires_at=None):
        self.pending_log.append({
            "changed_at": iso(now_utc()), "action": action, "principal": principal, "persona": persona,
            "resource": resource, "role": role, "approver": approver, "ticket": ticket,
            "expires_at": iso(expires_at), "performed_by": current_account(),
        })

    def flush(self):
        if self.dry or not self.pending_log:
            return
        append_rows(self.bq, f"{project()}.{LOG_TABLE}", self.pending_log, LOG_SCHEMA,
                    partition_field="changed_at")
        log("INFO", f"Audit log: {len(self.pending_log)} change(s) written to {LOG_TABLE}")


def member_of(email, is_group):
    if ":" in email:
        return email
    if email.endswith(".gserviceaccount.com"):
        return f"serviceAccount:{email}"
    return f"{'group' if is_group else 'user'}:{email}"


# ---------------- primitive grant / revoke operations ----------------

def project_grant(ctx, member, role, expires_at):
    cmd = ["gcloud", "projects", "add-iam-policy-binding", project(), f"--member={member}",
           f"--role={role}", "--quiet", "--format=none"]
    if expires_at:
        ts = expires_at.strftime("%Y-%m-%dT%H:%M:%SZ")
        cmd.append(f"--condition=expression=request.time < timestamp(\"{ts}\"),"
                   f"title=expires-{expires_at.date()},description=Granted by bqaccess")
    else:
        cmd.append("--condition=None")
    log("INFO", f"Project role {role} -> {member}" + (f" (expires {expires_at.date()})" if expires_at else ""))
    if not ctx.dry:
        run(cmd)


def project_revoke(ctx, member, role):
    log("INFO", f"Remove project role {role} from {member}")
    if not ctx.dry:
        run(["gcloud", "projects", "remove-iam-policy-binding", project(), f"--member={member}",
             f"--role={role}", "--all", "--quiet", "--format=none"], check=False)


def dataset_set(ctx, dataset_id, member, role, remove=False):
    ds = ctx.bq.get_dataset(f"{project()}.{dataset_id}")
    kind, email = member.split(":", 1)
    entity_type = "groupByEmail" if kind == "group" else "userByEmail"
    entries = [e for e in ds.access_entries if not (e.entity_id == email and (remove or e.role == role))]
    removed = len(ds.access_entries) - len(entries)
    if not remove:
        if removed:  # already had exactly this role
            return False
        entries.append(bigquery.AccessEntry(role=role, entity_type=entity_type, entity_id=email))
    elif not removed:
        return False
    log("INFO", f"{'Remove' if remove else 'Grant'} dataset {dataset_id} {role or ''} {'from' if remove else '->'} {member}")
    if not ctx.dry:
        ds.access_entries = entries
        ctx.bq.update_dataset(ds, ["access_entries"])
    return True


def tag_grant(ctx, tag_name, member, remove=False):
    tag = ctx.tags.get(tag_name)
    if not tag:
        log("WARNING", f"Policy tag {tag_name} not found")
        return
    log("INFO", f"{'Remove' if remove else 'Grant'} Fine-Grained Reader (UNMASKED) on {tag_name} {'from' if remove else '->'} {member}")
    if ctx.dry:
        return
    if remove:
        gov.remove_member(ctx.ptm, tag.name, member, gov.FINE_GRAINED_READER)
    else:
        gov.add_member(ctx.ptm, tag.name, gov.FINE_GRAINED_READER, member)


def masked_grant(ctx, tag_name, member, remove=False):
    tag = ctx.tags.get(tag_name)
    pol = ctx.policies.get(tag.name) if tag else None
    if not pol:
        if not getattr(ctx, "_masking_note_shown", False):
            log("INFO", "Dynamic masking unavailable (project has no Organization): masked-reader tags are "
                        "DENIED on raw tables; use marts.contacts_masked for pseudonymised PII.")
            ctx._masking_note_shown = True
        return
    log("INFO", f"{'Remove' if remove else 'Grant'} Masked Reader on {tag_name} {'from' if remove else '->'} {member}")
    if ctx.dry:
        return
    if remove:
        gov.remove_member(ctx.dpc, pol.name, member, gov.MASKED_READER)
    else:
        gov.add_member(ctx.dpc, pol.name, gov.MASKED_READER, member)


# ---------------- persona-level operations ----------------

def apply_persona(ctx, member, persona_name, approver, ticket, days, remove=False):
    p = ctx.personas.get(persona_name)
    if not p:
        sys.exit(f"Unknown persona '{persona_name}'. Options: {', '.join(ctx.personas)}")
    expires_at = None
    if not remove:
        max_days = p.get("max_days", 365)
        days = days or max_days
        if days > max_days:
            sys.exit(f"Policy violation: persona '{persona_name}' allows at most {max_days} days (asked {days}).")
        if not approver or not ticket:
            sys.exit("Policy violation: --approver and --ticket are required for every grant.")
        expires_at = now_utc() + datetime.timedelta(days=days)

    for role in p.get("project_roles", []):
        (project_revoke(ctx, member, role) if remove else project_grant(ctx, member, role, expires_at))
    for ds, role in (p.get("datasets") or {}).items():
        dataset_set(ctx, ds, member, role, remove=remove)
    for t in p.get("fine_grained_reader", []):
        tag_grant(ctx, t, member, remove=remove)
    for t in p.get("masked_reader", []):
        masked_grant(ctx, t, member, remove=remove)

    ctx.record("REVOKE_PERSONA" if remove else "GRANT_PERSONA", member, persona_name,
               approver=approver or "", ticket=ticket or "", expires_at=expires_at)


# ---------------- inventory (used by offboard + review) ----------------

def inventory(ctx, only_member=None):
    """Every BigQuery / policy-tag / masking grant in the project: list of dicts."""
    rows = []
    pol = json.loads(run(["gcloud", "projects", "get-iam-policy", project(), "--format=json"]))
    for b in pol.get("bindings", []):
        if b["role"].startswith(WATCHED_PROJECT_ROLE_PREFIXES) or b["role"] in ("roles/owner", "roles/editor"):
            for m in b["members"]:
                rows.append({"principal": m, "resource_type": "project", "resource": project(),
                             "role": b["role"], "conditional": "condition" in b})
    for ds_item in ctx.bq.list_datasets():
        ds = ctx.bq.get_dataset(ds_item.reference)
        for e in ds.access_entries:
            if e.entity_type in ("userByEmail", "groupByEmail"):
                prefix = "group" if e.entity_type == "groupByEmail" else (
                    "serviceAccount" if str(e.entity_id).endswith(".gserviceaccount.com") else "user")
                rows.append({"principal": f"{prefix}:{e.entity_id}", "resource_type": "dataset",
                             "resource": ds.dataset_id, "role": LEGACY_TO_IAM.get(e.role, e.role),
                             "conditional": False})
    for name, tag in ctx.tags.items():
        for role, members in gov.members_by_role(ctx.ptm, tag.name).items():
            for m in members:
                rows.append({"principal": m, "resource_type": "policy_tag", "resource": name, "role": role,
                             "conditional": False})
        pol_obj = ctx.policies.get(tag.name)
        if pol_obj:
            for role, members in gov.members_by_role(ctx.dpc, pol_obj.name).items():
                for m in members:
                    rows.append({"principal": m, "resource_type": "data_policy", "resource": name,
                                 "role": role, "conditional": False})
    if only_member:
        rows = [r for r in rows if r["principal"] == only_member]
    return rows


def offboard(ctx, member, ticket):
    found = inventory(ctx, only_member=member)
    if not found:
        log("INFO", f"{member} has no BigQuery/Dataplex access. Nothing to do.")
        return
    for r in found:
        if r["resource_type"] == "project":
            if r["role"] in ("roles/owner", "roles/editor"):
                log("WARNING", f"{member} has {r['role']} on the project - remove it manually and review why.")
                continue
            project_revoke(ctx, member, r["role"])
        elif r["resource_type"] == "dataset":
            dataset_set(ctx, r["resource"], member, None, remove=True)
        elif r["resource_type"] == "policy_tag":
            if not ctx.dry:
                gov.remove_member(ctx.ptm, ctx.tags[r["resource"]].name, member)
            log("INFO", f"Remove {r['role']} on tag {r['resource']} from {member}")
        elif r["resource_type"] == "data_policy":
            if not ctx.dry:
                gov.remove_member(ctx.dpc, ctx.policies[ctx.tags[r["resource"]].name].name, member)
            log("INFO", f"Remove Masked Reader on {r['resource']} from {member}")
        ctx.record("OFFBOARD", member, resource=f"{r['resource_type']}:{r['resource']}", role=r["role"],
                   ticket=ticket or "")
    if ctx.dry:
        return
    leftover = [r for r in inventory(ctx, only_member=member) if r["role"] not in ("roles/owner", "roles/editor")]
    if leftover:
        log("ERROR", f"Offboarding incomplete, still found: {leftover}")
    else:
        log("INFO", f"VERIFIED: {member} has no remaining BigQuery / policy tag / masking access.")
        ctx.record("OFFBOARD_VERIFIED", member, ticket=ticket or "")


def last_activity(ctx):
    sql = f"""
      SELECT user_email, MAX(creation_time) AS last_query_at
      FROM `{project()}`.`region-{location().lower()}`.INFORMATION_SCHEMA.JOBS_BY_PROJECT
      WHERE creation_time > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 180 DAY)
      GROUP BY user_email"""
    return {r.user_email: r.last_query_at for r in ctx.bq.query(sql).result()}


def review(ctx, inactive_days):
    rows = inventory(ctx)
    activity = last_activity(ctx)
    now = now_utc()
    out = []
    for r in rows:
        kind, _, email = r["principal"].partition(":")
        last = activity.get(email)
        days_inactive = (now - last).days if last else None
        flags = []
        if kind == "user":
            flags.append("INDIVIDUAL_GRANT(use a group)")
        if r["resource_type"] == "project" and kind == "user" and not r["conditional"] \
                and r["role"] not in ("roles/owner", "roles/editor"):
            flags.append("NO_EXPIRY")
        if r["role"] == gov.FINE_GRAINED_READER and kind == "user":
            flags.append("UNMASKED_PII")
            if days_inactive is None or days_inactive >= inactive_days:
                flags.append(f"PII_ACCESS_UNUSED_{inactive_days}D")
        if r["role"] in ("roles/owner", "roles/editor"):
            flags.append("BROAD_ROLE")
        out.append({"review_ts": iso(now), "principal": r["principal"], "principal_type": kind,
                    "resource_type": r["resource_type"], "resource": r["resource"], "role": r["role"],
                    "last_query_at": iso(last), "days_inactive": days_inactive, "flags": ";".join(flags)})

    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    path = reports / f"access_review_{now:%Y%m%d}.csv"
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()) if out else ["principal"])
        w.writeheader()
        w.writerows(out)
    append_rows(ctx.bq, f"{project()}.platform_ops.access_review", out, REVIEW_SCHEMA, partition_field="review_ts")

    print(f"\n{'PRINCIPAL':45} {'TYPE':12} {'RESOURCE':22} {'ROLE':45} FLAGS")
    for o in sorted(out, key=lambda x: x["principal"]):
        print(f"{o['principal'][:45]:45} {o['resource_type']:12} {o['resource'][:22]:22} {o['role'][:45]:45} {o['flags']}")
    flagged = sum(1 for o in out if "PII" in o["flags"] or "BROAD" in o["flags"])
    log("INFO", f"Review written to {path} and platform_ops.access_review. {flagged} grant(s) need attention.")


def expire(ctx):
    sql = f"""
      WITH g AS (
        SELECT principal, persona, expires_at, changed_at FROM `{project()}.{LOG_TABLE}`
        WHERE action = 'GRANT_PERSONA'
        QUALIFY ROW_NUMBER() OVER (PARTITION BY principal, persona ORDER BY changed_at DESC) = 1),
      r AS (
        SELECT principal, persona, MAX(changed_at) AS revoked_at FROM `{project()}.{LOG_TABLE}`
        WHERE action IN ('REVOKE_PERSONA', 'OFFBOARD') GROUP BY 1, 2)
      SELECT g.principal, g.persona, g.expires_at FROM g
      LEFT JOIN r ON r.principal = g.principal AND (r.persona = g.persona OR r.persona = '')
                 AND r.revoked_at > g.changed_at
      WHERE g.expires_at < CURRENT_TIMESTAMP() AND r.principal IS NULL"""
    rows = list(ctx.bq.query(sql).result())
    if not rows:
        log("INFO", "No expired grants.")
    for r in rows:
        log("INFO", f"Expired on {r.expires_at:%Y-%m-%d}: {r.principal} ({r.persona}) - revoking")
        apply_persona(ctx, r.principal, r.persona, "auto-expiry", "AUTO-EXPIRE", None, remove=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="show what would change, change nothing")
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("grant")
    g.add_argument("email"); g.add_argument("--persona", required=True)
    g.add_argument("--approver"); g.add_argument("--ticket"); g.add_argument("--days", type=int)
    g.add_argument("--group", action="store_true")

    c = sub.add_parser("change")
    c.add_argument("email"); c.add_argument("--from", dest="from_p", required=True)
    c.add_argument("--to", dest="to_p", required=True)
    c.add_argument("--approver"); c.add_argument("--ticket"); c.add_argument("--days", type=int)
    c.add_argument("--group", action="store_true")

    r = sub.add_parser("revoke")
    r.add_argument("email"); r.add_argument("--persona", required=True); r.add_argument("--ticket")
    r.add_argument("--group", action="store_true")

    o = sub.add_parser("offboard")
    o.add_argument("email"); o.add_argument("--ticket"); o.add_argument("--group", action="store_true")

    rv = sub.add_parser("review"); rv.add_argument("--inactive-days", type=int, default=90)
    sub.add_parser("expire")
    sub.add_parser("personas")

    a = ap.parse_args()
    ctx = Ctx(a.dry_run)
    try:
        if a.cmd == "personas":
            for name, p in ctx.personas.items():
                print(f"{name:15} {p['description']}")
        elif a.cmd == "grant":
            apply_persona(ctx, member_of(a.email, a.group), a.persona, a.approver, a.ticket, a.days)
        elif a.cmd == "change":
            m = member_of(a.email, a.group)
            apply_persona(ctx, m, a.from_p, a.approver, a.ticket, None, remove=True)
            apply_persona(ctx, m, a.to_p, a.approver, a.ticket, a.days)
        elif a.cmd == "revoke":
            apply_persona(ctx, member_of(a.email, a.group), a.persona, None, a.ticket, None, remove=True)
        elif a.cmd == "offboard":
            offboard(ctx, member_of(a.email, a.group), a.ticket)
        elif a.cmd == "review":
            review(ctx, a.inactive_days)
        elif a.cmd == "expire":
            expire(ctx)
    finally:
        ctx.flush()
    if a.dry_run:
        log("INFO", "Dry run - nothing was changed.")


if __name__ == "__main__":
    main()
