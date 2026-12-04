#!/usr/bin/env bash
# `scripts/hostcheck.sh` as `allgates.sh` runs it on the Mac (docs/self-hosting.md
# §6.32): stage 2 built from this checkout (`scripts/stage2_build.sh`), the
# archive for TRIPLE packed by it (`scripts/stage2_package.sh`), and the
# archive checked on this machine -- arm64 natively, x86-64 under Rosetta.
# The Linux archives are checked on CI's Linux runners
# (`.github/workflows/stage2.yml`).
#
#   scripts/hostgate.sh aarch64-apple-darwin | x86_64-apple-darwin
#
# HOSTGATE_STAGE2=<dir> takes a stage 2 already built (the `d2` directory of
# `scripts/stage2_build.sh`) instead of building one. Exits 77 where the
# archive cannot run: x86-64 with no Rosetta, or not on a Mac.
set -uo pipefail
cd "$(dirname "$0")/.."
T=${1:-}
case "$T" in
aarch64-apple-darwin) [ "$(uname -s)-$(uname -m)" = Darwin-arm64 ] || { echo "not run: not an arm64 Mac"; exit 77; } ;;
x86_64-apple-darwin) [ "$(uname -s)-$(uname -m)" = Darwin-arm64 ] && arch -x86_64 /usr/bin/true 2>/dev/null ||
    { echo "not run: no Rosetta on an arm64 Mac to run the x86-64 archive"; exit 77; } ;;
*) echo "usage: $0 aarch64-apple-darwin | x86_64-apple-darwin"; exit 2 ;;
esac
W=$(mktemp -d "${TMPDIR:-/tmp}/hostgate.XXXXXX")
trap 'rm -rf "$W"' EXIT
S2=${HOSTGATE_STAGE2:-}
if [ -z "$S2" ]; then
    # Stage 0 is STAGE0, or the rust-final kit's command, checked
    # (docs/self-hosting.md §6.36): never a cargo build here.
    if [ -n "${STAGE0:-}" ]; then
        export GRASM=$STAGE0
    elif [ -n "${RUST_FINAL:-}" ]; then
        . scripts/lib/rustfinal.sh
        GRASM=$(rustfinal_file grasm) || exit 1
        export GRASM
    fi
    scripts/stage2_build.sh "$W/st" || exit 1
    S2="$W/st/d2"
fi
scripts/stage2_package.sh "$S2" "$T" "$W/dist" || exit 1
scripts/hostcheck.sh "$(ls "$W"/dist/grasm-*.tar.gz)"
