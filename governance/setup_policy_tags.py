"""
Creates the policy-tag taxonomy, masking data policies, and tags the PII columns.
Safe to re-run any time (it only creates what is missing).

    python governance/setup_policy_tags.py            # do it
    python governance/setup_policy_tags.py --dry-run  # just show what would change
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from google.api_core.exceptions import InvalidArgument, NotFound  # noqa: E402
from google.cloud import bigquery  # noqa: E402
from google.cloud import bigquery_datapolicies_v1 as dp  # noqa: E402
from google.cloud import datacatalog_v1  # noqa: E402

from lib import governance as gov  # noqa: E402
from lib.common import bq_client, load_yaml, log, project, raw_dataset  # noqa: E402


def ensure_taxonomy(ptm, cfg, dry):
    tax = gov.find_taxonomy(ptm, cfg["display_name"])
    if tax:
        log("INFO", f"Taxonomy exists: {tax.display_name}")
        return tax
    log("INFO", f"Creating taxonomy '{cfg['display_name']}' (access control ENFORCED)")
    if dry:
        return None
    tax = datacatalog_v1.Taxonomy(
        display_name=cfg["display_name"],
        description=cfg.get("description", ""),
        activated_policy_types=[datacatalog_v1.Taxonomy.PolicyType.FINE_GRAINED_ACCESS_CONTROL],
    )
    return ptm.create_taxonomy(parent=gov.parent(), taxonomy=tax)


def ensure_tags(ptm, tax, tag_cfgs, dry):
    existing = gov.tag_map(ptm, tax) if tax else {}
    wanted = []  # (name, description, parent_name, masking)
    for top in tag_cfgs:
        wanted.append((top["name"], top.get("description", ""), None, top.get("masking")))
        for child in top.get("children", []):
            wanted.append((child["name"], child.get("description", ""), top["name"], child.get("masking")))
    for name, desc, parent_name, _ in wanted:
        if name in existing:
            continue
        log("INFO", f"Creating policy tag: {name}" + (f" (child of {parent_name})" if parent_name else ""))
        if dry:
            continue
        tag = datacatalog_v1.PolicyTag(
            display_name=name,
            description=desc,
            parent_policy_tag=existing[parent_name].name if parent_name else "",
        )
        existing[name] = ptm.create_policy_tag(parent=tax.name, policy_tag=tag)
    return existing, {name: masking for name, _, _, masking in wanted if masking}


def ensure_data_policies(dpc, tags, masking_by_tag, dry):
    by_tag = gov.data_policies_by_tag(dpc) if not dry else {}
    for tag_name, rule in masking_by_tag.items():
        tag = tags.get(tag_name)
        if tag is None:
            continue
        if tag.name in by_tag:
            log("INFO", f"Masking policy exists for {tag_name}")
            continue
        policy_id = f"mask_{tag_name.lower()}"
        log("INFO", f"Creating masking policy {policy_id}: {tag_name} -> {rule}")
        if dry:
            continue
        policy = dp.DataPolicy(
            data_policy_id=policy_id,
            policy_tag=tag.name,
            data_policy_type=dp.DataPolicy.DataPolicyType.DATA_MASKING_POLICY,
            data_masking_policy=dp.DataMaskingPolicy(
                predefined_expression=dp.DataMaskingPolicy.PredefinedExpression[rule]
            ),
        )
        try:
            dpc.create_data_policy(parent=gov.parent(), data_policy=policy)
        except InvalidArgument as e:
            if "organization" in str(e):
                log("WARNING", "Dynamic data masking is not available: Google only allows it for projects "
                               "inside an Organization. Skipping masking policies. Policy tags still ENFORCE "
                               "column-level access (no grant = Access Denied); analysts use the pseudonymised "
                               "dbt model marts.contacts_masked instead.")
                return
            raise


def grant_system_readers(ptm, tags, readers, dry):
    for member in readers:
        if member.endswith(":") or member.split(":", 1)[1].strip() == "":
            log("WARNING", "A system reader is empty (FIVETRAN_SA not set yet?) - skipping. Re-run after setting it.")
            continue
        for name, tag in tags.items():
            if dry:
                log("INFO", f"Would grant Fine-Grained Reader on {name} to {member}")
                continue
            if gov.add_member(ptm, tag.name, gov.FINE_GRAINED_READER, member):
                log("INFO", f"Granted Fine-Grained Reader on {name} to {member}")


def tag_columns(client, tags, column_cfgs, dry):
    ds = raw_dataset()
    by_table = {}
    for c in column_cfgs:
        by_table.setdefault(c["table"], {})[c["column"]] = c["tag"]
    for table_name, mapping in by_table.items():
        table_id = f"{project()}.{ds}.{table_name}"
        try:
            table = client.get_table(table_id)
        except NotFound:
            log("WARNING", f"Table {table_id} not found - skipping (not synced yet?)")
            continue
        changed = False
        new_schema = []
        found = set()
        for field in table.schema:
            api = field.to_api_repr()
            if field.name in mapping and mapping[field.name] in tags:
                found.add(field.name)
                tag_res = tags[mapping[field.name]].name
                current = api.get("policyTags", {}).get("names", [])
                if current != [tag_res]:
                    api["policyTags"] = {"names": [tag_res]}
                    changed = True
                    log("INFO", f"Tagging {table_name}.{field.name} -> {mapping[field.name]}")
            new_schema.append(bigquery.SchemaField.from_api_repr(api))
        for missing in set(mapping) - found:
            log("WARNING", f"Column {table_name}.{missing} not found - skipped")
        if changed and not dry:
            table.schema = new_schema
            client.update_table(table, ["schema"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cfg = load_yaml("governance/pii_columns.yaml")
    ptm, dpc = gov.clients()
    tax = ensure_taxonomy(ptm, cfg["taxonomy"], args.dry_run)
    tags, masking = ensure_tags(ptm, tax, cfg["policy_tags"], args.dry_run)
    ensure_data_policies(dpc, tags, masking, args.dry_run)
    grant_system_readers(ptm, tags, cfg.get("system_readers", []), args.dry_run)
    tag_columns(bq_client(), tags, cfg["columns"], args.dry_run)
    log("INFO", "Governance setup complete." + (" (dry run - nothing changed)" if args.dry_run else ""))


if __name__ == "__main__":
    main()
