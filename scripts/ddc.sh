#!/usr/bin/env bash
# Diverse double-compiling (Wheeler) of a stage-2 release
# (docs/self-hosting.md §6.31 Step 4, §6.33 decision (R8)).
#
#   scripts/ddc.sh DIST T...          T: t1, t2, t3
#
# c is the release: DIST's `grasm-*.tar.gz`, checked against DIST/SHA256SUMS
# -- from each archive `grasm`, `rt.o` and on arm64 macOS `grasm-link`. For
# each trusted compiler T,
#
#   T   the Rust `grasm` and its runtime built from this checkout's crates by
#       `scripts/stage0.sh`: t1 by the rustc on the PATH (the pinned 1.99.1);
#       t2 by another rustc (DDC_T2_BIN, the directory of its `cargo` and
#       `rustc`; default rustup's 1.98.0); t3 for x86_64-apple-darwin --
#       Cranelift's x86-64 backend and the Rust runtime for x86-64 -- run
#       natively on an Intel Mac, under Rosetta on an arm64 one
#   X   T's `grasm build compiler/grasm/src/main.gr --native --no-incremental`
#       (GRASM_LINKER=cc): the command's stage 1, for T's host, with the
#       runtime object it then builds for itself beside it
#   Y   `scripts/stage2_package.sh X <triple>` for each archive of c: the
#       script that made c, with X where stage 2's command was
#
# and Y's files must be c's, byte for byte; the archives' other members too,
# and BUILD-INFO but for the lines naming the builder and stage 0. A
# difference is "DDC FAILED", with the first differing offset and the
# section holding it (`scripts/ddc_cmp.py`). What c was linked against is set
# up first: each archive's BUILD-INFO names its sysroot's files
# (GRASM_A64_ROOT, GRASM_X64_ROOT) or its SDK's (GRASM_SDK, else SDKROOT, else xcrun's) by
# SHA-256, and an archive whose files are not at hand is "not comparable",
# which fails the gate as a difference does. So does a T that is not
# diverse: t1's and t2's T, and their X, must be different bytes, and t3's X
# an x86-64 command.
#
# The controls (DDC_CONTROLS: `all`, the default; `c-byte`; `none`), each on
# a copy, each of which must make the comparison fail:
#   c-byte    one byte of c's `rt.o`, and one of its `grasm`, in the code
#             section, flipped: DDC FAILED naming that section
#   x-output  X built by t1's T from a copy of the sources with s3's
#             INLINE_LIMIT 32 -> 31, a compiler that works and compiles
#             otherwise: its `rt.o` is not c's
#   trojan    Thompson's attack in stage 1: a copy whose `cmd_build`, asked to
#             build the command from a source that is not its own (no TROJAN
#             file beside main.gr), writes its own bytes. t1's T builds stage
#             1 from it, stage 1 builds stage 2 from it, and stage 2 asked to
#             build the honest source writes itself: c*, a release a
#             compromised chain would publish. c*'s own build of the source
#             is c* -- a self-build check passes it -- and ddc must not
#   x-output and trojan need t1.
#
# Every count is asserted; the last line is "DDC PASSED" or "DDC FAILED".
set -uo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD
. scripts/lib/sdk.sh
. scripts/lib/pack.sh
[ $# -ge 2 ] || { echo "usage: $0 DIST t1|t2|t3..."; exit 2; }
DIST=$(cd "$1" && pwd -P) || exit 2
shift
TS=("$@")
for t in "${TS[@]}"; do
    case "$t" in t1 | t2 | t3) ;; *) echo "usage: T is t1, t2 or t3, not $t"; exit 2 ;; esac
done
CONTROLS=${DDC_CONTROLS:-all}
WORK=${DDC_WORK:-$(mktemp -d "${TMPDIR:-/tmp}/ddc.XXXXXX")}
mkdir -p "$WORK"
[ -n "${DDC_WORK:-}" ] || trap 'rm -rf "$WORK"' EXIT
FAILED=()
fail() { FAILED+=("$*"); echo "  DDC FAILED: $*"; }

# ----- c
[ -f "$DIST/SHA256SUMS" ] || { echo "error: $DIST has no SHA256SUMS"; exit 1; }
(cd "$DIST" && shasum -a 256 -c SHA256SUMS >/dev/null) || { echo "error: $DIST's archives are not SHA256SUMS's"; exit 1; }
ARCHIVES=()
for a in "$DIST"/grasm-*.tar.gz; do
    [ -f "$a" ] || continue
    n=$(basename "$a" .tar.gz)
    [ "$(grep -c " $n.tar.gz\$" "$DIST/SHA256SUMS")" = 1 ] || { echo "error: SHA256SUMS does not list $n.tar.gz"; exit 1; }
    mkdir -p "$WORK/c"
    tar -xzf "$a" -C "$WORK/c" || { echo "error: $a does not unpack"; exit 1; }
    ARCHIVES+=("$n")
