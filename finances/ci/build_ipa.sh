#!/usr/bin/env bash
# Builds an UNSIGNED MesFinances.ipa on a macOS runner (no Apple account needed).
# SideStore signs it on the iPad/iPhone at install time.
set -euo pipefail
cd "$(dirname "$0")/.."

BUILD_NUMBER="${GITHUB_RUN_NUMBER:-1}"
APP_VERSION="$(tr -d '[:space:]' < VERSION).${BUILD_NUMBER}"

command -v xcodegen >/dev/null || brew install xcodegen
xcodegen generate

mkdir -p build
if ! xcodebuild \
    -project MesFinances.xcodeproj \
    -scheme MesFinances \
    -configuration Release \
    -sdk iphoneos \
    -destination "generic/platform=iOS" \
    -derivedDataPath build/dd \
    MARKETING_VERSION="$APP_VERSION" CURRENT_PROJECT_VERSION="$BUILD_NUMBER" \
    CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY="" \
    DEVELOPMENT_TEAM="" PROVISIONING_PROFILE_SPECIFIER="" \
    build > build/xcodebuild.log 2>&1; then
  echo "::group::Compiler errors"
  grep -E "error:" -A 3 build/xcodebuild.log | head -n 200 || true
  echo "::endgroup::"
  grep -E "error:" build/xcodebuild.log | sort -u | head -n 40 | while IFS= read -r line; do
    echo "::error::${line}"
  done
  tail -n 30 build/xcodebuild.log
  exit 1
fi
grep -E "warning:" build/xcodebuild.log | sort -u | head -n 40 || true
tail -n 5 build/xcodebuild.log

APP="$(find build/dd/Build/Products -maxdepth 2 -name '*.app' -type d | head -n 1)"
[[ -n "$APP" ]] || { echo "::error::No .app produced"; exit 1; }

rm -rf build/ipa && mkdir -p build/ipa/Payload
cp -R "$APP" build/ipa/Payload/
(cd build/ipa && zip -qry MesFinances.ipa Payload && rm -rf Payload)
echo "$APP_VERSION" > build/ipa/version.txt
ls -la build/ipa
