#!/usr/bin/env bash
# Drill 5: an analyst runs a huge query. First it is BLOCKED by a bytes-billed cap,
# then (to create evidence for the cost views) a smaller one is allowed to run.
source "$(dirname "$0")/../scripts/_common.sh"
Q='SELECT repo_name, COUNT(*) c FROM `bigquery-public-data.github_repos.licenses` GROUP BY 1 ORDER BY c DESC LIMIT 10'
echo "--- Dry run (how many bytes would this read?)"
bq query --nouse_legacy_sql --dry_run "$Q"
echo "--- With a 1 MB cap (should be BLOCKED):"
bq query --nouse_legacy_sql --maximum_bytes_billed=1000000 "$Q" || echo ">>> Blocked by the guardrail, as intended."
echo "--- Without the cap (small, a few MB, essentially free):"
bq query --nouse_legacy_sql "$Q"
echo "Now look at platform_ops.v_top_queries_7d (US jobs show in region-us) and run the monitor."
