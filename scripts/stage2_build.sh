#!/usr/bin/env bash
# Stage 2 of the Grasm toolchain, built from this checkout by the Rust
# command (docs/self-hosting.md §6.14, §6.32): the pipeline's stages 1 and 2
# (`stage_one`, `stage_next`) and the `grasm` command's (`driver_one`,
# `driver_next`), each into a directory under DIR.
#
#   scripts/stage2_build.sh DIR
#
# DIR/d2 then holds the stage-2 command, `grasm`, and the runtime object it
# links every program with, `rt.o`: what `scripts/stage2_package.sh` makes
# the archives from. GRASM= names stage 0 (default: the Rust command in
# CARGO_TARGET_DIR, else ./target). Every build runs from this checkout's
# root, as the stage gates build, because an object carries its directory.
set -uo pipefail
cd "$(dirname "$0")/.."
[ $# -eq 1 ] || { echo "usage: $0 DIR"; exit 2; }
mkdir -p "$1" || exit 1
S=$(cd "$1" && pwd -P)
export GRASM=${GRASM:-${CARGO_TARGET_DIR:-./target}/release/grasm}
[ -x "$GRASM" ] || { echo "error: no stage 0 at $GRASM (cargo build --release -p grasm -p grasm_rt_abi)"; exit 1; }
. scripts/lib/stages.sh
step() { # name, the stage's directory, then the command
    local name=$1 dir=$2 t=$SECONDS
    shift 2
    "$@" || { echo "error: $name failed"; exit 1; }
    echo "$name: $(stage_cost "$dir") wall $((SECONDS - t)) s"
}
stage_poison_src "$S/rt.poison.src" || { echo "error: the poisoned runtime's source"; exit 1; }
step "stage 1" "$S/1" stage_one "$S/1"
step "stage 2" "$S/2" stage_next "$S/1" "$S/2"
step "the command's stage 1" "$S/d1" driver_one "$S/d1" "$S/2/rt.o"
step "the command's stage 2" "$S/d2" driver_next "$S/d1" "$S/d2"
ls -l "$S/d2/grasm" "$S/d2/rt.o"
