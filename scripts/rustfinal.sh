#!/usr/bin/env bash
# The reference the gates hold the Grasm toolchain to until part six makes
# the tag `rust-final` (docs/self-hosting.md §6.36, decisions (Q1), (Q2)):
# every file of the Rust tree's build a gate reads, built by
# `scripts/stage0.sh`'s recipe, into DIR -- the one script besides
# `stage0.sh` that runs cargo.
#
#   scripts/rustfinal.sh DIR
#
# DIR then holds
#
#   grasm                                 the Rust command
#   libgrasm_rt_abi.a                     the Rust runtime
#   libgrasm_rt_abi.poison.a              its poisoned build (--features grasm_rt/poison)
#   x86_64-apple-darwin/libgrasm_rt_abi.a the runtime for x86-64 macOS (on a Mac)
#   x86_64-unknown-linux-gnu/...,
#   aarch64-unknown-linux-gnu/...         the runtime for Linux, and its
#                                         poisoned build beside it
#                                         (libgrasm_rt_abi.poison.a), which
#                                         elfrtswap links (§6.18)
#   grasm_wasm.wasm                       the Rust playground module
#   grasm-link                            compiler/link built by the Rust command (arm64 macOS)
#   SHA256SUMS                            the SHA-256 of each
#
# and every file is checked against `scripts/lib/rust-final.sha256` for this
# host before the script says it is done: a build that differs from the
# manifest is an error, not a new reference. The recipe gives the same bytes
# from any directory (§6.36, measured: two directories, nine files). The
# bytes depend on `crates/`, `Cargo.toml`, `Cargo.lock`, the rustc and the
# flags, not on the commit -- and grasm-link's on `compiler/link` (and the
# packages it names) too, so a change there is a new manifest line.
set -uo pipefail
cd "$(dirname "$0")/.."
TREE=$(pwd -P)
[ $# -eq 1 ] || { echo "usage: $0 DIR"; exit 2; }
mkdir -p "$1" || exit 1
D=$(cd "$1" && pwd -P)
if [ "$(uname -s)" = Darwin ] && [ -n "${SDKROOT:-}" ] && [ ! -f "$SDKROOT/SDKSettings.plist" ]; then
    echo "error: SDKROOT=$SDKROOT is not a whole SDK (no SDKSettings.plist)"
    exit 1
fi
. scripts/lib/rustfinal.sh
HOST=$(rustfinal_host)
CH=${CARGO_HOME:-$HOME/.cargo}
BASE="--remap-path-prefix=$TREE=/grasm --remap-path-prefix=$D/target=/target --remap-path-prefix=$CH=/cargo"
HOSTFLAGS=$BASE
[ "$(uname -s)" = Darwin ] && HOSTFLAGS="$BASE -C link-arg=-Wl,-S"
build() { # name, RUSTFLAGS, cargo arguments...
    local name=$1 flags=$2 t=$SECONDS
    shift 2
    if ! CARGO_TARGET_DIR="$D/target" RUSTFLAGS="$flags" cargo build --release --locked -q "$@" >"$D/$name.log" 2>&1; then
        echo "error: $name does not build (cargo build $*)"
        tail -20 "$D/$name.log" | sed 's/^/  /'
        exit 1
    fi
    echo "$name: $((SECONDS - t)) s"
}
build host "$HOSTFLAGS" -p grasm -p grasm_rt_abi
cp "$D/target/release/grasm" "$D/grasm" && cp "$D/target/release/libgrasm_rt_abi.a" "$D/libgrasm_rt_abi.a" || exit 1
build poison "$BASE" -p grasm_rt_abi --features grasm_rt/poison --target-dir "$D/target/poison"
cp "$D/target/poison/release/libgrasm_rt_abi.a" "$D/libgrasm_rt_abi.poison.a" || exit 1
for tr in $(rustfinal_triples "$HOST"); do
    build "rt-$tr" "$BASE" -p grasm_rt_abi --target "$tr"
    mkdir -p "$D/$tr" && cp "$D/target/$tr/release/libgrasm_rt_abi.a" "$D/$tr/" || exit 1
    # The Linux gates' poisoned runtime: elfrtswap links each Linux
    # triple's, built with grasm_rt/poison as it builds it from a checkout
    # (`--target-dir .../elf-poison`), so the kit carries it too -- without
    # it the gate, run with RUST_FINAL, has nothing to hold the Grasm
    # runtime's poisoned build to (2026-12-19, CI's first whole run).
    case "$tr" in
    *-linux-gnu)
        build "rt-$tr-poison" "$BASE" -p grasm_rt_abi --features grasm_rt/poison --target "$tr" --target-dir "$D/target/elf-poison"
        cp "$D/target/elf-poison/$tr/release/libgrasm_rt_abi.a" "$D/$tr/libgrasm_rt_abi.poison.a" || exit 1
        ;;
    esac
