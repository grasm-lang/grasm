#!/usr/bin/env bash
# What the checker decides late, it decides as if it had not waited
# (docs/self-hosting.md §6.70 to §6.96).
#
# A closure whose parameter types nothing says where it is written, and a
# match arm that is a literal, are checked after what follows them, and a map
# key's type may be known only at the end. The
# programs in scripts/fixtures/late fix what their names mean then:
#
#   right/NAME.gr    is accepted, and prints right/NAME.out interpreted and
#                    built (`grasm run`, `grasm build --native`);
#   refused/NAME.gr  is refused with refused/NAME.txt, every word and place
#                    (refused/NAME/src/main.gr, where it needs packages);
#   tasks/NAME.gr    is as right/ is, and its first line says what the checker
#                    decides once a `parallel` block is read: whether its tasks
#                    are proved independent, as `tir` writes it;
#   keys/            is a map key the checker lets no program have, given to
#                    the interpreter in a TIR changed after the checker and to
#                    the runtime by its C names. Each must stop and name the
#                    whole key, and neither may once a fault is planted in it.
#
# The answers are stored, so no reference command is asked. Four programs
# are known not to be built by the Rust command, by name and by what it says
# (`KNOWN`); they are counted apart, and one that gets through after all must
# print its answer like the others.
#
# `FRONT=` names a prebuilt frontend and holds it alone to what the checker
# says of each program, which is all a planted fault needs
# (scripts/diagcontrols.sh).
set -uo pipefail
cd "$(dirname "$0")/.."
GRASM=${GRASM:-./target/release/grasm}
. "$(dirname "$0")/lib/fresh.sh"
fresh_or_stop "./target/release/grasm"
case $GRASM in
    /*) ;;
    *) GRASM="$PWD/$GRASM" ;;
esac
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
cd scripts/fixtures/late || exit 1

# NAME<tab>HOW<tab>what the command says of it. `both` is run and built.
KNOWN='right/16-in-a-generic-function	built	the generated code did not verify
right/open-const-place	built	this backend cannot resolve the way the checker did
right/open-learnt-map	built	this backend cannot resolve the way the checker did
right/open-none	built	this backend cannot resolve the way the checker did'

failed=0
checked=0
ran=0
built=0
known=0
refused=0

bad() {
    failed=$((failed + 1))
    echo "LATE FAILED: $*"
}

# known NAME HOW FILE: whether this program is known not to get through so.
known() {
    local name how said
    while IFS=$'\t' read -r name how said; do
        if [ "$name" = "$1" ] && { [ "$how" = both ] || [ "$how" = "$2" ]; } && grep -qF -- "$said" "$3"; then
            known=$((known + 1))
            echo "known: $1 is not $2 by this command: $said"
            return 0
        fi
    done <<<"$KNOWN"
    return 1
}

tasks=0
for f in right/*.gr tasks/*.gr; do
    n=${f%.gr}
    if [ ! -s "$n.out" ]; then
        bad "$n.out is missing or empty"
        continue
    fi
    if [[ $f == tasks/* ]]; then
        want=$(sed -n '1s|^//! tasks: ||p' "$f")
        got=$("${FRONT:-$GRASM}" tir "$f" 2>/dev/null | sed -n 's/.*(parallel sequential \([a-z]*\) .*/\1/p')
        if [ -n "$want" ] && [ "$got" = "$want" ]; then
            tasks=$((tasks + 1))
        else
            bad "$f: its tasks are '$got', not '$want'"
        fi
    fi
    if [ -n "${FRONT:-}" ]; then
        if "$FRONT" check "$f" >"$WORK/c" 2>&1; then
            checked=$((checked + 1))
        else
            bad "$f is refused: $(head -1 "$WORK/c")"
        fi
        continue
    fi
    "$GRASM" run "$f" >"$WORK/i" 2>"$WORK/i.err"
    code=$?
    if [ "$code" -eq 0 ] && cmp -s "$WORK/i" "$n.out"; then
        ran=$((ran + 1))
    elif ! known "$n" run "$WORK/i.err"; then
        bad "$f run, exit $code: $(diff "$n.out" "$WORK/i" | head -4 | tr '\n' ' ') $(head -2 "$WORK/i.err" | tr '\n' ' ')"
    fi
    rm -f "$WORK/n"
    if ! "$GRASM" build "$f" --native --no-incremental -o "$WORK/n" >"$WORK/b" 2>&1; then
        known "$n" built "$WORK/b" || bad "$f does not build: $(head -2 "$WORK/b" | tr '\n' ' ')"
        continue
    fi
    "$WORK/n" >"$WORK/o" 2>"$WORK/o.err"
    code=$?
    if [ "$code" -eq 0 ] && cmp -s "$WORK/o" "$n.out"; then
        built=$((built + 1))
    else
        bad "$f built, exit $code: $(diff "$n.out" "$WORK/o" | head -4 | tr '\n' ' ') $(head -2 "$WORK/o.err" | tr '\n' ' ')"
    fi
