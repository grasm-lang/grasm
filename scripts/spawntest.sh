#!/usr/bin/env bash
# Children started without `fork` (docs/self-hosting.md §6.35): both
# runtimes start a program by `posix_spawnp`, because a `fork` in a process
# with another thread runs the C library's fork handlers in the child, and on
# macOS one of them killed the child before it ran when another thread was
# part way through its first `getaddrinfo` -- a status of -1 for a program
# that never started.
#
# Four programs in scripts/fixtures/spawn, each run as a native build:
#
#   atfork   a fork handler of the program's own (`pthread_atfork`) that
#            writes a byte whenever it runs in a child, then a run and a
#            pipeline: no byte may arrive. Deterministic: `fork` runs it
#            every time.
#   race     a thread's first `getaddrinfo` while the main thread runs
#            `sh -c "exit 3"`, SPAWN_RUNS (1000) times, each a fresh
#            process: every run must print 3. With `fork` about one run in a
#            hundred printed -1 on arm64 macOS (22 of 2,000), so 1,000 runs
#            miss it with a chance near 1 in 60,000; on Linux it never failed.
#   script   an executable file with no `#!`, found by `PATH`, named by its
#            path, and as a pipeline's stage: run by `/bin/sh` with its
#            arguments, as `execvp` ran it, on every host
#   inherit  a descriptor that is not close-on-exec, which the child lists:
#            on macOS not inherited (`POSIX_SPAWN_CLOEXEC_DEFAULT`), on Linux
#            inherited, as `exec` inherits it -- the runtime's own pipes are
#            made close-on-exec there by `pipe2`
#
# Two ways to run it:
#
#   scripts/spawntest.sh        the Rust command, each program linked twice
#                               (scripts/lib/rtswap.sh): with the Rust runtime
#                               and with the Grasm runtime alone; then the
#                               control -- the Grasm runtime built from a copy
#                               of compiler/rt whose `start` is the `fork` and
#                               `exec` it replaced
#                               (scripts/fixtures/spawn/forkstart.gr) -- which
#                               `atfork` must catch; the `race` count under it
#                               is printed, the evidence, not required
#   SPAWN_GRASM=<grasm> ...     that command (a stage-2 archive's, from
#                               scripts/hostcheck.sh), each program built by
#                               it with its own runtime; no control
#
# With RUST_FINAL naming the reference (the stage-2 way, docs/self-hosting.md
# §6.36), the first way runs with the kit's command, and then the command
# under test, GRASM, builds each program too, with the rt.o beside it -- the
# second way's half, so that allgates' run gates the stage-2 command's own
# children as well (the coordinator's call of 2026-12-19: before, only the
# reference's half ran there). Each half's counts are on the last line, and
# a half that checked nothing fails.
#
# The last line starts "spawntest" and gives every count; each is asserted.
set -uo pipefail
cd "$(dirname "$0")/.."
RUNS=${SPAWN_RUNS:-1000}
FX=scripts/fixtures/spawn
WORK=$(mktemp -d "${TMPDIR:-/tmp}/spawntest.XXXXXX")
trap 'rm -rf "$WORK"' EXIT
FAILED=()
OS=$(uname -s)
if [ "$OS" = Darwin ]; then
    WANT_INHERIT="not inherited"
else
    WANT_INHERIT="inherited"
fi

# The script, in a directory of its own put on `PATH`.
mkdir -p "$WORK/bin"
printf "printf '%%s|' \"\$#\" \"\$@\"\necho\n" >"$WORK/bin/spawntest-noshebang"
chmod 755 "$WORK/bin/spawntest-noshebang"
SCRIPT="$WORK/bin/spawntest-noshebang"

MODE=""
BINS=()
if [ -n "${SPAWN_GRASM:-}" ]; then
    MODE="the command $SPAWN_GRASM"
    for p in atfork race script inherit; do
        if ! "$SPAWN_GRASM" build "$FX/$p.gr" --native -o "$WORK/$p" >"$WORK/$p.log" 2>&1 || [ ! -x "$WORK/$p" ]; then
            echo "error: $FX/$p.gr does not build:"
            sed 's/^/  /' "$WORK/$p.log" | head -10
            exit 1
        fi
    done
    BINS=("")
