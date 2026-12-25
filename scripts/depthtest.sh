#!/usr/bin/env bash
# [E-RECURSION-DEPTH] guarantees at least 10,000 nested calls. Nothing
# measured how much margin the interpreter actually has over that, and the
# margin moved: ProjectGold/08-fibonacci asserted depth(50000) and passed on
# 2026-09-13, then panicked on 2026-10-14 with the same stack budget. A
# frame had grown. The only thing depending on the margin was one test's
# expectation, so when it shrank the failure read as an engine disagreement
# (F99) rather than as what it was.
#
# This gate measures the margin instead of assuming it. Two checks:
#
#   1. The contract. 10,000 nested calls must work on every engine, and must
#      work through mutual recursion too, which counts against the same bound.
#   2. The margin. The interpreter's real capacity is bisected and compared
#      against a floor of twice the guarantee. Past its own bound a program
#      must *panic* and not abort, so exceeding capacity is not a failure --
#      losing the margin is.
#
# The bytes-per-frame figure is printed because it is the thing that actually
# moves: capacity is STACK_BUDGET divided by it, and the budget is a constant.
#
# Capacity is a property of a *shape*, not of the language: this gate's `down`
# measures ~31,000 where 08-fibonacci's `depth` measured ~42,000 on the same
# build, because a frame holds that function's locals. So the figure is only
# comparable against itself, which is why the shape below is fixed and should
# not be tidied -- changing it moves the number without anything changing.
set -u
cd "$(dirname "$0")/.."
GRASM=${GRASM:-./target/release/grasm}
. "$(dirname "$0")/lib/fresh.sh"
fresh_or_stop "./target/release/grasm"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

# The guaranteed floor, and the margin this gate insists on keeping over it.
# Twice is not a spec number -- it is the smallest margin in which a frame
# doubling is caught by this gate instead of by the guarantee failing.
GUARANTEED=10000
FLOOR=$((GUARANTEED * 2))
# STACK_BUDGET in crates/grasm_interp/src/interp.rs, release profile.
BUDGET_MB=448

prog() {  # $1 = depth
  cat <<GR
fn down(n: i64) -> i64 {
    if n <= 0 { 0 } else { down(n - 1) + 1 }
}

fn main() {
    print("{down($1)}")
}
GR
}

# Exit 0 if the interpreter reaches $1 and prints it.
reaches() {
  prog "$1" > "$WORK/d.gr"
  [ "$("$GRASM" run "$WORK/d.gr" 2>/dev/null)" = "$1" ]
}

fail=0

# 1. The contract, on all three engines, straight and mutual.
echo "the guarantee: $GUARANTEED nested calls on every engine"
prog "$GUARANTEED" > "$WORK/g.gr"
want=$GUARANTEED
got=$("$GRASM" run "$WORK/g.gr" 2>/dev/null)
[ "$got" = "$want" ] && echo "    interpreter: $got" || { echo "    interpreter: FAILED ($got)"; fail=1; }

if "$GRASM" build "$WORK/g.gr" -o "$WORK/g.bundle" >/dev/null 2>&1; then
    got=$("$WORK/g.bundle" 2>/dev/null)
    [ "$got" = "$want" ] && echo "    bundle:      $got" || { echo "    bundle:      FAILED ($got)"; fail=1; }
else
    echo "    bundle:      did not build"; fail=1
fi

if "$GRASM" build "$WORK/g.gr" --native -o "$WORK/g.native" >/dev/null 2>&1; then
    got=$("$WORK/g.native" 2>/dev/null)
    [ "$got" = "$want" ] && echo "    native:      $got" || { echo "    native:      FAILED ($got)"; fail=1; }
else
    echo "    native:      did not build"; fail=1
fi

# Mutual recursion counts against the same bound, so it is part of the
# contract and not a separate curiosity.
cat > "$WORK/m.gr" <<GR
fn ping(n: i64) -> i64 { if n <= 0 { 0 } else { pong(n - 1) + 1 } }
fn pong(n: i64) -> i64 { if n <= 0 { 0 } else { ping(n - 1) + 1 } }

