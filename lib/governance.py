"""Helpers for policy tags (Dataplex / Data Catalog Policy Tag Manager) and BigQuery data policies."""
from google.cloud import bigquery_datapolicies_v1 as dp
from google.cloud import datacatalog_v1

from lib.common import load_yaml, location, project

FINE_GRAINED_READER = "roles/datacatalog.categoryFineGrainedReader"
MASKED_READER = "roles/bigquerydatapolicy.maskedReader"


def parent():
    return f"projects/{project()}/locations/{location().lower()}"


def taxonomy_display_name():
    return load_yaml("governance/pii_columns.yaml")["taxonomy"]["display_name"]


def find_taxonomy(ptm, display_name=None):
    display_name = display_name or taxonomy_display_name()
    for tax in ptm.list_taxonomies(parent=parent()):
        if tax.display_name == display_name:
            return tax
    return None


def tag_map(ptm, taxonomy):
    """{display_name: PolicyTag} for every tag in the taxonomy."""
    return {t.display_name: t for t in ptm.list_policy_tags(parent=taxonomy.name)}


def data_policies_by_tag(dpc):
    """{policy_tag_resource_name: DataPolicy}"""
    out = {}
    for pol in dpc.list_data_policies(parent=parent()):
        if pol.policy_tag:
            out[pol.policy_tag] = pol
    return out


def clients():
    return datacatalog_v1.PolicyTagManagerClient(), dp.DataPolicyServiceClient()


# ---------- IAM policy editing (works for policy tags and data policies) ----------

def add_member(client, resource, role, member):
    policy = client.get_iam_policy(request={"resource": resource})
    for b in policy.bindings:
        if b.role == role:
            if member in b.members:
                return False
            b.members.append(member)
            break
    else:
        policy.bindings.add(role=role, members=[member])
    client.set_iam_policy(request={"resource": resource, "policy": policy})
    return True


def remove_member(client, resource, member, role=None):
    """Remove member from one role (or all roles). Returns list of roles removed."""
    policy = client.get_iam_policy(request={"resource": resource})
    removed = []
    for i in reversed(range(len(policy.bindings))):
        b = policy.bindings[i]
        if (role is None or b.role == role) and member in b.members:
            b.members.remove(member)
            removed.append(b.role)
            if len(b.members) == 0:
                del policy.bindings[i]
    if removed:
        client.set_iam_policy(request={"resource": resource, "policy": policy})
    return removed


def members_by_role(client, resource):
    policy = client.get_iam_policy(request={"resource": resource})
    return {b.role: list(b.members) for b in policy.bindings}
