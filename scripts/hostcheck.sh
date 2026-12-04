#!/usr/bin/env bash
# A stage-2 archive on its own host (docs/self-hosting.md §6.32, S9 part
# one): the `grasm` command built by stage 2 for this machine, checked the
# way someone who downloads it meets it, and against the Rust command here.
#
#   scripts/hostcheck.sh ARCHIVE.tar.gz
#
#   verify     `scripts/verify_release.sh` on it: `run`, `build --native`
#              and the binary built, from an empty directory, and the
#              platform's own checks
#   IoFailed   a program reading `/`: `grasm run`, its bundle and its
#              native build each print `IoFailed(Is a directory)`
#              ([L-LIB-IO], docs/self-hosting.md §6.34); and `grasm check`
#              of a missing file words it as the Rust command does, the
#              system's message and " (os error 2)", through the host's
#              `strerror_r`
#   replay     a program recorded (`GRASM_RECORD`) and replayed
#              (`GRASM_REPLAY`) by the command, the file it read changed in
#              between: the replay prints what was recorded. The command's
#              runtime journals nothing of its own because the command
#              exports `unjournaled_host` (§6.22, decision (2)); without the
#              export its own C calls stop the replay
#   self       the command builds itself from this checkout
#              (`MACOSX_DEPLOYMENT_TARGET=12.0`, as the archive's is linked)
#              and the result is the archive's `grasm` byte for byte -- the
#              cross build on the Mac and the build on this host, one answer.
#              On Linux the C library it links against is this machine's,
#              so BUILD-INFO's SHA-256 of each sysroot file must be this
#              machine's too. On macOS the SDK is this machine's: when its
#              version is not the one the archive was linked against, the
#              difference is printed and not held against it
#   spawn      `scripts/spawntest.sh` with this command (SPAWN_GRASM): a
#              child started with no fork handler run in it, a thread's
#              first `getaddrinfo` beside 1,000 runs of `sh -c "exit 3"`, a
#              script without `#!` run by `/bin/sh`, and which descriptors a
#              child inherits (docs/self-hosting.md §6.35)
#   subset     every tenth corpus program with a `main` that links no system
#              library, by the Rust command here (GRASM=) and by this one:
#              `run` (the Rust panic trace stripped, [E-PANIC-TRACE]) and
#              `build --native`'s binary, stdout, stderr and exit status
#   controls   the command built here from a copy of the checkout with one
#              fault planted, each of which one check above must catch:
#                iofailed-suffix  `std`'s " (os error N)" added to an
#                            IoFailed under `run` -> IoFailed
#                errno-form  `strerror_r`'s answer read in the other host's
#                            form -> IoFailed (the missing file's words);
#                            on Linux only, the one host whose loader reads it
#                stat-mode   `st_mode` read at the wrong offset -> IoFailed
#                            (`build --native` finds no runtime)
#                own-exe     the command's own path not found -> IoFailed
#                            (`build --native` finds no runtime)
#                no-export   `unjournaled_host` not exported -> replay
#              HOSTCHECK_CONTROLS=0 leaves them out (each builds the
#              command again).
#
# Exits 77 when the archive is not for this machine. Every count is
# asserted, so nothing passes by checking nothing.
set -uo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD
[ $# -eq 1 ] || { echo "usage: $0 ARCHIVE.tar.gz"; exit 2; }
A="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
REF=${GRASM:-${CARGO_TARGET_DIR:-./target}/release/grasm}
case "$REF" in /*) ;; *) REF="$ROOT/$REF" ;; esac
. scripts/lib/corpus.sh
. scripts/lib/trace.sh
WORK=$(mktemp -d "${TMPDIR:-/tmp}/hostcheck.XXXXXX")
trap 'rm -rf "$WORK"' EXIT
FAILED=()
n=$(basename "$A" .tar.gz)
n=${n#grasm-}

# ----- verify
vout=$(bash scripts/verify_release.sh "$A" 2>&1)
vcode=$?
echo "$vout" | sed 's/^/  verify: /'
if echo "$vout" | grep -c '^skip ' >/dev/null; then
    echo "hostcheck $n: not this machine, not run"
    exit 77
fi
[ "$vcode" = 0 ] && echo "$vout" | grep -c '^ok ' >/dev/null || FAILED+=("verify_release.sh: $(echo "$vout" | grep -m1 FAIL)")

mkdir -p "$WORK/unpacked"
tar -xzf "$A" -C "$WORK/unpacked"
G=$(ls -d "$WORK"/unpacked/*/grasm)
GD=$(dirname "$G")
grep -q '^builder: stage 2' "$GD/BUILD-INFO" || { echo "hostcheck $n: BUILD-INFO does not say stage 2 built it"; exit 1; }
LINUX=no
[ "$(uname -s)" = Linux ] && LINUX=yes

