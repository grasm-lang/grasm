#!/usr/bin/env bash
# The Grasm linker against ld-prime, on the same objects (docs/self-hosting.md,
# stage S4).
#
# For a sample of the corpus -- every fourth program with a `main`, and every
# one that has an `export fn`, uses a thread-local cell or links a system
# library -- the Cranelift backend's objects and link line are captured from
# `grasm build --native` (GRASM_LINKER=cc, `scripts/lib/linkcc/cc`), and:
#
#   * byte for byte, three ways (docs/self-hosting.md §6.28). The reference
#     is the shipped build -- ld with `-S`, then `strip`, which keeps ld's
#     LC_UUID -- put through `strip -no_uuid` under the same name:
#       (a) `compiler/link -strip -no_uuid`, told to write ld's tool entry in
#           LC_BUILD_VERSION (`-tool_version`, the one thing it does not
#           write by default), must give exactly the reference's bytes:
#           every section, every fixup chain, the export trie, function
#           starts, symbol and string tables and the signature;
#       (b) the shipped build must be the reference with an LC_UUID put in
#           -- its own, ld's, not zero -- and the signature's page hashes
#           redone, byte for byte (`scripts/link_uuid.py own`);
#       (c) `compiler/link -strip -tool_version`, what it ships, must be the
#           reference with compiler/link's UUID put in -- SHA-256 of the
#           image before the signature, computed here from the reference
#           alone -- and the page hashes redone (`scripts/link_uuid.py
#           sha256`);
#       (d) as many distinct UUIDs, from each linker, as distinct references;
#       (e) (a)'s link against an arm64e-only copy of the SDK -- every stub's
#           `arm64-macos` and `arm64-maccatalyst` taken out of its targets, as
#           SDK 26.5's stubs read (`scripts/link_sdk_arm64e.py`, built here
#           and removed with the rest) -- must give the reference's bytes too
#           (docs/self-hosting.md §6.29); and
#       (f) ld, linking the same objects unstripped against that copy, must
#           give the bytes of its link against the real SDK, so the copy is
#           one ld links as it links the real one;
#   * unstripped, against `cc` with `-Wl,-dead_strip` and the same exports:
#     `dyld_info -fixups -exports` and `nm -m` must print the same, and
#     `otool -l` the same load commands, minus what legitimately differs:
#       - LC_UUID's value: ld hashes its output with MD5, compiler/link its
#         own with SHA-256 (the stripped ones are held by (b) and (c));
#       - LC_BUILD_VERSION's tool entry: ld names itself, compiler/link names
#         no tool (it is not ld);
#       - the symbol table's size and what follows it in __LINKEDIT (symoff..,
#         the local-symbol counts, the indirect table's and the signature's
#         offsets, __LINKEDIT's size): ld writes a debug map (N_OSO stabs)
#         for every object carrying DWARF -- the runtime's members, the Grasm
#         backend's objects -- and compiler/link writes none, since those
#         objects live in a temporary directory and an N_OSO records a path
#         and a time. Symbols themselves are compared by `nm -m`. (Since
#         §6.28 the build, and so this reference, links with `-S`, which
#         leaves the debug map out; the comparison is left as it was.)
#   * unstripped, also every section's bytes and the fixups, trie, function
#     starts and data in code (`scripts/link_sections.py`);
#   * the C fixtures (`scripts/fixtures/link/`, built with `cc -c`): the same
#     comparisons against `cc`'s link, the symbol tables included, since C
#     objects carry no DWARF and ld writes no debug map for them;
#   * the whole runtime: every member of `libgrasm_rt_abi.a` given as an
#     object, after a C `main`, without -dead_strip, so every relocation,
#     section and unwind entry it has goes through both linkers -- the same
#     comparisons;
#   * (e) and (f) for the C fixtures and the whole runtime as well;
#   * the text stubs (`scripts/fixtures/link/stubs/`, §6.29): stubs in the
#     shapes ld was measured on -- documents listing both arm64 kinds, only
#     arm64e, neither; several documents in a file; re-exported libraries
#     the SDK has stubs of its own for, put under the arm64e-only copy from
#     `stubs/root/` -- linked against that copy by both linkers with a C
#     `main` that takes every symbol ld binds, compared as the C fixtures
#     are; and each symbol in `stubs/undefined.txt`, which ld leaves
#     undefined, must be refused by both, as undefined. The stubs' libraries
#     do not exist, so this is never run, and is not one of `linktest`'s
#     fixtures.
#
# Counts are derived and asserted: the sample is drawn from the same list
# `scripts/lib/s3.sh` collects, and every program in it is compared.
# `LINK=`, `LINK_EXTRA` and `LINK_PROGRAMS` as for `scripts/linktest.sh`.
set -uo pipefail
cd "$(dirname "$0")/.."
GRASM=${GRASM:-./target/release/grasm}
. "$(dirname "$0")/lib/fresh.sh"
fresh_or_stop "./target/release/grasm"
# The Rust side -- the Cranelift build, the Rust runtime and its archives --
# is the Rust reference, named and checked, never the command under test
# (docs/self-hosting.md §6.36, decision (Q2)); GRASM builds the subject.
. "$(dirname "$0")/lib/rustfinal.sh"
rustfinal_ref
NATIVE_GRASM=$REF
. "$(dirname "$0")/lib/corpus.sh"
CORPUS_DIRS=${DIRS:-$CORPUS_DIRS}
corpus_require

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
. "$(dirname "$0")/lib/s3.sh"
. "$(dirname "$0")/lib/link.sh"
link_driver
s3_driver
s3_runtime
s3_collect
EXTRA=${LINK_EXTRA:-}
link_sdl_present
LD_VERSION=$(ld -v 2>&1 | head -1 | sed -E 's/.*ld-([0-9.]+).*/\1/')
case "$LD_VERSION" in
[0-9]*) ;;
*)
    echo "error: cannot read ld's version from 'ld -v'"
    exit 1
    ;;