else
    GRASM=${GRASM:-./target/release/grasm}
    . "$(dirname "$0")/lib/fresh.sh"
    fresh_or_stop "./target/release/grasm"
    # The Rust side -- the Cranelift build, the Rust runtime and its archives --
    # is the Rust reference, named and checked, never the command under test
    # (docs/self-hosting.md §6.36, decision (Q2)); GRASM builds the subject.
    . "$(dirname "$0")/lib/rustfinal.sh"
    rustfinal_ref
    NATIVE_GRASM=$REF
    . "$(dirname "$0")/lib/corpus.sh"
    . "$(dirname "$0")/lib/s3.sh"
    . "$(dirname "$0")/lib/link.sh"
    . "$(dirname "$0")/lib/rtswap.sh"
    s3_driver
    link_driver
    rtswap_runtime
    rtswap_linker
    MODE="the Rust command, each program with the Rust runtime and the Grasm runtime"
    for p in atfork race script inherit; do
        if ! "$REF" build "$FX/$p.gr" --native -o "$WORK/$p" >"$WORK/$p.log" 2>&1 || [ ! -x "$WORK/$p.swap" ]; then
            echo "error: $FX/$p.gr does not build:"
            sed 's/^/  /' "$WORK/$p.log" | head -10
            exit 1
        fi
        # The swapped build took proc_run from the Grasm runtime, or it
        # compared nothing.
        if ! grep -cx "grasm proc_run" "$WORK/$p.swaplog" >/dev/null; then
            echo "FAIL: $p: the swapped build did not take proc_run from the Grasm runtime"
            exit 1
        fi
    done
    BINS=("" ".swap")
    # The command under test's half, when it is not the reference.
    if [ "$(rustfinal_mode)" = kit ]; then
        for p in atfork race script inherit; do
            if ! "$GRASM" build "$FX/$p.gr" --native -o "$WORK/$p.s2" >"$WORK/$p.s2.log" 2>&1 || [ ! -x "$WORK/$p.s2" ]; then
                echo "error: $FX/$p.gr does not build with $GRASM:"
                sed 's/^/  /' "$WORK/$p.s2.log" | head -10
                exit 1
            fi
        done
        BINS+=(".s2")
        MODE="$MODE; then the command under test ($GRASM), each program with its own runtime"
    fi
fi

# Each check on build suffix $1 ("" or ".swap"); a line of its result in
# $WORK/res.
atfork_heard() { # suffix -> the bytes heard, or "?" when the output is wrong
    local out
    out=$("$WORK/atfork$1" 2>&1)
    case "$out" in
    "run: 5"$'\n'"pipeline: 6"$'\n'"fork handlers run in a child: "*)
        echo "${out##*: }"
        ;;
    *) echo "?: $(echo "$out" | tr '\n' ' ')" ;;
    esac
}
race_wrong() { # suffix runs -> how many runs did not print 3
    local bin="$WORK/race$1" n=$2 i=0 wrong=0 out
    while [ "$i" -lt "$n" ]; do
        out=$("$bin" 2>&1)
        [ "$out" = 3 ] || wrong=$((wrong + 1))
        i=$((i + 1))
    done
    echo "$wrong"
}
script_right() { # suffix -> lines right, of 4
    local out right=0
    out=$(cd "$WORK" && PATH="$WORK/bin:$PATH" "$WORK/script$1" "$SCRIPT" 2>&1)
    echo "$out" >"$WORK/script$1.out"
    [ "$(sed -n 1p "$WORK/script$1.out")" = "by name: 0 2|a|b c| []" ] && right=$((right + 1))
    [ "$(sed -n 2p "$WORK/script$1.out")" = "by path: 0 1|d| []" ] && right=$((right + 1))
    [ "$(sed -n 3p "$WORK/script$1.out")" = "as a stage: 0 1|e| []" ] && right=$((right + 1))
    case "$(sed -n 4p "$WORK/script$1.out")" in
    "missing: ran"*) ;;
    "missing: "?*) right=$((right + 1)) ;;
    esac
    echo "$right"
}

