#!/usr/bin/env bash
# Does a compiled program free everything it allocated?
#
# The differential harness compares output, and a program that leaks produces
# exactly the right output — so a leak is invisible to every other check here.
# This runs the corpus with `GRASM_LEAK_CHECK=1`, which makes the runtime
# report allocations still live when `main` returns and exit 7.
#
# It is the prerequisite for Tier 1: a `region` works by *not* decrementing
# inside the block and sweeping at the brace, and a miscount there is either a
# double-free or a leak. Only one of those announces itself.
#
# One cause is already isolated, and it accounts for a good share of the 25.
# A *tuple pattern* binding a boxed component leaks that component:
#
#     let p = (1, "one")
#     match p { (a, b) -> print("{a} {b}") }     # leaks the string
#
# A tuple of two integers is clean, and a *variant* pattern binding a string is
# clean, so it is specific to the tuple path. There, each component is read out
# with `grasm_list_get`, which returns a +1, and bound to a temporary made with
# `new_var` — which is not in a scope, so nothing releases it. The variant path
# binds through the scope and is released with it.
#
# What is left is dominated by `write_place`: descending a multi-segment place
# (`rows[0].stack.pop()`) reads each intermediate with a +1 and writes a new
# child back without releasing the old one.
#
# Three repairs have been tried and each was wrong in a different way.
#
#   1. Release the old child unconditionally — three programs crashed.
#      `cow_list` returns the container *itself* when its refcount is one, so
#      the "old" child is frequently the very object just stored.
#   2. Release it only when the pointers differ — five crashed. Whether the
#      read handed over a reference at all depends on the payload kind: a
#      scalar list boxes an element on the fly, a boxed list increments an
#      existing one.
#   3. Borrow the child instead of owning it, so there is nothing to release —
#      also wrong, and it is the most instructive of the three. Borrowing
#      leaves the child's refcount at one, so the sub-write's `cow` mutates in
#      place and returns the same pointer; the parent's setter then decrements
#      what it thinks is the old element, which is the object just written.
#
# Every one of the three is defensible from the call site and every one is
# wrong, which is the point: the aliasing is decided inside the mutators.
#
# The conclusion is that this ownership contract is not derivable at the call
# site. `cow_list` and `cow_map` have ten call sites between them and each
# mutator decides independently whether it consumes its container, its value,
# both or neither — and the setters unconditionally release the element they
# overwrite, which is only correct when it is not the element being written.
#
# Fixing this means the setters stop releasing an element identical to the one
# being stored, *and* the descent borrows, *and* the contract is written down
# so the next reader does not have to rediscover it three times. That is a
# coordinated change across the runtime's mutator family, not a call-site
# patch, and until it happens the remaining count stays where it is rather
# than being traded for a use-after-free.
#
# Both attempts were caught by `difftest.sh` on the first run. That is the
# argument for having both harnesses: a leak is visible here and only here, a
# use-after-free is visible there and only there.
set -uo pipefail

cd "$(dirname "$0")/.."
. scripts/lib/corpus.sh
corpus_require
# Overridable so a gate can be run against a debug build, where Cranelift
# keeps its own assertions on and the runtime checks integer overflow.
GRASM=${GRASM:-./target/release/grasm}
. "$(dirname "$0")/lib/fresh.sh"
. "$(dirname "$0")/lib/native.sh"
fresh_or_stop "./target/release/grasm"
WORK="${TMPDIR:-/tmp}/grasm_leak_$$"
mkdir -p "$WORK"
trap 'rm -rf "$WORK"' EXIT

if [ ! -x "$GRASM" ]; then
    echo "error: $GRASM missing — run: cargo build --release --workspace"
    exit 1
fi

clean=0
leaked=0
skipped=0
external=0
timedout=0
crashed=0
early=0
declare -a CRASHED=()
declare -a EARLY=()
declare -a SKIPPED=()
declare -a LEAKS=()
declare -a EXTERNAL=()
declare -a TIMEDOUT=()

