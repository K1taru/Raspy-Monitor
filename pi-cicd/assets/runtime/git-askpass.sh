#!/usr/bin/env bash
set -euo pipefail
case "$1" in
  *Username*) printf '%s\n' x-access-token ;;
  *Password*) printf '%s\n' "${GH_READ_TOKEN:?read token missing}" ;;
  *) exit 1 ;;
esac