n_bins=0; atfork_ok=0; race_ok=0; race_bad=0; script_ok=0; inherit_ok=0
s2_ok=0; s2_cases=0
for s in "${BINS[@]}"; do
    n_bins=$((n_bins + 1))
    which="the Rust runtime"
    [ "$s" = .swap ] && which="the Grasm runtime"
    [ "$s" = .s2 ] && which="the command under test, its runtime"
    [ -n "${SPAWN_GRASM:-}" ] && which="its runtime"
    before=$((atfork_ok + race_ok + script_ok + inherit_ok))
    h=$(atfork_heard "$s")
    if [ "$h" = 0 ]; then atfork_ok=$((atfork_ok + 1)); else FAILED+=("atfork, $which: fork handler bytes heard: $h"); fi
    w=$(race_wrong "$s" "$RUNS")
    race_bad=$((race_bad + w))
    if [ "$w" = 0 ]; then race_ok=$((race_ok + 1)); else FAILED+=("race, $which: $w of $RUNS runs did not print 3"); fi
    r=$(script_right "$s")
    if [ "$r" = 4 ]; then script_ok=$((script_ok + 1)); else FAILED+=("script, $which: $r of 4 lines right: $(tr '\n' ' ' <"$WORK/script$s.out")"); fi
    i=$("$WORK/inherit$s" 2>&1)
    if [ "$i" = "descriptor 200 in the child: $WANT_INHERIT" ]; then inherit_ok=$((inherit_ok + 1)); else FAILED+=("inherit, $which: $i (want $WANT_INHERIT on $OS)"); fi
    if [ "$s" = .s2 ]; then
        s2_cases=4
        s2_ok=$((atfork_ok + race_ok + script_ok + inherit_ok - before))
    fi
done

# ----- the control: `fork` and `exec` planted back in the Grasm runtime.
control="not run (SPAWN_GRASM)"
ctl_caught=no
if [ -z "${SPAWN_GRASM:-}" ]; then
    P="$WORK/planted"
    cp -R compiler/rt "$P"
    if ! python3 - "$P/src/proc.gr" "$FX/forkstart.gr" <<'EOF'; then
import sys
path, plant = sys.argv[1], sys.argv[2]
s = open(path).read()
a = s.index("\nfn start(")
b = s.index("\n}\n", a) + 3
s = s[:a + 1] + s[b:] + "\n" + open(plant).read()
open(path, "w").write(s)
EOF
        echo "error: the control's planted runtime could not be written"
        exit 1
    fi
    if ! rtswap_build "$P" "$WORK/planted.o"; then
        echo "error: the planted runtime does not build:"
        sed 's/^/  /' "$WORK/planted.o.log" | head -10
        exit 1
    fi
    for p in atfork race; do
        if ! RTSWAP_RT="$WORK/planted.o" "$REF" build "$FX/$p.gr" --native -o "$WORK/$p.planted" >"$WORK/$p.planted.log" 2>&1 || [ ! -x "$WORK/$p.planted.swap" ]; then
            echo "error: $p does not build against the planted runtime"
            exit 1
        fi
    done
    h=$(atfork_heard .planted.swap)
    [ "$h" != 0 ] && ctl_caught=yes
    w=$(race_wrong .planted.swap "$RUNS")
    control="fork and exec planted in the Grasm runtime: atfork caught: $ctl_caught (bytes heard: $h), race: $w of $RUNS runs did not print 3"
    [ "$ctl_caught" = yes ] || FAILED+=("the control was not caught: $h")
fi

half=
case " ${BINS[*]} " in *" .s2 "*) half="   the command under test's half: $s2_ok of $s2_cases right (atfork, race, script, inherit)" ;; esac
echo "spawntest ($MODE, on $OS $(uname -m)): builds: $n_bins   atfork right: $atfork_ok   race right: $race_ok (runs: $RUNS each, wrong: $race_bad)   script right: $script_ok   inherit right: $inherit_ok ($WANT_INHERIT)   control: $control$half"
if [ ${#FAILED[@]} -gt 0 ]; then
    echo
    echo "FAILED:"
    printf '  %s\n' "${FAILED[@]}"
    exit 1
fi
want=${#BINS[@]}
[ "$n_bins" = "$want" ] && [ "$atfork_ok" = "$want" ] && [ "$race_ok" = "$want" ] && [ "$script_ok" = "$want" ] && [ "$inherit_ok" = "$want" ] || exit 1
if [ -z "${SPAWN_GRASM:-}" ] && [ "$ctl_caught" != yes ]; then
    exit 1
fi
# Each half checked something: the reference's two builds, and the command
# under test's when it has one.
[ "$want" -gt 0 ] || exit 1
case " ${BINS[*]} " in *" .s2 "*) [ "$s2_cases" = 4 ] && [ "$s2_ok" = 4 ] || exit 1 ;; esac
exit 0
