#!/usr/bin/env bash
# A parallel call answers, and ends the program, as if its elements were run
# in order on one thread (docs/self-hosting.md §6.74, §6.75).
#
# Each program NAME.gr of scripts/fixtures/par/end and /ref is run once by `grasm run`
# and, built by `grasm build --native`, PARTEST_RUNS (6) times, since a race is
# lost only sometimes. Every run must give what is stored beside it: NAME.out
# its standard output, NAME.err the first line of its standard error (empty for
# none), NAME.status its exit status. In `end`, several elements or tasks end
# the program and an earlier one does so later than the rest. In `ref`, the
# function or the elements reach a `ref`, by every way a value can hold one, or
# hold what does not.
#
# A first line `//! threads: some` or `none` says whether the built program
# starts any thread, which scripts/fixtures/par/count.c, loaded into it, counts:
# a call kept to one thread for nothing would print the right answer too.
#
# Then faults planted in a copy of the runtime, each of which must fail these
# programs, and by the difference it makes: a program that passes its time
# limit has shown none, and is an error of the control:
#
#   exit-at-once   `exit` in an element does not wait for the earlier ones
#   panic-at-once  nor does a panic
#   look-skipped   a parallel call does not ask what its function holds
#   look-shallow   a closure held by a closure is not looked into
#   look-again     a closure held in many places is looked into in each
#   net-unasked    `net_workers` does not ask
#
# `PARTEST_ONLY=<regex>` runs the programs whose names it matches, without the
# planted faults; that is not the gate, and it says so.
set -uo pipefail
cd "$(dirname "$0")/.."
GRASM=${GRASM:-./target/release/grasm}
. "$(dirname "$0")/lib/fresh.sh"
fresh_or_stop "./target/release/grasm"
case $GRASM in
    /*) ;;
    *) GRASM="$PWD/$GRASM" ;;
esac
RUNS=${PARTEST_RUNS:-6}
FIX=scripts/fixtures/par
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

if [ "$(uname)" = Darwin ]; then
    COUNT=(env DYLD_INSERT_LIBRARIES="$WORK/count.so")
    cc -dynamiclib -o "$WORK/count.so" "$FIX/count.c" >"$WORK/cc" 2>&1
else
    COUNT=(env LD_PRELOAD="$WORK/count.so")
    cc -shared -fPIC -o "$WORK/count.so" "$FIX/count.c" -ldl >"$WORK/cc" 2>&1
fi
if [ ! -s "$WORK/count.so" ]; then
    echo "PARTEST FAILED: $FIX/count.c does not build: $(head -3 "$WORK/cc" | tr '\n' ' ')"
    exit 1
fi

# What is said of a run that passed its limit.
LATE="did not end within its limit"

# same NAME HOW STATUS: whether the run whose output is in $WORK/o and $WORK/e
# gave what is stored; if not, says how it differs.
same() {
    local n=$1 how=$2 status=$3 err
    if [ "$status" = 124 ]; then
        echo "PARTEST FAILED: ${n#"$FIX/"} $how: $LATE"
        return 1
    fi
    err=$(head -1 "$WORK/e")
    if [ "$status" = "$(cat "$n.status")" ] && [ "$err" = "$(cat "$n.err")" ] && cmp -s "$WORK/o" "$n.out"; then
        return 0
    fi
    echo "PARTEST FAILED: ${n#"$FIX/"} $how: status $status, not $(cat "$n.status"); '$err', not '$(cat "$n.err")'; output $(cmp -s "$WORK/o" "$n.out" && echo the same || diff "$n.out" "$WORK/o" | head -3 | tr '\n' ' ')"
    return 1
}

# programs GRASM REGEX: the fixtures by one command. `ran`, `built` and
# `counted` are how many programs passed each way; answers whether all did.
programs() {
    local g=$1 only=$2 f n want i status ok bad=0
    ran=0 built=0 counted=0 seen=0
    for f in "$FIX"/*/*.gr; do
        n=${f%.gr}
        [[ ${n#"$FIX/"} =~ $only ]] || continue
        seen=$((seen + 1))
        if [ ! -f "$n.out" ] || [ ! -f "$n.err" ] || [ ! -s "$n.status" ]; then
            echo "PARTEST FAILED: ${n#"$FIX/"}: an answer is missing"
            bad=1
            continue
        fi
        if [ "$g" = "$GRASM" ]; then
            timeout 120 "$g" run "$f" >"$WORK/o" 2>"$WORK/e"
            status=$?
            if same "$n" run "$status"; then ran=$((ran + 1)); else bad=1; fi
        fi
        rm -f "$WORK/n"
        if ! "$g" build "$f" --native --no-incremental -o "$WORK/n" >"$WORK/b" 2>&1; then
            echo "PARTEST FAILED: ${n#"$FIX/"} does not build: $(head -2 "$WORK/b" | tr '\n' ' ')"
            bad=1
            continue
        fi
        ok=1
        for ((i = 0; i < RUNS && ok; i++)); do
            timeout 60 "$WORK/n" >"$WORK/o" 2>"$WORK/e"
            status=$?
            same "$n" "built, run $((i + 1))" "$status" || ok=0
        done
        if [ "$ok" = 1 ]; then built=$((built + 1)); else bad=1; fi
        want=$(sed -n '1s|^//! threads: ||p' "$f")
        [ -n "$want" ] || continue
        timeout 60 "${COUNT[@]}" "$WORK/n" >/dev/null 2>"$WORK/e"
        if [ $? = 124 ]; then
            echo "PARTEST FAILED: ${n#"$FIX/"} counted: $LATE"
            bad=1
            continue
        fi
        i=$(sed -n 's/^threads \([0-9]*\)$/\1/p' "$WORK/e")
        case $want:${i:-x} in
            some:[1-9]*) counted=$((counted + 1)) ;;
            none:0) counted=$((counted + 1)) ;;
            *)
                echo "PARTEST FAILED: ${n#"$FIX/"} starts ${i:-an unknown number of} threads, not $want"
                bad=1
                ;;
        esac
    done
    [ "$bad" = 0 ]
}

