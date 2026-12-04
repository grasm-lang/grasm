#!/usr/bin/env bash
# Reads and writes of 2 GiB or more (docs/self-hosting.md §6.34). macOS
# refuses a `read`, `write` or `send` whose count is above INT_MAX with
# EINVAL, and both runtimes handed the whole length to one call: a `print`
# of 2^31 bytes wrote nothing and exited 0, a `write_file` or `read_bytes_at`
# of that much failed with `IoFailed(Invalid argument)` -- under the native
# build of both commands and under the Grasm `grasm run` -- while the Rust
# `grasm run`, on `std`, which caps each call, was right. Each runtime now
# asks for at most 1 GiB a call (`sys.rw_chunk`, `grasm_sys::RW_CHUNK`).
#
#   scripts/bigio.sh
#
# Six operations, each at 2^31 - 1, 2^31 and 2^31 + 1 bytes: `print` and
# `eprint` of a string, counted by `wc -c`; `write_file`, `write_bytes` and
# `append_bytes` to /dev/null; and `read_bytes_at` asking for that many bytes
# of a small file, which must answer the file. Each under three engines: the
# Grasm command's `run` and its native build, and the Rust command's native
# build. Nothing touches the disk but the small file.
#
# The strings are held in memory, more than once: the gate needs 6,800 MiB
# free (below), says so and exits 77 (NOT RUN) when there is less, never
# passing in silence. CLI=<dir> names the Grasm command to check, a
# `grasm` with `rt.o` beside it (an archive's, on CI); without it stage 2 is
# built from this checkout (`scripts/stage2_build.sh`). GRASM= is the Rust
# command.
#
# The controls, each a fault planted in the runtime's write loop, `rt.o`
# built from that copy by the command and put beside a copy of it, so the
# programs it builds natively link the planted runtime; a `print` of 2^31
# bytes must then come out short:
#
#   nocap     the whole length handed to one `write` again. On macOS alone,
#             the one system that refuses a count above INT_MAX: Linux moves
#             at most 0x7ffff000 bytes a call and says so, so there the loop
#             finishes the write and this plants nothing (CI found it, the
#             control not caught on both Linux runners).
#   one-call  the loop taking a short write for the whole: it stops after
#             the first call that wrote anything. A fault on every host:
#             on Linux the first call moves 0x7ffff000 bytes, on macOS the
#             1 GiB the cap asks for.
#
# Two controls on macOS, one on Linux, every one caught.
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
WORK=$(mktemp -d "${TMPDIR:-/tmp}/bigio.XXXXXX")
trap 'rm -rf "$WORK"' EXIT

# Memory first: what the system says it can give without swapping, against
# the worst single run's peak -- the runs go one at a time. Measured
# 2026-12-02 on arm64 macOS, each of the 54 runs under `/usr/bin/time -l`
# (docs/self-hosting.md §6.34): the peak memory footprint, which counts
# what the system compressed or swapped out where the resident size does
# not, was at most 6,447,592,384 bytes (6,149 MiB), `print` of 2^31 + 1
# bytes under the Grasm `grasm run` -- its native build 6,446,674,816,
# `eprint` the same; the Rust native build's worst 4,298,122,176; the
# byte operations about 2,150 MB; `read_bytes_at` 2 MB. The largest
# resident size was 3,996,631,040, bounded by this machine's memory, not
# by the run. 6,149 MiB and a tenth over it, rounded up: 6,800 MiB.
NEED_MB=6800
if [ "$(uname -s)" = Darwin ]; then
    page=$(sysctl -n hw.pagesize)
    avail_mb=$(vm_stat | awk -v p="$page" '/^Pages (free|inactive|speculative|purgeable):/ { gsub(/\./, "", $NF); n += $NF } END { printf "%d", n * p / 1048576 }')
else
    avail_mb=$(awk '/^MemAvailable:/ { printf "%d", $2 / 1024 }' /proc/meminfo)
fi
if [ -z "$avail_mb" ] || [ "$avail_mb" -lt "$NEED_MB" ]; then
    echo "bigio: NOT RUN: ${avail_mb:-unknown} MiB of memory available, and the gate needs $NEED_MB MiB"
    exit 77
fi

if [ -n "${CLI:-}" ]; then
    CLI=$(cd "$CLI" && pwd) || exit 1
else
    scripts/stage2_build.sh "$WORK/st" >"$WORK/st.log" 2>&1 || { echo "error: stage 2 does not build:"; tail -5 "$WORK/st.log"; exit 1; }
    CLI="$WORK/st/d2"
fi
G="$CLI/grasm"
[ -x "$G" ] && [ -f "$CLI/rt.o" ] || { echo "error: $CLI holds no grasm with rt.o beside it"; exit 1; }

