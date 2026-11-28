#!/usr/bin/env bash
# The language server's query engine held to the checker (docs/self-hosting.md
# §6.27): `front querytest P` loads P as `grasm lsp` loads a buffer and checks
# it three times with one engine -- from scratch, after a statement with a type
# error is added to its first function (every other module's check reused), and
# back to the text -- and each list of diagnostics, every module's, must be
# `check_program`'s for the same text (compiler/front/src/qtest.gr). The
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
        same=$((same + 1))
        # same: N diagnostics, M edited, reused R of K
        read -r _ n _ m _ _ r _ k <<<"$out"
        diags=$((diags + n))
        edited=$((edited + m))
        reused=$((reused + r))
        modules=$((modules + k))
        ;;
    "skip: "*)
        skipped=$((skipped + 1))
        ;;
    *)
        FAILED+=("$f: exit $rc: ${out:-(nothing)} $(head -c 300 "$WORK/err")")
        ;;
    esac
done <"$WORK/files"

echo "querytest: $runs programs   the same: $same   skipped (the loader or the parser reports): $skipped   diagnostics compared: $diags, $edited after the edit   modules reused after the edit: $reused of $modules"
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
    # programs, 2,685 the same, 437 diagnostics from scratch and 3,064 after
    # the edit, 6,001 modules reused of 8,700).
    if [ "$same" -lt 2600 ] || [ "$diags" -lt 400 ] || [ "$edited" -lt 2900 ] || [ "$reused" -lt 5700 ]; then
        echo "too little compared: $same programs the same, $diags diagnostics and $edited after the edit, $reused modules reused"
        exit 1
    fi
fi