programs=$(corpus_programs)

# Every program below runs with stdin closed. A program that reads stdin
# otherwise inherits this script's, and `packages/rmcp-demo` -- an MCP server
# whose loop runs until end of input -- hung the whole suite for an hour with
# nothing printed, because this gate buffers its output until the end. Closed
# stdin is also the only comparable choice: `input()` answers "" at end of
# input, so both engines see the same thing instead of whatever a terminal
# happened to supply.
for src in $programs; do
    grep -qE '^\s*(pub )?fn main\(' "$src" || continue
    grep -q '^//! expect: error$' "$src" && continue
    # A program needing a system library cannot be linked here: the search
    # path is a property of the machine. `scripts/sdltest.sh` builds these
    # with it and `corpus_external_covered` below checks that it still does.
    if corpus_external "$src"; then
        external=$((external + 1))
        EXTERNAL+=("$src")
        continue
    fi
    # One reused file for every program in the corpus, so macOS admits a new
    # executable once instead of ~500 times (see lib/native.sh).
    bin="$WORK/p"
    if ! build_log=$(grasm_build_native "$src" "$bin"); then
        # Counted and passed over in silence, so a program that stopped
        # compiling moved from "leak-free" to "not compiled" and the gate
        # still said PASS — about a program it had not run (F76).
        skipped=$((skipped + 1))
        reason=$(echo "$build_log" | grep -o "does not yet support [^—]*" | head -1)
        SKIPPED+=("$src — ${reason:-$(echo "$build_log" | head -1)}")
        continue
    fi
    ended=$(GRASM_LEAK_CHECK=1 python3 scripts/lib/exitkind.py "$RUN_LIMIT_SECONDS" "$bin" 2>"$WORK/err")
    err=$(cat "$WORK/err")
    code=${ended#exit }
    # A timeout is neither leak nor clean: the program was stopped at its wall
    # clock and never reached the check, so it leaked nothing only in the
    # sense that it never finished. `else clean` counted it as leak-free.
    #
    # Clean is the runtime saying so: `main` returned, the check ran, and it
    # printed that nothing was live. Exit 0 alone is not that -- `exit(0)`
    # part-way through ends the process without the check -- and `else clean`
    # used to count a segfault as leak-free too. A death by signal is a crash
    # and fails. Any other way of ending before the check (a panic, an error
    # out of `main`, `exit(n)`) is a program this gate did not check, and is
    # counted and named as that.
    if [ "$ended" = timeout ]; then
        timedout=$((timedout + 1))
        TIMEDOUT+=("$src")
        echo "TIMED OUT: $src after ${RUN_LIMIT_SECONDS}s"
    elif [ "${ended%% *}" = signal ]; then
        crashed=$((crashed + 1))
        CRASHED+=("$src — killed by ${ended}")
    elif [ "$code" = 7 ] && grep -q '^leak: ' <<<"$err"; then
        leaked=$((leaked + 1))
        LEAKS+=("$src — $(grep -o 'leak: .*' <<<"$err" | head -1)")
    elif [ "$code" = 0 ] && grep -q '^leak check: nothing live at exit$' <<<"$err"; then
        clean=$((clean + 1))
    else
        early=$((early + 1))
        EARLY+=("$src — exit $code: $(tail -1 <<<"$err" | cut -c1-100)")
    fi
done

echo
echo "=========================================="
echo "leak-free: $clean   leaking: $leaked   not compiled: $skipped   \
external: $external   timed out: $timedout   crashed: $crashed   \
ended before the check: $early"
echo "=========================================="

# Programs that end before `main` returns on purpose, so the check cannot run
# in them. Until 2026-10-19 all of these were counted leak-free. Each is here
# for a reason, and a program not on the list that ends early fails the gate:
# it is either a new way to stop that should be added with its reason, or a
# program that used to return and now does not.
#   spec/conformance/E-*, L-LIB-*, T-CONTRACT-*, T-REF-STALE: they exist to
#     show a panic, an error out of `main`, or `exit(-1)`.
#   *-demo that read a file or stdin: stdin is closed here, so they stop on
#     their "not a ... file" error.
#   cjktest, h2diff, httpsdiff: harnesses driven by arguments, given none.
KNOWN_EARLY="
spec/conformance/E-CHANNEL.gr spec/conformance/E-DEADLOCK.gr
spec/conformance/E-DIV-ZERO.gr spec/conformance/E-INDEX-BOUNDS.gr
spec/conformance/E-MAIN-ERR.gr spec/conformance/E-PANIC-TRACE.gr
spec/conformance/E-POW-NEG.gr spec/conformance/E-TASK-PANIC.gr
spec/conformance/L-LIB-BYTES-WRITE.gr spec/conformance/L-LIB-BYTES.gr
spec/conformance/L-LIB-CODES.gr spec/conformance/L-LIB-EXIT.gr
spec/conformance/L-LIB-REMOVE.gr spec/conformance/T-CONTRACT-ENSURES.gr
spec/conformance/T-CONTRACT-REQUIRES.gr spec/conformance/T-REF-STALE.gr
packages/image-demo/src/main.gr packages/pcfont-demo/src/main.gr
packages/ron-demo/src/main.gr packages/tiff-demo/src/main.gr
packages/webp-demo/src/main.gr packages/zstd-demo/src/main.gr
packages/cjktest/src/main.gr packages/h2diff/src/main.gr
packages/httpsdiff/src/main.gr
"
new_early=0
if [ "$early" -gt 0 ]; then
    echo
    echo "these ended before main returned, so the check never ran:"
    for entry in "${EARLY[@]}"; do
        src="${entry%% —*}"
        case " $(echo $KNOWN_EARLY) " in
            *" $src "*) echo "  $entry" ;;
            *) echo "  NEW: $entry"; new_early=$((new_early + 1)) ;;
        esac
    done
