#!/usr/bin/env bash
# The check that a macOS release archive's files ask for no newer a macOS
# than its `grasm` does (`scripts/lib/minos.sh`), and its controls. The
# packaging scripts and verify_release.sh run the check on each archive; this
# holds it to small Mach-O files made here, so it needs cc and no build of
# Grasm. The planted faults, each of which must be refused for its reason:
#
#   newer-linker   a grasm-link for macOS 26 beside a grasm for 11.0: what
#                  the release runner made of it with no minimum named
#   newer-x86_64   the same against 10.12, which is written in the older load
#                  command (LC_VERSION_MIN_MACOSX)
#   newer-member   one object of the runtime archive for 12.0
#   newer-object   an rt.o for 12.0
#   minor          11.1 against 11.0
#   unsaid         a grasm that names no minimum
#   wired          verify_release.sh given a packed archive with the first
#                  fault, which it must refuse before it runs anything
#
# and archives that are right must pass: all equal, and one with a file for
# an older macOS than grasm's.
set -uo pipefail
cd "$(dirname "$0")/.."
[ "$(uname -s)" = Darwin ] || { echo "not run: macOS only (otool, and cc for macOS)"; exit 77; }
. scripts/lib/minos.sh
W=$(mktemp -d "${TMPDIR:-/tmp}/minostest.XXXXXX")
trap 'rm -rf "$W"' EXIT
echo 'int main(void) { return 0; }' >"$W/main.c"
echo 'int one(void) { return 1; }' >"$W/one.c"
echo 'int two(void) { return 2; }' >"$W/two.c"
# No SDK holds macOS 26's minimum on every machine, and ld only warns.
exe() { cc -arch "$1" -mmacosx-version-min="$2" "$W/main.c" -o "$3" 2>"$W/cc.log" || { cat "$W/cc.log"; exit 1; }; }
obj() { cc -arch "$1" -mmacosx-version-min="$2" -c "$3" -o "$4" 2>"$W/cc.log" || { cat "$W/cc.log"; exit 1; }; }
archive() { # DIR ARCH GRASM LINKER MEMBER
    mkdir -p "$1"
    exe "$2" "$3" "$1/grasm"
    exe "$2" "$4" "$1/grasm-link"
    obj "$2" "$3" "$W/one.c" "$W/one.o"
    obj "$2" "$5" "$W/two.c" "$W/two.o"
    rm -f "$1/libgrasm_rt_abi.a"
    ar -rc "$1/libgrasm_rt_abi.a" "$W/one.o" "$W/two.o" 2>/dev/null || exit 1
    echo "not a Mach-O file" >"$1/README.md"
}
right=0 controls=0 caught=0
passes() {
    if minos_check "$2" >"$W/log" 2>&1; then
        right=$((right + 1)); echo "passes: $1 ($(tr '\n' ';' <"$W/log"))"
    else
        echo "WRONG: $1 refused"; sed 's/^/  /' "$W/log"
    fi
}
refused() { # name, the line it must say, command...
    local name=$1 want=$2
    shift 2
    controls=$((controls + 1))
    if ! "$@" >"$W/log" 2>&1 && grep -cF -- "$want" "$W/log" >/dev/null; then
        caught=$((caught + 1)); echo "caught: $name ($(grep -F -- "$want" "$W/log" | head -1))"
    else
        echo "MISSED: $name"; sed 's/^/  /' "$W/log" | head -5
    fi
}
archive "$W/equal" arm64 11.0 11.0 11.0
passes equal "$W/equal"
archive "$W/x64" x86_64 10.12 10.12 10.12
passes equal-x86_64 "$W/x64"
archive "$W/older" x86_64 11.0 10.12 10.12
passes older "$W/older"
archive "$W/linker" arm64 11.0 26.0 11.0
refused newer-linker "grasm-link needs macOS 26.0, and grasm 11.0" minos_check "$W/linker"
archive "$W/linkerx" x86_64 10.12 26.0 10.12
refused newer-x86_64 "grasm-link needs macOS 26.0, and grasm 10.12" minos_check "$W/linkerx"
archive "$W/member" arm64 11.0 11.0 12.0
refused newer-member "libgrasm_rt_abi.a needs macOS 12.0" minos_check "$W/member"
archive "$W/object" arm64 11.0 11.0 11.0
obj arm64 12.0 "$W/one.c" "$W/object/rt.o"
refused newer-object "rt.o needs macOS 12.0" minos_check "$W/object"
archive "$W/minor" arm64 11.0 11.1 11.0
refused minor "grasm-link needs macOS 11.1" minos_check "$W/minor"
archive "$W/unsaid" arm64 11.0 11.0 11.0
echo "no Mach-O" >"$W/unsaid/grasm"
refused unsaid "names no minimum macOS" minos_check "$W/unsaid"
A=arm64; [ "$(uname -m)" = arm64 ] || A=x86_64
mkdir -p "$W/pack"
cp -R "$W/linker" "$W/pack/grasm-macos-$A"
echo "rustc: planted" >"$W/pack/grasm-macos-$A/BUILD-INFO"
tar -czf "$W/pack/grasm-macos-$A.tar.gz" -C "$W/pack" "grasm-macos-$A"
refused wired "grasm-link needs macOS 26.0, and grasm 11.0" scripts/verify_release.sh "$W/pack/grasm-macos-$A.tar.gz"
echo "archives that are right: $right of 3   controls: $controls   caught: $caught   missed: $((controls - caught))"
[ "$right" = 3 ] && [ "$controls" = 7 ] && [ "$caught" = "$controls" ]
