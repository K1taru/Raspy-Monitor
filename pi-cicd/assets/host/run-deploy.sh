set -euo pipefail
project=${GITHUB_REPOSITORY#K1taru/}
[[ "$GITHUB_REPOSITORY" == K1taru/* && "$project" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]]
export RELEASE_ARCHIVE="$RUNNER_TEMP/pi-release-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT/release.tgz"
export DOCKER_CONFIG="$RUNNER_TEMP/pi-docker-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
bash "/home/k1taru/srv/source/$project/.deploy/tools/deploy.sh"