# ----- the checks, each a function of the command it checks, true when it
# holds; what went wrong in $WHY.
WHY=""
iofailed_ok() { # grasm
    local g=$1 d="$WORK/io.$RANDOM" out
    mkdir -p "$d"
    printf 'fn main() {\n    match read_file("/") {\n        Ok(_) -> print("read a directory")\n        Err(e) -> print("{e}")\n    }\n}\n' >"$d/io.gr"
    # One text from every engine ([L-LIB-IO]: the system's description and
    # nothing else, the owner's decision of 2026-12-01).
    out=$(cd "$d" && "$g" run io.gr 2>&1)
    if [ "$out" != "IoFailed(Is a directory)" ]; then
        WHY="grasm run: $out"
        return 1
    fi
    if ! out=$(cd "$d" && "$g" build io.gr -o iob 2>&1); then
        WHY="grasm build: $out"
        return 1
    fi
    out=$(cd "$d" && ./iob 2>&1)
    if [ "$out" != "IoFailed(Is a directory)" ]; then
        WHY="the bundle: $out"
        return 1
    fi
    if ! out=$(cd "$d" && "$g" build io.gr --native -o io 2>&1); then
        WHY="grasm build --native: $out"
        return 1
    fi
    out=$(cd "$d" && ./io 2>&1)
    if [ "$out" != "IoFailed(Is a directory)" ]; then
        WHY="the native binary: $out"
        return 1
    fi
    # The command's own words for a source it cannot read are the Rust
    # command's, the system's message and its number, read through the
    # host's `strerror_r` (`host.errno_text`).
    out=$(cd "$d" && "$g" check missing.gr 2>&1)
    if [ "$out" != 'error: cannot read `missing.gr`: No such file or directory (os error 2)' ]; then
        WHY="grasm check of a missing file: $out"
        return 1
    fi
}
replay_ok() { # grasm
    local g=$1 d="$WORK/replay.$RANDOM" out
    mkdir -p "$d"
    printf 'fn main() {\n    match read_file("data.txt") {\n        Ok(t) -> print("read: {t.trim()}")\n        Err(e) -> print("{e}")\n    }\n}\n' >"$d/r.gr"
    echo recorded >"$d/data.txt"
    out=$(cd "$d" && GRASM_RECORD=r.jrnl "$g" run r.gr 2>&1)
    if [ "$out" != "read: recorded" ]; then
        WHY="recording: $out"
        return 1
    fi
    echo changed >"$d/data.txt"
    out=$(cd "$d" && GRASM_REPLAY=r.jrnl "$g" run r.gr 2>&1)
    if [ "$out" != "read: recorded" ]; then
        WHY="replaying: $(echo "$out" | head -2 | tr '\n' ' ')"
        return 1
    fi
}

io=0
if iofailed_ok "$G"; then io=4; else FAILED+=("IoFailed: $WHY"); fi
replay="not the same"
if replay_ok "$G"; then replay="the same"; else FAILED+=("replay: $WHY"); fi
if [ "$LINUX" = yes ]; then
    readelf --dyn-syms -W "$G" | grep -cw unjournaled_host >/dev/null && exported=yes || exported=no
else
    nm -gU "$G" 2>/dev/null | grep -cw _unjournaled_host >/dev/null && exported=yes || exported=no