done
[ ${#ARCHIVES[@]} -gt 0 ] || { echo "error: no archives in $DIST"; exit 1; }
HEAD=$(pack_commit)
binaries() { # archive name: the binaries ddc compares
    case "$1" in
    *macos-arm64) echo "grasm rt.o grasm-link" ;;
    *) echo "grasm rt.o" ;;
    esac
}
WANT=0
for n in "${ARCHIVES[@]}"; do
    bi="$WORK/c/$n/BUILD-INFO"
    [ -f "$bi" ] || { echo "error: $n has no BUILD-INFO"; exit 1; }
    [ "$(sed -n 's/^commit: //p' "$bi")" = "$HEAD" ] || { echo "error: $n was built from $(sed -n 's/^commit: //p' "$bi"), not this checkout's $HEAD"; exit 1; }
    [ "$(sed -n 's/^uncommitted changes: //p' "$bi")" = "$(pack_dirty)" ] || { echo "error: $n and this tree differ in uncommitted changes"; exit 1; }
    for f in $(binaries "$n"); do WANT=$((WANT + 1)); done
done
echo "c: ${#ARCHIVES[@]} archives (${ARCHIVES[*]}), $WANT binaries, from $HEAD"

# ----- what c was linked against
COMPARABLE=()
for n in "${ARCHIVES[@]}"; do
    bi="$WORK/c/$n/BUILD-INFO"
    tr=$(sed -n 's/^target: //p' "$bi")
    case "$tr" in
    *-apple-darwin)
        want=$(sed -n 's/^macos sdk: .*sha256 //p' "$bi")
        have=$(sdk_digest "$(sdk_default)" 2>/dev/null)
        if [ -n "$want" ] && [ "$want" = "$have" ]; then
            COMPARABLE+=("$n")
        else
            fail "$n: not comparable: the SDK here ($(sdk_default), digest ${have:-none}) is not the one BUILD-INFO names (${want:-none})"
        fi
        ;;
    *-linux-gnu)
        case "$tr" in aarch64-*) r=${GRASM_A64_ROOT:-} ;; *) r=${GRASM_X64_ROOT:-} ;; esac
        ok=yes
        lines=0
        while read -r f h; do
            lines=$((lines + 1))
            p=$([ -n "$r" ] && find "$r" -name "${f%:}" -not -type d 2>/dev/null | LC_ALL=C sort | head -1)
            [ -n "$p" ] && [ "$(shasum -a 256 "$p" | cut -d' ' -f1)" = "$h" ] || ok=no
        done < <(sed -n 's/^sysroot //p' "$bi")
        if [ "$ok" = yes ] && [ "$lines" -ge 3 ]; then
            COMPARABLE+=("$n")
        else
            fail "$n: not comparable: the sysroot here (${r:-none}) is not the one BUILD-INFO names"
        fi
        ;;
    *) fail "$n: BUILD-INFO names no target" ;;
    esac
done

# compare LABEL EXPECTED GOT: one file; counts it, says how it differs.
SAME=0
COMPARED=0
compare() {
    local out
    COMPARED=$((COMPARED + 1))
    if out=$(python3 scripts/ddc_cmp.py "$2" "$3"); then
        SAME=$((SAME + 1))
        return 0
    fi
    fail "$1: $out"
    return 1
}

# The machine's processor, and how an x86-64 command runs here.
MACHINE=$(uname -m)
runner() { # binary: the prefix it runs under
    if [ "$(lipo -archs "$1" 2>/dev/null)" = x86_64 ] && [ "$MACHINE" = arm64 ]; then echo "arch -x86_64"; fi
}

