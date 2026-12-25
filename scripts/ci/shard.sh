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
#
# In a shard with the `oracles` profile, each leaf oracle gate that failed
# (scripts/ci/coverage.py leaves) then runs again here with GRASM= the Rust
# reference's grasm, the seed its log names given back to it: the owner's
# rule of 2026-12-10 is that a gate failing the same both ways is reported
# by name as oracle drift. The same failure -- the same log, but for
# temporary paths and the two commands' own -- gives results.txt a line
# `drift: <gate> ...`; a pass with the Rust grasm, or another failure, a line
# `not drift: <gate> ...`, which is the command under test failing where the
# Rust one does not. The reruns' output and logs go to <out>/drift/, never
# to results.txt's gate lines, so each gate keeps its one result there, and
# scripts/ci/coverage.py collect reads the drift lines.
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
part=
for w in "${words[@]:2}"; do
    case "$w" in
    clidiff:*)
        sections=${w#clidiff:}
        pats+=("=clidiff")
        ;;
    clicontrols:*)
        part=${w#clicontrols:}
        pats+=("=clicontrols")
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
    [ -n "$part" ] && echo "clicontrols part: $part"
    echo "gates: ${pats[*]}"
    echo "bash: $(command -v bash) $(bash --version | head -1)"
    echo "ld: $(ld -v 2>&1 | sed -n 's/.*PROJECT:ld-\([0-9.]*\).*/\1/p' | head -1) ($(ld -v 2>&1 | head -1))"
    echo "sdk: $(xcrun --show-sdk-version 2>/dev/null) $(xcrun --show-sdk-path 2>/dev/null)"
    echo "xcode: $(xcode-select -p 2>/dev/null)${DEVELOPER_DIR:+ (DEVELOPER_DIR=$DEVELOPER_DIR)}; macOS $(sw_vers -productVersion 2>/dev/null)"
} >"$OUT/results.txt"
# CLIDIFF_SECTIONS names the slice to clidiff alone, CLICONTROLS_PART the part
# to clicontrols alone; no other gate reads either.
CLIDIFF_SECTIONS=$sections CLICONTROLS_PART=$part LOGS="$OUT/logs" scripts/allgates.sh "${pats[@]}" 2>&1 | tee -a "$OUT/results.txt"
rc=${PIPESTATUS[0]}
for g in $(python3 scripts/ci/coverage.py leaves "$SHARD"); do
    grep -qE "^$g +FAIL " "$OUT/results.txt" || continue
    seed=$(sed -n 's/.*SEED=\([0-9][0-9]*\).*/\1/p' "$OUT/logs/$g.log" | tail -1)
    mkdir -p "$OUT/drift/logs"
    # shellcheck disable=SC2086
    env ${seed:+SEED=$seed} GRASM="$RUST_FINAL/grasm" LOGS="$OUT/drift/logs" scripts/allgates.sh "=$g" >"$OUT/drift/$g.txt" 2>&1
    with="with GRASM= the Rust reference's grasm${seed:+ (SEED=$seed)}"
    if ! grep -qE "^$g +FAIL " "$OUT/drift/$g.txt"; then
        line=$(grep -E "^$g " "$OUT/drift/$g.txt" | head -1 | cut -c1-200)
        echo "not drift: $g $with: ${line:-no result line}" | tee -a "$OUT/results.txt"
    elif why=$(python3 scripts/ci/coverage.py samefail "$OUT/logs/$g.log" "$OUT/drift/logs/$g.log" "$GRASM" "$RUST_FINAL/grasm"); then
        echo "drift: $g the same failure $with: $why" | tee -a "$OUT/results.txt"
    else
        echo "not drift: $g failed otherwise $with: $why" | tee -a "$OUT/results.txt"
    fi
done
echo "exit: $rc" >>"$OUT/results.txt"
exit "$rc"