esac

# The arm64e-only copy of the SDK (e, f), with the text stubs' own SDK files
# put under it.
SDKE="$WORK/arm64e/MacOSX.sdk"
if ! python3 scripts/link_sdk_arm64e.py "$(xcrun --show-sdk-path)" "$WORK/arm64e" >"$WORK/sdke.log" 2>&1; then
    echo "error: cannot make the arm64e-only SDK:"
    sed 's/^/  /' "$WORK/sdke.log"
    exit 1
fi
cat "$WORK/sdke.log"
TS=scripts/fixtures/link/stubs
cp -R "$TS/root/." "$SDKE/"

# otool -l without what legitimately differs (see above).
otool_norm() {
    otool -l "$1" | sed 1d | awk '
        /^Load command/ { next }
        /cmd LC_UUID/ { skip_uuid = 1 }
        skip_uuid && /uuid/ { skip_uuid = 0; next }
        /cmd / { inbv = 0 }
        /cmd LC_BUILD_VERSION/ { inbv = 1 }
        inbv && /^ *cmdsize/ { next }
        inbv && /^ *ntools/ { next }
        inbv && /^ *tool / { next }
        inbv && /^ *version / { next }
        /cmd / { cmd = $2 }
        /sizeofcmds/ { next }
        cmd == "LC_SYMTAB" && /symoff|nsyms|stroff|strsize/ { next }
        cmd == "LC_DYSYMTAB" && /ilocalsym|nlocalsym|iextdefsym|iundefsym|indirectsymoff/ { next }
        cmd == "LC_CODE_SIGNATURE" && /dataoff|datasize/ { next }
        { print }
    ' | awk '
        /segname __LINKEDIT/ { le = 1 }
        le && /vmsize|filesize/ { next }
        /segname / && !/__LINKEDIT/ { le = 0 }
        { print }
    '
}

