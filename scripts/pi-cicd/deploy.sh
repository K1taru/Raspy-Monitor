#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "$0")/common.sh"
stage=authorization
outcome=not-rolled-back
affected=false
candidate=
dry_run=false
authorized=false
manual=false
pull=false
case "${1:-}" in
  --dry-run) dry_run=true ;;
  --manual)
    [[ $# == 3 && "$KIND" != docker && -f "$3" ]]
    manual=true
    export TARGET_SHA="$2" RELEASE_ARCHIVE="$3" GITHUB_SHA="$2"
    ;;
  --pull)
    [[ $# == 3 && "$KIND" == python && -f "$3" ]]
    pull=true
    export TARGET_SHA="$2" RELEASE_ARCHIVE="$3" GITHUB_SHA="$2"
    ;;
  '') ;;
  *) echo 'Usage: deploy.sh [--dry-run | --manual SHA /path/to/release.tgz | --pull SHA /path/to/release.tgz]' >&2; exit 2 ;;
esac
finish() {
  local status=$?
  trap - EXIT
  trap '' INT TERM
  if (( status != 0 )); then
    if $affected && [[ -f "$PENDING" ]]; then
      if rollback_to "$PENDING" && rm -f "$PENDING"; then outcome=rolled-back; else outcome=rollback-failed; fi
    fi
    echo "::error::Deploy failed stage=$stage outcome=$outcome"
    if ! $dry_run && [[ -n "${NTFY_URL:-}" && -n "${NTFY_TOKEN:-}" ]] && notify "$stage" "$outcome"; then delivered=true; else delivered=false; fi
  fi
  if $authorized && ! $dry_run; then
    python3 "$HERE/event.py" "$STATE/logs" "$stage" "$outcome" "$status" || echo "Could not write deployment event" >&2
  fi
  if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
    printf 'stage=%s\noutcome=%s\nnotified=%s\n' "$stage" "$outcome" "${delivered:-false}" >> "$GITHUB_OUTPUT"
  fi
  exit "$status"
}
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

confirm_account
if $dry_run; then
  :
elif $manual; then
  [[ $(git -C "$REPO_PATH" symbolic-ref -q HEAD) == refs/heads/main &&
     $(git -C "$REPO_PATH" rev-parse HEAD) == "$TARGET_SHA" ]]
  unset GH_READ_TOKEN
elif $pull; then
  unset GH_READ_TOKEN
else
  [[ "${GITHUB_EVENT_NAME:-}" == push && "${GITHUB_REF:-}" == refs/heads/main &&
     "${GITHUB_ACTOR:-}" == K1taru && "${GITHUB_RUN_ATTEMPT:-1}" == 1 ]]
fi
[[ "${TARGET_SHA:-}" =~ ^[0-9a-f]{40}$ ]]
stage=preflight
[[ -d "$REPO_PATH/.git" ]]
if ! $manual; then
  [[ $(git -C "$REPO_PATH" remote get-url origin) == "https://github.com/K1taru/${REPO_NAME:-$PROJECT}.git" ]]
fi
lock
authorized=true
old_sha=$(read_state "$GOOD" sha)
old_image=$(read_state "$GOOD" image)
[[ -d "$RELEASES/$old_sha" ]]
disk_paths=("$REPO_PATH" "$STATE")
if ! $manual && ! $pull && ! $dry_run; then
  disk_paths+=("$RUNNER_ROOT")
fi
if [[ "$KIND" == docker ]]; then
  stage=docker-daemon
  if ! docker info >/dev/null 2>&1; then
    $dry_run && exit 1
    systemctl --user restart docker
    retry docker info >/dev/null
  fi
  docker info --format '{{json .SecurityOptions}}' | python3 -c 'import json, sys; sys.exit(not any("name=rootless" in s for s in json.load(sys.stdin)))'
  disk_paths+=("$(docker info --format '{{.DockerRootDir}}')")
fi
stage=disk
check_space() {
  local free inodes
  free=$(df -Pk -- "$1" | awk 'NR==2 {print $4}') || return 1
  inodes=$(df -Pi -- "$1" | awk 'NR==2 {print $4}') || return 1
  [[ "$free" =~ ^[0-9]+$ ]] && (( free >= MIN_FREE_KB )) || return 1
  [[ "$inodes" == '-' ]] || { [[ "$inodes" =~ ^[0-9]+$ ]] && (( inodes >= 1024 )); }
}
for path in "${disk_paths[@]}"; do
  if ! check_space "$path"; then
    if [[ "$KIND" == docker ]] && ! $dry_run; then prune_safe; fi
    check_space "$path" || { echo "Insufficient disk capacity at $path" >&2; exit 1; }
  fi
done
if $dry_run; then
  stage=dry-run
  [[ ! -e "$PENDING" && -L "$CURRENT" && $(readlink -f -- "$CURRENT") == "$RELEASES/$old_sha" ]]
  if [[ "$KIND" == docker ]]; then compose_images "$old_sha" "$old_image" >/dev/null; fi
  health
  echo 'Dry run passed: baseline, account, disk and localhost health'
  exit 0
fi
if [[ -e "$PENDING" ]]; then
  stage=recover-interrupted-deploy
  rollback_to "$PENDING" || { outcome=rollback-failed; exit 1; }
  rm -- "$PENDING"
  notify "$stage" rolled-back || true
  old_sha=$(read_state "$GOOD" sha)
  old_image=$(read_state "$GOOD" image)
fi
[[ -L "$CURRENT" && $(readlink -f -- "$CURRENT") == "$RELEASES/$old_sha" ]] || {
  echo 'Current release does not match known-good state; reconcile before deploy' >&2; exit 1;
}
fetch_main() {
  local askpass="$HERE/git-askpass.sh"
  if $pull; then askpass=/bin/false; fi
  GIT_TERMINAL_PROMPT=0 GIT_ASKPASS="$askpass" LC_ALL=C \
    git -C "$REPO_PATH" -c credential.helper= -c http.followRedirects=false fetch --no-tags origin \
    +refs/heads/main:refs/remotes/origin/main
}
stage=fetch
if $manual; then
  head=$(git -C "$REPO_PATH" rev-parse HEAD)
else
  retry fetch_main
  head=$(git -C "$REPO_PATH" rev-parse refs/remotes/origin/main)
fi
if [[ "$head" != "$TARGET_SHA" ]]; then echo 'Skipped stale commit'; outcome=skipped-stale; exit 0; fi
if [[ "$old_sha" == "$TARGET_SHA" ]]; then stage=health; health; outcome=already-current; exit 0; fi
stage=prepare
candidate="$RELEASES/$TARGET_SHA"
if [[ -e "$candidate" ]]; then
  # The previous release is already complete. Other candidates may be partial.
  prior_sha=''
  if [[ -f "$PREVIOUS" ]]; then prior_sha=$(read_state "$PREVIOUS" sha); fi
  if [[ "$prior_sha" != "$TARGET_SHA" ]]; then
    [[ ! -L "$candidate" ]]
    git -C "$REPO_PATH" worktree remove --force -- "$candidate"
  fi
fi
if [[ ! -d "$candidate" ]]; then
  git -C "$REPO_PATH" -c core.hooksPath=/dev/null worktree add --detach -- "$candidate" "$TARGET_SHA"
fi
image=''
if [[ "$KIND" == docker ]]; then
  image="${TARGET_IMAGE:?missing build digest}"
  digest=${image#"ghcr.io/k1taru/$PROJECT@sha256:"}
  [[ "$digest" =~ ^[0-9a-f]{64}$ && "$image" == "ghcr.io/k1taru/$PROJECT@sha256:$digest" ]]
  stage=compose-config
  compose_images "$TARGET_SHA" "$image" >/dev/null
  retain_images "$old_sha" "$old_image"
  stage=pull
  retry compose "$TARGET_SHA" "$image" pull
  retain_images "$TARGET_SHA" "$image"
else
  stage=artifact
  python3 "$HERE/release.py" unpack "${RELEASE_ARCHIVE:?missing build artifact}" "$candidate" "$TARGET_SHA"
  stage=dependencies
  if [[ -f "$PREVIOUS" ]] && [[ $(read_state "$PREVIOUS" sha) == "$TARGET_SHA" ]]; then
    refresh_old_deps "$candidate"
  else
    deps "$candidate"
  fi
fi
stage=recheck-main
if $manual; then
  head=$(git -C "$REPO_PATH" rev-parse HEAD)
else
  retry fetch_main
  head=$(git -C "$REPO_PATH" rev-parse refs/remotes/origin/main)
fi
if [[ "$head" != "$TARGET_SHA" ]]; then echo 'Skipped stale candidate'; outcome=skipped-stale; exit 0; fi

stage=security-compatibility
security_compatible "$TARGET_SHA"

stage=backup
python3 "$HERE/backup.py" "$DATA_DIR" "${BACKUP_DIR:-$REPO_PATH/../../backups/$PROJECT}"
stage=activate
write_state "$PENDING" "$old_sha" "$old_image"
affected=true
switch_release "$TARGET_SHA"
restart_release "$TARGET_SHA" "$image"
stage=health
health
stage=record
write_state "$PREVIOUS" "$old_sha" "$old_image"
write_state "$GOOD" "$TARGET_SHA" "$image"
rm -- "$PENDING"
affected=false
outcome=healthy

stage=housekeeping
for path in "$RELEASES"/*; do
  [[ -d "$path" && ! -L "$path" ]] || continue
  sha=${path##*/}
  [[ "$sha" =~ ^[0-9a-f]{40}$ && "$sha" != "$old_sha" && "$sha" != "$TARGET_SHA" ]] || continue
  git -C "$REPO_PATH" worktree remove --force -- "$path"
done
if [[ "$KIND" == docker ]]; then
  tags=$(docker image ls "pi-cicd/$PROJECT" --format '{{.Tag}}')
  while IFS= read -r tag; do
    [[ "$tag" =~ ^([0-9a-f]{40})-[0-9]+$ ]] || continue
    sha="${BASH_REMATCH[1]}"
    if [[ "$sha" != "$old_sha" && "$sha" != "$TARGET_SHA" ]]; then
      docker image rm "pi-cicd/$PROJECT:$tag"
    fi
  done <<< "$tags"
  prune_safe
fi
stage=complete
echo "Healthy deployment at $TARGET_SHA"
