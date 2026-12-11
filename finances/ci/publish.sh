#!/usr/bin/env bash
# Publishes the IPA as a release "finances-build-N" (never marked "latest", so the
# Mini Planète source is untouched) and refreshes the stable SideStore source:
#   https://github.com/<owner>/<repo>/releases/download/finances/source.json
set -euo pipefail
cd "$(dirname "$0")/.."

export APP_VERSION="$(cat build/ipa/version.txt)"
export BUILD_NUMBER="${GITHUB_RUN_NUMBER:?}"
export RELEASE_TAG="finances-build-${BUILD_NUMBER}"
export IPA_PATH="build/ipa/MesFinances.ipa"
export CHANGELOG="$(git log -1 --pretty=%s)"

python3 ci/make_source.py > build/ipa/source.json

gh release create "$RELEASE_TAG" "$IPA_PATH" \
  --title "Mes Finances ${APP_VERSION}" \
  --notes "${CHANGELOG}" \
  --target "$GITHUB_SHA" \
  --latest=false

gh release view finances >/dev/null 2>&1 || \
  gh release create finances --prerelease --latest=false \
    --title "Mes Finances – source SideStore" \
    --notes "Ajoute ce lien dans SideStore → Sources : https://github.com/${GITHUB_REPOSITORY}/releases/download/finances/source.json"
gh release upload finances build/ipa/source.json --clobber

# Keep the 3 most recent builds.
gh release list --limit 100 --json tagName --jq '.[].tagName' \
  | grep '^finances-build-' | sort -t- -k3 -n -r | tail -n +4 \
  | xargs -r -n1 gh release delete --cleanup-tag --yes

echo "SideStore source: https://github.com/${GITHUB_REPOSITORY}/releases/download/finances/source.json"