# Section contents and __LINKEDIT blobs, byte for byte (scripts/link_sections.py).
check_sections() { # LD_OUT OURS NAME [--symbols]
    if python3 scripts/link_sections.py "$1" "$2" ${4:-} >"$WORK/s.log" 2>&1; then
        return 0
    fi
    FAILED+=("$3 — sections differ: $(grep -E 'DIFFERS|missing|differ in' "$WORK/s.log" | head -3 | tr '\n' ' ')")
    return 1
}

dyld_norm() {
    dyld_info -fixups -exports "$1" 2>&1 | sed 1d
}

considered=0
sampled=0
identical=0
compared=0
cc_uuid=0
our_uuid=0
e_ok=0
f_ok=0
efx=0
declare -a FAILED=()
declare -a refs=() cc_uuids=() our_uuids=()

check_tools() { # LD_OUT OURS NAME
    local ref=$1 ours=$2 name=$3 bad=0
    if ! diff <(dyld_norm "$ref") <(dyld_norm "$ours") >"$WORK/d.diff"; then
        FAILED+=("$name — dyld_info -fixups -exports differ: $(head -4 "$WORK/d.diff" | tr '\n' ' ')")
        bad=1
    fi
    if ! diff <(nm -m "$ref") <(nm -m "$ours") >"$WORK/n.diff"; then
        FAILED+=("$name — nm -m differs: $(head -4 "$WORK/n.diff" | tr '\n' ' ')")
        bad=1
    fi
    if ! diff <(otool_norm "$ref") <(otool_norm "$ours") >"$WORK/o.diff"; then
        FAILED+=("$name — otool -l differs: $(head -6 "$WORK/o.diff" | tr '\n' ' ')")
        bad=1
    fi
    return $bad
}

