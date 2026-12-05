# The Rust reference, named and checked (docs/self-hosting.md §6.36,
# decisions (Q1), (Q2)). A gate that holds the Grasm toolchain to the Rust
# one reads the Rust side from here, never from `GRASM`.
#
#   RUST_FINAL=<dir>   a directory `scripts/rustfinal.sh` made: each file a
#                      gate reads must have the SHA-256 that
#                      `scripts/lib/rust-final.sha256` records for this host,
#                      and the gate names it in its log.
#   unset, GRASM unset or the checkout's own ./target/release/grasm:
#                      today's behaviour (decision (11)): the reference is
#                      the checkout's own build, which `fresh_or_stop` keeps
#                      fresh, and the log says it is not checked.
#   unset, GRASM anything else:
#                      exit 1. A gate given a command and no reference would
#                      otherwise compare that command with itself -- which
#                      is how every A1 gate passed with GRASM= the stage-2
#                      command (§6.36).
#
# And the two roles must be two programs: with RUST_FINAL set, its `grasm`
# and GRASM (the command that builds the subject, or is it) must differ by
# path and by SHA-256, or the gate exits 1 (`rustfinal_roles`).
#
# Sourced from the checkout's root, after the gate has set GRASM; bash 3.2.

RF_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)
RF_MANIFEST="$RF_ROOT/scripts/lib/rust-final.sha256"

rustfinal_host() {
    local m
    m=$(uname -m)
    case "$m" in arm64) m=aarch64 ;; esac
    case "$(uname -s)" in
    Darwin) echo "$m-apple-darwin" ;;
    Linux) echo "$m-unknown-linux-gnu" ;;
    *) echo "$m-unknown" ;;
    esac
}

# The runtimes for other triples the kit carries on HOST.
rustfinal_triples() {
    case "$1" in
    *-apple-darwin) echo "x86_64-apple-darwin x86_64-unknown-linux-gnu aarch64-unknown-linux-gnu" ;;
    *) echo "" ;;
    esac
}

# What, besides the source and the rustc, an executable's bytes depend on:
# the linker and the SDK it links against, which write their versions into
# the binary (LC_BUILD_VERSION) and lay it out. The runtime archives are
# not linked, and are the same on every host of a triple (measured on CI,
# §6.36); the executables are recorded per toolchain, under
# `<triple>@<toolchain>`, and an archive under the plain triple.
rustfinal_toolchain() {
    # RUSTFINAL_TOOLCHAIN names another, for the controls.
    [ -n "${RUSTFINAL_TOOLCHAIN:-}" ] && { echo "$RUSTFINAL_TOOLCHAIN"; return; }
    case "$(uname -s)" in
    Darwin) echo "sdk$(xcrun --show-sdk-version 2>/dev/null)-ld$(ld -v 2>&1 | sed -n 's/.*PROJECT:ld-\([0-9.]*\).*/\1/p' | head -1)" ;;
    Linux) echo "ld$(ld --version 2>/dev/null | head -1 | awk '{print $NF}')" ;;
    *) echo unknown ;;
    esac
}

# The manifest's SHA-256 for one file on this host and toolchain.
rf_recorded() {
    local f=$1 h k
    h=$(rustfinal_host)
    k="$h@$(rustfinal_toolchain)"
    awk -v h="$h" -v k="$k" -v f="$f" '!/^#/ && $3 == f && $1 == k {print $2; found = 1; exit}
        END { if (!found) exit 1 }' "$RF_MANIFEST" ||
        awk -v h="$h" -v f="$f" '!/^#/ && $3 == f && $1 == h {print $2; exit}' "$RF_MANIFEST"
}

rf_sha() { shasum -a 256 "$1" | cut -d' ' -f1; }
rf_abs() { (cd "$(dirname "$1")" 2>/dev/null && echo "$(pwd -P)/$(basename "$1")"); }

# Which mode: kit, checkout or refused.
rustfinal_mode() {
    if [ -n "${RUST_FINAL:-}" ]; then
        echo kit
    elif [ -z "${GRASM:-}" ] || [ "$(rf_abs "$GRASM")" = "$(rf_abs "$RF_ROOT/target/release/grasm")" ]; then
        echo checkout
    else
        echo refused
    fi
}

# The checkout's own path for a kit file, as the gates have always read it.
rf_checkout_path() {
    case "$1" in
    grasm | libgrasm_rt_abi.a | grasm-link) echo "$RF_ROOT/target/release/$1" ;;
    libgrasm_rt_abi.poison.a) echo "$RF_ROOT/target/s3rc-poison/release/libgrasm_rt_abi.a" ;;
    grasm_wasm.wasm) echo "$RF_ROOT/target/wasm32-unknown-unknown/release/grasm_wasm.wasm" ;;
    */libgrasm_rt_abi.a) echo "$RF_ROOT/target/${1%%/*}/release/libgrasm_rt_abi.a" ;;
    *) echo "$RF_ROOT/target/release/$1" ;;
    esac
}

