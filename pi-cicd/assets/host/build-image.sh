set -euo pipefail
image="ghcr.io/${GITHUB_REPOSITORY,,}"
for delay in 4 8 0; do
  if docker buildx build --platform "$PI_PLATFORM" --push --tag "$image:$GITHUB_SHA" \
    --metadata-file "$RUNNER_TEMP/image.json" .; then
    digest=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["containerimage.digest"])' "$RUNNER_TEMP/image.json")
    [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]]
    printf 'image=%s@%s\n' "$image" "$digest" >> "$GITHUB_OUTPUT"
    exit 0
  fi
  if (( delay > 0 )); then sleep "$delay"; fi
done
exit 1