for k in "${!S3_SRC[@]}"; do
    src=${S3_SRC[$k]}
    rule=${S3_RULE[$k]}
    if [ -n "${LINK_PROGRAMS:-}" ] && ! [[ "$src" =~ $LINK_PROGRAMS ]]; then
        continue
    fi
    considered=$((considered + 1))
    take=0
    [ -n "${LINK_PROGRAMS:-}" ] && take=1
    [ $((k % 4)) = 0 ] && take=1
    grep -cE '^[[:space:]]*(pub )?export fn|mem_tls' "$src" >/dev/null && take=1
    case "$rule" in
    external:*) take=1 ;;
    esac
    [ "$take" = 1 ] || continue
    case "$rule" in
    external:*)
        if [ "$SDL" != yes ]; then
            echo "set aside (no SDL2): $src"
            continue
        fi
        ;;
    esac
    sampled=$((sampled + 1))
    if ! link_capture "$src" "$WORK/cl"; then
        FAILED+=("$src — the native build fails: $(head -1 "$WORK/cl.log")")
        continue
    fi
    if ! args=$(link_args "$WORK/cl.cap"); then
        FAILED+=("$src — its link line has a flag compiler/link does not take")
        continue
    fi
    IFS=$'\n' read -r -d '' -a argv <<<"$args"
    mkdir -p "$WORK/s" "$WORK/u" "$WORK/ld"
    # Byte for byte against what the native build shipped. The output's
    # name is the signature's identifier, so it is the build's: `cl`. The
    # reference is the shipped build without its UUID, `strip -no_uuid`'s,
    # told the exports to keep as the build told `strip` (without them it
    # takes them out of the export trie).
    rm -rf "$WORK/r" "$WORK/n"
    mkdir -p "$WORK/r" "$WORK/n"
    cp "$WORK/cl" "$WORK/r/cl"
    sed -n 's/^ARG -Wl,-exported_symbol,//p' "$WORK/cl.cap/args" >"$WORK/r.exports"
    keep=()
    [ -s "$WORK/r.exports" ] && keep=(-s "$WORK/r.exports")
    if ! strip -no_uuid "${keep[@]}" "$WORK/r/cl" 2>"$WORK/strip.log"; then
        FAILED+=("$src — strip -no_uuid refuses the shipped build: $(head -1 "$WORK/strip.log")")
        continue
    fi
    # (a)
    # shellcheck disable=SC2086
    if ! "$LINK" "${argv[@]}" -strip -no_uuid -tool_version "$LD_VERSION" $EXTRA -o "$WORK/n/cl" >"$WORK/link.log" 2>&1; then
        FAILED+=("$src — compiler/link failed: $(head -2 "$WORK/link.log" | tr '\n' ' ')")
        continue
    fi
    if cmp -s "$WORK/r/cl" "$WORK/n/cl"; then
        identical=$((identical + 1))
    else
        FAILED+=("$src — not the bytes the native build shipped (first difference at byte $(cmp "$WORK/r/cl" "$WORK/n/cl" | awk '{print $5}' | tr -d ,))")
    fi
    refs+=("$(shasum -a 256 "$WORK/r/cl" | awk '{print $1}')")
    # (b)
    if why=$(python3 scripts/link_uuid.py own "$WORK/r/cl" "$WORK/cl"); then
        cc_uuid=$((cc_uuid + 1))
        cc_uuids+=("$why")
    else
        FAILED+=("$src — the shipped build is not the reference with ld's UUID: $why")
    fi
    # (c)
    # shellcheck disable=SC2086
    if ! "$LINK" "${argv[@]}" -strip -tool_version "$LD_VERSION" $EXTRA -o "$WORK/s/cl" >"$WORK/link.log" 2>&1; then
        FAILED+=("$src — compiler/link failed: $(head -2 "$WORK/link.log" | tr '\n' ' ')")
        continue
    fi
    if why=$(python3 scripts/link_uuid.py sha256 "$WORK/r/cl" "$WORK/s/cl"); then
        our_uuid=$((our_uuid + 1))
        our_uuids+=("$why")
    else
        FAILED+=("$src — compiler/link -strip is not the reference with its UUID: $why")
    fi
    # (e)
    mkdir -p "$WORK/e"
    # shellcheck disable=SC2086
    if ! "$LINK" "${argv[@]}" -strip -no_uuid -tool_version "$LD_VERSION" -syslibroot "$SDKE" $EXTRA -o "$WORK/e/cl" >"$WORK/link.log" 2>&1; then
        FAILED+=("$src — against the arm64e-only SDK, compiler/link failed: $(head -2 "$WORK/link.log" | tr '\n' ' ')")
    elif cmp -s "$WORK/r/cl" "$WORK/e/cl"; then
        e_ok=$((e_ok + 1))
    else
        FAILED+=("$src — against the arm64e-only SDK, not the reference's bytes (first difference at byte $(cmp "$WORK/r/cl" "$WORK/e/cl" | awk '{print $5}' | tr -d ,))")
    fi
    # Unstripped, against cc.
    ccargs=()
    skip=0
    while read -r kind val; do
        if [ "$skip" = 1 ]; then
            skip=0
            continue
        fi
        if [ "$kind" = OBJ ]; then
            ccargs+=("$WORK/cl.cap/$val")
        elif [ "$val" = -o ]; then
            skip=1
        else
            ccargs+=("$val")
        fi
    done <"$WORK/cl.cap/args"
    if ! cc "${ccargs[@]}" -o "$WORK/ld/p" >"$WORK/cc.log" 2>&1; then
        FAILED+=("$src — cc does not link the captured objects again: $(head -2 "$WORK/cc.log" | tr '\n' ' ')")
        continue
    fi
    # (f)
    mkdir -p "$WORK/lde"
    if ! SDKROOT="$SDKE" cc "${ccargs[@]}" -o "$WORK/lde/p" >"$WORK/cc.log" 2>&1; then
        FAILED+=("$src — against the arm64e-only SDK, cc does not link: $(head -2 "$WORK/cc.log" | tr '\n' ' ')")
    elif cmp -s "$WORK/ld/p" "$WORK/lde/p"; then
        f_ok=$((f_ok + 1))
    else
        FAILED+=("$src — against the arm64e-only SDK, ld's link is not its link against the real one")
    fi
    # shellcheck disable=SC2086
    if ! "$LINK" "${argv[@]}" $EXTRA -o "$WORK/u/p" >"$WORK/link.log" 2>&1; then
        FAILED+=("$src — compiler/link failed unstripped: $(head -2 "$WORK/link.log" | tr '\n' ' ')")
        continue
    fi
    if check_tools "$WORK/ld/p" "$WORK/u/p" "$src" && check_sections "$WORK/ld/p" "$WORK/u/p" "$src"; then
        compared=$((compared + 1))
    fi
