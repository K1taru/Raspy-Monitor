#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "$0")/common.sh"
confirm_account
lock
source_state="$PREVIOUS"
if [[ -f "$PENDING" ]]; then
  source_state="$PENDING"
else
  # Keep the current known-good release available if this operator's target fails.
  read_state "$PREVIOUS" sha >/dev/null
  write_state "$PENDING" "$(read_state "$GOOD" sha)" "$(read_state "$GOOD" image)"
fi
export GITHUB_SHA
GITHUB_SHA=$(read_state "$source_state" sha)
if rollback_to "$source_state" && rm -f "$PENDING"; then
  echo "Restored and verified $GITHUB_SHA"
  notify manual-rollback rolled-back
else
  if [[ "$source_state" == "$PREVIOUS" ]] && rollback_to "$PENDING" && rm -f "$PENDING"; then
    notify manual-rollback target-unhealthy-original-restored || true
  else
    notify manual-rollback rollback-failed || true
  fi
  exit 1
fi