fi
[ "$exported" = yes ] || FAILED+=("the command does not export unjournaled_host")

# ----- self
self="not built"
if [ "$LINUX" = yes ]; then
    # An `if`, not a `case` inside `$( )`: bash 3.2, the macOS runners',
    # does not parse a `case` pattern's bare `)` there.
    if [ "$(uname -m)" = x86_64 ]; then ma=x86_64-linux-gnu; else ma=aarch64-linux-gnu; fi
    for f in libc.so.6 libm.so.6; do
        want=$(sed -n "s/^sysroot $f: //p" "$GD/BUILD-INFO")
        have=$(sha256sum "/lib/$ma/$f" 2>/dev/null | cut -d' ' -f1)
        [ -n "$want" ] && [ "$want" = "$have" ] || FAILED+=("the archive was linked against another $f than this machine's (BUILD-INFO ${want:-none}, here ${have:-none})")
    done
fi
# On macOS, the SDK: when the one here (GRASM_SDK, else SDKROOT, else
# xcrun's) is the one
# BUILD-INFO names by digest -- CI carries the release's to every macOS job
# (docs/self-hosting.md §6.33, decision (R9)) -- the self-build must be the
# archive's bytes; when it is another, the difference is printed.
SAME_SDK=no
if [ "$LINUX" = no ]; then
    . scripts/lib/sdk.sh
    sdk_here=$(sdk_default)
    sdk_want=$(sed -n 's/^macos sdk: .*sha256 //p' "$GD/BUILD-INFO")
    if [ -n "$sdk_want" ] && [ "$(sdk_digest "$sdk_here" 2>/dev/null)" = "$sdk_want" ]; then
        SAME_SDK=yes
    fi
fi
# Written as `grasm`, as the archive's is: the code signature names the
# file it was written as.
mkdir -p "$WORK/self"
SELF="$WORK/self/grasm"
# The SDK reaches the self-build alone: the subset's Rust command links
# with `cc`, which needs the whole SDK (scripts/lib/sdk.sh).
if (if [ "$SAME_SDK" = yes ]; then export SDKROOT=$sdk_here; fi
    MACOSX_DEPLOYMENT_TARGET=12.0 "$G" build compiler/grasm/src/main.gr --native --no-incremental -o "$SELF" >"$WORK/self.log" 2>&1); then
    if cmp -s "$SELF" "$G"; then
        self="the archive's bytes"
        [ "$SAME_SDK" = yes ] && self="the archive's bytes, against its SDK"
    elif [ "$SAME_SDK" = yes ]; then
        self="different"
        FAILED+=("self: built here against the archive's own SDK, not the archive's bytes ($(cmp "$SELF" "$G" | head -1))")
    elif [ "$LINUX" = no ]; then
        sdk_a=$(otool -l "$G" | awk '/LC_BUILD_VERSION/ { f = 1 } f && $1 == "sdk" { print $2; exit }')
        sdk_s=$(otool -l "$SELF" | awk '/LC_BUILD_VERSION/ { f = 1 } f && $1 == "sdk" { print $2; exit }')
        if [ "$sdk_a" = "$sdk_s" ]; then
            self="different"
            FAILED+=("self: built here against the same SDK ($sdk_s), not the archive's bytes ($(cmp "$SELF" "$G" | head -1))")
        else
            self="different, as the SDKs are ($sdk_a for the archive, $sdk_s here): $(cmp -l "$SELF" "$G" 2>/dev/null | wc -l | tr -d ' ') bytes differ"
        fi
    else
        self="different"
        FAILED+=("self: not the archive's bytes ($(cmp "$SELF" "$G" | head -1))")
    fi
else
    FAILED+=("self: the command does not build itself: $(tail -2 "$WORK/self.log" | tr '\n' ' ')")
fi

# ----- spawn
spawn="wrong"
SPAWN_GRASM="$G" scripts/spawntest.sh >"$WORK/spawn.log" 2>&1
scode=$?
sed 's/^/  spawn: /' "$WORK/spawn.log" | tail -8
if [ "$scode" = 0 ] && grep -c '^spawntest ' "$WORK/spawn.log" >/dev/null; then
    spawn="right"