programs "$GRASM" "${PARTEST_ONLY:-.}"
good=$?
all=$seen
echo "programs: $all   run: $ran   built: $built, $RUNS times each   threads as said: $counted"
if [ -n "${PARTEST_ONLY:-}" ]; then
    echo "NOT THE GATE: only the programs that match PARTEST_ONLY='$PARTEST_ONLY' were run"
    exit "$good"
fi

caught=0
planted=0

# fault NAME PROGRAMS WHY FILE OLD NEW: a copy of the command with a runtime
# whose FILE has NEW in place of OLD, which PROGRAMS must fail, saying WHY.
fault() {
    local name=$1 only=$2 why=$3 file=$4
    planted=$((planted + 1))
    rm -rf "${WORK:?}/rt" "${WORK:?}/cmd"
    cp -R compiler/rt "$WORK/rt"
    mkdir "$WORK/cmd"
    cp "$GRASM" "$WORK/cmd/grasm"
    if ! python3 scripts/s3_mutate.py "$WORK/rt/src/$file" "$5" "$6" >"$WORK/log" 2>&1 ||
        ! "$GRASM" build "$WORK/rt/src/main.gr" --native -o "$WORK/cmd/rt.o" >"$WORK/log" 2>&1; then
        echo "MISSED: $name could not be planted: $(tail -2 "$WORK/log" | tr '\n' ' ')"
        return
    fi
    if programs "$WORK/cmd/grasm" "$only" >"$WORK/log"; then
        echo "MISSED: $name: every program passes"
    elif grep -F "$LATE" "$WORK/log" >"$WORK/late"; then
        echo "MISSED: $name: a run was cut short, which shows nothing: $(head -1 "$WORK/late" | cut -c1-150)"
    elif grep -E "^PARTEST FAILED: $why" "$WORK/log" >"$WORK/why"; then
        caught=$((caught + 1))
        echo "caught: $name -- $(head -1 "$WORK/why" | cut -c1-150)"
    else
        echo "MISSED: $name: failed, but not for its reason: $(head -1 "$WORK/log" | cut -c1-150)"
    fi
}

fault exit-at-once '^end/own-(1|4)' 'end/own-[14][^ ]* built, run [0-9]+: status ' io.gr $'export fn grt_exit(code: i64) {\n    wait_for_earlier()\n' \
    $'export fn grt_exit(code: i64) {\n'
fault panic-at-once '^end/own-(2|5)' 'end/own-[25][^ ]* built, run [0-9]+: status ' io.gr $'pub fn panic_bytes(p: addr, n: i64) {\n    wait_for_earlier()\n' \
    $'pub fn panic_bytes(p: addr, n: i64) {\n'
fault look-skipped '^ref/own-(ref-parameter|way-field)$' \
    'ref/own-[a-z-]+ (built, run [0-9]+: status |starts [1-9][0-9]* threads, not none)' par.gr \
    'if reaches_ref(f, LOOK_MAX) or reaches_ref(l, LOOK_MAX) {' 'if false {'
fault look-shallow '^ref/own-ref-(called-by-a-called|in-a-struct)$' \
    'ref/own-ref-[a-z-]+ (built, run [0-9]+: status |starts [1-9][0-9]* threads, not none)' par.gr \
    'let m = funcs.captures_mask(v)' 'let m = funcs.captures_mask(v).bit_and(if looked > 1 { 0 } else { -1 })'
fault look-again '^ref/own-shared-60-levels$' \
    'ref/own-shared-60-levels starts 0 threads, not some' par.gr \
    '(leaf(v) or not add_seen(v, seen, room, held))' 'leaf(v)'
fault net-unasked '^ref/own-net-fails$' \
    'ref/own-net-fails built, run [0-9]+: status 0, not 101' par.gr \
    'if n > 1 and n <= NET_WORKERS_MAX and' 'if n < 0 and'

echo "controls: $planted   caught: $caught"
# A corpus or a list of faults that shrank has checked less than it says.
if [ "$good" -ne 0 ] || [ "$caught" -ne "$planted" ] || [ "$planted" -ne 6 ] || [ "$all" -lt 93 ]; then
    echo "PARTEST FAILED"
    exit 1
fi
echo "PARTEST PASSED"
