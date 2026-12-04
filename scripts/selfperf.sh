#!/usr/bin/env bash
# The bar of docs/self-hosting.md §6.31 (4b), the owner's, as a gate (§6.36,
# decision (Q8)): the stage-2 command's code and speed against the Rust
# reference's, two sessions taken apart (scripts/selfperf.py says how).
# Expected to fail until part five: allgates.sh names it in EXPECTED_FAIL,
# and it is never weakened to pass.
#
# The subject is GRASM when it is a Grasm command (rt.o beside it); with GRASM
# unset or the Rust command, stage 2 is built from this checkout first, so the
# Rust command is never compared with itself. The reference is the Rust
# reference's `grasm`, named and checked (scripts/lib/rustfinal.sh), and the
# two must be two programs.
set -uo pipefail
cd "$(dirname "$0")/.."
GRASM=${GRASM:-./target/release/grasm}
. scripts/lib/fresh.sh
fresh_or_stop "./target/release/grasm"
. scripts/lib/rustfinal.sh
WORK=$(mktemp -d "${TMPDIR:-/tmp}/selfperf.XXXXXX")
trap 'rm -rf "$WORK"' EXIT
if [ -f "$(dirname "$GRASM")/rt.o" ]; then
    SUBJECT=$GRASM
    rustfinal_ref
else
    rustfinal_ref
    GRASM="$REF" scripts/stage2_build.sh "$WORK/st" >"$WORK/st.log" 2>&1 || { echo "error: stage 2 does not build"; tail -5 "$WORK/st.log"; exit 1; }
    SUBJECT="$WORK/st/d2/grasm"
fi
rustfinal_roles "$SUBJECT"
[ "$(shasum -a 256 "$SUBJECT" | cut -d' ' -f1)" != "$(shasum -a 256 "$REF" | cut -d' ' -f1)" ] ||
    { echo "error: the subject and the reference are one program"; exit 1; }
echo "subject: $SUBJECT sha256 $(shasum -a 256 "$SUBJECT" | cut -d' ' -f1)"
echo "reference: $REF sha256 $(shasum -a 256 "$REF" | cut -d' ' -f1)"
exec python3 scripts/selfperf.py "$SUBJECT" "$REF"
