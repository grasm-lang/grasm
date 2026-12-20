#!/usr/bin/env bash
# A stage-2 release: the archives built by the Grasm compiler built by
# itself, from this commit (docs/self-hosting.md §6.33, decision (R5)).
# Nothing here publishes anything; publishing is the owner's word alone.
#
#   scripts/package.sh OUT [TRIPLE...]
#
# OUT/stage0     stage 0, `scripts/stage0.sh`: the Rust `grasm` at this
#                commit (the first stage-2 release's; `rust-final` at the
#                cutover). STAGE0=<path to a grasm> takes a stage 0 built
#                elsewhere instead, with STAGE0_SHA256 its expected SHA-256
#                (the previous release's, after the cutover); nothing here
#                downloads.
# OUT/st         `scripts/stage2_build.sh`: stages 1 and 2, the command's
#                stages 1 and 2
# OUT/dist       one archive per TRIPLE by `scripts/stage2_package.sh` (by
#                default the four, a Linux one only when its sysroot is
#                given: GRASM_A64_ROOT, GRASM_X64_ROOT), and SHA256SUMS
#
# A dirty tree is refused, because BUILD-INFO would name a commit the
# archives were not built from; GRASM_PACKAGE_DIRTY=1 overrides for a trial,
# and BUILD-INFO then says so. The Rust-built release of today is
# `scripts/package_rust.sh`.
set -uo pipefail
cd "$(dirname "$0")/.."
. scripts/lib/pack.sh
[ $# -ge 1 ] || { echo "usage: $0 OUT [TRIPLE...]"; exit 2; }
mkdir -p "$1" || exit 1
OUT=$(cd "$1" && pwd -P)
shift
if [ "$(pack_dirty)" = yes ] && [ "${GRASM_PACKAGE_DIRTY:-}" != 1 ]; then
    echo "the working tree has uncommitted changes; archives built now would"
    echo "not be the commit BUILD-INFO names. Commit first, or set"
    echo "GRASM_PACKAGE_DIRTY=1 for a trial that says it is one."
    exit 1
fi
triples=("$@")
if [ ${#triples[@]} = 0 ]; then
    triples=(aarch64-apple-darwin x86_64-apple-darwin)
    [ -n "${GRASM_X64_ROOT:-}" ] && triples+=(x86_64-unknown-linux-gnu)
    [ -n "${GRASM_A64_ROOT:-}" ] && triples+=(aarch64-unknown-linux-gnu)
fi
t=$SECONDS
# allgates.sh names STAGE0 as RUST_FINAL's grasm when it is not given
# (docs/self-hosting.md §6.36): that one is the kit's, checked against the
# manifest below as the kit is, not against a STAGE0_SHA256 nobody set.
# CI's whole run on 3244f323 found reproarchive stopping on it ("STAGE0_SHA256
# (unset)"), and ddcgate would have.
if [ -n "${STAGE0:-}" ] && [ -z "${STAGE0_SHA256:-}" ] && [ -n "${RUST_FINAL:-}" ] && [ "$STAGE0" -ef "$RUST_FINAL/grasm" ]; then
    STAGE0=
fi
if [ -n "${STAGE0:-}" ]; then
    [ -x "$STAGE0" ] || { echo "error: STAGE0=$STAGE0 is not an executable"; exit 1; }
    have=$(shasum -a 256 "$STAGE0" | cut -d' ' -f1)
    if [ "$have" != "${STAGE0_SHA256:-}" ]; then
        echo "error: STAGE0's SHA-256 is $have, not STAGE0_SHA256 (${STAGE0_SHA256:-unset})"
        exit 1
    fi
    S0=$STAGE0
elif [ -n "${RUST_FINAL:-}" ]; then
    # The rust-final kit, checked against its manifest, in place of a cargo
    # build (docs/self-hosting.md §6.36): what builds with no cargo here.
    . scripts/lib/rustfinal.sh
    rustfinal_stage0 "$OUT/stage0" || exit 1
    S0="$OUT/stage0/grasm"
else
    scripts/stage0.sh "$OUT/stage0" || exit 1
    S0="$OUT/stage0/grasm"
fi
GRASM=$S0 scripts/stage2_build.sh "$OUT/st" || exit 1
echo "stage 0 and stage 2: $((SECONDS - t)) s"
mkdir -p "$OUT/dist"
for tr in "${triples[@]}"; do
    t=$SECONDS
    scripts/stage2_package.sh "$OUT/st/d2" "$tr" "$OUT/dist" || { echo "error: the $tr archive"; exit 1; }
    echo "$tr: $((SECONDS - t)) s"
done
(cd "$OUT/dist" && shasum -a 256 grasm-*.tar.gz | LC_ALL=C sort -k2 >SHA256SUMS) || exit 1
cat "$OUT/dist/SHA256SUMS"
echo "packaged ${#triples[@]} archive(s) in $OUT/dist from $(pack_commit) (uncommitted changes: $(pack_dirty))"