fi

# The list is empty: every program in the corpus frees everything it allocates,
# so any leak at all is a regression and fails. It was a ratchet with one entry
# while the last cause was being found; it is a gate now.
KNOWN=""

new_leaks=0
for entry in "${LEAKS[@]:-}"; do
    [ -z "$entry" ] && continue
    src="${entry%% —*}"
    case " $KNOWN " in
        *" $src "*) ;;
        *) new_leaks=$((new_leaks + 1)) ;;
    esac
done

if [ "$leaked" -gt 0 ]; then
    echo
    echo "LEAKS:"
    printf '  %s\n' "${LEAKS[@]}"
    echo
    echo "27 programs were leaking the day this check was written and none are"
    echo "now, so any leak here is a regression. No other check can see one:"
    echo "a leaking program produces exactly the right output."
    if [ "$new_leaks" -gt 0 ]; then
        echo
        echo "$new_leaks of these are NOT on the known list — that is a regression."
        exit 1
    fi
    echo
    echo "All of them are known. No new leak."
fi

# What a program gives back, it has to give back in time. The first `xs` of
# `let xs = big()`, `let xs = [xs.len()]` cannot be named after the second, and
# held to the end of the block it lives as long as whatever the block calls:
# this recursion held 309 MB for the 4 it needs.
again="$WORK/again"
cat > "$again.gr" <<'GR'
fn big(n: i64) -> [i64] {
    var out: [i64] = []
    for i in 0..n { out.push(i) }
    out
}
fn go(d: i64) -> i64 {
    if d == 0 { return 0 }
    let xs = big(200000)
    let xs = [xs.len()]
    xs[0] + go(d - 1)
}
fn main() { print("{go(200)}") }
GR
# The Rust command's build gives it back there. compiler/mir, the Grasm
# command's, does not yet (docs/known-issues.md, open, S3), and is held to
# exactly that: past the 48 MB, and right within 400. So a worse hold, a
# wrong answer and a crash are red, and so is the mend, until its line here
# is taken out and it is asked what the other is. Which of the two built the
# program is what the build says of itself; anything else is held to 48 MB.
again_kind() {
    case "$1" in
    *" bytes, Grasm)"*) echo grasm ;;
    *" bytes, Cranelift)"*) echo rust ;;
    *) echo unknown ;;
    esac
}
# again_right KIND ANSWER MB: whether that is what a command of KIND is held to.
again_right() {
    [ "$2" = 40000000 ] || return 1
    case "$3" in "" | *[!0-9]*) return 1 ;; esac
    case "$1" in
    grasm) [ "$3" -gt 48 ] && [ "$3" -le 400 ] ;;
    *) [ "$3" -le 48 ] ;;
    esac
}
kind=$(again_kind "$("$GRASM" build "$again.gr" --native -o "$again" 2>&1)")
rm -f "$again.peak"
got=$(MEMCAP_PEAKS="$again.peak" python3 scripts/lib/memcap.py 400 -- "$again" 2>&1)
# The larger of the kernel's maximum resident size, which leaves out what was
# compressed, and the footprint memcap sampled, which can miss a short run;
# rounded up, and none if the program was stopped at the 400.
peak=$(awk '{ m = $1 > $5 ? $1 : $5; print (m == int(m)) ? m : int(m) + 1; exit }' "$again.peak" 2>/dev/null)
echo
if ! again_right "$kind" "$got" "$peak"; then
    if [ "$kind" = grasm ] && again_right rust "$got" "$peak"; then
        echo "a value bound over by a second \`let\` is given back by this Grasm command, $peak MB: take the known difference out of scripts/leakcheck.sh and close the S3 in docs/known-issues.md"
    else
        echo "a value bound over by a second \`let\` is held (command: $kind): ${got:-no answer}, ${peak:-no} MB"
    fi
    exit 1
