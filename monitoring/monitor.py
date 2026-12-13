"""
Platform monitor: runs every check, prints/logs alerts, stores results in platform_ops.

Checks
  1. Fivetran connector health   (REST API: broken / failed / delayed / paused / warnings)
  2. Freshness SLAs               (MAX(_fivetran_synced) per table)
  3. Volume anomalies             (row count jumps or drops between runs)
  4. Schema drift                 (columns added / removed / retyped since last run)
  5. Untagged PII                 (PII-looking column with no policy tag)
  6. Query cost guardrails        (expensive queries, daily spend)

Run it:  python monitoring/monitor.py            (add --only freshness,schema to run some checks)
"""
import argparse
import base64
import fnmatch
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from google.api_core.exceptions import NotFound  # noqa: E402
from google.cloud import bigquery  # noqa: E402

from lib.common import append_rows, bq_client, iso, load_yaml, log, now_utc, project  # noqa: E402

S = bigquery.SchemaField
SCHEMAS = {
    "alerts": [S("alert_ts", "TIMESTAMP"), S("check_name", "STRING"), S("severity", "STRING"),
               S("object", "STRING"), S("message", "STRING"), S("details", "STRING")],
    "freshness_checks": [S("check_ts", "TIMESTAMP"), S("table_ref", "STRING"), S("last_loaded_at", "TIMESTAMP"),
                         S("lag_hours", "FLOAT"), S("max_lag_hours", "FLOAT"), S("status", "STRING")],
    "table_volume": [S("snapshot_ts", "TIMESTAMP"), S("dataset", "STRING"), S("table_name", "STRING"),
                     S("row_count", "INTEGER")],
    "schema_snapshots": [S("snapshot_ts", "TIMESTAMP"), S("dataset", "STRING"), S("table_name", "STRING"),
                         S("column_name", "STRING"), S("data_type", "STRING"),
                         S("policy_tags", "STRING", mode="REPEATED")],
    "fivetran_connector_status": [S("check_ts", "TIMESTAMP"), S("connection_id", "STRING"),
                                  S("schema_name", "STRING"), S("service", "STRING"), S("setup_state", "STRING"),
                                  S("sync_state", "STRING"), S("update_state", "STRING"), S("paused", "BOOLEAN"),
                                  S("succeeded_at", "TIMESTAMP"), S("failed_at", "TIMESTAMP"),
                                  S("warnings", "INTEGER"), S("tasks", "INTEGER")],
}
PARTITION = {"alerts": "alert_ts", "freshness_checks": "check_ts", "table_volume": "snapshot_ts",
             "schema_snapshots": "snapshot_ts", "fivetran_connector_status": "check_ts"}