fn main() {
    print("{ping($GUARANTEED)}")
}
GR
got=$("$GRASM" run "$WORK/m.gr" 2>/dev/null)
[ "$got" = "$want" ] && echo "    mutual:      $got" || { echo "    mutual:      FAILED ($got)"; fail=1; }

# 2. The margin. Bisect the interpreter's real capacity between the guarantee
#    and MAX_DEPTH, which is the depth guard's own ceiling.
echo "the margin: bisecting the interpreter's capacity"
lo=$GUARANTEED
hi=100000
if reaches "$hi"; then
    echo "    reaches MAX_DEPTH -- the depth guard stops it, not the stack"
    echo "    capacity: $hi nested calls (the guard's own ceiling)"
    cap=$hi
else
    while [ $((hi - lo)) -gt 500 ]; do
        mid=$(( (lo + hi) / 2 ))
        if reaches "$mid"; then lo=$mid; else hi=$mid; fi
    done
    cap=$lo
fi
bytes=$(( BUDGET_MB * 1024 * 1024 / cap ))
echo "    capacity: $cap nested calls (bisected to within 500)"
echo "    per frame: ~$bytes bytes of the ${BUDGET_MB} MB budget"
echo "    margin:    $(( cap / GUARANTEED ))x the guarantee (floor is $(( FLOOR / GUARANTEED ))x)"

# Past its own bound the program must panic, not abort: a signal here would
# be the defect [E-RECURSION-DEPTH] names, and the engines are licensed to
# stop in different places only because this holds.
over=$(( cap * 2 ))
prog "$over" > "$WORK/o.gr"
out=$("$GRASM" run "$WORK/o.gr" 2>&1); code=$?
case "$code" in
  101) echo "    past capacity ($over): panics, exit 101" ;;
  0)   echo "    past capacity ($over): completed -- capacity measurement is wrong"; fail=1 ;;
  *)   echo "    past capacity ($over): exit $code, not a panic -- aborted where it must panic"
       echo "        $(printf '%s' "$out" | tail -1 | cut -c1-80)"; fail=1 ;;
esac