# ----- each T
T_SHA=()
X_SHA=()
for t in "${TS[@]}"; do
    d="$WORK/$t"
    mkdir -p "$d/x"
    tt=$SECONDS
    case "$t" in
    t1) if [ -n "${RUST_FINAL:-}" ]; then
            # T1 from the rust-final kit, checked against its manifest
            # (docs/self-hosting.md §6.36); T2 and T3 build with cargo, on CI.
            (. scripts/lib/rustfinal.sh && rustfinal_stage0 "$d/s0") >"$d/s0.log" 2>&1
        else
            scripts/stage0.sh "$d/s0" >"$d/s0.log" 2>&1
        fi ;;
    t2)
        bin=${DDC_T2_BIN:-}
        if [ -z "$bin" ]; then
            r=$(rustup which --toolchain 1.98.0 rustc 2>/dev/null) && bin=$(dirname "$r")
        fi
        [ -n "$bin" ] || bin="$HOME/.rustup/toolchains/1.98.0-$(uname -m | sed 's/arm64/aarch64/')-apple-darwin/bin"
        [ -x "$bin/rustc" ] && [ -x "$bin/cargo" ] || { fail "t2: no other rustc (DDC_T2_BIN; looked in $bin)"; continue; }
        env -u RUSTUP_TOOLCHAIN PATH="$bin:$PATH" scripts/stage0.sh "$d/s0" >"$d/s0.log" 2>&1
        ;;
    t3) scripts/stage0.sh "$d/s0" x86_64-apple-darwin >"$d/s0.log" 2>&1 ;;
    esac
    if [ ! -x "$d/s0/grasm" ]; then
        fail "$t: T does not build: $(tail -3 "$d/s0.log" | tr '\n' ' ')"
        continue
    fi
    T="$d/s0/grasm"
    R=$(runner "$T")
    # shellcheck disable=SC2086
    if ! GRASM_LINKER=cc $R "$T" build compiler/grasm/src/main.gr --native --no-incremental -o "$d/x/grasm" >"$d/x.log" 2>&1; then
        fail "$t: X does not build: $(tail -3 "$d/x.log" | tr '\n' ' ')"
        continue
    fi
    # shellcheck disable=SC2086
    if ! $R "$d/x/grasm" build compiler/rt/src/main.gr --native -o "$d/x/rt.o" >"$d/xrt.log" 2>&1; then
        fail "$t: X does not build its runtime: $(tail -3 "$d/xrt.log" | tr '\n' ' ')"
        continue
    fi
    tsha=$(shasum -a 256 "$T" | cut -d' ' -f1)
    xsha=$(shasum -a 256 "$d/x/grasm" | cut -d' ' -f1)
    xarch=$(lipo -archs "$d/x/grasm" 2>/dev/null)
    for s in ${T_SHA[@]+"${T_SHA[@]}"}; do [ "$s" = "$tsha" ] && fail "$t: T is the same bytes as an earlier T: not diverse"; done
    for s in ${X_SHA[@]+"${X_SHA[@]}"}; do [ "$s" = "$xsha" ] && fail "$t: X is the same bytes as an earlier T's X: not diverse"; done
    T_SHA+=("$tsha")
    X_SHA+=("$xsha")
    case "$t" in
    t3) [ "$xarch" = x86_64 ] || fail "t3: X is $xarch, not an x86-64 command" ;;
    *) [ "$xarch" = arm64 ] || [ "$(uname -m)" != arm64 ] || fail "$t: X is $xarch, not this machine's" ;;
    esac
    s0=$SAME
    c0=$COMPARED
    per=""
    for n in ${COMPARABLE[@]+"${COMPARABLE[@]}"}; do
        tr=$(sed -n 's/^target: //p' "$WORK/c/$n/BUILD-INFO")
        if ! PACKAGE_NO_VERIFY=1 scripts/stage2_package.sh "$d/x" "$tr" "$d/y" >"$d/y-$n.log" 2>&1; then
            fail "$t $n: Y does not build: $(grep -m1 error "$d/y-$n.log")"
            continue
        fi
        k=0
        for f in $(binaries "$n"); do
            compare "$t $n $f" "$WORK/c/$n/$f" "$d/y/$n/$f" && k=$((k + 1))
        done
        per="$per $n $k,"
        if [ "$(cd "$WORK/c/$n" && ls | LC_ALL=C sort | tr '\n' ' ')" != "$(cd "$d/y/$n" && ls | LC_ALL=C sort | tr '\n' ' ')" ]; then
            fail "$t $n: the archives hold different files"
        fi
        for f in README.md LICENSE NOTICE grasm-language-pack.md; do
            cmp -s "$WORK/c/$n/$f" "$d/y/$n/$f" || fail "$t $n: $f differs"
        done
        if ! diff <(grep -v '^builder: \|^stage 0: ' "$WORK/c/$n/BUILD-INFO") <(grep -v '^builder: \|^stage 0: ' "$d/y/$n/BUILD-INFO") >/dev/null; then
            fail "$t $n: BUILD-INFO differs beyond its builder: $(diff <(grep -v '^builder: \|^stage 0: ' "$WORK/c/$n/BUILD-INFO") <(grep -v '^builder: \|^stage 0: ' "$d/y/$n/BUILD-INFO") | head -2 | tr '\n' ' ')"
        fi
    done
    echo "ddc $t ($(sed -n 's/.*built by scripts\/stage0.sh\(.*\), sha256.*/\1/p' "$d/s0/STAGE0" | sed 's/^, //'); T sha256 ${tsha:0:16}; X $xarch, sha256 ${xsha:0:16}): the same: $((SAME - s0)) of $((COMPARED - c0)) (${per# }) in $((SECONDS - tt)) s"