done
build wasm "$BASE" --target wasm32-unknown-unknown -p grasm_wasm
cp "$D/target/wasm32-unknown-unknown/release/grasm_wasm.wasm" "$D/" || exit 1
if [ "$HOST" = aarch64-apple-darwin ]; then
    t=$SECONDS
    # The minimum macOS named, as the SDK's version: given none, cc and
    # compiler/link take it from the host's Darwin release, held to the
    # SDK's (compiler/link's default_minos), so without it grasm-link's
    # bytes would follow the host's macOS as well as its linker and SDK --
    # 15.0 on CI's macos-15 (darwin24) and 15.2 here, with the same ld and
    # SDK (docs/self-hosting.md §6.36, the third whole run). The SDK's
    # version is what compiler/link wrote before it followed cc.
    MIN=$(xcrun --show-sdk-version)
    MACOSX_DEPLOYMENT_TARGET=$MIN GRASM_LINKER=cc "$D/grasm" build compiler/link/src/main.gr --native -o "$D/grasm-link.stage" >"$D/link.log" 2>&1 &&
        MACOSX_DEPLOYMENT_TARGET=$MIN GRASM_LINKER="$D/grasm-link.stage" "$D/grasm" build compiler/link/src/main.gr --native -o "$D/grasm-link" >>"$D/link.log" 2>&1 ||
        { echo "error: grasm-link does not build"; tail -5 "$D/link.log"; exit 1; }
    rm -f "$D/grasm-link.stage"
    rm -rf "$D/.grasm-cache"
    echo "grasm-link: $((SECONDS - t)) s"
fi
rm -rf "$D/target"
# The line BUILD-INFO and stage2_build.sh name this stage 0 by, in
# stage0.sh's form, with the rustc that built it -- not whatever rustc a
# later job has on its PATH.
echo "stage 0: grasm (Rust) at $(git rev-parse HEAD 2>/dev/null || echo unknown), built by scripts/rustfinal.sh (stage0.sh's recipe), rustc $(rustc -V 2>/dev/null | sed 's/^rustc //'), sha256 $(shasum -a 256 "$D/grasm" | cut -d' ' -f1)" >"$D/STAGE0"
(cd "$D" && find . -type f ! -name '*.log' ! -name SHA256SUMS ! -name STAGE0 | sed 's#^\./##' | LC_ALL=C sort | xargs shasum -a 256 >SHA256SUMS) || exit 1
cat "$D/SHA256SUMS"
# In the manifest's form, so a new host's lines can be read off the log: the
# executables under the toolchain that linked them, the archives under the
# triple.
echo "this host: $HOST, toolchain $(rustfinal_toolchain); in the manifest's form:"
while read -r sum f; do
    case "$f" in grasm | grasm-link) k="$HOST@$(rustfinal_toolchain)" ;; *) k=$HOST ;; esac
    echo "  $k  $sum  $f"
done <"$D/SHA256SUMS"
RUST_FINAL=$D rustfinal_check_all || exit 1
echo "rust-final: $D matches scripts/lib/rust-final.sha256 for $HOST ($(rustc -V 2>/dev/null))"
