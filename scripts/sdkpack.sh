#!/usr/bin/env bash
# The macOS SDK files a release's link reads, packed for another machine
# (docs/self-hosting.md §6.33, decision (R9)): `OUT/MacOSX.sdk` and
# `OUT/sdk.tar`, the copy as one file (so that libSystem.tbd stays a link
# through CI's artifacts). Prints the SDK's version and digest
# (`scripts/lib/sdk.sh`).
#
#   scripts/sdkpack.sh OUT            the SDK GRASM_SDK or SDKROOT names, else xcrun's
set -uo pipefail
cd "$(dirname "$0")/.."
. scripts/lib/sdk.sh
[ $# -eq 1 ] || { echo "usage: $0 OUT"; exit 2; }
mkdir -p "$1" || exit 1
OUT=$(cd "$1" && pwd -P)
SDK=$(sdk_default)
[ -n "$SDK" ] && [ -f "$SDK/SDKSettings.json" ] || { echo "error: no macOS SDK"; exit 1; }
sdk_pack "$SDK" "$OUT" || exit 1
(cd "$OUT" && tar -cf sdk.tar MacOSX.sdk) || exit 1
echo "sdk: $SDK, version $(sdk_version "$SDK"), $(sdk_count "$SDK") files, sha256 $(sdk_digest "$OUT/MacOSX.sdk")"