done

# The C fixtures.
fx=0
for entry in "${LINK_FIXTURES[@]}"; do
    name=${entry%%|*}
    if ! link_fixture_build "$name" >"$WORK/fx.log" 2>&1; then
        FAILED+=("fixture $name — cc does not build it: $(head -2 "$WORK/fx.log" | tr '\n' ' ')")
        continue
    fi
    mkdir -p "$WORK/fx/$name/o"
    # The same name as cc's output, for the signature's identifier.
    # shellcheck disable=SC2086
    if ! "$LINK" "${FX_OBJS[@]}" "${FX_FLAGS[@]}" $EXTRA -o "$WORK/fx/$name/o/ref" >"$WORK/link.log" 2>&1; then
        FAILED+=("fixture $name — compiler/link failed: $(head -2 "$WORK/link.log" | tr '\n' ' ')")
        continue
    fi
    # C objects carry no DWARF, so ld writes no debug map and the symbol
    # tables are compared too.
    if check_tools "$WORK/fx/$name/ref" "$WORK/fx/$name/o/ref" "fixture $name" &&
        check_sections "$WORK/fx/$name/ref" "$WORK/fx/$name/o/ref" "fixture $name" --symbols; then
        fx=$((fx + 1))
    fi
    # (e) and (f)
    mkdir -p "$WORK/fx/$name/e" "$WORK/fx/$name/f"
    # shellcheck disable=SC2086
    if "$LINK" "${FX_OBJS[@]}" "${FX_FLAGS[@]}" -syslibroot "$SDKE" $EXTRA -o "$WORK/fx/$name/e/ref" >"$WORK/link.log" 2>&1 &&
        cmp -s "$WORK/fx/$name/o/ref" "$WORK/fx/$name/e/ref"; then
        efx=$((efx + 1))
    else
        FAILED+=("fixture $name — against the arm64e-only SDK, compiler/link does not give its link against the real one: $(head -2 "$WORK/link.log" | tr '\n' ' ')")
    fi
    if SDKROOT="$SDKE" cc "${FX_OBJS[@]}" "${FX_CCFLAGS[@]}" -o "$WORK/fx/$name/f/ref" >"$WORK/cc.log" 2>&1 &&
        cmp -s "$WORK/fx/$name/ref" "$WORK/fx/$name/f/ref"; then
        efx=$((efx + 1))
    else
        FAILED+=("fixture $name — against the arm64e-only SDK, ld does not give its link against the real one: $(head -2 "$WORK/cc.log" | tr '\n' ' ')")
    fi
done

# The whole runtime: every member of the archive given as an object, in
# archive order, after a C `main`, without -dead_strip -- every function,
# relocation and unwind entry it has, where a program keeps a sliver.
whole=0
mkdir -p "$WORK/rt/m" "$WORK/rt/o"
printf 'int main(void) { return 0; }\n' >"$WORK/rt/main.c"
members=()
while IFS= read -r m; do
    case "$m" in
    __.SYMDEF*) ;;
    *) members+=("$WORK/rt/m/$m") ;;
    esac
