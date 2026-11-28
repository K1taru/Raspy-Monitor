#!/usr/bin/env bash
set -euo pipefail
runner=$(cd -- "$(dirname -- "$0")" && pwd -P)
workspace=$(realpath -m -- "${GITHUB_WORKSPACE:?}")
relative=${workspace#"$runner/_work/"}
[[ "$relative" =~ ^[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+$ && "$workspace" == "$runner/_work/$relative" ]]
[[ "$workspace" == "$GITHUB_WORKSPACE" ]]
[[ -d "$workspace" ]] || exit 0
find "$workspace" -mindepth 1 -maxdepth 1 -exec rm -rf -- {} +
