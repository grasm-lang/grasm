#!/usr/bin/env bash
# Selects one of the image's Xcodes for the rest of a CI job, and holds it to
# the linker and SDK it is meant to have (docs/self-hosting.md §6.36,
# scripts/ci/coverage.py's RUNNERS): xcode-select for every program the job
# starts, DEVELOPER_DIR for the later steps as well, in case something set
# one before. It stops the job when the image lacks that Xcode or when its
# ld or SDK is not the one named, so an image that moves cannot move the
# pin with it.
#
#   scripts/ci/xcode.sh <Xcode.app> <ld version> <SDK version>
#
# Run before Homebrew's bash is on the PATH, so bash 3.2 must do.
set -euo pipefail
[ $# -eq 3 ] || { echo "usage: scripts/ci/xcode.sh <Xcode.app> <ld version> <SDK version>"; exit 2; }
APP=$1
WANT_LD=$2
WANT_SDK=$3
if [ ! -d "$APP/Contents/Developer" ]; then
    echo "error: this image has no $APP; it has:"
    ls -d /Applications/Xcode*.app 2>/dev/null | sed 's/^/  /' || true
    exit 1
fi
sudo xcode-select -s "$APP/Contents/Developer"
export DEVELOPER_DIR="$APP/Contents/Developer"
[ -n "${GITHUB_ENV:-}" ] && echo "DEVELOPER_DIR=$DEVELOPER_DIR" >>"$GITHUB_ENV"
ld_v=$(ld -v 2>&1 | sed -n 's/.*PROJECT:ld-\([0-9.]*\).*/\1/p' | head -1) || true
sdk_v=$(xcrun --show-sdk-version 2>/dev/null) || true
echo "xcode-select: $(xcode-select -p)"
echo "ld: $ld_v ($(ld -v 2>&1 | head -1 || true))"
echo "sdk: $sdk_v $(xcrun --show-sdk-path 2>/dev/null)"
echo "cc: $(cc --version 2>/dev/null | head -1)"
if [ "$ld_v" != "$WANT_LD" ] || [ "$sdk_v" != "$WANT_SDK" ]; then
    echo "error: $APP gives ld ${ld_v:-unknown} and SDK ${sdk_v:-unknown}, not the ld-$WANT_LD and SDK $WANT_SDK it is selected for"
    exit 1
fi
