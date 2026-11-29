#!/usr/bin/env bash
# The same program compiles to the same bytes.
#
# Every fourth corpus program with a `main` is built natively twice, into two
# empty directories under the same name (the linker's ad-hoc signature takes
# the file name as its identifier), and the two executables must be
# identical. They were not: the loader named a package reached two ways by
# whichever path a `HashMap` happened to walk first, and the native backend
# released a scope's variables in the scope map's hash order -- so the same
# program could link to a different binary on every build. MASTERPLAN 14.4
# asks for reproducible builds, and the self-hosting plan's fixed point
# (stage 2 = stage 3) is impossible without them.
#
# On macOS every executable must also carry an LC_UUID, which arm64 macOS
# 26.7 starts no program without (docs/self-hosting.md §6.28), and the UUID
# is among the bytes compared -- so it must see nothing but the program. The
# second build of each pair takes the runtime archive from a copy at another
# path (GRASM_RUNTIME): a debug map names the archive, and ld's UUID hashed
# it. Every sixteenth program is also built the same two ways with
# `GRASM_LINKER=cc` (ld, then `strip`), and with each linker keeping the
# symbol table (GRASM_KEEP_SYMBOLS=1).
#
# `LINK=<linker>` builds with that grasm-link (scripts/linkcontrols.sh);
# `DIRS=` and `LINK_PROGRAMS=<regex>` narrow the corpus as for the linker
# gates: every program it names with a `main` (`pub fn main` too, as
# `examples/hello.gr` has it) is then taken, and the floors are not held.
set -uo pipefail
cd "$(dirname "$0")/.."
GRASM=${GRASM:-./target/release/grasm}
. "$(dirname "$0")/lib/fresh.sh"
fresh_or_stop "./target/release/grasm"
. "$(dirname "$0")/lib/corpus.sh"
CORPUS_DIRS=${DIRS:-$CORPUS_DIRS}
corpus_require

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

if [ -n "${LINK:-}" ]; then
    export GRASM_LINKER=$LINK
fi
MACOS=$([ "$(uname -s)" = Darwin ] && echo 1)
# The runtime the build finds, and a copy of it elsewhere.
RT=${GRASM_RUNTIME:-$(dirname "$GRASM")/libgrasm_rt_abi.a}
if [ ! -f "$RT" ]; then
    echo "error: no runtime archive at $RT"
    exit 1
fi
RT2="$WORK/rt2/another/place/libgrasm_rt_abi.a"
mkdir -p "$(dirname "$RT2")"
cp "$RT" "$RT2"

built=0
differ=0
skipped=0
uuids=0
cc_built=0
i=0
declare -a NO_UUID=()

has_uuid() {
    [ -z "$MACOS" ] && return 0
    otool -l "$1" 2>/dev/null | grep -cF 'cmd LC_UUID' >/dev/null
}

# twice LABEL SRC [VAR=VALUE...]: builds SRC into a/prog with the runtime
# where it is and into b/prog with its copy, under the environment given.
# 0 when both built alike, each with an LC_UUID; 1 when the first did not
# build; 2 when they differ or one has no LC_UUID (said, and counted).
twice() {
    local label=$1 src=$2
    shift 2
    rm -rf "$WORK/a" "$WORK/b"
    mkdir -p "$WORK/a" "$WORK/b"
    if ! env "$@" GRASM_RUNTIME="$RT" "$GRASM" build "$src" --native --no-incremental -o "$WORK/a/prog" >/dev/null 2>&1; then
        return 1
    fi
    env "$@" GRASM_RUNTIME="$RT2" "$GRASM" build "$src" --native --no-incremental -o "$WORK/b/prog" >/dev/null 2>&1
    local bad=0 f
    if ! cmp -s "$WORK/a/prog" "$WORK/b/prog"; then
        differ=$((differ + 1))
        echo "NOT REPRODUCIBLE ($label): $src"
        bad=2
    fi
    for f in "$WORK/a/prog" "$WORK/b/prog"; do
        if [ -f "$f" ] && has_uuid "$f"; then
            uuids=$((uuids + 1))
        else
            NO_UUID+=("$label: $src")
            echo "no LC_UUID ($label): $src"
            bad=2
        fi
    done
    return $bad
}

# The other three builds of a program on the subsample; a first build that
# fails there is a failure, since the plain build of it worked.
leg() { # LABEL SRC VAR=VALUE...
    twice "$@"
    if [ $? = 1 ]; then
        differ=$((differ + 1))
        echo "the build fails ($1): $2"
    fi
}

for src in $(corpus_programs); do
    if [ -n "${LINK_PROGRAMS:-}" ]; then
        [[ "$src" =~ $LINK_PROGRAMS ]] && grep -qE '^(pub )?fn main' "$src" || continue
    else
        grep -q '^fn main' "$src" || continue
    fi
    i=$((i + 1))
    [ -n "${LINK_PROGRAMS:-}" ] || [ $((i % 4)) = 0 ] || continue
    twice build "$src"
    if [ $? = 1 ]; then
        skipped=$((skipped + 1))
        continue
    fi
    built=$((built + 1))
    [ -n "$MACOS" ] || continue
    [ -n "${LINK_PROGRAMS:-}" ] || [ $((i % 16)) = 0 ] || continue
    cc_built=$((cc_built + 1))
    leg cc "$src" GRASM_LINKER=cc
    leg keep "$src" GRASM_KEEP_SYMBOLS=1
    leg "cc keep" "$src" GRASM_LINKER=cc GRASM_KEEP_SYMBOLS=1
done
rm -rf "$WORK/a" "$WORK/b"

echo "built twice: $built   differ: $differ   not buildable natively: $skipped   also with ld and keeping symbols: $cc_built   executables with an LC_UUID: $uuids   without: ${#NO_UUID[@]}"
[ "$differ" -eq 0 ] && [ ${#NO_UUID[@]} -eq 0 ] || exit 1
# Every executable built here was looked at for its UUID.
if [ -n "$MACOS" ] && [ "$uuids" -ne $((2 * built + 6 * cc_built)) ]; then
    echo "$uuids executables were looked at for an LC_UUID; $((2 * built + 6 * cc_built)) were built"
    exit 1
fi
# A gate that built nothing has compared nothing.
if [ -n "${LINK_PROGRAMS:-}" ]; then
    [ "$built" -ge 1 ] || { echo "no program was built"; exit 1; }
    exit 0
fi
if [ "$built" -lt 100 ]; then
    echo "only $built programs were built; expected well over 100"
    exit 1
fi
if [ -n "$MACOS" ] && [ "$cc_built" -lt 25 ]; then
    echo "only $cc_built programs were also built with ld; expected over 25"
    exit 1
fi
exit 0
