#!/usr/bin/env bash
# The language server's query engine held to the checker (docs/self-hosting.md
# §6.27): `front querytest P` loads P as `grasm lsp` loads a buffer; the first
# effect pass from summaries must give `effrows.build`'s rows; then one engine
# checks it five times -- from scratch, after a statement with a type error is
# added to its first function (a body), after a closure is bound there instead
# (a closure's row), after a call that performs `net` is (a function's row),
# and back to the text -- with the verify switch on, and each list of
# diagnostics, every module's, must be `check_program`'s for the same text
# (compiler/front/src/qtest.gr). The
# programs: every `.gr` file git tracks, and the programs diagdiff writes from
# the Rust test suites (scripts/lib/rust_sources.py) and its package graphs
# (scripts/lib/diagcases.py), which reach the checker's errors the corpus does
# not.
#
# The counts must add up, and a run that compared too few programs, too few
# diagnostics or reused too few modules fails: a gate that compared nothing,
# or an engine that reused nothing, has shown nothing.
#
# `FRONT=` names a prebuilt frontend (a stage's, or a control's); `FILES=` a
# file listing the paths to compare instead (the floors then do not hold).
set -uo pipefail
cd "$(dirname "$0")/.."
GRASM=${GRASM:-./target/release/grasm}
. "$(dirname "$0")/lib/fresh.sh"
fresh_or_stop "./target/release/grasm"

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

FRONT=${FRONT:-}
if [ -z "$FRONT" ]; then
    FRONT="$WORK/front"
    if ! "$GRASM" build compiler/front/src/main.gr --native -o "$FRONT" >"$WORK/build.log" 2>&1; then
        echo "error: compiler/front does not build:"
        sed 's/^/  /' "$WORK/build.log"
        exit 1
    fi
fi

if [ -n "${FILES:-}" ]; then
    cp "$FILES" "$WORK/files"
else
    git ls-files '*.gr' >"$WORK/files"
    mkdir -p "$WORK/rust"
    python3 scripts/lib/rust_sources.py "$WORK/rust" crates/grasm_sema/tests/check_tests.rs \
        crates/grasm_syntax/tests/parser_tests.rs crates/grasm_sema/tests/module_tests.rs \
        crates/grasm_sema/tests/stress_tests.rs crates/grasm/tests/cli_tests.rs >/dev/null
    find "$WORK/rust" -name '*.gr' | sort >>"$WORK/files"
    python3 scripts/lib/diagcases.py "$WORK/cases" >>"$WORK/files"
fi

runs=0
same=0
skipped=0
diags=0
edited=0
reused=0
modules=0
rowch=0
clonly=0
effr=0
efft=0
sumr=0
sumt=0
declare -a FAILED=()
while IFS= read -r f; do
    runs=$((runs + 1))
    out=$("$FRONT" querytest "$f" 2>"$WORK/err")
    rc=$?
    case "$out" in
    "same: "*)
        if [ $rc -ne 0 ]; then
            FAILED+=("$f: exit $rc after \"$out\"")
            continue
        fi
        # same: N diagnostics, M edited, reused R of K, rows changed A,
        # closure rows alone B, effect parts reused C of D, summaries reused
        # E of F
        re='^same: ([0-9]+) diagnostics, ([0-9]+) edited, reused ([0-9]+) of ([0-9]+), rows changed ([0-9]+), closure rows alone ([0-9]+), effect parts reused ([0-9]+) of ([0-9]+), summaries reused ([0-9]+) of ([0-9]+)$'
        if ! [[ "$out" =~ $re ]]; then
            FAILED+=("$f: a line this gate does not read: $out")
            continue
        fi
        same=$((same + 1))
        diags=$((diags + BASH_REMATCH[1]))
        edited=$((edited + BASH_REMATCH[2]))
        reused=$((reused + BASH_REMATCH[3]))
        modules=$((modules + BASH_REMATCH[4]))
        rowch=$((rowch + (BASH_REMATCH[5] > 0)))
        clonly=$((clonly + (BASH_REMATCH[6] > 0)))
        effr=$((effr + BASH_REMATCH[7]))
        efft=$((efft + BASH_REMATCH[8]))
        sumr=$((sumr + BASH_REMATCH[9]))
        sumt=$((sumt + BASH_REMATCH[10]))
        ;;
    "skip: "*)
        skipped=$((skipped + 1))
        ;;
    *)
        FAILED+=("$f: exit $rc: ${out:-(nothing)} $(head -c 300 "$WORK/err")")
        ;;
    esac
done <"$WORK/files"

echo "querytest: $runs programs   the same: $same   skipped (the loader or the parser reports): $skipped   diagnostics compared: $diags, $edited after the last edit   modules reused after the body edit: $reused of $modules"
echo "querytest effects: programs where an edit changed a function's row: $rowch, a closure's row alone: $clonly   effect parts reused: $effr of $efft   summaries reused: $sumr of $sumt"
if [ ${#FAILED[@]} -gt 0 ]; then
    printf 'DIFF: %s\n' "${FAILED[@]}" | head -40
    echo "${#FAILED[@]} program(s) differ"
    exit 1
fi
if [ $((same + skipped)) -ne "$runs" ]; then
    echo "the counts do not add up"
    exit 1
fi
if [ -z "${FILES:-}" ]; then
    # Floors, a margin below the first whole run (2026-11-26, 919ac402: 2,975
    # programs, 2,685 the same, 437 diagnostics from scratch, 6,001 modules
    # reused of 8,700 after the body edit; after the last edit, which is the
    # one that performs `net` since step three, 4,407 on da75006f).
    if [ "$same" -lt 2600 ] || [ "$diags" -lt 400 ] || [ "$edited" -lt 4200 ] || [ "$reused" -lt 5700 ]; then
        echo "too little compared: $same programs the same, $diags diagnostics and $edited after the edit, $reused modules reused"
        exit 1
    fi
    # The effect rows', a margin below step three's whole run (2026-11-26,
    # da75006f: 2,603 programs where an edit changed a function's row and
    # 2,626 where one changed a closure's alone; 13,044 of 43,500 effect
    # parts and 37,188 of 87,000 summaries reused).
    if [ "$rowch" -lt 2500 ] || [ "$clonly" -lt 2500 ] || [ "$effr" -lt 12000 ] || [ "$sumr" -lt 35000 ]; then
        echo "too little compared: $rowch programs with a function's row changed, $clonly with a closure's alone, $effr effect parts and $sumr summaries reused"
        exit 1
    fi
fi
