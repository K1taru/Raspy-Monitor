#!/usr/bin/env bash
set -euo pipefail
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
source "$HERE/config.env"
umask 077
export GITHUB_REPOSITORY="K1taru/${REPO_NAME:-$PROJECT}" GITHUB_SHA="${TARGET_SHA:-unknown}"
export XDG_RUNTIME_DIR="/run/user/$(id -u)"
export DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"
export DOCKER_HOST="unix://$XDG_RUNTIME_DIR/docker.sock"
STATE="$REPO_PATH/.deploy"
RELEASES="$STATE/releases"
CURRENT="$STATE/current"
DATA_DIR="$STATE/data"
GOOD="$STATE/last-good.json"
PREVIOUS="$STATE/previous.json"
PENDING="$STATE/pending.json"

notify() { python3 "$HERE/notify.py" "$1" "$2"; }
read_state() { python3 "$HERE/release.py" read "$1" "$2"; }
write_state() { python3 "$HERE/release.py" write "$@"; }
retry() {
  local delay
  for delay in 3 6 0; do
    if "$@"; then return 0; fi
    if (( delay > 0 )); then sleep "$delay"; fi
  done
  return 1
}
health() (
  unset GH_READ_TOKEN NTFY_URL NTFY_TOKEN
  local attempt code
  for attempt in 1 2 3 4 5 6; do
    if [[ -n "$HEALTH_COMMAND" ]]; then
      if timeout 5s "$HEALTH_COMMAND"; then return 0; fi
    elif code=$(curl --silent --fail --noproxy '*' --max-time 5 --output /dev/null --write-out '%{http_code}' "$HEALTH_URL") && [[ "$code" == 2?? ]]; then
      return 0
    fi
    if (( attempt < 6 )); then sleep 2; fi
  done
  return 1
)
switch_release() {
  local staged="$CURRENT.next"
  rm -f -- "$staged" || return 1
  ln -s -- "$RELEASES/$1" "$staged" || return 1
  mv -Tf -- "$staged" "$CURRENT"
}
deps() (
  unset GH_READ_TOKEN NTFY_URL NTFY_TOKEN
  cd -- "$1" || exit 1
  if [[ -n "${PREPARE_COMMAND:-}" ]]; then
    "$PREPARE_COMMAND"
    exit
  fi
  case "$KIND" in
    node) npm ci --omit=dev --ignore-scripts --no-audit --no-fund ;;
    python)
      python3 -m venv .venv || exit 1
      .venv/bin/pip install --require-hashes --only-binary=:all: -r requirements.lock || exit 1
      .venv/bin/pip install --no-deps --only-binary=:all: dist/*.whl ;;
  esac
)
refresh_old_deps() {
  local release="$1" dependency_dir=node_modules
  [[ "$KIND" != python ]] || dependency_dir=.venv
  local live="$release/$dependency_dir" saved="$release/$dependency_dir.pi-save"
  if [[ -e "$saved" ]]; then
    rm -rf -- "$live" || return 1
    mv -- "$saved" "$live" || return 1
  fi
  if [[ -e "$live" ]]; then mv -- "$live" "$saved" || return 1; fi
  if deps "$release"; then
    rm -rf -- "$saved"
  elif [[ -e "$saved" ]]; then
    rm -rf -- "$live" || return 1
    mv -- "$saved" "$live" || return 1
    echo 'Dependency reinstall failed; restored retained known-good dependencies' >&2
  else
    return 1
  fi
}
compose() (
  unset GH_READ_TOKEN NTFY_URL NTFY_TOKEN
  PI_IMAGE="$2" docker compose --project-name "$PROJECT" --file "$RELEASES/$1/compose.deploy.yaml" "${@:3}"
)
compose_images() {
  compose "$1" "$2" config --format json | python3 "$HERE/compose-check.py" "$2" "$DATA_DIR"
}
retain_images() {
  local images image index=0
  images=$(compose_images "$1" "$2") || return 1
  while IFS= read -r image; do
    docker image tag "$image" "pi-cicd/$PROJECT:$1-$index" || return 1
    index=$((index + 1))
  done <<< "$images"
}
restart_release() {
  if [[ "$KIND" == docker ]]; then
    compose_images "$1" "$2" >/dev/null && compose "$1" "$2" up -d --no-build --pull never --remove-orphans
  elif [[ -n "$SERVICE" ]]; then
    systemctl --user restart "$SERVICE"
  fi
}
prune_safe() {
  docker image prune --force --filter until=168h || return 1
  docker builder prune --force --filter until=168h --keep-storage 1GB
}
security_compatible() {
  if [[ -f "$STATE/config/security-required" && ! -f "$RELEASES/$1/Backend/database/security_schema.py" ]]; then
    printf '%s\n' 'Refused a pre-MFA release because the secure cutover is active' >&2
    return 1
  fi
}
rollback_to() {
  local sha image
  sha=$(read_state "$1" sha) || return 1
  image=$(read_state "$1" image) || return 1
  [[ -d "$RELEASES/$sha" ]] || return 1
  security_compatible "$sha" || return 1
  if [[ "$KIND" != docker ]]; then refresh_old_deps "$RELEASES/$sha" || return 1; fi
  switch_release "$sha" && restart_release "$sha" "$image" && health && write_state "$GOOD" "$sha" "$image"
}
lock() {
  mkdir -p -- "$RELEASES" && { exec 9>"$STATE/deploy.lock"; } && flock -w 30 9
}
confirm_account() { [[ $(id -un) == "${DEPLOY_USER:-k1taru}" && $(id -u) != 0 ]]; }