# A native build checks the stack only in a function that can reach itself, so
# it has to see every way there is of doing that: by method, by a method of
# another function, through an interface, from inside a map or a handler, and
# through a function that a value holds, which may be any. A way it does not
# see ends in a signal.
echo "past the native build's stack, by every kind of call"
deeps=0
deep() { # NAME PROGRAM
    deeps=$((deeps + 1))
    local at="$WORK/deep$deeps"
    printf '%s\n' "$2" > "$at.gr"
    "$GRASM" build "$at.gr" --native --no-incremental -o "$at.native" >/dev/null 2>&1 ||
        { echo "    $1: did not build"; fail=1; return; }
    out=$("$at.native" 2>&1); code=$?
    case "$code:$out" in
      101:*"stack overflow"*) echo "    $1: panics, exit 101" ;;
      *) echo "    $1: exit $code, not the panic"; fail=1 ;;
    esac
}
deep "a call" 'fn f(n: i64) -> i64 { if n == 0 { 0 } else { 1 + f(n - 1) } }
fn main() { print("{f(100000000)}") }'
deep "a method call" 'fn f(n: i64) -> i64 { if n == 0 { 0 } else { 1 + (n - 1).f() } }
fn main() { print("{f(100000000)}") }'
deep "a method call of another function" 'fn f(n: i64) -> i64 { if n == 0 { 0 } else { 1 + (n - 1).g() } }
fn g(n: i64) -> i64 { if n == 0 { 0 } else { 1 + f(n - 1) } }
fn main() { print("{f(100000000)}") }'
deep "a method call in a generic function" 'fn f[T](x: T, n: i64) -> i64 { if n == 0 { 0 } else { 1 + x.f(n - 1) } }
fn main() { print("{f("a", 100000000)}") }'
deep "a method call with a built-in's name" 'type W = { k: i64 }
fn len(w: W, n: i64) -> i64 { if n == 0 { [w.k].len() } else { 1 + w.len(n - 1) } }
fn main() { print("{len(W{ k: 1 }, 100000000)}") }'
deep "a method of an interface" 'interface Deep { fn f(self, n: i64) -> i64 }
type W = { k: i64 }
impl Deep for W {
    fn f(self, n: i64) -> i64 { if n == 0 { 0 } else { self.k + self.f(n - 1) } }
}
fn main() { print("{W{ k: 1 }.f(100000000)}") }'
printf '%s\n' 'pub interface Down { fn down(self, n: i64) -> i64 }
pub fn go[T: Down](x: T, n: i64) -> i64 { if n == 0 { 0 } else { x.down(n) } }' > "$WORK/steps.gr"
deep "a call of a module that calls back through a bound" 'import steps
type W = { k: i64 }
impl Down for W {
    fn down(self, n: i64) -> i64 { self.k + steps.go(self, n - 1) }
}
fn main() { print("{steps.go(W{ k: 1 }, 100000000)}") }'
deep "a call in a map" 'fn f(n: i64) -> i64 { if n == 0 { 0 } else { [n - 1].map(|k| k.f() + 1)[0] } }
fn main() { print("{f(100000000)}") }'
deep "a call in a handler" 'effect Say {
    fn say(n: i64) -> i64
}
fn f(n: i64) -> i64 {
    var r = 0
    if n > 0 {
        with Say handled_by SayHandler{ say: |k| k.f() } { r = 1 + Say.say(n - 1) }
    }
    r
}
fn main() { print("{f(100000000)}") }'
deep "a call of what a constant's list holds" 'let OPS: [fn(i64) -> i64] = [f]
fn f(n: i64) -> i64 { if n == 0 { 0 } else { 1 + OPS[0](n - 1) } }
fn main() { print("{f(100000000)}") }'
deep "a call in a constant that a function reads" 'let OPS: [fn(i64) -> i64] = [f]
let NEXT = OPS[0](5)
fn f(n: i64) -> i64 { if n == 0 { 0 } else { 1 + NEXT } }
fn main() { print("{f(100000000)}") }'
deep "a call of what a function gives back" 'let OPS: [fn(i64) -> i64] = [f]
fn pick(k: i64) -> fn(i64) -> i64 { OPS[k] }
fn step(n: i64) -> i64 { pick(0)(n) }
fn f(n: i64) -> i64 { if n == 0 { 0 } else { 1 + step(n - 1) } }
fn main() { print("{f(100000000)}") }'
deep "a function handed to a built-in by a variable" 'let OPS: [fn(i64) -> i64] = [f]
fn f(n: i64) -> i64 {
    if n == 0 { return 0 }
    var xs = [n - 1]
    let by = OPS[0]
    xs.sort_by(by)
    xs[0]
}
fn main() { print("{f(100000000)}") }'
# Through a struct's field the Grasm command's own build still runs off the
# stack (docs/known-issues.md), so these two are asked of the Rust command's.
if "$GRASM" build "$WORK/g.gr" --native -o "$WORK/g.native" 2>&1 | grep -q Cranelift; then
    deep "a call of a struct's field" 'type B = { f: fn(B, i64) -> i64 }
fn go(b: B, n: i64) -> i64 { if n == 0 { 0 } else { 1 + (b.f)(b, n - 1) } }
fn main() { print("{go(B{ f: go }, 100000000)}") }'
    deep "a call of a struct's field, as a method" 'type B = { f: fn(B, i64) -> i64 }
fn go(b: B, n: i64) -> i64 { if n == 0 { 0 } else { 1 + b.f(b, n - 1) } }
fn main() { print("{go(B{ f: go }, 100000000)}") }'
else
    echo "    a call of a struct's field: NOT RUN, two kinds, open for this command"
fi

if [ "$cap" -lt "$FLOOR" ]; then
    echo
    echo "capacity $cap is under the floor of $FLOOR."
    echo "The guarantee is $GUARANTEED and nothing here raised the stack budget,"
    echo "so an interpreter frame got fatter -- it is ~$bytes bytes now. Either"
    echo "shrink the frame or raise STACK_BUDGET in crates/grasm_interp/src/"
    echo "interp.rs, and do not lower this floor to make the gate pass: the"
    echo "floor exists so a frame doubling is caught here rather than by"
    echo "[E-RECURSION-DEPTH] failing."
    fail=1
fi

[ "$fail" -eq 0 ] && echo "depth: contract holds, margin $(( cap / GUARANTEED ))x" || echo "depth: FAILED"
exit "$fail"