# The path of one kit file, checked; exits the gate on a mismatch.
#   rustfinal_file grasm
rustfinal_file() {
    local name=$1 p want have
    case "$(rustfinal_mode)" in
    kit)
        p="$RUST_FINAL/$name"
        want=$(rf_recorded "$name")
        if [ -z "$want" ]; then
            echo "error: scripts/lib/rust-final.sha256 records no $name for $(rustfinal_host)@$(rustfinal_toolchain): no reference to check RUST_FINAL against" >&2
            exit 1
        fi
        if [ ! -f "$p" ]; then
            echo "error: RUST_FINAL has no $name ($p)" >&2
            exit 1
        fi
        have=$(rf_sha "$p")
        if [ "$have" != "$want" ]; then
            echo "error: RUST_FINAL's $name is $have; the recorded rust-final is $want -- not the reference ($(rustfinal_host)@$(rustfinal_toolchain))" >&2
            exit 1
        fi
        echo "rust-final: $name sha256 $have (the manifest's)" >&2
        echo "$p"
        ;;
    checkout)
        p=$(rf_checkout_path "$name")
        echo "rust-final: $name the checkout's own build ($p), not checked against the manifest" >&2
        echo "$p"
        ;;
    *)
        echo "error: GRASM=$GRASM names the command under test and RUST_FINAL is unset: this gate compares with the Rust command; name it with RUST_FINAL (scripts/rustfinal.sh)" >&2
        exit 1
        ;;
    esac
}

# The two roles are two programs: RUST_FINAL's grasm against each command
# given (GRASM by default). Kit mode only: in the checkout's mode the Rust
# command is both the reference and the builder of the subject, as it always
# was.
rustfinal_roles() {
    [ "$(rustfinal_mode)" = kit ] || return 0
    local ref c
    ref="$RUST_FINAL/grasm"
    [ $# -eq 0 ] && set -- "$GRASM"
    for c in "$@"; do
        [ -n "$c" ] && [ -e "$c" ] || continue
        if [ "$(rf_abs "$c")" = "$(rf_abs "$ref")" ] || [ "$(rf_sha "$c")" = "$(rf_sha "$ref")" ]; then
            echo "error: the reference and the command under test are one program ($c, sha256 $(rf_sha "$c")): a comparison of a program with itself checks nothing" >&2
            exit 1
        fi
    done
    return 0
}

# The reference command, checked, its roles held apart: REF.
rustfinal_ref() {
    REF=$(rustfinal_file grasm) || exit 1
    rustfinal_roles "$@"
}

# The kit whole (scripts/rustfinal.sh, and the gate `rustfinal`): every file
# in RUST_FINAL resolves to a manifest entry -- under `<host>@<toolchain>`,
# else under `<host>` -- and has its SHA-256; and every file the manifest
# records for this host and toolchain is in the kit. A file with no entry is
# a failure naming it and the label: a check that found nothing to compare
# would otherwise pass, as the first CI run's did for two executables.
rustfinal_check_all() {
    local f n=0 miss=0 label
    label="$(rustfinal_host)@$(rustfinal_toolchain)"
    for f in $(cd "$RUST_FINAL" && find . -type f ! -name '*.log' ! -name SHA256SUMS ! -name STAGE0 | sed 's#^\./##' | LC_ALL=C sort); do
        if [ -z "$(rf_recorded "$f")" ]; then
            echo "error: RUST_FINAL's $f has no entry in scripts/lib/rust-final.sha256 under $label or $(rustfinal_host)" >&2
            miss=$((miss + 1))
            continue
        fi
        rustfinal_file "$f" >/dev/null || return 1
        n=$((n + 1))
    done
    for f in $(awk -v h="$(rustfinal_host)" -v k="$label" '!/^#/ && ($1 == h || $1 == k) {print $3}' "$RF_MANIFEST" | sort -u); do
        [ -f "$RUST_FINAL/$f" ] || { echo "error: the manifest records $f for $label and RUST_FINAL has none" >&2; miss=$((miss + 1)); }
    done
    [ "$miss" -eq 0 ] || return 1
    [ "$n" -gt 0 ] || { echo "error: RUST_FINAL holds no file to check" >&2; return 1; }
    echo "rust-final files checked: $n (as $label)" >&2
}

# A stage 0 from the kit, in `scripts/stage0.sh`'s shape: DIR/grasm,
# DIR/libgrasm_rt_abi.a and DIR/STAGE0, both files checked against the
# manifest -- what `package.sh` and `ddc`'s T1 take in place of a cargo build
# when RUST_FINAL is named (docs/self-hosting.md §6.36).
rustfinal_stage0() {
    local d=$1 g a c v
    mkdir -p "$d" || return 1
    g=$(rustfinal_file grasm) || return 1
    a=$(rustfinal_file libgrasm_rt_abi.a) || return 1
    cp "$g" "$d/grasm" && cp "$a" "$d/libgrasm_rt_abi.a" || return 1
    c=$(sed -n 's/^# commit: //p' "$RF_MANIFEST")
    v=$(sed -n 's/^# rustc: //p' "$RF_MANIFEST")
    echo "stage 0: grasm (Rust) at $c, built by scripts/stage0.sh (the rust-final kit), rustc $v, sha256 $(rf_sha "$d/grasm")" >"$d/STAGE0"
}