else
    FAILED+=("spawn: scripts/spawntest.sh exit $scode: $(grep -m1 -A3 '^FAILED' "$WORK/spawn.log" | tr '\n' ' ')")
fi

# ----- subset
sub_n=0; sub_run=0; sub_nat=0; sub_want=0
if [ -x "$REF" ] && "$REF" --version >/dev/null 2>&1; then
    k=0
    for src in $(corpus_programs); do
        grep -q '^fn main' "$src" || continue
        GRASM=$REF corpus_external "$src" && continue
        k=$((k + 1))
        [ $((k % 10)) -eq 1 ] || continue
        sub_want=$((sub_want + 1))
        d="$WORK/sub/$k"
        mkdir -p "$d"
        $RUN_LIMIT "$REF" run "$src" >"$d/r.out" 2>"$d/r.err" </dev/null
        rc=$?
        $RUN_LIMIT "$G" run "$src" >"$d/g.out" 2>"$d/g.err" </dev/null
        gc=$?
        sub_n=$((sub_n + 1))
        if [ "$rc" = "$gc" ] && cmp -s "$d/r.out" "$d/g.out" && [ "$(strip_trace "$(cat "$d/r.err")")" == "$(cat "$d/g.err")" ]; then
            sub_run=$((sub_run + 1))
        else
            FAILED+=("subset run $src: exit $rc and $gc, $(diff <(strip_trace "$(cat "$d/r.err")"; cat "$d/r.out") <(cat "$d/g.err" "$d/g.out") | head -3 | tr '\n' ' ')")
        fi
        # The Rust command links with `cc` here (on macOS it would want a
        # `grasm-link` beside it); the program is the same. A program both
        # refuse -- a conformance negative -- is refused alike: the same exit
        # status and the same words.
        GRASM_LINKER=cc "$REF" build "$src" --native --no-incremental -o "$d/r.bin" >"$d/rb.log" 2>&1
        rbc=$?
        "$G" build "$src" --native -o "$d/g.bin" >"$d/gb.log" 2>&1
        gbc=$?
        if [ "$rbc" != 0 ] || [ "$gbc" != 0 ]; then
            if [ "$rbc" = "$gbc" ] && cmp -s "$d/rb.log" "$d/gb.log"; then
                sub_nat=$((sub_nat + 1))
            else
                FAILED+=("subset native $src: built with exit $rbc (Rust) and $gbc: $(tail -1 "$d/rb.log") / $(tail -1 "$d/gb.log")")
            fi
        else
            $RUN_LIMIT "$d/r.bin" >"$d/rn.out" 2>"$d/rn.err" </dev/null
            rc=$?
            $RUN_LIMIT "$d/g.bin" >"$d/gn.out" 2>"$d/gn.err" </dev/null
            gc=$?
            if [ "$rc" = "$gc" ] && cmp -s "$d/rn.out" "$d/gn.out" && cmp -s "$d/rn.err" "$d/gn.err"; then
                sub_nat=$((sub_nat + 1))
            else
                FAILED+=("subset native $src: exit $rc and $gc")
            fi
        fi
        rm -rf "$d"
    done
    [ "$sub_want" -ge 60 ] || FAILED+=("subset: $sub_want programs chosen, fewer than 60")
else
    FAILED+=("subset: no Rust command at $REF to compare with (GRASM=)")
fi