class Monitor:
    def __init__(self):
        self.bq = bq_client()
        self.cfg = load_yaml("monitoring/checks.yaml")
        self.ts = now_utc()
        self.alerts = []

    def table(self, name):
        return f"{project()}.platform_ops.{name}"

    def save(self, name, rows):
        append_rows(self.bq, self.table(name), rows, SCHEMAS[name], partition_field=PARTITION[name])

    def alert(self, check, severity, obj, message, **details):
        self.alerts.append({"alert_ts": iso(self.ts), "check_name": check, "severity": severity, "object": obj,
                            "message": message, "details": json.dumps(details, default=str)})
        log("ERROR" if severity == "CRITICAL" else "WARNING", f"{check}: {obj} - {message}",
            check=check, alert_severity=severity, **details)

    # ---------------- 1. Fivetran ----------------
    def check_fivetran(self):
        key, secret = os.environ.get("FIVETRAN_API_KEY"), os.environ.get("FIVETRAN_API_SECRET")
        if not key or not secret:
            log("INFO", "Fivetran API key not set - skipping connector health check.")
            return
        auth = base64.b64encode(f"{key}:{secret}".encode()).decode()
        items, cursor = [], None
        while True:
            url = "https://api.fivetran.com/v1/connections?limit=100" + (f"&cursor={cursor}" if cursor else "")
            req = urllib.request.Request(url, headers={"Authorization": f"Basic {auth}",
                                                       "Accept": "application/json;version=2"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.load(resp)["data"]
            items += data.get("items", [])
            cursor = data.get("next_cursor")
            if not cursor:
                break
        rows = []
        for c in items:
            st = c.get("status", {}) or {}
            name = c.get("schema") or c.get("id")
            succeeded, failed = c.get("succeeded_at"), c.get("failed_at")
            rows.append({"check_ts": iso(self.ts), "connection_id": c.get("id"), "schema_name": name,
                         "service": c.get("service"), "setup_state": st.get("setup_state"),
                         "sync_state": st.get("sync_state"), "update_state": st.get("update_state"),
                         "paused": bool(c.get("paused")), "succeeded_at": succeeded, "failed_at": failed,
                         "warnings": len(st.get("warnings") or []), "tasks": len(st.get("tasks") or [])})
            if st.get("setup_state") == "broken":
                self.alert("fivetran", "CRITICAL", name, "Connector setup is BROKEN (credentials/permissions?)",
                           tasks=st.get("tasks"))
            if failed and (not succeeded or failed > succeeded):
                self.alert("fivetran", "CRITICAL", name, "Last sync FAILED", failed_at=failed,
                           last_success=succeeded)
            if st.get("update_state") == "delayed":
                self.alert("fivetran", "WARNING", name, "Data is DELAYED beyond expected schedule")
            if c.get("paused"):
                self.alert("fivetran", "WARNING", name, "Connector is PAUSED")
            for w in st.get("warnings") or []:
                self.alert("fivetran", "WARNING", name, f"Fivetran warning: {w.get('message', w.get('code'))}")
        self.save("fivetran_connector_status", rows)
        log("INFO", f"Fivetran: checked {len(rows)} connector(s).")

    # ---------------- 2. Freshness ----------------
    def check_freshness(self):
        ds = self.cfg["raw_datasets"][0]
        col = self.cfg["freshness"]["timestamp_column"]
        rows = []
        for t in self.cfg["freshness"]["tables"]:
            ref = f"{project()}.{ds}.{t['table']}"
            try:
                r = list(self.bq.query(f"SELECT MAX({col}) AS last FROM `{ref}`").result())[0]
            except NotFound:
                self.alert("freshness", "CRITICAL", ref, "Table is missing")
                continue
            last = r.last
            lag = (self.ts - last).total_seconds() / 3600 if last else None
            status = "OK" if lag is not None and lag <= t["max_lag_hours"] else "BREACH"
            rows.append({"check_ts": iso(self.ts), "table_ref": ref, "last_loaded_at": iso(last),
                         "lag_hours": round(lag, 2) if lag is not None else None,
                         "max_lag_hours": t["max_lag_hours"], "status": status})
            if status == "BREACH":
                self.alert("freshness", "CRITICAL", ref,
                           f"Stale: last load {lag:.1f}h ago (SLA {t['max_lag_hours']}h)" if lag else "No data",
                           last_loaded_at=last)
        self.save("freshness_checks", rows)
        log("INFO", f"Freshness: checked {len(rows)} table(s).")

    # ---------------- 3. Volume ----------------
    def check_volume(self):
        vcfg = self.cfg["volume"]
        rows = []
        for ds in self.cfg["raw_datasets"]:
            current = {r.table_id: r.row_count for r in self.bq.query(
                f"SELECT table_id, row_count FROM `{project()}.{ds}.__TABLES__` WHERE type = 1").result()}
            previous = {}
            try:
                previous = {r.table_name: r.row_count for r in self.bq.query(f"""
                    SELECT table_name, row_count FROM `{self.table('table_volume')}`
                    WHERE dataset = '{ds}'
                    QUALIFY ROW_NUMBER() OVER (PARTITION BY table_name ORDER BY snapshot_ts DESC) = 1""").result()}
            except NotFound:
                pass
            for tbl, n in current.items():
                rows.append({"snapshot_ts": iso(self.ts), "dataset": ds, "table_name": tbl, "row_count": n})
                before = previous.get(tbl)
                if before is None or max(before, n) < vcfg["min_rows_for_check"]:
                    continue
                if before > 0 and n == 0:
                    self.alert("volume", "CRITICAL", f"{ds}.{tbl}", f"Table EMPTIED ({before} -> 0 rows)")
                elif before > 0:
                    pct = (n - before) / before * 100
                    if abs(pct) > vcfg["max_change_pct"]:
                        self.alert("volume", "WARNING", f"{ds}.{tbl}",
                                   f"Row count changed {pct:+.0f}% ({before} -> {n})", before=before, after=n)
        self.save("table_volume", rows)
        log("INFO", f"Volume: checked {len(rows)} table(s).")

    # ---------------- 4 + 5. Schema drift and untagged PII ----------------
    def _current_columns(self, ds):
        sql = f"""
          SELECT c.table_name, c.column_name, c.data_type, f.policy_tags
          FROM `{project()}.{ds}.INFORMATION_SCHEMA.COLUMNS` c
          JOIN `{project()}.{ds}.INFORMATION_SCHEMA.TABLES` t USING (table_name)
          LEFT JOIN `{project()}.{ds}.INFORMATION_SCHEMA.COLUMN_FIELD_PATHS` f
            ON f.table_name = c.table_name AND f.field_path = c.column_name
          WHERE t.table_type = 'BASE TABLE'"""
        return {(r.table_name, r.column_name): (r.data_type, list(r.policy_tags or []))
                for r in self.bq.query(sql).result()}

    def check_schema(self):
        patterns = [re.compile(p, re.I) for p in self.cfg["pii_name_patterns"]]
        allow = self.cfg.get("pii_allowlist", [])
        rows = []
        for ds in self.cfg["raw_datasets"]:
            current = self._current_columns(ds)
            previous = {}
            try:
                previous = {(r.table_name, r.column_name): r.data_type for r in self.bq.query(f"""
                    SELECT table_name, column_name, data_type FROM `{self.table('schema_snapshots')}`
                    WHERE dataset = '{ds}' AND snapshot_ts = (
                      SELECT MAX(snapshot_ts) FROM `{self.table('schema_snapshots')}` WHERE dataset = '{ds}')
                """).result()}
            except NotFound:
                pass
            if previous:
                prev_tables = {t for t, _ in previous}
                for key, (dtype, _) in current.items():
                    if key not in previous and key[0] in prev_tables:
                        self.alert("schema_drift", "WARNING", f"{ds}.{key[0]}.{key[1]}",
                                   f"NEW column ({dtype}) - check classification and downstream models")
                    elif key in previous and previous[key] != dtype:
                        self.alert("schema_drift", "CRITICAL", f"{ds}.{key[0]}.{key[1]}",
                                   f"Type changed {previous[key]} -> {dtype}")
                for key in previous:
                    if key not in current and key[0] in {t for t, _ in current}:
                        self.alert("schema_drift", "CRITICAL", f"{ds}.{key[0]}.{key[1]}",
                                   "Column REMOVED - downstream models may break")
            else:
                log("INFO", f"Schema: first snapshot for {ds} saved as the baseline.")

            for (tbl, colname), (dtype, tags) in current.items():
                rows.append({"snapshot_ts": iso(self.ts), "dataset": ds, "table_name": tbl,
                             "column_name": colname, "data_type": dtype, "policy_tags": tags})
                if colname.startswith("_fivetran"):
                    continue
                if any(fnmatch.fnmatch(f"{tbl}.{colname}", a) for a in allow):
                    continue
                if any(p.search(colname) for p in patterns) and not tags:
                    self.alert("untagged_pii", "CRITICAL", f"{ds}.{tbl}.{colname}",
                               "Looks like PII but has NO policy tag - classify it and add it to "
                               "governance/pii_columns.yaml, then re-run setup_policy_tags.py")
        self.save("schema_snapshots", rows)
        log("INFO", f"Schema: snapshotted {len(rows)} column(s).")

    # ---------------- 6. Cost ----------------
    def check_cost(self):
        c = self.cfg["cost"]
        for region in dict.fromkeys(r.lower() for r in c["regions"]):
            sql = f"""
              SELECT job_id, user_email, total_bytes_billed / POW(1024, 3) AS gb_billed
              FROM `{project()}`.`region-{region}`.INFORMATION_SCHEMA.JOBS_BY_PROJECT
              WHERE creation_time > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 24 HOUR)
                AND job_type = 'QUERY' AND (statement_type IS NULL OR statement_type != 'SCRIPT')"""
            try:
                jobs = list(self.bq.query(sql).result())
            except Exception as e:  # region never used / no permission
                log("INFO", f"Cost: skipped region {region} ({type(e).__name__})")
                continue
            total = sum(j.gb_billed or 0 for j in jobs)
            for j in jobs:
                if (j.gb_billed or 0) > c["per_query_gb_alert"]:
                    self.alert("cost", "WARNING", j.user_email,
                               f"Expensive query: {j.gb_billed:.1f} GB billed (limit {c['per_query_gb_alert']} GB)",
                               job_id=j.job_id, region=region)
            if total > c["daily_gb_alert"]:
                self.alert("cost", "WARNING", f"region-{region}",
                           f"{total:.1f} GB billed in 24h (limit {c['daily_gb_alert']} GB)")
            log("INFO", f"Cost: {len(jobs)} queries, {total:.2f} GB billed in last 24h in {region}.")

    def notify(self):
        if self.alerts:
            self.save("alerts", self.alerts)
        hook = os.environ.get("SLACK_WEBHOOK_URL")
        if hook and self.alerts:
            text = "*Data platform alerts*\n" + "\n".join(
                f"{'🔴' if a['severity'] == 'CRITICAL' else '🟠'} *{a['check_name']}* `{a['object']}` - {a['message']}"
                for a in self.alerts[:30])
            req = urllib.request.Request(hook, data=json.dumps({"text": text}).encode(),
                                         headers={"Content-Type": "application/json"})
            try:
                urllib.request.urlopen(req, timeout=15)
            except Exception as e:
                log("WARNING", f"Slack notification failed: {e}")


CHECKS = ["fivetran", "freshness", "volume", "schema", "cost"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", help=f"comma-separated subset of: {','.join(CHECKS)}")
    ap.add_argument("--fail-on-critical", action="store_true", help="exit 1 if any CRITICAL alert")
    a = ap.parse_args()
    m = Monitor()
    selected = a.only.split(",") if a.only else CHECKS
    for name in selected:
        try:
            getattr(m, f"check_{name}")()
        except Exception as e:  # one broken check must not hide the others
            m.alert("monitor", "CRITICAL", name, f"Check crashed: {type(e).__name__}: {e}")
    m.notify()
    crit = sum(1 for x in m.alerts if x["severity"] == "CRITICAL")
    log("INFO", f"Done. {len(m.alerts)} alert(s), {crit} critical.")
    if a.fail_on_critical and crit:
        sys.exit(1)


if __name__ == "__main__":
    main()
