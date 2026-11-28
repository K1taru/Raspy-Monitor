set -euo pipefail
umask 077
export DOCKER_HOST="unix:///run/user/$(id -u)/docker.sock"
export DOCKER_CONFIG="$RUNNER_TEMP/pi-docker-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
mkdir -p -- "$DOCKER_CONFIG"
printf '%s' "$GHCR_TOKEN" | docker login ghcr.io --username K1taru --password-stdin >/dev/null
