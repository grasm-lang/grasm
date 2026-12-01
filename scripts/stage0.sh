#!/usr/bin/env bash
# Stage 0 of a release: the Rust `grasm` and its runtime archive, built from
# this checkout's crates by the rustc on the PATH (docs/self-hosting.md
# §6.33, decision (R4)), so that its SHA-256 says what it is wherever it is
# built. `rust-final` is built the same way at the cutover (§6.31, decision
# (10)).
#
#   scripts/stage0.sh DIR [TRIPLE]
#
# DIR/target is cargo's target directory; DIR/grasm and
# DIR/libgrasm_rt_abi.a the result (for TRIPLE when given, as `ddc`'s T3
# takes x86_64-apple-darwin), and DIR/STAGE0 the line every archive's
# BUILD-INFO names it by:
#
#   stage 0: grasm (Rust) at <commit>, built by scripts/stage0.sh, rustc <version>, sha256 <hash>
#
# What makes the bytes the same from any directory (tried in §6.33): the
# checkout, the target directory and cargo's home remapped
# (`--remap-path-prefix`), since otherwise the binary names all three -- the
# registry's sources and Cranelift's generated ones -- and on macOS
# `-Wl,-S`, since ld's LC_UUID hashes the debug map, which names the
# objects in the target directory (§6.28's finding, on the Rust side). The
# gates' own `cargo build` is not this one: it is a release's stage 0 only
# (decision (11) of §6.31).
set -uo pipefail
cd "$(dirname "$0")/.."
TREE=$(pwd -P)
[ $# -ge 1 ] && [ $# -le 2 ] || { echo "usage: $0 DIR [TRIPLE]"; exit 2; }
mkdir -p "$1" || exit 1
D=$(cd "$1" && pwd -P)
TRIPLE=${2:-}
# SDKROOT is the C toolchain's here (cargo's build scripts, `cc`): a copy of
# the SDK that holds only what Grasm's linker reads is refused by name, not
# met as "Failed to open property list" (scripts/lib/sdk.sh).
if [ "$(uname -s)" = Darwin ] && [ -n "${SDKROOT:-}" ] && [ ! -f "$SDKROOT/SDKSettings.plist" ]; then
    echo "error: SDKROOT=$SDKROOT is not a whole SDK (no SDKSettings.plist); a carried copy goes in GRASM_SDK"
    exit 1
fi
CH=${CARGO_HOME:-$HOME/.cargo}
FLAGS="--remap-path-prefix=$TREE=/grasm --remap-path-prefix=$D/target=/target --remap-path-prefix=$CH=/cargo"
[ "$(uname -s)" = Darwin ] && FLAGS="$FLAGS -C link-arg=-Wl,-S"
args=(build --release --locked -p grasm -p grasm_rt_abi)
out="$D/target/release"
if [ -n "$TRIPLE" ]; then
    args+=(--target "$TRIPLE")
    out="$D/target/$TRIPLE/release"
fi
t=$SECONDS
if ! CARGO_TARGET_DIR="$D/target" RUSTFLAGS="$FLAGS" cargo "${args[@]}" >"$D/cargo.log" 2>&1; then
    echo "error: stage 0 does not build (cargo ${args[*]})"
    tail -20 "$D/cargo.log" | sed 's/^/  /'
    exit 1
fi
cp "$out/grasm" "$D/grasm" && cp "$out/libgrasm_rt_abi.a" "$D/libgrasm_rt_abi.a" || exit 1
. scripts/lib/pack.sh
commit=$(pack_commit)
[ -n "$commit" ] || { echo "error: no commit (no repository here, and GRASM_COMMIT unset)"; exit 1; }
[ "$(pack_dirty)" = yes ] && commit="$commit with uncommitted changes"
rustc_v=$(rustc -V 2>/dev/null | sed "s/^rustc //")
echo "stage 0: grasm (Rust) at $commit, built by scripts/stage0.sh${TRIPLE:+ for $TRIPLE}, rustc $rustc_v, sha256 $(shasum -a 256 "$D/grasm" | cut -d' ' -f1)" >"$D/STAGE0"
echo "stage 0 in $((SECONDS - t)) s: $D/grasm"
cat "$D/STAGE0"
