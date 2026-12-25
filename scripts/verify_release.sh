#!/usr/bin/env bash
# Checks release archives the way someone who downloads one meets them.
#
#   scripts/verify_release.sh ARCHIVE.tar.gz...    archives on disk
#   scripts/verify_release.sh --tag vX.Y.Z [-R owner/repo]
#                                                  the published release
#
# Each archive is unpacked into an empty directory outside the source tree --
# so nothing from a checkout or `target/` can stand in for a missing file --
# and must: run a program with `grasm run`, build it with `--native`, and run
# the binary that built. Which runtime it must hold is what its BUILD-INFO
# says built it: the Rust command's archive `libgrasm_rt_abi.a` and no
# `rt.o`; a stage-2 archive (`builder: stage 2 ...`, docs/self-hosting.md
# §6.32) the Grasm runtime's `rt.o` and no `libgrasm_rt_abi.a` -- so neither
# kind passes for the other by carrying a stray file. On Linux the binary
# it builds must name its loader and need only libc and libm, and the
# newest glibc version it requires is printed. With --tag, the assets are
# downloaded with `gh`
# first and every archive is checked against the release's SHA256SUMS, which
# must list it. This is the check v1.0.0 never had.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
. "$ROOT/scripts/lib/minos.sh"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

archives=()
if [ "${1:-}" = --tag ]; then
    TAG=$2; shift 2
    REPO_ARGS=()
    if [ "${1:-}" = -R ]; then REPO_ARGS=(-R "$2"); fi
    mkdir -p "$WORK/download"
    gh release download "$TAG" "${REPO_ARGS[@]}" -D "$WORK/download" -p '*.tar.gz' -p SHA256SUMS
    [ -f "$WORK/download/SHA256SUMS" ] || { echo "$TAG has no SHA256SUMS"; exit 1; }
    for a in "$WORK/download"/*.tar.gz; do
        [ -e "$a" ] || { echo "$TAG has no .tar.gz archives"; exit 1; }
        n=$(basename "$a")
        grep -q " $n\$" "$WORK/download/SHA256SUMS" || { echo "SHA256SUMS does not list $n"; exit 1; }
        archives+=("$a")
    done
    (cd "$WORK/download" && shasum -a 256 -c SHA256SUMS)
else
    for a in "$@"; do archives+=("$(cd "$(dirname "$a")" && pwd)/$(basename "$a")"); done
fi
[ ${#archives[@]} -gt 0 ] || { echo "usage: $0 ARCHIVE.tar.gz... | --tag vX.Y.Z [-R owner/repo]"; exit 1; }

fail=0
for a in "${archives[@]}"; do
    n=$(basename "$a" .tar.gz)
    case "$n" in
        *macos-arm64) [ "$(uname -s)-$(uname -m)" = Darwin-arm64 ] || { echo "skip $n: not this machine"; continue; } ;;
        # An arm64 Mac runs it under Rosetta, when Rosetta is installed.
        *macos-x86_64) [ "$(uname -s)" = Darwin ] && arch -x86_64 /usr/bin/true 2>/dev/null \
                           || { echo "skip $n: not this machine"; continue; } ;;
        *linux-x86_64) [ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || { echo "skip $n: not this machine"; continue; } ;;
        *linux-arm64) [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] || { echo "skip $n: not this machine"; continue; } ;;
    esac
    d="$WORK/$n"
    mkdir -p "$d/unpacked" "$d/project"
    # Read by this machine's own gzip and tar, as a user reads it: the
    # stage-2 archives are written by Grasm's `tools/pack`, not by either
    # (docs/self-hosting.md §6.33, decision (R2)).
    if ! gzip -t "$a" 2>"$d/gzip.err"; then
        echo "FAIL $n: gzip -t: $(head -1 "$d/gzip.err")"; fail=1; continue
    fi
    if ! tar -xzf "$a" -C "$d/unpacked" 2>"$d/tar.err"; then
        echo "FAIL $n: tar -xzf: $(head -1 "$d/tar.err")"; fail=1; continue
    fi
    readers="read by $(gzip --version 2>&1 | head -1) and $(tar --version 2>&1 | head -1)"
    g=$(ls -d "$d/unpacked"/*/grasm)
    gd=$(dirname "$g")
    [ -f "$gd/BUILD-INFO" ] || { echo "FAIL $n: the archive has no BUILD-INFO"; fail=1; continue; }
    if grep -q '^builder: stage 2' "$gd/BUILD-INFO"; then
        kind="stage 2"
        need=(grasm rt.o)
        absent=libgrasm_rt_abi.a
    elif grep -q '^rustc: ' "$gd/BUILD-INFO"; then
        kind="rustc"
        need=(grasm libgrasm_rt_abi.a)
        absent=rt.o
    else
        echo "FAIL $n: BUILD-INFO names neither a rustc nor stage 2 as the builder"; fail=1; continue
    fi
    case "$n" in *macos-arm64) need+=(grasm-link) ;; esac
    for f in "${need[@]}"; do
        [ -f "$gd/$f" ] || { echo "FAIL $n: the archive ($kind) has no $f"; fail=1; continue 2; }
    done
    if [ -e "$gd/$absent" ]; then
        echo "FAIL $n: the archive ($kind) holds $absent, which only the other kind holds"; fail=1; continue
    fi
    # No file of it asks for a newer macOS than `grasm` does: on the Macs
    # between the two `grasm run` would work and `build --native` not.
    case "$n" in
    *macos-*)
        if ! minos_check "$gd" >"$d/minos.log" 2>&1; then
            echo "FAIL $n: $(grep '^error: ' "$d/minos.log" | head -1)"; fail=1; continue
        fi
        sed "s/^/$n: /" "$d/minos.log"
        ;;
    esac
    cd "$d/project"
    printf 'fn main() {\n    let xs = [3, 1, 2]\n    print("release ok {xs.len()}")\n}\n' > check.gr
    # Nothing from the environment may point back at a build tree.
    if ! out=$(env -u GRASM_RUNTIME "$g" run check.gr 2>&1) || [ "$out" != "release ok 3" ]; then
        echo "FAIL $n: grasm run: $out"; fail=1; cd "$ROOT"; continue
    fi
    if ! out=$(env -u GRASM_RUNTIME "$g" build check.gr --native -o check 2>&1); then
        echo "FAIL $n: grasm build --native: $out"; fail=1; cd "$ROOT"; continue
    fi
    if ! out=$(./check 2>&1) || [ "$out" != "release ok 3" ]; then
        echo "FAIL $n: the native binary: $out"; fail=1; cd "$ROOT"; continue
    fi
    # On macOS the binary and the archive's own linker carry an LC_UUID:
    # arm64 macOS 26.7 starts no program without one (docs/self-hosting.md
    # §6.28), and 1.1.1 shipped no macOS archive for want of it.
    case "$n" in
    *macos-*)
        for f in check "$(dirname "$g")/grasm-link" "$g"; do
            [ -f "$f" ] || continue
            if ! otool -l "$f" | grep -cF 'cmd LC_UUID' >/dev/null; then
                echo "FAIL $n: $(basename "$f") has no LC_UUID load command"; fail=1; cd "$ROOT"; continue 2
            fi
        done
        ;;
    esac
    # On Linux the binary asks for its loader and for libc and libm alone,
    # and says the newest glibc it needs (docs/self-hosting.md §6.32).
    extra=""
    case "$n" in
    *linux-*)
        interp=$(readelf -l check | sed -n 's/.*Requesting program interpreter: \(.*\)]/\1/p')
        needed=$(readelf -d check | sed -n 's/.*(NEEDED).*\[\(.*\)\]/\1/p' | sort | tr '\n' ' ')
        case "$interp" in
        /lib64/ld-linux-x86-64.so.2 | /lib/ld-linux-aarch64.so.1) ;;
        *) echo "FAIL $n: the native binary's loader is \"$interp\""; fail=1; cd "$ROOT"; continue ;;
        esac
        if [ "$kind" = "stage 2" ] && [ "$needed" != "libc.so.6 libm.so.6 " ]; then
            echo "FAIL $n: the native binary needs $needed, not libc.so.6 and libm.so.6"; fail=1; cd "$ROOT"; continue
        fi
        newest=$(readelf -V -W check | grep -oE 'Name: GLIBC_[0-9.]+' | sed 's/Name: GLIBC_//' | sort -t. -k1,1n -k2,2n | tail -1)
        newest_g=$(readelf -V -W "$g" | grep -oE 'Name: GLIBC_[0-9.]+' | sed 's/Name: GLIBC_//' | sort -t. -k1,1n -k2,2n | tail -1)
        extra=", glibc $newest_g or later for grasm, $newest for the binary it built"
        ;;
    esac
    # On arm64 macOS the archive's own linker made it, not cc: ld names
    # itself in LC_BUILD_VERSION and grasm-link names no tool.
    case "$n" in
    *macos-arm64)
        tools=$(otool -l check | awk '/cmd LC_BUILD_VERSION/ { f = 1 } f && /ntools/ { print $2; exit }')
        if [ "$tools" != 0 ]; then
            echo "FAIL $n: the native binary was not linked by grasm-link (LC_BUILD_VERSION names $tools tool(s))"; fail=1; cd "$ROOT"; continue
        fi
        ;;
    esac
    echo "ok $n: run, build --native and the native binary all work from the archive alone ($kind; $(grep '^commit' "$gd/BUILD-INFO")$extra; $readers)"
    cd "$ROOT"
done
exit $fail
