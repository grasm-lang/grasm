#!/usr/bin/env bash
# One release archive built by stage 2 (docs/self-hosting.md §6.32, §6.33):
# the Grasm compiler built by itself, for one of the four hosts, with
# nothing of Rust in it, written so that two builds in two directories, or
# on two machines, are the same bytes.
#
#   scripts/stage2_package.sh STAGE2 TRIPLE OUT
#
# STAGE2 is a directory holding a `grasm` command and, beside it, the
# runtime object `rt.o` for that command's own host: `scripts/stage2_build.sh`'s
# `d2`, or -- for `scripts/ddc.sh` -- a command built by another compiler.
# TRIPLE is one of aarch64-apple-darwin, x86_64-apple-darwin,
# aarch64-unknown-linux-gnu, x86_64-unknown-linux-gnu; OUT the directory
# `grasm-<platform>.tar.gz` is written to. Run from this checkout on macOS
# (an x86-64 command runs under Rosetta on an arm64 Mac). Each binary in the
# archive is built by STAGE2's command:
#
#   rt.o        `grasm build compiler/rt/src/main.gr --native`, with
#               `--target TRIPLE` when TRIPLE is not the command's host (for
#               Linux the runtime with `os/linux.gr`, which the command reads
#               in memory)
#   grasm       for the command's own host, `grasm build
#               compiler/grasm/src/main.gr --native` by a copy of the command
#               with the archive's `rt.o` beside it, so that the archive's
#               `grasm` is linked with the archive's runtime by construction;
#               for another host, its object (`--target TRIPLE`) linked by the
#               host's `grasm-link` with the line the command's own link would
#               give it -- `-interpose rt.o`, `-dead_strip`, an
#               `-exported_symbol` for each `export fn` (each global the
#               object defines but `main`), `-strip`, and for Linux `-sysroot`.
#               The two ways give the same bytes (tried, §6.33), and
#               `scripts/hostcheck.sh` holds the cross-built command to its own
#               build on its host
#   grasm-link  arm64 macOS only (decision (9) of §6.31): `compiler/link`, the
#               same two ways
#
# with README.md, LICENSE, NOTICE, the language pack and BUILD-INFO: the
# commit, whether the tree had uncommitted changes, the target, the builder
# (stage 2, and the building command's SHA-256), stage 0 as STAGE2/STAGE0
# records it, and what the binaries were linked against -- for macOS the
# minimum (12.0, MACOSX_DEPLOYMENT_TARGET, decision (P6)), the SDK's version
# and the digest of the SDK files the link reads (`scripts/lib/sdk.sh`;
# GRASM_SDK chooses the SDK, else SDKROOT, else xcrun's; it is given to
# the Grasm links here as SDKROOT, and nothing else runs here), for Linux the SHA-256 of each
# sysroot file (GRASM_A64_ROOT or GRASM_X64_ROOT). The archive is written by
# `tools/pack` (`scripts/lib/pack.sh`): sorted names, fixed modes and owner,
# every time the commit's.
#
# Where the archive runs here -- arm64 macOS, and x86-64 macOS under Rosetta
# -- it ends with `scripts/verify_release.sh` on it, unless
# PACKAGE_NO_VERIFY=1.
set -uo pipefail
cd "$(dirname "$0")/.."
. scripts/lib/sdk.sh
. scripts/lib/pack.sh
[ $# -eq 3 ] || { echo "usage: $0 STAGE2 TRIPLE OUT"; exit 2; }
S2=$(cd "$1" && pwd -P) || exit 1
TRIPLE=$2
mkdir -p "$3" || exit 1
OUT=$(cd "$3" && pwd -P)
[ -x "$S2/grasm" ] && [ -f "$S2/rt.o" ] || { echo "error: $S2 holds no grasm and rt.o"; exit 1; }
[ "$(uname -s)" = Darwin ] || { echo "error: the archives are built on macOS"; exit 1; }
ROOT=""
case "$TRIPLE" in
aarch64-apple-darwin) NAME=macos-arm64 ;;
x86_64-apple-darwin) NAME=macos-x86_64 ;;
aarch64-unknown-linux-gnu) NAME=linux-arm64; ROOT=${GRASM_A64_ROOT:-} ;;
x86_64-unknown-linux-gnu) NAME=linux-x86_64; ROOT=${GRASM_X64_ROOT:-} ;;
*) echo "error: no archive for $TRIPLE"; exit 2 ;;
esac
case "$TRIPLE" in
*-linux-gnu) [ -n "$ROOT" ] && [ -d "$ROOT" ] || { echo "error: $TRIPLE needs its sysroot (GRASM_A64_ROOT or GRASM_X64_ROOT)"; exit 1; } ;;
esac
G="$S2/grasm"
# The command's host, and how it runs here: an x86-64 command on an arm64
# Mac runs under Rosetta.
case "$(lipo -archs "$G" 2>/dev/null)" in
arm64) HOST=aarch64-apple-darwin; RUN="" ;;
x86_64)
    HOST=x86_64-apple-darwin
    RUN=""
    [ "$(uname -m)" = arm64 ] && RUN="arch -x86_64"
    ;;