done < <(ar t "$S3_RT")
rt_abs="$(cd "$(dirname "$S3_RT")" && pwd)/$(basename "$S3_RT")"
if cc -c "$WORK/rt/main.c" -o "$WORK/rt/main.o" && (cd "$WORK/rt/m" && ar x "$rt_abs") &&
    cc "$WORK/rt/main.o" "${members[@]}" -o "$WORK/rt/whole" >"$WORK/rt.log" 2>&1; then
    # shellcheck disable=SC2086
    if "$LINK" "$WORK/rt/main.o" "${members[@]}" $EXTRA -o "$WORK/rt/o/whole" >"$WORK/link.log" 2>&1; then
        if check_tools "$WORK/rt/whole" "$WORK/rt/o/whole" "the whole runtime" &&
            check_sections "$WORK/rt/whole" "$WORK/rt/o/whole" "the whole runtime"; then
            whole=1
        fi
        # (e) and (f)
        mkdir -p "$WORK/rt/e" "$WORK/rt/f"
        # shellcheck disable=SC2086
        if "$LINK" "$WORK/rt/main.o" "${members[@]}" -syslibroot "$SDKE" $EXTRA -o "$WORK/rt/e/whole" >"$WORK/link.log" 2>&1 &&
            cmp -s "$WORK/rt/o/whole" "$WORK/rt/e/whole"; then
            efx=$((efx + 1))
        else
            FAILED+=("the whole runtime — against the arm64e-only SDK, compiler/link does not give its link against the real one: $(head -2 "$WORK/link.log" | tr '\n' ' ')")
        fi
        if SDKROOT="$SDKE" cc "$WORK/rt/main.o" "${members[@]}" -o "$WORK/rt/f/whole" >"$WORK/cc.log" 2>&1 &&
            cmp -s "$WORK/rt/whole" "$WORK/rt/f/whole"; then
            efx=$((efx + 1))
        else
            FAILED+=("the whole runtime — against the arm64e-only SDK, ld does not give its link against the real one: $(head -2 "$WORK/cc.log" | tr '\n' ' ')")
        fi
    else
        FAILED+=("the whole runtime — compiler/link failed: $(head -2 "$WORK/link.log" | tr '\n' ' ')")
    fi
else
    FAILED+=("the whole runtime — cc does not link its ${#members[@]} members: $(head -2 "$WORK/rt.log" | tr '\n' ' ')")
fi

