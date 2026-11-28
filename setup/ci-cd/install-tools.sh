#!/usr/bin/env bash
set -euo pipefail

repo=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
expected="/home/k1taru/srv/source/Raspy-Monitor"
[[ "$(id -un)" == k1taru && "$repo" == "$expected" ]] || {
  echo "Run as k1taru from the production clone at $expected" >&2
  exit 1
}

tools="$repo/.deploy/tools"
[[ -f "$repo/.deploy/last-good.json" && -f "$tools/config.env" ]] || {
  echo 'Bootstrap and verify a healthy baseline before installing CI/CD tools' >&2
  exit 1
}

for source in "$repo"/scripts/pi-cicd/*.sh "$repo"/scripts/pi-cicd/*.py; do
  install -m 700 -- "$source" "$tools/${source##*/}"
done
echo "Installed deploy tools in $tools; preserved the host config and prepare command"
