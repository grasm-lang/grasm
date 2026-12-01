#!/usr/bin/env bash
# A stage-2 release, built twice in two directories, is the same bytes
# (docs/self-hosting.md §6.33, decisions (R1), (R2) and (R4)).
#
#   scripts/reproarchive.sh
#
# `scripts/package.sh` runs twice from source -- stage 0, stage 2 and the
# archives -- once from this checkout and once from a copy of its tracked
# files at a longer path, with another TMPDIR, another umask and later in
# time (the copy has no repository, so it is told the commit, whether the
# tree had uncommitted changes and the commit's time). Then:
#
#   stage 0     the Rust `grasm` the two built is the same bytes
#               (`scripts/stage0.sh`'s recipe, decision (R4))
#   stage 2     the stage-2 command is
#   archives    every archive, and SHA256SUMS, are (the arm64 and x86-64
#               macOS ones, and x86-64 Linux when GRASM_X64_ROOT is set; arm64
#               Linux when GRASM_A64_ROOT is)
#   paths       no member of any archive names either directory, the work
#               directory, $HOME or the login name
#
# and two controls, each of which must make it fail:
#   comp-dir    `s3` writing the process's directory into an object again, as
#               it did before (R1): a command built from that copy by the
#               first build's stage 2 builds the runtime in each directory,
#               and the two objects differ and name their directories
#   mtime       an archive's files written by `tools/pack` twice, a second
#               apart, with the time of the writing rather than the
#               commit's: the two archives differ (and with the commit's,
#               they do not)
#
# REPRO_CONTROLS=0 leaves the controls out.
set -uo pipefail
cd "$(dirname "$0")/.."
A=$(pwd -P)
. scripts/lib/pack.sh
WORK=$(mktemp -d "${TMPDIR:-/tmp}/reproarchive.XXXXXX")
WORK=$(cd "$WORK" && pwd -P)
trap 'rm -rf "$WORK"' EXIT
FAILED=()
COMMIT=$(pack_commit)
DIRTY=$(pack_dirty)
EPOCH=$(pack_epoch)
[ -n "$COMMIT" ] && [ -n "$EPOCH" ] || { echo "error: no commit here"; exit 1; }

# The second directory: this tree's tracked files, as they are now.
B="$WORK/the/second/directory/at/a/longer/path/grasm"
mkdir -p "$B"
git ls-files -z | tar --null -T - -cf - | tar -xf - -C "$B" || { echo "error: the copy"; exit 1; }
mkdir -p "$WORK/tmp-a" "$WORK/tmp-b"

t=$SECONDS
if ! (umask 022 && TMPDIR="$WORK/tmp-a" GRASM_PACKAGE_DIRTY=1 scripts/package.sh "$WORK/a") >"$WORK/a.log" 2>&1; then
    echo "error: the first build failed"
    tail -20 "$WORK/a.log"
    exit 1
fi
echo "the first build ($A): $((SECONDS - t)) s"
sleep 1
t=$SECONDS
if ! (cd "$B" && umask 027 && TMPDIR="$WORK/tmp-b" GRASM_COMMIT=$COMMIT GRASM_DIRTY=$DIRTY SOURCE_DATE_EPOCH=$EPOCH GRASM_PACKAGE_DIRTY=1 \
    scripts/package.sh "$WORK/b") >"$WORK/b.log" 2>&1; then
    echo "error: the second build failed"
    tail -20 "$WORK/b.log"
    exit 1
fi
echo "the second build ($B): $((SECONDS - t)) s"

same() { cmp -s "$1" "$2"; }
s0="different"
same "$WORK/a/stage0/grasm" "$WORK/b/stage0/grasm" && s0="the same" || FAILED+=("stage 0: $(python3 scripts/ddc_cmp.py "$WORK/a/stage0/grasm" "$WORK/b/stage0/grasm")")
s2="different"
same "$WORK/a/st/d2/grasm" "$WORK/b/st/d2/grasm" && s2="the same" || FAILED+=("stage 2: $(python3 scripts/ddc_cmp.py "$WORK/a/st/d2/grasm" "$WORK/b/st/d2/grasm")")
n=0
k=0
for a in "$WORK"/a/dist/grasm-*.tar.gz; do
    [ -f "$a" ] || continue
    name=$(basename "$a")
    n=$((n + 1))
    if same "$a" "$WORK/b/dist/$name"; then
        k=$((k + 1))
    else
        FAILED+=("$name: not the same bytes")
        for f in $(cd "$WORK/a/dist/${name%.tar.gz}" && ls); do
            same "$WORK/a/dist/${name%.tar.gz}/$f" "$WORK/b/dist/${name%.tar.gz}/$f" ||
                FAILED+=("  $f: $(python3 scripts/ddc_cmp.py "$WORK/a/dist/${name%.tar.gz}/$f" "$WORK/b/dist/${name%.tar.gz}/$f")")
        done
    fi
done
sums="different"
same "$WORK/a/dist/SHA256SUMS" "$WORK/b/dist/SHA256SUMS" && sums="the same" || FAILED+=("SHA256SUMS differ")
want=2
[ -n "${GRASM_X64_ROOT:-}" ] && want=$((want + 1))
[ -n "${GRASM_A64_ROOT:-}" ] && want=$((want + 1))
[ "$n" = "$want" ] || FAILED+=("$n archives built, not $want")

