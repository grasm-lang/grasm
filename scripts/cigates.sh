#!/usr/bin/env bash
# The quick subset of the gates CI runs without the Rust toolchain
# (docs/self-hosting.md §6.36, decision (Q11)), on every push by
# nocargo.yml. The whole suite runs on CI too since the owner's decision of
# 2026-12-19, in the shards of scripts/ci/shards.txt
# (.github/workflows/allgates.yml); this is the check that comes back in
# hours, not a day. The subset, by rule, not by choice:
#
#   1. every gate ci.yml ran before part four, as it ran them: difftest,
#      agreetest, nativegaps, northstar, gold, leakcheck, and the generators
#      fuzz_rows, fuzz_extern, fuzz_handlers, fuzz_differential,
#      fuzz_fallible, fuzz_generics, fuzz_places, fuzz_methods, fuzz_fusions;
#   2. the part-four gates that read no corpus: rustfinal, conformance,
#      kernel;
#   3. the first gate of each A group that compares with the Rust reference
#      over the corpus -- tokentest (A1), tirinterp (A2), s3subset (A3),
#      rtswap (A4), wasmsubset (A6) -- on one directory of it, `examples`
#      (DIRS=, FILES=): enough to show each still compares, not a census.
#      clidiff (A5) is not among them: it has no slice, and costs hours.
#
#   GRASM=<stage-2 grasm> RUST_FINAL=<kit> scripts/cigates.sh
#
# Each gate is run as allgates.sh runs it and judged by its exit status; a
# gate that exits 77 is counted as not run, never as passed. With cargo or
# rustc on the PATH this refuses to start: it is the run without them.
set -uo pipefail
cd "$(dirname "$0")/.."
for t in cargo rustc; do
    if command -v "$t" >/dev/null 2>&1; then
        echo "error: $t is on the PATH ($(command -v "$t")): this is the run without the Rust toolchain"
        exit 1
    fi
done
[ -n "${GRASM:-}" ] && [ -n "${RUST_FINAL:-}" ] || { echo "error: GRASM and RUST_FINAL must both be named"; exit 1; }
# The bash the gates run under, and this script's own, as allgates.sh holds
# them: 4.4 or later. Under macOS's /bin/bash 3.2, the only one a GitHub
# runner has, wasmsubset stopped at its stack table ("closure: unbound
# variable", where 3.2 refuses `declare -A` and reads the subscript as
# arithmetic) with exit 0, so on nocargo.yml it passed whatever its corpus
# loop had found (docs/self-hosting.md §6.36).
for b in "$BASH" "$(command -v bash)"; do
    v=$("$b" -c 'echo "${BASH_VERSINFO[0]} ${BASH_VERSINFO[1]}"' 2>/dev/null)
    if [ -z "$v" ] || [ "${v% *}" -lt 4 ] || { [ "${v% *}" -eq 4 ] && [ "${v#* }" -lt 4 ]; }; then
        echo "error: bash $b is $(echo "${v:-unknown}" | tr ' ' .): the gates need 4.4 or later (Homebrew's bash first on the PATH)"
        exit 1
    fi
done
export GRASM RUST_FINAL
LOGS=${LOGS:-$(mktemp -d)}
mkdir -p "$LOGS"
git ls-files '*.gr' | grep '^examples/' >"$LOGS/examples.txt"
passed=0
failed=0
notrun=0
declare -a FAILED=()
gate() { # name, then the command
    local name=$1 rc t=$SECONDS
    shift
    printf '%-14s ' "$name"
    "$@" >"$LOGS/$name.log" 2>&1
    rc=$?
    if [ "$rc" = 0 ]; then
        passed=$((passed + 1))
        echo "PASS  $((SECONDS - t)) s  $(grep -hE '[a-z-]+: [0-9]+.*[a-z-]+: [0-9]+' "$LOGS/$name.log" | tail -1)"
    elif [ "$rc" = 77 ]; then
        notrun=$((notrun + 1))
        echo "NOT RUN  $(tail -1 "$LOGS/$name.log")"
    else
        failed=$((failed + 1))
        FAILED+=("$name")
        echo "FAIL  (exit $rc) $((SECONDS - t)) s"
        tail -15 "$LOGS/$name.log" | sed 's/^/    /'
    fi
}
# 1
gate difftest scripts/difftest.sh
gate agreetest scripts/agreetest.sh
gate nativegaps scripts/nativegaps.sh
gate northstar scripts/northstar.sh
gate gold ProjectGold/run.sh
gate leakcheck scripts/leakcheck.sh
gate fuzz_rows python3 scripts/fuzz_rows.py --packages
gate fuzz_extern python3 scripts/fuzz_extern.py
gate fuzz_handlers python3 scripts/fuzz_handlers.py --count 120
gate fuzz_differential python3 scripts/fuzz_differential.py --count 150
gate fuzz_fallible python3 scripts/fuzz_fallible.py 100
gate fuzz_generics python3 scripts/fuzz_generics.py --count 100
gate fuzz_places python3 scripts/fuzz_places.py
gate fuzz_methods python3 scripts/fuzz_methods.py
gate fuzz_fusions python3 scripts/fuzz_fusions.py
# 2
gate rustfinal scripts/rustfinaltest.sh
gate conformance python3 scripts/conformance.py
gate kernel python3 scripts/kernel.py
# 3
gate tokentest env FILES="$LOGS/examples.txt" scripts/tokentest.sh
gate tirinterp env DIRS=examples scripts/tirinterp.sh
gate s3subset env DIRS=examples scripts/s3subset.sh
gate rtswap env DIRS=examples scripts/rtswap.sh
gate wasmsubset env DIRS=examples scripts/wasmsubset.sh
total=$((passed + failed + notrun))
echo "cigates: $total gates   passed: $passed   failed: $failed   not run: $notrun"
echo "the subset of docs/self-hosting.md §6.36 (Q11); the whole suite is allgates.yml's, in the shards of scripts/ci/shards.txt"
[ "$total" = 23 ] || { echo "error: $total gates ran, not the 23 the rule names"; exit 1; }
[ "$failed" = 0 ] || { echo "failed: ${FAILED[*]}"; exit 1; }
