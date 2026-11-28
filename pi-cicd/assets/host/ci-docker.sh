#!/usr/bin/env bash
set -euo pipefail
docker buildx build --platform "$PI_PLATFORM" --target test --load --tag pi-ci-test .
docker run --rm pi-ci-test