# ----- controls
ctl_n=0; ctl_caught=0
control() { # name file old new check
    local name=$1 file=$2 old=$3 new=$4 check=$5 src="$WORK/ctl/$1"
    ctl_n=$((ctl_n + 1))
    mkdir -p "$src/tools" "$src/bin"
    cp -R compiler "$src/"
    cp -R tools/tirinterp tools/gfmt "$src/tools/"
    ln -s "$ROOT/packages" "$src/packages"
    if ! python3 scripts/s3_mutate.py "$src/$file" "$old" "$new" >/dev/null; then
        FAILED+=("control $name: the mutation does not apply")
        return
    fi
    MACOSX_DEPLOYMENT_TARGET=12.0 "$G" build "$src/compiler/grasm/src/main.gr" --native --no-incremental -o "$src/bin/grasm" >"$src/build.log" 2>&1
    local rc=$?
    if [ "$rc" != 0 ] || [ ! -x "$src/bin/grasm" ]; then
        # The exit status and the output, whatever they are: an empty log
        # with a status past 128 is a signal (on 2026-11-30 the x86-64
        # command's build of this copy, under Rosetta and at 17 GB of
        # swap, ended so, and built when run again).
        FAILED+=("control $name: the planted command does not build (exit $rc$( [ "$rc" -gt 128 ] && echo ", signal $((rc - 128))")): $(tail -3 "$src/build.log" | tr '\n' ' ')")
        return
    fi
    cp "$GD/rt.o" "$src/bin/rt.o"
    if "$check" "$src/bin/grasm"; then
        FAILED+=("control $name: not caught by $check")
    else
        ctl_caught=$((ctl_caught + 1))
        echo "  control $name: caught by $check ($WHY)" | head -c 300
        echo
    fi
    rm -rf "$src"
}
if [ "${HOSTCHECK_CONTROLS:-1}" != 0 ]; then
    # `std`'s suffix back on an IoFailed under `grasm run` and the bundle.
    control iofailed-suffix tools/tirinterp/src/builtins.gr \
        '[VStr(msg)]' '[VStr(msg + " (os error 21)")]' iofailed_ok
    # On Linux alone: since the interpreter stopped asking for error numbers
    # (§6.34), `strerror_r` is read only by the loader's words on Linux --
    # on macOS they come from a table -- so on macOS the planted form is in
    # code nothing runs.
    if [ "$LINUX" = yes ]; then
        control errno-form compiler/host/src/main.gr \
            $'    if h.linux {\n        if r == 0 {' $'    if not h.linux {\n        if r == 0 {' iofailed_ok
    fi
    control stat-mode compiler/grasm/src/build.gr \
        '    let at = host.st_mode_offset(host.host())' '    let at = host.st_mode_offset(host.host()) + 2' iofailed_ok
    control own-exe compiler/grasm/src/bundle.gr \
        $'    if not h.known {\n        return ""\n    }\n    if h.linux {\n        let buf = bytes_filled(4096, 0)' \
        $'    if h.known {\n        return ""\n    }\n    if h.linux {\n        let buf = bytes_filled(4096, 0)' iofailed_ok
    control no-export compiler/grasm/src/main.gr \
        'export fn unjournaled_host() -> i64 {' 'fn unjournaled_host() -> i64 {' replay_ok
fi

echo
echo "hostcheck $n (on $(uname -s) $(uname -m)$( [ "$(uname -s)" = Darwin ] && file "$G" | grep -c x86_64 >/dev/null && [ "$(uname -m)" = arm64 ] && echo ", under Rosetta")): IoFailed lines: $io of 4   replay: $replay   exports unjournaled_host: $exported   self-build: $self   spawn: $spawn   subset: $sub_n of $sub_want programs, run the same: $sub_run, native the same: $sub_nat (against $("$REF" --version 2>/dev/null || echo 'no Rust command'))   controls: $ctl_n   caught: $ctl_caught"
if [ ${#FAILED[@]} -gt 0 ]; then
    echo
    echo "FAILED:"
    printf '  %s\n' "${FAILED[@]}" | head -60
    exit 1
fi
CTL_WANT=4
[ "$LINUX" = yes ] && CTL_WANT=5
if [ "${HOSTCHECK_CONTROLS:-1}" != 0 ] && { [ "$ctl_n" -ne "$CTL_WANT" ] || [ "$ctl_caught" -ne "$CTL_WANT" ]; }; then
    echo "expected $CTL_WANT controls caught, ran $ctl_n and caught $ctl_caught"
    exit 1
fi
[ "$sub_n" = "$sub_want" ] && [ "$sub_run" = "$sub_n" ] && [ "$sub_nat" = "$sub_n" ] || exit 1
exit 0
