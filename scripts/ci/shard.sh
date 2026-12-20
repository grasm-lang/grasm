#!/usr/bin/env bash
# One shard of CI's whole-suite run (.github/workflows/allgates.yml,
# docs/self-hosting.md §6.36, the decision of 2026-12-19): the gates
# scripts/ci/shards.txt gives it, through scripts/allgates.sh as the local
# run runs them, each named `=gate` so it matches that gate alone, then
# `litter`.
#
#   GRASM=<stage-2 grasm> RUST_FINAL=<kit> scripts/ci/shard.sh <shard> <out>
#
# <out> gets results.txt -- the shard's name, its clidiff slice if it has
# one, the bash, ld and SDK the gates meet, and allgates' own output, every
# gate's line -- and logs/, the gates' logs. The exit status is allgates'.
# With cargo or rustc on the PATH this refuses to start: it is the run
# without them.
set -uo pipefail
cd "$(dirname "$0")/../.."
[ $# -eq 2 ] || { echo "usage: scripts/ci/shard.sh <shard> <out>"; exit 2; }
SHARD=$1
OUT=$2
for t in cargo rustc; do
    if command -v "$t" >/dev/null 2>&1; then
        echo "error: $t is on the PATH ($(command -v "$t")): this is the run without the Rust toolchain"
        exit 1
    fi
done
[ -n "${GRASM:-}" ] && [ -n "${RUST_FINAL:-}" ] || { echo "error: GRASM and RUST_FINAL must both be named"; exit 1; }
line=$(awk -v s="$SHARD" '$1 == s' scripts/ci/shards.txt)
[ -n "$line" ] || { echo "error: no shard $SHARD in scripts/ci/shards.txt"; exit 1; }
read -r -a words <<<"$line"
declare -a pats=()
sections=
for w in "${words[@]:2}"; do
    case "$w" in
    clidiff:*)
        sections=${w#clidiff:}
        pats+=("=clidiff")
        ;;
    *) pats+=("=$w") ;;
    esac
done
pats+=("=litter")
mkdir -p "$OUT/logs"
# What the gates meet that this Mac and the runner can differ in: the bash
# every `#!/usr/bin/env bash` reaches (scripts/ci/oracles.sh puts Homebrew's
# first; the image's own is 3.2, under which the second whole run's gates
# went wrong), and the linker and SDK, which compiler/link's byte-for-byte
# comparisons follow (scripts/ci/coverage.py, RUNNERS). collect holds a
# shard whose profile pins them to its `ld:` and `sdk:` lines.
{
    echo "shard: $SHARD"
    [ -n "$sections" ] && echo "clidiff sections: $sections"
    echo "gates: ${pats[*]}"
    echo "bash: $(command -v bash) $(bash --version | head -1)"
    echo "ld: $(ld -v 2>&1 | sed -n 's/.*PROJECT:ld-\([0-9.]*\).*/\1/p' | head -1) ($(ld -v 2>&1 | head -1))"
    echo "sdk: $(xcrun --show-sdk-version 2>/dev/null) $(xcrun --show-sdk-path 2>/dev/null)"
    echo "xcode: $(xcode-select -p 2>/dev/null)${DEVELOPER_DIR:+ (DEVELOPER_DIR=$DEVELOPER_DIR)}; macOS $(sw_vers -productVersion 2>/dev/null)"
} >"$OUT/results.txt"
# CLIDIFF_SECTIONS names the slice to clidiff alone; no other gate reads it.
CLIDIFF_SECTIONS=$sections LOGS="$OUT/logs" scripts/allgates.sh "${pats[@]}" 2>&1 | tee -a "$OUT/results.txt"
rc=${PIPESTATUS[0]}
echo "exit: $rc" >>"$OUT/results.txt"
exit "$rc"