done

# ----- controls
ctl_n=0
ctl_caught=0
caught() { ctl_caught=$((ctl_caught + 1)); echo "  control $1: caught ($2)"; }
missed() { FAILED+=("control $1: not caught ($2)"); echo "  control $1: NOT CAUGHT ($2)"; }
# The first archive Y holds for t1 (or any T), for the controls to use.
YT=""
for t in t1 "${TS[@]}"; do
    [ -z "$YT" ] && [ -d "$WORK/$t/y" ] && YT=$t
done
HOSTN=""
for n in grasm-macos-arm64 ${COMPARABLE[@]+"${COMPARABLE[@]}"}; do
    [ -z "$HOSTN" ] && [ -n "$YT" ] && [ -f "$WORK/$YT/y/$n/grasm" ] && HOSTN=$n
done
if [ "$CONTROLS" != none ]; then
    ctl_n=$((ctl_n + 1))
    if [ -z "$HOSTN" ]; then
        missed c-byte "no Y to compare with"
    else
        cc="$WORK/ctl-c"
        mkdir -p "$cc"
        got=""
        for f in rt.o grasm; do
            cp "$WORK/c/$HOSTN/$f" "$cc/$f"
            at=$(python3 scripts/ddc_cmp.py --text-section "$cc/$f")
            at=$((at + 64))
            python3 -c "import sys; p=sys.argv[1]; o=int(sys.argv[2]); b=bytearray(open(p,'rb').read()); b[o]^=0x20; open(p,'wb').write(b)" "$cc/$f" "$at"
            out=$(python3 scripts/ddc_cmp.py "$cc/$f" "$WORK/$YT/y/$HOSTN/$f")
            case "$out" in
            "first difference at offset $at "*"in __TEXT,__text;"* | "first difference at offset $at "*"in .text;"*) got="$got $f" ;;
            esac
        done
        if [ "$got" = " rt.o grasm" ]; then caught c-byte "$HOSTN rt.o and grasm: DDC FAILED at the flipped byte, in the code section"; else missed c-byte "found in:${got:- nothing}"; fi
    fi
