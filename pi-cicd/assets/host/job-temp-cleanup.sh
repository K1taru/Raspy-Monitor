set -euo pipefail
[[ "$GITHUB_RUN_ID" =~ ^[0-9]+$ && "$GITHUB_RUN_ATTEMPT" =~ ^[0-9]+$ && "$RUNNER_TEMP" == /* ]]
rm -rf -- "$RUNNER_TEMP/pi-release-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT" \
          "$RUNNER_TEMP/pi-docker-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
