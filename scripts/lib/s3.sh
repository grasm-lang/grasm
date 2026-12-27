# What the S3 gates share: the backend's driver, and the corpus programs in
# the subset it compiles (docs/self-hosting.md, stage S3). The generators'
# copy of the same build and link, for the programs they invent, is
# `scripts/lib/s3engine.py`.
#
# Sourced after `corpus.sh` and `fresh.sh`, with `GRASM` and `WORK` set.

# The driver under test, in `$S3`. Built here from `compiler/s3`, natively
# and once per gate, so no gate passes against a backend older than its
# source. A caller that names its own binary through `S3=` -- the mutation
# controls do, with a deliberately broken one -- gets that binary instead.
s3_driver() {
    if [ -n "${S3:-}" ]; then
        if [ ! -x "$S3" ]; then
            echo "error: S3=$S3 is not an executable"
            exit 1
        fi
        return 0
    fi
    S3="$WORK/s3"
    if ! "$GRASM" build compiler/s3/src/main.gr --native -o "$S3" >"$WORK/s3-build.log" 2>&1; then
        echo "error: compiler/s3 does not build:"
        sed 's/^/  /' "$WORK/s3-build.log"
        exit 1
    fi
}

# Links object `$1` into executable `$2` with `cc` and the runtime, as `grasm
# build --native` links a Cranelift object, writing through `$2` if it exists
# so the file keeps its inode and macOS its verdict on it (`lib/native.sh`
# explains the ~450ms that saves per program). The linker's own output goes
# to `$3`. Fails, leaving no executable behind, when the link does. `$4`, if
# given, is the runtime to link instead of `$S3_RT` (the RC gate's poisoned
# one). `S3_LINKER=<binary>` links with that instead of `cc`: compiler/link
# (docs/self-hosting.md, stage S4), given the same objects and -dead_strip.
s3_link() {
    local obj=$1 out=$2 log=$3 stage="$2.stage" rt=${4:-$S3_RT}
    if [ -n "${S3_LINKER:-}" ]; then
        if ! "$S3_LINKER" "$obj" "$rt" -dead_strip -o "$stage" >"$log" 2>&1; then
            rm -f "$out" "$stage"
            return 1
        fi
    elif ! cc "$obj" "$rt" -o "$stage" -Wl,-dead_strip >"$log" 2>&1; then
        rm -f "$out" "$stage"
        return 1
    fi
    if [ -e "$out" ]; then
        cat "$stage" >"$out"
        rm -f "$stage"
    else
        mv "$stage" "$out"
    fi
}

# The runtime every native build links against; `S3_RT=` names another
# build of the same sources.
s3_runtime() {
    # The Rust runtime, from the Rust reference (docs/self-hosting.md §6.36).
    if [ -z "${S3_RT:-}" ]; then
        . "$PWD/scripts/lib/rustfinal.sh"
        S3_RT=$(rustfinal_file libgrasm_rt_abi.a) || exit 1
    fi
    if [ ! -f "$S3_RT" ]; then
        echo "error: $S3_RT is missing"
        exit 1
    fi
}

# Every corpus program with a `main`, its TIR, and whether the subset rule
# (`scripts/s3_subset.py`) has it in: `S3_SRC[k]`, `S3_TIR[k]` and
# `S3_RULE[k]` ("in" or "out: <reasons>"). A program that emits no TIR is
# recorded in `S3_NOTIR` and fails the gate: `tirtest` requires the whole
# corpus to emit. The work is `scripts/s3_collect.py`'s, which emits the TIR
# eight programs at a time and asks the rule of each, in the corpus's order;
# with `grasm tir`, or with `$FRONT tir` when `FRONT=` names a frontend
# (`scripts/withstage.sh`).
s3_collect() {
    S3_SRC=()
    S3_TIR=()
    S3_RULE=()
    S3_NOTIR=()
    corpus_programs >"$WORK/programs.txt" || exit 1
    if ! python3 scripts/s3_collect.py "$GRASM" "$WORK/tir" <"$WORK/programs.txt" >"$WORK/collected.tsv"; then
        echo "error: scripts/s3_collect.py failed"
        exit 1
    fi
    local a b c
    while IFS=$'\t' read -r a b c; do
        if [ "$a" = "NOTIR" ]; then
            S3_NOTIR+=("$b — emits no TIR: $c")
        else
            S3_SRC+=("$a")
            S3_TIR+=("$b")
            S3_RULE+=("$c")
        fi
    done <"$WORK/collected.tsv"
}

# How long one run of one program may take in these gates. A program in the
# subset finishes in well under a second, and the corpus limit (`corpus.sh`,
# 1800 s, sized for an interpreted password KDF) let a planted fault that
# loops forever -- `s3controls` plants them on purpose -- spend half an hour
# on each program it broke: one control ran for three hours. A run past this
# is a failure in a gate and a difference found in a control.
# `S3_RUN_LIMIT=` overrides it.
S3_RUN_SECONDS=${S3_RUN_LIMIT:-20}
if command -v timeout >/dev/null 2>&1; then
    S3_RUN="timeout $S3_RUN_SECONDS"
else
    S3_RUN=""
fi

# s3_exec OUT ERR FILE [WORD...]: runs FILE, after the words given (`arch
# -x86_64`), under the limit, with its output in OUT and ERR, and answers its
# code. The gates write each program over the last one's file
# (`scripts/lib/native.sh`), and now and then macOS holds the old program's
# signature against the new one and kills it before it starts, every time it
# is run from that file. So one that ends by SIGKILL is run once more from a
# new file, as `scripts/lib/inplace.py` does for the fuzzers; one that really
# is killed is killed again. `s3_reruns` counts them.
s3_reruns=0
s3_exec() {
    local out=$1 err=$2 file=$3 code
    shift 3
    $S3_RUN "$@" "$file" >"$out" 2>"$err" </dev/null
    code=$?
    if [ "$code" = 137 ]; then
        s3_reruns=$((s3_reruns + 1))
        cp "$file" "$file.fresh" && mv "$file.fresh" "$file"
        $S3_RUN "$@" "$file" >"$out" 2>"$err" </dev/null
        code=$?
    fi
    return "$code"
}

# s3_cut CODE: whether a run that answered CODE did not end by itself, and
# how: past the limit above (`timeout` answers 124), or by a signal (128 and
# the signal's number). Two such runs print the same nothing and answer the
# same code, which is not agreement, so a gate that compares runs asks this of
# each side before it compares them. No program of the corpus ends by a signal
# or answers one of these codes itself; one that does must be named here.
s3_cut() {
    if [ "$1" = 124 ]; then
        echo "timed out after ${S3_RUN_SECONDS}s"
    elif [ "$1" -gt 128 ] && [ "$1" -lt 160 ]; then
        echo "was ended by signal $(($1 - 128))"
    else
        return 1
    fi
}

# How many programs the rule has in; a floor below which the subset is too
# small for agreement on it to mean much. 37 programs were in when the gates
# were written (2026-10-21), 289 once part two added heap values and
# fallible functions, 474 once part three added doubles, function values and
# generics (both 2026-10-22), and 648 -- every program with a `main` that
# does not link a system library -- once part four added the rest
# (2026-10-25); a shrinking subset should be noticed. `s3rc` holds the
# programs that reach its leak check to the same floor, and 25 of the 648
# end by design before it (a panic, an `exit`), so the floor sits below 623.
S3_SUBSET_FLOOR=620