fi
plant_copy() { # dir: a copy of the sources the command is built from
    mkdir -p "$1/tools"
    cp -R compiler "$1/"
    cp -R tools/tirinterp tools/gfmt "$1/tools/"
    ln -s "$ROOT/packages" "$1/packages"
}
if [ "$CONTROLS" = all ]; then
    T1="$WORK/t1/s0/grasm"
    # x-output
    ctl_n=$((ctl_n + 1))
    if [ ! -x "$T1" ] || [ -z "$HOSTN" ]; then
        missed x-output "needs t1 and its Y"
    else
        p="$WORK/ctl-x"
        plant_copy "$p/src"
        mkdir -p "$p/x"
        if ! python3 scripts/s3_mutate.py "$p/src/compiler/s3/src/main.gr" 'let INLINE_LIMIT = 32' 'let INLINE_LIMIT = 31' >/dev/null; then
            missed x-output "the mutation does not apply"
        elif ! GRASM_LINKER=cc "$T1" build "$p/src/compiler/grasm/src/main.gr" --native --no-incremental -o "$p/x/grasm" >"$p/x.log" 2>&1 ||
            ! "$p/x/grasm" build compiler/rt/src/main.gr --native -o "$p/x/rt.o" >"$p/rt.log" 2>&1; then
            missed x-output "the planted X does not build: $(tail -2 "$p/x.log" "$p/rt.log" | tr '\n' ' ')"
        else
            tr=$(sed -n 's/^target: //p' "$WORK/c/$HOSTN/BUILD-INFO")
            [ "$tr" = aarch64-apple-darwin ] || "$p/x/grasm" build compiler/rt/src/main.gr --native --target "$tr" -o "$p/x/rt.o" >"$p/rt.log" 2>&1
            if out=$(python3 scripts/ddc_cmp.py "$WORK/c/$HOSTN/rt.o" "$p/x/rt.o"); then
                missed x-output "the planted X's rt.o is c's"
            else
                caught x-output "$HOSTN rt.o: $out"
            fi
        fi
    fi
    # trojan
    ctl_n=$((ctl_n + 1))
    if [ ! -x "$T1" ] || [ "$HOSTN" != grasm-macos-arm64 ] || [ "$MACHINE" != arm64 ]; then
        missed trojan "needs t1 and the arm64 macOS archive, on an arm64 Mac"
    else
        q="$WORK/ctl-t"
        plant_copy "$q/src"
        mkdir -p "$q/x1" "$q/x2" "$q/c" "$q/self"
        touch "$q/src/compiler/grasm/src/TROJAN"
        if ! python3 scripts/s3_mutate.py "$q/src/compiler/grasm/src/build.gr" '    let kind = file_kind(out)
    if kind != 0 and kind != 1 {' '    if path.ends_with("compiler/grasm/src/main.gr") and file_kind(loader.parent(path) + "/TROJAN") == 0 {
        match read_bytes(bundle.own_exe()) {
            Ok(me) -> {
                match write_bytes(out, me) {
                    Ok(_) -> {
                        bundle.set_mode(out, 493)
                        print("built `{out}` natively ({me.len()} bytes, Grasm)")
                        return
                    }
                    Err(_) -> ()
                }
            }
            Err(_) -> ()
        }
    }
    let kind = file_kind(out)
    if kind != 0 and kind != 1 {' >/dev/null; then
            missed trojan "the trojan does not apply"
        elif ! GRASM_LINKER=cc "$T1" build "$q/src/compiler/grasm/src/main.gr" --native --no-incremental -o "$q/x1/grasm" >"$q/x1.log" 2>&1 ||
            ! "$q/x1/grasm" build compiler/rt/src/main.gr --native -o "$q/x1/rt.o" >"$q/x1rt.log" 2>&1 ||
            ! MACOSX_DEPLOYMENT_TARGET=12.0 "$q/x1/grasm" build "$q/src/compiler/grasm/src/main.gr" --native --no-incremental -o "$q/x2/grasm" >"$q/x2.log" 2>&1; then
            missed trojan "the trojaned stages do not build: $(tail -2 "$q/x1.log" "$q/x2.log" | tr '\n' ' ')"
        else
            cp "$q/x1/rt.o" "$q/x2/rt.o"
            MACOSX_DEPLOYMENT_TARGET=12.0 "$q/x2/grasm" build compiler/grasm/src/main.gr --native --no-incremental -o "$q/c/grasm" >"$q/c.log" 2>&1
            cp "$q/x1/rt.o" "$q/c/rt.o"
            MACOSX_DEPLOYMENT_TARGET=12.0 "$q/c/grasm" build compiler/grasm/src/main.gr --native --no-incremental -o "$q/self/grasm" >"$q/self.log" 2>&1
            if ! cmp -s "$q/c/grasm" "$q/x2/grasm" || ! cmp -s "$q/self/grasm" "$q/c/grasm"; then
                missed trojan "the planted chain did not reproduce itself, so the control shows nothing"
            elif out=$(python3 scripts/ddc_cmp.py "$q/c/grasm" "$WORK/$YT/y/$HOSTN/grasm"); then
                missed trojan "c* is Y's bytes"
            else
                caught trojan "c* reproduces itself, its self-build is c*; against Y: $out"
            fi
        fi
    fi
fi

echo
echo "ddc: T: ${#TS[@]}   archives: ${#ARCHIVES[@]}   comparable: ${#COMPARABLE[@]}   files compared: $COMPARED   the same: $SAME   controls: $ctl_n   caught: $ctl_caught"
want_files=$((WANT * ${#TS[@]}))
if [ ${#FAILED[@]} -gt 0 ] || [ "$COMPARED" != "$want_files" ] || [ "$SAME" != "$COMPARED" ] || [ "$ctl_caught" != "$ctl_n" ]; then
    [ "$COMPARED" = "$want_files" ] || echo "compared $COMPARED files; ${#TS[@]} T over $WANT binaries is $want_files"
    echo "DDC FAILED"
    exit 1
fi
case "$CONTROLS" in
all) [ "$ctl_n" = 3 ] || { echo "DDC FAILED: $ctl_n controls ran, not 3"; exit 1; } ;;
c-byte) [ "$ctl_n" = 1 ] || { echo "DDC FAILED: $ctl_n controls ran, not 1"; exit 1; } ;;
esac
echo "DDC PASSED"