# Paths: every member of every archive, unpacked by the system's tar.
paths=0
mkdir -p "$WORK/unpacked"
user=$(id -un)
for a in "$WORK"/a/dist/grasm-*.tar.gz; do
    tar -xzf "$a" -C "$WORK/unpacked" || FAILED+=("$(basename "$a"): the system's tar does not unpack it")
done
for f in "$WORK"/unpacked/*/*; do
    for p in "$A" "$B" "$WORK" "$HOME" "/$user/"; do
        c=$(strings -a "$f" | grep -cF "$p")
        if [ "$c" != 0 ]; then
            paths=$((paths + c))
            FAILED+=("$(basename "$(dirname "$f")")/$(basename "$f") names $p ($c)")
        fi
    done
done

ctl_n=0
ctl_caught=0
if [ "${REPRO_CONTROLS:-1}" != 0 ]; then
    G="$WORK/a/st/d2/grasm"
    # comp-dir
    ctl_n=$((ctl_n + 1))
    p="$WORK/ctl-dir"
    mkdir -p "$p/src/tools" "$p/bin"
    cp -R compiler "$p/src/"
    cp -R tools/tirinterp tools/gfmt "$p/src/tools/"
    ln -s "$A/packages" "$p/src/packages"
    if ! python3 scripts/s3_mutate.py "$p/src/compiler/s3/src/main.gr" '    unit.comp_dir = "."' '    unit.comp_dir = env("PWD") ?? ""' >/dev/null; then
        FAILED+=("control comp-dir: the mutation does not apply")
    elif ! "$G" build "$p/src/compiler/grasm/src/main.gr" --native --no-incremental -o "$p/bin/grasm" >"$p/build.log" 2>&1; then
        FAILED+=("control comp-dir: the planted command does not build: $(tail -2 "$p/build.log" | tr '\n' ' ')")
    else
        cp "$WORK/a/st/d2/rt.o" "$p/bin/rt.o"
        (cd "$A" && "$p/bin/grasm" build compiler/rt/src/main.gr --native -o "$p/a.o") >/dev/null 2>&1
        (cd "$B" && "$p/bin/grasm" build compiler/rt/src/main.gr --native -o "$p/b.o") >/dev/null 2>&1
        named=$(strings -a "$p/a.o" | grep -cF "$A")
        if [ -f "$p/a.o" ] && [ -f "$p/b.o" ] && ! same "$p/a.o" "$p/b.o" && [ "$named" != 0 ]; then
            ctl_caught=$((ctl_caught + 1))
            echo "  control comp-dir: caught (the runtime from the two directories: $(python3 scripts/ddc_cmp.py "$p/a.o" "$p/b.o"); the first names its directory $named time(s))"
        else
            FAILED+=("control comp-dir: not caught")
        fi
    fi
    # mtime
    ctl_n=$((ctl_n + 1))
    m="$WORK/ctl-mtime"
    nm=grasm-macos-arm64
    for i in 1 2 3; do
        mkdir -p "$m/$i"
        cp -R "$WORK/a/dist/$nm" "$m/$i/"
    done
    P="$WORK/a/dist/work-macos-arm64/pack"
    pack_archive "$P" "" "$m/1" "$nm" "$EPOCH" >/dev/null && pack_archive "$P" "" "$m/2" "$nm" "$EPOCH" >/dev/null
    base=no
    same "$m/1/$nm.tar.gz" "$m/2/$nm.tar.gz" && same "$m/1/$nm.tar.gz" "$WORK/a/dist/$nm.tar.gz" && base=yes
    sleep 1
    pack_archive "$P" "" "$m/3" "$nm" "$(date +%s)" >/dev/null
    if [ "$base" = yes ] && [ -f "$m/3/$nm.tar.gz" ] && ! same "$m/1/$nm.tar.gz" "$m/3/$nm.tar.gz"; then
        ctl_caught=$((ctl_caught + 1))
        echo "  control mtime: caught (with the commit's time packed twice the same and the release's bytes; with the time of writing: $(python3 scripts/ddc_cmp.py "$m/1/$nm.tar.gz" "$m/3/$nm.tar.gz"))"
    else
        FAILED+=("control mtime: not caught (the commit's time twice the same: $base)")
    fi
fi

echo
echo "reproarchive: stage 0: $s0   stage 2: $s2   archives: $n   the same: $k   SHA256SUMS: $sums   paths found: $paths   controls: $ctl_n   caught: $ctl_caught"
if [ ${#FAILED[@]} -gt 0 ]; then
    echo
    echo "FAILED:"
    printf '  %s\n' "${FAILED[@]}" | head -40
    exit 1
fi
if [ "${REPRO_CONTROLS:-1}" != 0 ] && [ "$ctl_caught" != 2 ]; then
    echo "expected 2 controls caught, caught $ctl_caught"
    exit 1
fi
[ "$k" = "$n" ] && [ "$n" -ge 2 ] || exit 1
exit 0