*) echo "error: $G is not a macOS command for arm64 or x86-64"; exit 1 ;;
esac
COMMIT=$(pack_commit)
EPOCH=$(pack_epoch)
[ -n "$COMMIT" ] && [ -n "$EPOCH" ] || { echo "error: no commit or time to build from (no repository, and GRASM_COMMIT or SOURCE_DATE_EPOCH unset)"; exit 1; }
DIRTY=$(pack_dirty)
[ -f dist/grasm-language-pack.md ] || { echo "error: dist/grasm-language-pack.md is missing"; exit 1; }
export MACOSX_DEPLOYMENT_TARGET=12.0
SDK=$(sdk_default)
[ -n "$SDK" ] && [ -f "$SDK/SDKSettings.json" ] || { echo "error: no macOS SDK (GRASM_SDK, SDKROOT, or xcrun's)"; exit 1; }
SDK_DIGEST=$(sdk_digest "$SDK") || { echo "error: $SDK lacks a file the link reads"; exit 1; }
export SDKROOT=$SDK
W="$OUT/work-$NAME"
DIR="$OUT/grasm-$NAME"
rm -rf "$W" "$DIR" "$OUT/grasm-$NAME.tar.gz"
mkdir -p "$W/self" "$DIR"
run() {
    local what=$1 t=$SECONDS
    shift
    if ! "$@" >"$W/$what.log" 2>&1; then
        echo "error: $what failed: $*"
        sed 's/^/  /' "$W/$what.log" | head -20
        exit 1
    fi
    echo "$what: $((SECONDS - t)) s"
}
# shellcheck disable=SC2086
g() { $RUN "$G" "$@"; }

# The host's linker, and the packer, by the command with its own runtime.
run host-link g build compiler/link/src/main.gr --native --no-incremental -o "$W/grasm-link"
run pack g build tools/pack/src/main.gr --native --no-incremental -o "$W/pack"

# The runtime, then a copy of the command with it beside, for the host.
if [ "$TRIPLE" = "$HOST" ]; then
    run rt g build compiler/rt/src/main.gr --native -o "$DIR/rt.o"
    cp "$G" "$W/self/grasm" && cp "$DIR/rt.o" "$W/self/rt.o" || exit 1
else
    run rt g build compiler/rt/src/main.gr --native --target "$TRIPLE" -o "$DIR/rt.o"
fi

# exe NAME SOURCE: the archive's executable NAME, for TRIPLE.
exe() {
    local name=$1 src=$2 exports=() sym
    if [ "$TRIPLE" = "$HOST" ]; then
        # shellcheck disable=SC2086
        run "$name" $RUN "$W/self/grasm" build "$src" --native --no-incremental -o "$DIR/$name"
        return
    fi
    run "$name.o" g build "$src" --native --target "$TRIPLE" -o "$W/$name.o"
    while read -r sym; do
        [ "$sym" = main ] || [ "$sym" = _main ] || exports+=(-exported_symbol "$sym")
    done < <(/usr/bin/nm -gUj "$W/$name.o" | LC_ALL=C sort)
    # shellcheck disable=SC2086
    case "$TRIPLE" in
    *-apple-darwin) run "$name.link" $RUN "$W/grasm-link" -interpose "$DIR/rt.o" "$W/$name.o" -dead_strip ${exports[@]+"${exports[@]}"} -strip -o "$DIR/$name" ;;
    *) run "$name.link" $RUN "$W/grasm-link" -sysroot "$ROOT" -interpose "$DIR/rt.o" "$W/$name.o" -dead_strip ${exports[@]+"${exports[@]}"} -strip -o "$DIR/$name" ;;
    esac
}
exe grasm compiler/grasm/src/main.gr
if [ "$TRIPLE" != "$HOST" ] && [ "$(/usr/bin/nm -gUj "$W/grasm.o" | grep -cx '_*unjournaled_host')" = 0 ]; then
    echo "error: the command's object does not export unjournaled_host (docs/self-hosting.md §6.22)"
    exit 1
fi
[ "$TRIPLE" = aarch64-apple-darwin ] && exe grasm-link compiler/link/src/main.gr

cp README.md LICENSE NOTICE dist/grasm-language-pack.md "$DIR/" || exit 1
{
    echo "commit: $COMMIT"
    echo "uncommitted changes: $DIRTY"
    echo "target: $TRIPLE"
    echo "builder: stage 2 (stage-2 grasm sha256 $(shasum -a 256 "$G" | cut -d' ' -f1))"
    if [ -f "$S2/STAGE0" ]; then
        grep -m1 '^stage 0: ' "$S2/STAGE0" || echo "stage 0: not recorded"
    else
        echo "stage 0: not recorded"
    fi
    case "$TRIPLE" in
    *-apple-darwin)
        echo "macos minimum: $MACOSX_DEPLOYMENT_TARGET"
        echo "macos sdk: $(sdk_version "$SDK"), the $(sdk_count "$SDK") files the link reads: sha256 $SDK_DIGEST"
        ;;
    *)
        for f in libc.so.6 libm.so.6 ld-linux-x86-64.so.2 ld-linux-aarch64.so.1; do
            p=$(find "$ROOT" -name "$f" -not -type d 2>/dev/null | LC_ALL=C sort | head -1)
            [ -n "$p" ] && echo "sysroot $f: $(shasum -a 256 "$p" | cut -d' ' -f1)"
        done
        ;;
    esac
    echo "version: grasm $(sed -n 's/^let VERSION = "\(.*\)"$/\1/p' compiler/grasm/src/main.gr)"
} >"$DIR/BUILD-INFO"
. scripts/lib/minos.sh
case "$TRIPLE" in *-apple-darwin) minos_check "$DIR" || exit 1 ;; esac
t=$SECONDS
pack_archive "$W/pack" "$RUN" "$OUT" "grasm-$NAME" "$EPOCH" || { echo "error: the archive was not written"; exit 1; }
echo "archive: $((SECONDS - t)) s"
ls -l "$OUT/grasm-$NAME.tar.gz"
[ "${PACKAGE_NO_VERIFY:-}" = 1 ] && exit 0
case "$NAME" in
macos-arm64 | macos-x86_64) bash scripts/verify_release.sh "$OUT/grasm-$NAME.tar.gz" ;;
*) echo "not verified here: $NAME runs on its own runner (scripts/hostcheck.sh)" ;;
esac
