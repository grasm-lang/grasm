#!/usr/bin/env bash
# Deep shapes through every subcommand that reads a program
# (docs/self-hosting.md §6.34). [G-NEST-LIMIT]: exceeding the cap is a
# diagnostic, never a crash. Before 2026-12-01 a `^` chain was not charged
# to the cap: 100,000 terms aborted the Rust `grasm check` (exit 134), and
# under the Grasm command `check` answered while `lint` overflowed its
# stack past 50,000 terms and `build --native` panicked at 100,000 on a TIR
# of about 20 GB -- `check` alone had been tried, so the S1 was thought
# gone. This tries them all; on its first run it found that an `else if`
# chain of 20,000 arms or more, which the cap does not charge, panicked
# the Grasm backend's lowering (`lower_if` recursed per arm) where the Rust
# command builds it.
#
#   scripts/deepshape.sh
#
# Shapes, each at 1,000, 6,000, 60,000 and 100,000 terms: a `^` chain, a
# left fold (`+`), a method chain, a `??` chain and nested brackets, which
# the cap charges a level each, so past it each must be refused as "code is
# nested too deeply" and under it answered; and an `else if` chain, as a
# value and as statements, which the cap does not charge, so each must be
# answered at every length. Through the Grasm command's `check`, `lint`,
# `fmt --check`, `run` and `build --native` (and the binary it builds), and
# the Rust command's `check`. Each either answers -- `run` and the binary
# print what the program computes -- or gives the cap's diagnostic, exit 1;
# never a panic, an abort or another refusal.
#
# CLI=<dir> names the Grasm command (`grasm` and `rt.o`), else stage 2 is
# built from this checkout; GRASM= is the Rust command. The control,
# `uncharged-pow`: the Grasm parser's charge per `^` removed, the command
# rebuilt by itself from that copy; the `^` chain past the cap must then be
# caught (`check` answers it, and the native build does not).
set -uo pipefail
cd "$(dirname "$0")/.."
ROOT=$(pwd)
GRASM=${GRASM:-./target/release/grasm}
case "$GRASM" in /*) ;; *) GRASM="$ROOT/$GRASM" ;; esac
# The Rust command is the Rust reference, named and checked (docs/self-hosting.md
# §6.36, decision (Q2)). With RUST_FINAL given, the Grasm command under test
# is GRASM itself, with the rt.o beside it, and not rebuilt; from here on
# GRASM names the Rust command.
. scripts/lib/rustfinal.sh
if [ "$(rustfinal_mode)" = kit ] && [ -z "${CLI:-}" ]; then
    CLI=$(dirname "$GRASM")
fi
rustfinal_ref
GRASM=$REF
. scripts/lib/corpus.sh
WORK=$(mktemp -d "${TMPDIR:-/tmp}/deepshape.XXXXXX")
trap 'rm -rf "$WORK"' EXIT
if [ -n "${CLI:-}" ]; then
    CLI=$(cd "$CLI" && pwd) || exit 1
else
    scripts/stage2_build.sh "$WORK/st" >"$WORK/st.log" 2>&1 || { echo "error: stage 2 does not build:"; tail -5 "$WORK/st.log"; exit 1; }
    CLI="$WORK/st/d2"
fi
[ -x "$CLI/grasm" ] && [ -f "$CLI/rt.o" ] || { echo "error: $CLI holds no grasm with rt.o beside it"; exit 1; }
[ -x "$GRASM" ] || { echo "error: no Rust command at $GRASM (GRASM=)"; exit 1; }

LENGTHS="1000 6000 60000 100000"
CHARGED="pow fold method coalesce brackets"
SHAPES="$CHARGED elseif elseifstmt"
# Each program, written formatted, and what it prints.
python3 - "$WORK/p" "$LENGTHS" "$SHAPES" <<'PY'
import os, sys
out, lengths, shapes = sys.argv[1], [int(n) for n in sys.argv[2].split()], sys.argv[3].split()
os.makedirs(out, exist_ok=True)

def program(shape, n):
    if shape == "pow":
        return "fn main() {\n    let x = 1" + " ^ 1" * (n - 1) + "\n    print(x)\n}\n", "1"
    if shape == "fold":
        return "fn main() {\n    let x = 1" + " + 1" * (n - 1) + "\n    print(x)\n}\n", str(n)
    if shape == "method":
        return "fn main() {\n    let x = 1" + ".max(1)" * (n - 1) + "\n    print(x)\n}\n", "1"
    if shape == "coalesce":
        return ("fn main() {\n    let a: Option[i64] = None\n    let x = a" + " ?? a" * (n - 2) + " ?? 5\n"
                "    print(x)\n}\n"), "5"
    if shape == "brackets":
        return "fn main() {\n    let x = " + "(" * n + "1" + ")" * n + "\n    print(x)\n}\n", "1"
    if shape == "elseif":
        s = "fn f(k: i64) -> i64 {\n    if k == 0 {\n        0\n    }"
        s += "".join(" else if k == %d {\n        %d\n    }" % (i, i) for i in range(1, n))
        return s + " else {\n        -1\n    }\n}\n\nfn main() {\n    print(f(7))\n}\n", "7"
    s = "fn main() {\n    let k = 7\n    if k == 0 {\n        print(0)\n    }"
    s += "".join(" else if k == %d {\n        print(%d)\n    }" % (i, i) for i in range(1, n))
    return s + "\n}\n", "7"

for shape in shapes:
    for n in lengths:
        src, want = program(shape, n)
        with open(os.path.join(out, f"{shape}{n}.gr"), "w") as f:
            f.write(src)
        with open(os.path.join(out, f"{shape}{n}.want"), "w") as f:
            f.write(want + "\n")
PY

DEEP="code is nested too deeply"
runs=0
answered=0
capped=0
declare -a FAILED=()
# One subcommand's verdict on one program: "answer", "capped", or why not.
verdict() { # label exit-status output-file want-file kind
    local st=$2 out=$3 want=$4 kind=$5
    if grep -c 'panic\|overflowed its stack\|fatal runtime error' "$out" >/dev/null; then
        echo "crashed (exit $st): $(grep -m1 'panic\|overflowed\|fatal' "$out" | cut -c1-160)"
        return
    fi
    if [ "$st" = 1 ] && grep -c "$DEEP" "$out" >/dev/null; then
        echo capped
        return
    fi
    case "$kind" in
        check) [ "$st" = 0 ] && grep -c '^ok: ' "$out" >/dev/null && { echo answer; return; } ;;
        lint) [ "$st" -le 1 ] && grep -c '^findings: [0-9]' "$out" >/dev/null && { echo answer; return; } ;;
        fmt) [ "$st" = 0 ] && { echo answer; return; } ;;
        run) [ "$st" = 0 ] && cmp -s "$out" "$want" && { echo answer; return; } ;;
    esac
    echo "exit $st: $(head -c 200 "$out" | tr '\n' ' ')"
}
# A program under one command: every subcommand, each judged; whether all
# answered or all gave the cap's diagnostic, and the first that did neither.
judge() { # grasm rust program want
    local g=$1 r=$2 p=$3 want=$4 v sub kinds=""
    for sub in check lint fmt run native rust; do
        case "$sub" in
            check) $RUN_LIMIT "$g" check "$p" >"$WORK/o" 2>&1; v=$(verdict "$sub" $? "$WORK/o" "$want" check) ;;
            lint) $RUN_LIMIT "$g" lint "$p" >"$WORK/o" 2>&1; v=$(verdict "$sub" $? "$WORK/o" "$want" lint) ;;
            fmt) $RUN_LIMIT "$g" fmt --check "$p" >"$WORK/o" 2>&1; v=$(verdict "$sub" $? "$WORK/o" "$want" fmt) ;;
            run) $RUN_LIMIT "$g" run "$p" >"$WORK/o" 2>"$WORK/e"; st=$?; cat "$WORK/e" >>"$WORK/o"; v=$(verdict "$sub" $st "$WORK/o" "$want" run) ;;
            native)
                rm -f "$WORK/bin"
                $RUN_LIMIT "$g" build "$p" --native -o "$WORK/bin" >"$WORK/o" 2>&1
                st=$?
                if [ "$st" = 0 ]; then
                    $RUN_LIMIT "$WORK/bin" >"$WORK/o" 2>"$WORK/e"
                    st=$?
                    cat "$WORK/e" >>"$WORK/o"
                    v=$(verdict "$sub" $st "$WORK/o" "$want" run)
                else
                    v=$(verdict "$sub" $st "$WORK/o" "$want" build)
                fi
                ;;
            rust) $RUN_LIMIT "$r" check "$p" >"$WORK/o" 2>&1; v=$(verdict "$sub" $? "$WORK/o" "$want" check) ;;
        esac
        kinds="$kinds $sub=$v"
    done
    echo "$kinds"
}

for shape in $SHAPES; do
    for n in $LENGTHS; do
        p="$WORK/p/$shape$n.gr"
        res=$(judge "$CLI/grasm" "$GRASM" "$p" "$WORK/p/$shape$n.want")
        runs=$((runs + 1))
        # What the shape must do at this length: the charged shapes are
        # answered at 1,000 terms and capped past the cap; `else if` is
        # answered at every length.
        expect=answer
        case " $CHARGED " in *" $shape "*) [ "$n" -gt 2048 ] && expect=capped ;; esac
        bad=""
        for kv in $res; do
            case "$kv" in
                *="$expect") ;;
                *) bad="$bad $kv" ;;
            esac
        done
        # A verdict carries spaces when it is a failure; re-read them whole.
        if [ -z "$bad" ] && [ "$(echo "$res" | tr ' ' '\n' | grep -c "=$expect\$")" = 6 ]; then
            [ "$expect" = answer ] && answered=$((answered + 1)) || capped=$((capped + 1))
        else
            FAILED+=("$shape $n (want every subcommand to $expect): $(echo "$res" | cut -c1-400)")
        fi
    done
done

# ----- the control
ctl=0
caught=0
P="$WORK/planted"
mkdir -p "$P/tools" "$P/bin"
cp -R compiler "$P/"
cp -R tools/tirinterp tools/gfmt "$P/tools/"
ln -s "$ROOT/packages" "$P/packages"
if python3 scripts/s3_mutate.py "$P/compiler/front/src/parse.gr" \
    $'    while at(p, ev, lex.T_CARET) {\n        if not fold(p, ev) {\n            return bad()\n        }\n' \
    $'    while at(p, ev, lex.T_CARET) {\n' >/dev/null &&
    "$CLI/grasm" build "$P/compiler/grasm/src/main.gr" --native --no-incremental -o "$P/bin/grasm" >"$P/build.log" 2>&1; then
    cp "$CLI/rt.o" "$P/bin/rt.o"
    ctl=1
    res=$(judge "$P/bin/grasm" "$GRASM" "$WORK/p/pow100000.gr" "$WORK/p/pow100000.want")
    if [ "$(echo "$res" | tr ' ' '\n' | grep -c '=capped$')" = 6 ]; then
        FAILED+=("control uncharged-pow: not caught ($res)")
    else
        caught=1
        echo "  control uncharged-pow: caught ($(echo "$res" | cut -c1-300))"
    fi
else
    FAILED+=("control uncharged-pow: the planted command does not build or apply: $(tail -2 "$P/build.log" 2>/dev/null | tr '\n' ' ')")
fi

echo "deepshape: programs: $runs ($(echo $SHAPES | wc -w | tr -d ' ') shapes at $(echo $LENGTHS | wc -w | tr -d ' ') lengths, 6 subcommands each)   answered by all: $answered   capped by all: $capped   controls: $ctl   caught: $caught"
if [ ${#FAILED[@]} -gt 0 ]; then
    echo "FAILED:"
    printf '  %s\n' "${FAILED[@]}" | head -40
    exit 1
fi
[ "$runs" -eq 28 ] && [ $((answered + capped)) -eq 28 ] && [ "$capped" -eq 15 ] && [ "$caught" -eq 1 ] ||
    { echo "expected 28 programs, 15 capped and 13 answered, and the control caught"; exit 1; }