cat >"$WORK/bigio.gr" <<'GR'
// One operation of `n` bytes, named by the first argument (scripts/bigio.sh).
fn main() / {io} {
    let a = args()
    let op = a[0]
    let n = a[1].parse_int() ?? 0
    if op == "print" {
        print("x".repeat(n))
    } else if op == "eprint" {
        eprint("x".repeat(n))
    } else if op == "write_file" {
        match write_file("/dev/null", "x".repeat(n)) {
            Ok(_) -> print("wrote")
            Err(e) -> print("{e}")
        }
    } else if op == "write_bytes" {
        match write_bytes("/dev/null", bytes_filled(n, 120)) {
            Ok(_) -> print("wrote")
            Err(e) -> print("{e}")
        }
    } else if op == "append_bytes" {
        match append_bytes("/dev/null", bytes_filled(n, 120)) {
            Ok(_) -> print("appended")
            Err(e) -> print("{e}")
        }
    } else if op == "read_bytes_at" {
        match read_bytes_at(a[2], 0, n) {
            Ok(b) -> print("read {b.len()}")
            Err(e) -> print("{e}")
        }
    }
}
GR
printf 'ninety-two bytes or so, the file read_bytes_at is asked for far more of than it holds.\n' >"$WORK/small"
SMALL=$(wc -c <"$WORK/small" | tr -d ' ')
"$G" build "$WORK/bigio.gr" --native -o "$WORK/g.bin" >"$WORK/g.log" 2>&1 || { echo "error: the Grasm command does not build the program:"; cat "$WORK/g.log"; exit 1; }
ENGINES="grasm-run grasm-native"
if [ -x "$GRASM" ] && GRASM_LINKER=cc "$GRASM" build "$WORK/bigio.gr" --native --no-incremental -o "$WORK/r.bin" >"$WORK/r.log" 2>&1; then
    ENGINES="$ENGINES rust-native"
else
    echo "error: no Rust command at $GRASM builds the program (GRASM=):"
    cat "$WORK/r.log" 2>/dev/null
    exit 1
fi

# What one run printed, by the operation: a count of bytes for the two
# streams, the program's line for the rest.
one() { # engine op n
    local cmd
    case "$1" in
        grasm-run) cmd=("$G" run "$WORK/bigio.gr" --) ;;
        grasm-native) cmd=("$WORK/g.bin") ;;
        rust-native) cmd=("$WORK/r.bin") ;;
    esac
    case "$2" in
        print) "${cmd[@]}" print "$3" 2>/dev/null | wc -c | tr -d ' ' ;;
        eprint) "${cmd[@]}" eprint "$3" 2>&1 >/dev/null | wc -c | tr -d ' ' ;;
        read_bytes_at) "${cmd[@]}" read_bytes_at "$3" "$WORK/small" 2>&1 ;;
        *) "${cmd[@]}" "$2" "$3" 2>&1 ;;
    esac
}

runs=0
right=0
declare -a FAILED=()
for n in 2147483647 2147483648 2147483649; do
    for op in print eprint write_file write_bytes append_bytes read_bytes_at; do
        case "$op" in
            print | eprint) want=$((n + 1)) ;;
            write_file | write_bytes) want=wrote ;;
            append_bytes) want=appended ;;
            read_bytes_at) want="read $SMALL" ;;
        esac
        for e in $ENGINES; do
            runs=$((runs + 1))
            got=$(one "$e" "$op" "$n")
            if [ "$got" = "$want" ]; then
                right=$((right + 1))
            else
                FAILED+=("$e $op $n: $(printf '%s' "$got" | head -c 200) (wanted $want)")
            fi
        done
    done
done

# ----- the controls
ctl=0
caught=0
control() { # name old new
    local name=$1 d="$WORK/planted-$1"
    ctl=$((ctl + 1))
    mkdir -p "$d/rt" "$d/bin"
    cp -R compiler/rt/. "$d/rt/"
    if python3 scripts/s3_mutate.py "$d/rt/src/io.gr" "$2" "$3" >"$d/log" 2>&1 &&
        "$G" build "$d/rt/src/main.gr" --native -o "$d/bin/rt.o" >>"$d/log" 2>&1 &&
        cp "$G" "$d/bin/grasm" &&
        "$d/bin/grasm" build "$WORK/bigio.gr" --native -o "$d/p.bin" >>"$d/log" 2>&1; then
        local got
        got=$("$d/p.bin" print 2147483648 2>/dev/null | wc -c | tr -d ' ')
        if [ "$got" != 2147483649 ]; then
            caught=$((caught + 1))
            echo "  control $name: caught (a print of 2147483648 bytes gave $got)"
        else
            FAILED+=("control $name: not caught (the planted runtime printed all $got bytes)")
        fi
    else
        FAILED+=("control $name: the planted runtime does not build or apply: $(tail -2 "$d/log" 2>/dev/null | tr '\n' ' ')")
    fi
    rm -rf "$d"
}
CTL_WANT=1
if [ "$(uname -s)" = Darwin ]; then
    CTL_WANT=2
    control nocap \
        'write(fd.as_i32(), p.offset(done), sys.rw_chunk(n - done))' 'write(fd.as_i32(), p.offset(done), n - done)'
fi
control one-call \
    $'            done += w\n        } else if w < 0 and errno() == EINTR {' \
    $'            done = n\n        } else if w < 0 and errno() == EINTR {'

echo "bigio ($(uname -s) $(uname -m), ${avail_mb} MB available): engines: $(echo $ENGINES | wc -w | tr -d ' ') ($ENGINES)   runs: $runs   right: $right   controls: $ctl   caught: $caught"
if [ ${#FAILED[@]} -gt 0 ]; then
    echo "FAILED:"
    printf '  %s\n' "${FAILED[@]}" | head -60
    exit 1
fi
[ "$runs" -eq 54 ] && [ "$right" -eq 54 ] && [ "$ctl" -eq "$CTL_WANT" ] && [ "$caught" -eq "$CTL_WANT" ] ||
    { echo "expected 54 runs right and $CTL_WANT controls caught"; exit 1; }
