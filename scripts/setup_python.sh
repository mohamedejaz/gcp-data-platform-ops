#!/usr/bin/env bash
# One-time: create a Python virtual environment in your Cloud Shell home folder
# and install everything the project needs (Google client libraries + dbt).
set -euo pipefail
cd "$(dirname "$0")/.."

python3 -m venv ~/venv
# shellcheck disable=SC1090
source ~/venv/bin/activate
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt -r requirements-dbt.txt
echo
echo "Done. In every new Cloud Shell session run:"
echo "  cd ~/gcp-data-platform-ops && source ~/venv/bin/activate && source config.env"