fi
if [ "$kind" = grasm ]; then
    echo "known difference, open S3: a value bound over is held to the end of the block by compiler/mir ($peak MB)"
else
    echo "a value bound over by a second \`let\` is given back there (48 MB is enough; $peak MB, command: $kind)"
fi
# The control: each command's figure in the other's place, and a command that
# says neither name with the Grasm one's.
again_caught=0
again_right grasm 40000000 5 || again_caught=$((again_caught + 1))
again_right rust 40000000 310 || again_caught=$((again_caught + 1))
again_right "$(again_kind "built it, by something else")" 40000000 310 || again_caught=$((again_caught + 1))
if [ "$again_caught" -ne 3 ]; then
    echo "one command's figure passes in the other's place ($again_caught of 3 controls caught)"
    exit 1
fi
echo "controls: 3   caught: $again_caught"

# A program that did not compile is a program this gate did not run. §11's
# list is one entry long and nothing in the corpus is on it, so a skip is a
# defect rather than a fact about the language.
if [ "$timedout" -gt 0 ]; then
    echo
    echo "these did not finish, so they were not checked for leaks:"
    printf '  %s\n' "${TIMEDOUT[@]}"
    exit 1
fi

if [ "$new_early" -gt 0 ]; then
    echo
    echo "$new_early program(s) ended before the check and are not on the known list."
    exit 1
fi

if [ "$crashed" -gt 0 ]; then
    echo
    echo "these died on a signal, so nothing about their leaks is known:"
    printf '  %s\n' "${CRASHED[@]}"
    exit 1
fi

if [ "$skipped" -gt 0 ]; then
    echo
    echo "the native backend declined these, so they were never run:"
    printf '  %s\n' "${SKIPPED[@]}"
    exit 1
fi

# A program needing a system library was not linked here, so it was not
# checked for leaks here either. That is only honest if another gate builds
# it, which is asserted rather than assumed.
if [ "$external" -gt 0 ]; then
    echo
    echo "not linkable without a library search path, so built by sdltest:"
    printf '  %s\n' "${EXTERNAL[@]}"
    corpus_external_covered "${EXTERNAL[@]}" || exit 1
fi
exit 0