# The text stubs.
undefined_in() { sed -n 's/^  "\(.*\)", referenced from:$/\1/p' "$1"; }
ts_bound=0
ts_refused=0
ts_n=0
mkdir -p "$WORK/ts/o" "$WORK/ts/n"
if cc -O1 -c "$TS/stubs.c" -o "$WORK/ts/stubs.o" &&
    SDKROOT="$SDKE" cc "$WORK/ts/stubs.o" "$TS"/*.tbd -o "$WORK/ts/o/stubs" >"$WORK/ts.log" 2>&1; then
    # shellcheck disable=SC2086
    if "$LINK" "$WORK/ts/stubs.o" "$TS"/*.tbd -syslibroot "$SDKE" $EXTRA -o "$WORK/ts/n/stubs" >"$WORK/link.log" 2>&1; then
        if check_tools "$WORK/ts/o/stubs" "$WORK/ts/n/stubs" "text stubs" &&
            check_sections "$WORK/ts/o/stubs" "$WORK/ts/n/stubs" "text stubs" --symbols; then
            ts_bound=1
        fi
    else
        missing=$(undefined_in "$WORK/link.log")
        [ -n "$missing" ] || FAILED+=("text stubs — compiler/link failed: $(head -2 "$WORK/link.log" | tr '\n' ' ')")
        for s in $missing; do
            FAILED+=("text stubs — compiler/link leaves $s undefined, which ld binds")
        done
    fi
else
    FAILED+=("text stubs — cc does not link them: $(head -2 "$WORK/ts.log" | tr '\n' ' ')")
fi
while read -r s; do
    ts_n=$((ts_n + 1))
    printf 'extern int %s(void);\nint main(void) { return %s(); }\n' "${s#_}" "${s#_}" >"$WORK/ts/u.c"
    cc -O1 -c "$WORK/ts/u.c" -o "$WORK/ts/u.o"
    if SDKROOT="$SDKE" cc "$WORK/ts/u.o" "$TS"/*.tbd -o "$WORK/ts/o/u" >"$WORK/ts.log" 2>&1; then
        FAILED+=("text stubs — ld binds $s, which stubs/undefined.txt says it leaves undefined")
        continue
    fi
    # shellcheck disable=SC2086
    if "$LINK" "$WORK/ts/u.o" "$TS"/*.tbd -syslibroot "$SDKE" $EXTRA -o "$WORK/ts/n/u" >"$WORK/link.log" 2>&1; then
        FAILED+=("text stubs — compiler/link binds $s, which ld leaves undefined")
    elif [ "$(undefined_in "$WORK/ts.log")" = "$s" ] && [ "$(undefined_in "$WORK/link.log")" = "$s" ]; then
        ts_refused=$((ts_refused + 1))
    else
        FAILED+=("text stubs — $s: ld and compiler/link do not refuse it alike: ld $(undefined_in "$WORK/ts.log" | tr '\n' ' '), compiler/link $(undefined_in "$WORK/link.log" | tr '\n' ' ')$(head -1 "$WORK/link.log")")
    fi
done <"$TS/undefined.txt"

# (d) A UUID per program: as many distinct ones from each linker as there
# are distinct programs (two corpus programs may build to the same bytes).
distinct() { [ $# -eq 0 ] && echo 0 || printf '%s\n' "$@" | sort -u | grep -c .; }
n_refs=$(distinct "${refs[@]}")
n_cc=$(distinct "${cc_uuids[@]}")
n_ours=$(distinct "${our_uuids[@]}")
if [ "$n_cc" -ne "$n_refs" ] || [ "$n_ours" -ne "$n_refs" ]; then
    FAILED+=("distinct UUIDs: ld's $n_cc, compiler/link's $n_ours, for $n_refs distinct programs")
fi

echo
n_efx=$((2 * (${#LINK_FIXTURES[@]} + 1)))
echo "sampled: $sampled   byte-identical to the shipped build without its UUID: $identical   the shipped build with ld's UUID: $cc_uuid   compiler/link's with its own: $our_uuid   distinct UUIDs: $n_ours of $n_refs   tools and sections agree: $compared   C fixtures agree: $fx of ${#LINK_FIXTURES[@]}   whole runtime (${#members[@]} members) agrees: $whole   against the arm64e-only SDK, compiler/link (e): $e_ok   ld (f): $f_ok   C fixtures and the whole runtime: $efx of $n_efx   text stubs bound: $ts_bound of 1   refused: $ts_refused of $ts_n   (ld $LD_VERSION)"
if [ ${#FAILED[@]} -gt 0 ]; then
    echo
    echo "FAILED:"
    printf '  %s\n' "${FAILED[@]}"
    exit 1
fi
if [ "$identical" -ne "$sampled" ] || [ "$cc_uuid" -ne "$sampled" ] || [ "$our_uuid" -ne "$sampled" ] ||
    [ "$compared" -ne "$sampled" ] || [ "$fx" -ne ${#LINK_FIXTURES[@]} ] || [ "$whole" -ne 1 ] ||
    [ "$e_ok" -ne "$sampled" ] || [ "$f_ok" -ne "$sampled" ] || [ "$efx" -ne "$n_efx" ] ||
    [ "$ts_bound" -ne 1 ] || [ "$ts_n" -lt 1 ] || [ "$ts_refused" -ne "$ts_n" ]; then
    echo "not every sampled program was compared"
    exit 1
fi
# A quarter of the programs with a main, at least.
if [ "$sampled" -lt $(( considered / 4 )) ] || [ "$sampled" -lt 1 ]; then
    echo "the sample is too small: $sampled of $considered"
    exit 1
fi
exit 0
