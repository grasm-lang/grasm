#!/usr/bin/env bash
# A program and the same without the types it writes down
# (docs/self-hosting.md §6.105).
#
# Where a `let` writes its type the checker knows it before the name is used;
# without it, often only afterwards. The two must come to the same: every
# `let` and `var` with a written type loses it, one at a time, in the
# conformance programs, the fixtures and the programs of the Rust test suites,
# and the checker is asked again (scripts/lib/erase.py says what it may
# answer). An erased program that is accepted has the written one's TIR but
# for its places, so it need not be run: it is the same program from there on.
#
# scripts/fixtures/erase holds programs whose list, map, `None` or closure is
# looked into before anything says what it is; nothing else in the repository
# does that.
#
# SWEEP=1 adds the examples, tools and packages, ten times as many: 4 min 45 s
# for one checker with the Mac busy, so it is for a change of the checker and
# not in the suite.
#
# Both commands are held to it, each to its own answers. `FRONT=` names a
# prebuilt frontend and holds it alone (scripts/diagcontrols.sh).
set -uo pipefail
cd "$(dirname "$0")/.."
GRASM=${GRASM:-./target/release/grasm}
. "$(dirname "$0")/lib/fresh.sh"
fresh_or_stop "./target/release/grasm"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

if [ -n "${FRONT:-}" ]; then
    checkers=("$FRONT")
else
    . "$(dirname "$0")/lib/rustfinal.sh"
    rustfinal_roles "$GRASM" || exit 1
    rust=$(rustfinal_file grasm) || exit 1
    checkers=("$rust")
    [ "$(rf_abs "$rust")" = "$(rf_abs "$GRASM")" ] || checkers+=("$GRASM")
fi

git ls-files 'spec/conformance/*.gr' 'scripts/fixtures/*.gr' >"$WORK/files"
[ -z "${SWEEP:-}" ] || git ls-files 'examples/*.gr' 'tools/*.gr' 'packages/*.gr' >>"$WORK/files"
mkdir -p "$WORK/rust"
python3 scripts/lib/rust_sources.py --from scripts/lib/rust-literals.jsonl "$WORK/rust" >/dev/null || exit 1
find "$WORK/rust" -name '*.gr' | sort >>"$WORK/files"
python3 scripts/lib/erase.py --floor 470 "${checkers[@]}" <"$WORK/files"
