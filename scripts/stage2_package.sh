#!/usr/bin/env bash
# One release archive built by stage 2 (docs/self-hosting.md §6.31 part one,
# §6.32): the Grasm compiler built by itself, for one of the four hosts,
# with nothing of Rust in it.
#
#   scripts/stage2_package.sh STAGE2 TRIPLE OUT
#
# STAGE2 is the directory `scripts/stage2_build.sh` leaves the command's
# stage 2 in (its `grasm` and `rt.o`); TRIPLE one of aarch64-apple-darwin,
# x86_64-apple-darwin, aarch64-unknown-linux-gnu, x86_64-unknown-linux-gnu;
# OUT the directory the archive, `grasm-<platform>.tar.gz`, is written to.
# Run from this checkout on arm64 macOS, as stage 2 runs there. Each file
# the archive holds is built by stage 2's command:
#
#   rt.o        `grasm build compiler/rt/src/main.gr --native [--target T]`
#               (for Linux the runtime with `os/linux.gr`, which the command
#               reads in memory)
#   grasm       on arm64 macOS `grasm build compiler/grasm/src/main.gr
#               --native` with that `rt.o` beside the command; for another
#               host its object (`--target T`), linked by `grasm-link` with
#               the line the command's own link would give it -- `-interpose
#               rt.o`, `-dead_strip`, an `-exported_symbol` for each `export
#               fn` (read off the object: every global it defines but
#               `main`), `-strip`, and for Linux `-sysroot` -- so that the
#               command built on its own host builds itself to these bytes
#               (`scripts/hostcheck.sh`)
#   grasm-link  arm64 macOS only: `compiler/link`, built natively (decision
#               (9) of §6.31); it is also the linker of the other hosts'
#               commands here
#
# with README.md, LICENSE, NOTICE, the language pack when dist/ has it, and
# BUILD-INFO: the commit, the builder (`stage 2`, stage 0's rustc as
# `stage2_build.sh` recorded it in STAGE2/STAGE0, and the stage-2 command's
# SHA-256), the target, and for Linux the SHA-256 of each
# file of the C library it was linked against. macOS binaries are linked for
# macOS 12.0 and later (MACOSX_DEPLOYMENT_TARGET, the coordinator's decision
# (P6)); Linux ones against the sysroot GRASM_A64_ROOT or GRASM_X64_ROOT
# names, the target's runner's own glibc on CI (`scripts/elfci.sh sysroot`).
#
# Where the archive runs here -- arm64 macOS, and x86-64 macOS under
# Rosetta -- it ends with `scripts/verify_release.sh` on it.
set -uo pipefail
cd "$(dirname "$0")/.."
[ $# -eq 3 ] || { echo "usage: $0 STAGE2 TRIPLE OUT"; exit 2; }
S2=$(cd "$1" && pwd -P) || exit 1
TRIPLE=$2
mkdir -p "$3" || exit 1
OUT=$(cd "$3" && pwd -P)
[ -x "$S2/grasm" ] && [ -f "$S2/rt.o" ] || { echo "error: $S2 holds no stage-2 grasm and rt.o"; exit 1; }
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
export MACOSX_DEPLOYMENT_TARGET=12.0
G="$S2/grasm"
W="$OUT/work-$NAME"
DIR="$OUT/grasm-$NAME"
rm -rf "$W" "$DIR" "$OUT/grasm-$NAME.tar.gz"
mkdir -p "$W" "$DIR"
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

# The linker, built natively by stage 2: the arm64 archive's grasm-link,
# and every other host's linker here.
run grasm-link "$G" build compiler/link/src/main.gr --native --no-incremental -o "$W/grasm-link"
case "$TRIPLE" in
aarch64-apple-darwin)
    run rt "$G" build compiler/rt/src/main.gr --native -o "$DIR/rt.o"
    # The command finds the runtime beside itself: stage 2's, for the build.
    run grasm "$G" build compiler/grasm/src/main.gr --native --no-incremental -o "$DIR/grasm"
    cp "$W/grasm-link" "$DIR/grasm-link"
    ;;
*)
    run rt "$G" build compiler/rt/src/main.gr --native --target "$TRIPLE" -o "$DIR/rt.o"
    run grasm.o "$G" build compiler/grasm/src/main.gr --native --target "$TRIPLE" -o "$W/grasm.o"
    # The exports, as the command's link gives them: each global the object
    # defines but `main`. Mach-O's names carry the leading underscore.
    exports=()
    while read -r name; do
        [ "$name" = main ] || [ "$name" = _main ] || exports+=(-exported_symbol "$name")
    done < <(/usr/bin/nm -gUj "$W/grasm.o" | sort)
    [ ${#exports[@]} -gt 0 ] || { echo "error: the command's object exports nothing; it exports unjournaled_host (docs/self-hosting.md §6.22)"; exit 1; }
    case "$TRIPLE" in
    *-apple-darwin) run link "$W/grasm-link" -interpose "$DIR/rt.o" "$W/grasm.o" -dead_strip "${exports[@]}" -strip -o "$DIR/grasm" ;;
    *) run link "$W/grasm-link" -sysroot "$ROOT" -interpose "$DIR/rt.o" "$W/grasm.o" -dead_strip "${exports[@]}" -strip -o "$DIR/grasm" ;;
    esac
    ;;
esac
cp README.md LICENSE NOTICE "$DIR/"
[ -f dist/grasm-language-pack.md ] && cp dist/grasm-language-pack.md "$DIR/"
DIRTY=no
[ -n "$(git status --porcelain --untracked-files=no)" ] && DIRTY=yes
{
    echo "commit: $(git rev-parse HEAD)"
    echo "uncommitted changes: $DIRTY"
    echo "target: $TRIPLE"
    echo "builder: stage 2 (stage 0: $(sed -n 's/^rustc: //p' "$S2/STAGE0" 2>/dev/null | grep . || echo 'not recorded'); stage-2 grasm sha256 $(shasum -a 256 "$G" | cut -d' ' -f1))"
    case "$TRIPLE" in
    *-apple-darwin) echo "macos minimum: $MACOSX_DEPLOYMENT_TARGET" ;;
    *)
        for f in libc.so.6 libm.so.6 ld-linux-x86-64.so.2 ld-linux-aarch64.so.1; do
            p=$(find "$ROOT" -name "$f" -not -type d 2>/dev/null | head -1)
            [ -n "$p" ] && echo "sysroot $f: $(shasum -a 256 "$p" | cut -d' ' -f1)"
        done
        ;;
    esac
    echo "version: grasm $(sed -n 's/^let VERSION = "\(.*\)"$/\1/p' compiler/grasm/src/main.gr)"
} >"$DIR/BUILD-INFO"
COPYFILE_DISABLE=1 tar -czf "$OUT/grasm-$NAME.tar.gz" -C "$OUT" "grasm-$NAME"
ls -l "$OUT/grasm-$NAME.tar.gz"
case "$NAME" in
macos-arm64 | macos-x86_64) bash scripts/verify_release.sh "$OUT/grasm-$NAME.tar.gz" ;;
*) echo "not verified here: $NAME runs on its own runner (scripts/hostcheck.sh)" ;;
esac
