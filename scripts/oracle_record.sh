#!/usr/bin/env bash
# The recorded Rust oracles (docs/self-hosting.md §6.36, decision (Q6), the
# coordinator's): the answers Rust's standard library gives the package gates
# b54diff, b56diff, b60diff and b61diff, tracked in
# scripts/lib/oracle-answers/, and the wasm libm probe fuzz_wasmmath holds the
# Grasm one to, tracked as scripts/wasm/libmprobe.wasm. The gates replay them
# and call no rustc. This makes them, with a rustc (the pinned one, 1.99.1),
# by running those gates with GRASM_RECORD_ORACLES set:
#
#   scripts/oracle_record.sh           writes the record into the tree
#   scripts/oracle_record.sh --check   makes it again elsewhere and fails on any
#                                      difference: CI's Rust job runs this, so
#                                      the record cannot rot silently
#
# GRASM= names the command the gates run, as for any gate.
set -uo pipefail
cd "$(dirname "$0")/.."
command -v rustc >/dev/null 2>&1 || { echo "error: a rustc is needed to make the record"; exit 1; }
echo "rustc: $(rustc -V)"
CHECK=0
[ "${1:-}" = --check ] && CHECK=1
OUT=$(mktemp -d "${TMPDIR:-/tmp}/oracle_record.XXXXXX")
trap 'rm -rf "$OUT"' EXIT
status=0
for g in b54 b56 b60 b61; do
    if ! GRASM_RECORD_ORACLES="$OUT/answers" "scripts/${g}_diff.sh" >"$OUT/$g.log" 2>&1; then
        echo "error: ${g}_diff failed while recording:"
        tail -5 "$OUT/$g.log" | sed 's/^/  /'
        status=1
    fi
done
if ! GRASM_RECORD_ORACLES="$OUT/wasm" FUZZ_WASMMATH_SEEDS=1 FUZZ_WASMMATH_CALLS=10 scripts/fuzz_wasmmath.sh >"$OUT/wasmmath.log" 2>&1; then
    echo "error: fuzz_wasmmath failed while recording:"
    tail -5 "$OUT/wasmmath.log" | sed 's/^/  /'
    status=1
fi
# ORACLE_RECORD_KEEP=<dir> keeps what was made, whatever happens next: CI's
# Rust job uploads it, so a record can be made where rustc is and committed.
if [ -n "${ORACLE_RECORD_KEEP:-}" ]; then
    mkdir -p "$ORACLE_RECORD_KEEP"
    cp -R "$OUT/answers" "$OUT/wasm" "$ORACLE_RECORD_KEEP/" 2>/dev/null
fi
[ "$status" = 0 ] || exit 1
want="rustnum rustpath rustescape rustfmt rustduration rustipaddr"
n=0
for name in $want; do
    [ -f "$OUT/answers/$name.txt" ] || { echo "error: no answers recorded for $name"; exit 1; }
    n=$((n + 1))
done
if [ "$CHECK" = 1 ]; then
    differ=0
    for name in $want; do
        cmp -s "$OUT/answers/$name.txt" "scripts/lib/oracle-answers/$name.txt" ||
            { echo "DIFFERS: $name: the tracked record is not what rustc answers now"; differ=$((differ + 1)); }
    done
    cmp -s "$OUT/wasm/libmprobe.wasm" scripts/wasm/libmprobe.wasm ||
        { echo "DIFFERS: libmprobe.wasm: the tracked probe is not what rustc builds now"; differ=$((differ + 1)); }
    echo "oracles: $((n + 1))   differ: $differ"
    [ "$differ" = 0 ] || exit 1
else
    mkdir -p scripts/lib/oracle-answers
    for name in $want; do cp "$OUT/answers/$name.txt" "scripts/lib/oracle-answers/$name.txt"; done
    cp "$OUT/wasm/libmprobe.wasm" scripts/wasm/libmprobe.wasm
    echo "recorded: $((n + 1)) oracles into scripts/lib/oracle-answers and scripts/wasm/libmprobe.wasm"
fi