done
for f in refused/*.gr refused/*/src/main.gr; do
    n=${f%.gr}
    if [ ! -s "$n.txt" ]; then
        bad "$n.txt is missing or empty"
        continue
    fi
    "${FRONT:-$GRASM}" check "$f" >"$WORK/c" 2>&1
    code=$?
    if [ "$code" -ne 0 ] && cmp -s "$WORK/c" "$n.txt"; then
        refused=$((refused + 1))
    else
        bad "$f, exit $code: $(diff "$n.txt" "$WORK/c" | head -4 | tr '\n' ' ')"
    fi
done

if [ -n "${FRONT:-}" ]; then
    echo "right: $checked accepted   refused: $refused"
else
    echo "right: $ran run, $built built, $known known not to be   refused: $refused"
fi

# words KEY COMMAND...: whether COMMAND panics naming KEY, whole.
words() {
    local want="panic: invalid map key \`$1\`"
    shift
    "$@" >"$WORK/o" 2>"$WORK/o.err"
    local code=$?
    said="exit $code: $(head -1 "$WORK/o.err")"
    [ "$code" -eq 101 ] && [ "$(cat "$WORK/o.err")" = "$want" ] && [ ! -s "$WORK/o" ]
}

# The key given to an interpreter, and to the runtime beside a command.
interpreted() {
    words '((1, 2.5), a)' "$1" "$WORK/key.tir"
}
compiled() {
    "$1" build keys/built.gr --native --no-incremental -o "$WORK/k" >"$WORK/b" 2>&1 &&
        words '((1, 2.5), 7)' "$WORK/k"
}

if [ -z "${FRONT:-}" ]; then
    keys=0
    caught=0
    said="nothing"
    "$GRASM" tir keys/interpreted.gr | sed 's/(int i64 \(@[0-9:]*\) 25)/(float f64 \1 0x4004000000000000)/' >"$WORK/key.tir"
    grep -q '(float f64 ' "$WORK/key.tir" || bad "keys/interpreted.gr: no key to change in its TIR"
    if "$GRASM" build ../../../tools/tirinterp/src/main.gr --native -o "$WORK/interp" >"$WORK/b" 2>&1 && interpreted "$WORK/interp"; then
        keys=$((keys + 1))
    else
        bad "keys/interpreted.gr, $said $(head -1 "$WORK/b")"
    fi
    if compiled "$GRASM"; then
        keys=$((keys + 1))
    else
        bad "keys/built.gr, $said $(head -1 "$WORK/b")"
    fi
    # The faults: a tuple is a key whatever its parts are, and only the part
    # that is no key is named.
    mkdir -p "$WORK/t/tools" "$WORK/t/compiler" "$WORK/cmd"
    cp -R ../../../tools/tirinterp ../../../tools/gfmt "$WORK/t/tools/"
    cp -R ../../../compiler/host ../../../compiler/rt "$WORK/t/compiler/"
    if ! python3 ../../s3_mutate.py "$WORK/t/tools/tirinterp/src/value.gr" '                if not key_text_into(x, out) {
                    return false
                }' '                let _ = key_text_into(x, out)' >"$WORK/b" 2>&1 ||
        ! "$GRASM" build "$WORK/t/tools/tirinterp/src/main.gr" --native -o "$WORK/interp" >"$WORK/b" 2>&1; then
        bad "key-parts could not be planted: $(tail -2 "$WORK/b" | tr '\n' ' ')"
    elif interpreted "$WORK/interp"; then
        bad "MISSED: key-parts"
    else
        caught=$((caught + 1))
        echo "caught: key-parts -- $said"
    fi
    cp "$GRASM" "$WORK/cmd/grasm"
    if ! python3 ../../s3_mutate.py "$WORK/t/compiler/rt/src/maps.gr" 'invalid_key(v)' 'invalid_key(x)' >"$WORK/b" 2>&1 ||
        ! "$GRASM" build "$WORK/t/compiler/rt/src/main.gr" --native -o "$WORK/cmd/rt.o" >"$WORK/b" 2>&1; then
        bad "key-inner could not be planted: $(tail -2 "$WORK/b" | tr '\n' ' ')"
    elif compiled "$WORK/cmd/grasm"; then
        bad "MISSED: key-inner"
    else
        caught=$((caught + 1))
        echo "caught: key-inner -- $said"
    fi
    echo "keys: $keys of 2 stopped, whole   faults: $caught of 2 caught"
    if [ "$keys" -ne 2 ] || [ "$caught" -ne 2 ]; then
        bad "the words of a key that is none"
    fi
fi
# A corpus that shrank has checked less than it says.
echo "tasks: $tasks as said"
if [ $((checked + ran + refused)) -lt 199 ] || [ "$tasks" -lt 13 ]; then
    bad "too few programs"
fi
if [ "$failed" -ne 0 ]; then
    echo "LATE FAILED: $failed"
    exit 1
fi
echo "LATE PASSED"
