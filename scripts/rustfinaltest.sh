#!/usr/bin/env bash
# The Rust reference and its controls (docs/self-hosting.md §6.36, decisions
# (Q1), (Q2)): every file `scripts/lib/rust-final.sha256` records for this
# host is in RUST_FINAL with that SHA-256, and the rule that keeps a gate from
# comparing a program with itself catches each way of breaking it.
#
#   RUST_FINAL=<kit> GRASM=<the command under test> scripts/rustfinaltest.sh
#
# The controls, each of which must be refused for its reason:
#
#   one-binary   RUST_FINAL a kit whose `grasm` is GRASM, the command under
#                test: tokentest must refuse it ("not the reference")
#   same-program GRASM the kit's own `grasm`, both roles one program:
#                tokentest must refuse it ("are one program")
#   no-reference GRASM the command under test and RUST_FINAL unset:
#                tokentest must refuse to run ("RUST_FINAL is unset")
#   byte         a kit whose runtime archive has one byte changed:
#                the library and its Python twin must refuse it
#   unlabelled  the kit checked as from a toolchain the manifest has no
#                executables for: every file must resolve, so it must fail
#                ("has no entry") rather than pass on the archives alone
#   python-roles the Python twin given one program for both roles
#
# With no RUST_FINAL there is no kit to check, and the gate says it did not
# run (77), as the Linux gates do without their machine.
set -uo pipefail
cd "$(dirname "$0")/.."
[ -n "${RUST_FINAL:-}" ] || { echo "not run: no RUST_FINAL kit named (scripts/rustfinal.sh)"; exit 77; }
[ -n "${GRASM:-}" ] && [ -x "$GRASM" ] || { echo "error: GRASM must name the command under test"; exit 1; }
. scripts/lib/rustfinal.sh
rustfinal_check_all || exit 1
WORK=$(mktemp -d "${TMPDIR:-/tmp}/rustfinaltest.XXXXXX")
trap 'rm -rf "$WORK"' EXIT
kit_copy() { # DIR: a copy of the kit, by file
    mkdir -p "$1"
    (cd "$RUST_FINAL" && find . -type f ! -name '*.log' | while read -r f; do mkdir -p "$1/$(dirname "$f")"; cp "$f" "$1/$f"; done)
}
controls=0
caught=0
declare -a MISSED=()
expect() { # name, the line it must say, then the command
    local name=$1 want=$2 rc
    shift 2
    controls=$((controls + 1))
    "$@" >"$WORK/$name.log" 2>&1
    rc=$?
    if [ "$rc" -ne 0 ] && grep -q -- "$want" "$WORK/$name.log"; then
        caught=$((caught + 1))
        echo "caught: $name (exit $rc; \"$want\")"
    else
        MISSED+=("$name")
        echo "MISSED: $name (exit $rc)"
        sed 's/^/  /' "$WORK/$name.log" | head -5
    fi
}
kit_copy "$WORK/one"
cp "$GRASM" "$WORK/one/grasm"
expect one-binary "not the reference" env RUST_FINAL="$WORK/one" GRASM="$GRASM" FILES=/dev/null scripts/tokentest.sh
expect same-program "are one program" env RUST_FINAL="$RUST_FINAL" GRASM="$RUST_FINAL/grasm" FILES=/dev/null scripts/tokentest.sh
expect no-reference "RUST_FINAL is unset" env -u RUST_FINAL GRASM="$GRASM" FILES=/dev/null scripts/tokentest.sh
kit_copy "$WORK/byte"
python3 - "$WORK/byte/libgrasm_rt_abi.a" <<'PY'
import sys
p = sys.argv[1]
b = bytearray(open(p, "rb").read())
b[len(b) // 2] ^= 1
open(p, "wb").write(bytes(b))
PY
expect byte "not the reference" env RUST_FINAL="$WORK/byte" bash -c '. scripts/lib/rustfinal.sh; rustfinal_file libgrasm_rt_abi.a'
expect byte-python "not the reference" env RUST_FINAL="$WORK/byte" python3 -c 'import sys; sys.path.insert(0, "scripts/lib"); import rustfinal; rustfinal.path("libgrasm_rt_abi.a")'
expect unlabelled "has no entry" env RUST_FINAL="$RUST_FINAL" RUSTFINAL_TOOLCHAIN=sdk0-ld0 bash -c '. scripts/lib/rustfinal.sh; rustfinal_check_all'
expect python-roles "are one program" env RUST_FINAL="$RUST_FINAL" python3 -c 'import os, sys; sys.path.insert(0, "scripts/lib"); import rustfinal; r = rustfinal.path("grasm"); rustfinal.roles(r, os.environ["RUST_FINAL"] + "/grasm")'
echo "controls: $controls   caught: $caught   missed: ${#MISSED[@]}"
[ "$controls" -eq 7 ] && [ "$caught" -eq "$controls" ] || exit 1
