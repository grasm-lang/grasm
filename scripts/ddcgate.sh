#!/usr/bin/env bash
# `scripts/ddc.sh` as `allgates.sh` runs it (docs/self-hosting.md §6.33,
# decision (R10)): the release built from this checkout by
# `scripts/package.sh` -- the arm64 and x86-64 macOS archives, and x86-64
# Linux when GRASM_X64_ROOT is set -- then rebuilt by each T given (t1 by
# default; T2 and T3 run on CI on every run of the stage-2 path, and here
# before a release) and the three controls.
#
#   scripts/ddcgate.sh [T...]
#
# DDC_DIST=<dir> takes a release already built (a `package.sh` OUT's `dist`)
# instead of building one.
set -uo pipefail
cd "$(dirname "$0")/.."
[ $# -gt 0 ] || set -- t1
WORK=$(mktemp -d "${TMPDIR:-/tmp}/ddcgate.XXXXXX")
trap 'rm -rf "$WORK"' EXIT
DIST=${DDC_DIST:-}
if [ -z "$DIST" ]; then
    t=$SECONDS
    if ! GRASM_PACKAGE_DIRTY=1 scripts/package.sh "$WORK/rel" >"$WORK/package.log" 2>&1; then
        echo "error: the release does not build"
        tail -20 "$WORK/package.log"
        exit 1
    fi
    echo "the release: $((SECONDS - t)) s"
    DIST="$WORK/rel/dist"
fi
DDC_WORK="$WORK/ddc" scripts/ddc.sh "$DIST" "$@"
