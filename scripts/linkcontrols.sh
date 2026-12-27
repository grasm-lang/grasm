#!/usr/bin/env bash
# The linker gates' controls (docs/self-hosting.md, stage S4): each plants one
# fault in a copy of compiler/link's source -- or of codesig's, which signs
# its output -- builds that linker, and runs `scripts/linktest.sh`,
# `scripts/linkdiff.sh` and `scripts/reprotest.sh` with it on a small corner
# of the corpus; the last two put a tool first on PATH instead, a fault in
# how `grasm build --native` links with `cc`. Every gate a control names must
# fail, and fail for the reason it names:
#
#   branch26    every BRANCH26 one instruction past its target
#               -> linktest (the programs run differently), linkdiff (bytes)
#   pageoff12   a load or store's PAGEOFF12 scaled by the wrong size
#               -> linkdiff (bytes). Not linktest here: the three loads it
#               changes in hello are on paths hello never runs
#   gotbind     each GOT entry and bound pointer bound to the next import
#               -> linktest, linkdiff (dyld_info -fixups)
#   sigpage     the signature's hash of the second page wrong
#               -> linktest (codesign -v --strict)
#   dropexport  dead-strip not rooting -exported_symbol, so an `export fn`
#               nothing calls is dropped
#               -> linktest, linkdiff (the export fixture)
#   tlvbind     thread-local descriptors not bound to __tlv_bootstrap
#               -> linkdiff (dyld_info -fixups on the thread-local
#               fixture). Not linktest: dyld writes its own thunk into
#               every descriptor of an image it loads, so a program runs
#               the same with the bind missing; only the image is wrong
#
# The LC_UUID (§6.28):
#   nouuid      `-strip` writes no LC_UUID, as before §6.28
#               -> linkdiff (c), reprotest (an executable without one)
#   pathuuid    the UUID hashes the output's path too, so two identical
#               links under two directories differ
#               -> linkdiff (c), reprotest (not reproducible)
#   constuuid   the UUID hashes nothing, the same whatever the bytes
#               -> linkdiff (c: not the image's hash)
#   ccnouuid    a `strip` first on PATH that adds `-no_uuid`, as the cc
#               path ran it before §6.28
#               -> linkdiff (b: the shipped build has none), reprotest
#   ccdebugmap  a `cc` first on PATH that drops `-Wl,-S`, so ld writes a
#               debug map naming the runtime archive and hashes it into its
#               UUID -> reprotest (the runtime copied elsewhere: not
#               reproducible). Not linkdiff: its own links take the same
#               archive, and its capture runs the real cc
#
# These four reach reprotest through the Rust command, which runs the linker
# GRASM_LINKER names, or cc and strip, with the archive GRASM_RUNTIME names; a
# Grasm command links in its own process and reads neither. With RUST_FINAL
# named, reprotest here runs with the reference -- the kit's grasm and its
# archive (docs/self-hosting.md §6.36, decision (Q2)) -- and else with GRASM.
#
# The relocated install (§6.36): reprotest copies a Grasm command and its
# rt.o to two other installs, whose builds must be the first's bytes. The
# fault is built into a Grasm command -- compiler/grasm, its linker inside
# it -- beside the rt.o the unmutated one makes:
#   rtpathuuid  the UUID hashes the linker's input paths too, the runtime's
#               among them, which is where the command is installed
#               -> reprotest (relocated: not reproducible)
#
# Text stubs (§6.29):
#   tbdnoarm64e a document listing arm64e-macos and not arm64-macos read for
#               arm64-macos, as before §6.29
#               -> linkdiff (e: hello does not link against the arm64e-only
#               SDK)
#   tbdeither   an entry counted when it lists either arm64 kind, whatever
#               its document lists. No stub of the SDK's has an entry that
#               lists one kind and not the other, so only the text-stub
#               fixture shows it -> linkdiff (text stubs: an arm64e-only
#               entry of a document listing both binds)
#   tbdfirstdoc the first document's choice taken for every document in the
#               file -> linkdiff (text stubs: an arm64e-only document
#               re-exported by one listing both gives nothing)
#   tbdinline   a re-exported library read from the document inlined in the
#               stub, never from the SDK's own stub for it, as before §6.29.
#               The SDK's two copies agree, so only the text-stub fixture
#               shows it -> linkdiff (text stubs: the inlined copy's symbol
#               binds)
#
# And a program that is killed, in both builds and every time, which is no
# fault in the linker: linktest runs a killed one again from a new file, once,
# and had taken two killed ones for the same:
#   killed      -> linktest (the program and the side that was killed)
#
# First the unmutated linker passes the three gates on the same programs, and
# the unmutated Grasm command reprotest, so a failure below is the fault's and
# not the corner's.
set -uo pipefail
cd "$(dirname "$0")/.."
GRASM=${GRASM:-./target/release/grasm}
. "$(dirname "$0")/lib/fresh.sh"
. "$(dirname "$0")/lib/pkgcopy.sh"
fresh_or_stop "./target/release/grasm"

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

# The corner: one program, from a directory small enough to collect fast.
export DIRS=examples
export LINK_PROGRAMS='^examples/hello\.gr$'
export GRASM_NO_BUILD=1
export GRASM

# One S3 driver for every run.
S3="$WORK/s3"
if ! "$GRASM" build compiler/s3/src/main.gr --native -o "$S3" >"$WORK/s3-build.log" 2>&1; then
    echo "error: compiler/s3 does not build"
    exit 1
fi
export S3

# reprotest's command for the linker controls: the reference with RUST_FINAL
# named, else GRASM.
. "$(dirname "$0")/lib/rustfinal.sh"
REPRO_GRASM=$GRASM
REPRO_RT=
if [ "$(rustfinal_mode)" = kit ]; then
    rustfinal_ref
    REPRO_GRASM=$REF
    REPRO_RT=$(rustfinal_file libgrasm_rt_abi.a) || exit 1
    echo "reprotest runs with the reference $REPRO_GRASM and $REPRO_RT"
fi

controls=0
caught=0
baseline=0
declare -a MISSED=()

# The linker's source and the packages it depends on, copied where their
# relative paths still hold.
copy_source() {
    rm -rf "$WORK/src"
    # Read from the manifests (scripts/lib/pkgcopy.sh), not listed by hand.
    pkg_copy "$WORK/src" compiler/link
}

# run_gate NAME LINKER GATE: the gate's exit status; its log at $WORK/NAME-GATE.log.
run_gate() {
    local name=$1 linker=$2 gate=$3
    if [ "$(basename "$gate")" = reprotest.sh ]; then
        env LINK="$linker" GRASM="$REPRO_GRASM" ${REPRO_RT:+"GRASM_RUNTIME=$REPRO_RT"} "$gate" >"$WORK/$name-$(basename "$gate" .sh).log" 2>&1
        return
    fi
    LINK="$linker" "$gate" >"$WORK/$name-$(basename "$gate" .sh).log" 2>&1
}

copy_source
if ! "$GRASM" build "$WORK/src/compiler/link/src/main.gr" --native -o "$WORK/link-clean" >"$WORK/build-clean.log" 2>&1; then
    echo "error: compiler/link does not build"
    exit 1
fi
for gate in scripts/linktest.sh scripts/linkdiff.sh scripts/reprotest.sh; do
    if run_gate clean "$WORK/link-clean" "$gate"; then
        baseline=$((baseline + 1))
        echo "baseline: $(basename "$gate" .sh) passes unmutated"
    else
        echo "baseline: $(basename "$gate" .sh) FAILS unmutated; the controls below would prove nothing"
        tail -8 "$WORK/clean-$(basename "$gate" .sh).log" | sed 's/^/    /'
    fi
done

# control NAME FILE OLD NEW -- GATE SYMPTOM ...
control() {
    local name=$1 file=$2 old=$3 new=$4
    shift 5
    copy_source
    if ! python3 scripts/s3_mutate.py "$WORK/src/$file" "$old" "$new"; then
        MISSED+=("$name: the mutation does not apply")
        return
    fi
    local linker="$WORK/link-$name"
    if ! "$GRASM" build "$WORK/src/compiler/link/src/main.gr" --native -o "$linker" >"$WORK/build-$name.log" 2>&1; then
        MISSED+=("$name: the mutated linker does not build")
        sed 's/^/    /' "$WORK/build-$name.log" | head -5
        return
    fi
    expect "$name" "$linker" "$@"
}

# expect NAME LINKER GATE SYMPTOM ...: each gate, run with LINKER, must fail
# with its symptom.
expect() {
    local name=$1 linker=$2
    shift 2
    while [ $# -ge 2 ]; do
        local gate=$1 symptom=$2
        shift 2
        controls=$((controls + 1))
        run_gate "$name" "$linker" "$gate"
        local code=$?
        local log="$WORK/$name-$(basename "$gate" .sh).log"
        if [ "$code" != 0 ] && grep -cF -- "$symptom" "$log" >/dev/null; then
            caught=$((caught + 1))
            echo "caught: $name by $(basename "$gate" .sh) (exit $code; \"$symptom\")"
        elif [ "$code" != 0 ] && grep -cF -- "the link by compiler/link timed out after" "$log" >/dev/null; then
            caught=$((caught + 1))
            echo "caught: $name by $(basename "$gate" .sh) (exit $code; a program ran past the limit)"
        elif [ "$code" != 0 ]; then
            MISSED+=("$name: $(basename "$gate" .sh) failed (exit $code) but not with \"$symptom\"")
            tail -5 "$log" | sed 's/^/    /'
        else
            MISSED+=("$name: $(basename "$gate" .sh) passed with the fault in place")
        fi
    done
}

control branch26 compiler/link/src/apply.gr \
    "delta.shr(2).bit_and(0x3ffffff)" "(delta.shr(2) + 1).bit_and(0x3ffffff)" -- \
    scripts/linktest.sh "FAIL: examples/hello.gr" \
    scripts/linkdiff.sh "not the bytes the native build shipped"

control pageoff12 compiler/link/src/apply.gr \
    "var shift = insn.ushr(30).bit_and(3)" "var shift = insn.ushr(30).bit_and(1)" -- \
    scripts/linkdiff.sh "not the bytes the native build shipped"

control gotbind compiler/link/src/image.gr \
    "v = l.g_import[fx.target[i]].bit_and(0xffffff)" \
    "v = ((l.g_import[fx.target[i]] + 1) % l.imp_g.len()).bit_and(0xffffff)" -- \
    scripts/linktest.sh "FAIL: examples/hello.gr" \
    scripts/linkdiff.sh "dyld_info -fixups -exports differ"

control sigpage packages/codesig/src/main.gr \
    "crypto_hash.sha256_of(image.slice(k * 4096, to))" \
    "crypto_hash.sha256_of(image.slice(k * 4096 + (if k == 1 { 1 } else { 0 }), to))" -- \
    scripts/linktest.sh "codesign -v --strict refuses it"

control dropexport compiler/link/src/deadstrip.gr \
    "    for name in l.exp_list {" "    for name in l.exp_list.slice(0, 0) {" -- \
    scripts/linktest.sh "fixture export" \
    scripts/linkdiff.sh "fixture export"

control tlvbind compiler/link/src/apply.gr \
    "                    if k == state.T_IMPORT {
                        fx.addr.push(pc)" \
    "                    if k == state.T_IMPORT and l.s_flags[si].bit_and(255) == 0x13 {
                        continue
                    } else if k == state.T_IMPORT {
                        fx.addr.push(pc)" -- \
    scripts/linkdiff.sh "fixture tlv — dyld_info -fixups -exports differ"

# The LC_UUID (docs/self-hosting.md §6.28).
control nouuid compiler/link/src/main.gr \
    "            l.strip = true
            i += 1" \
    "            l.strip = true
            l.uuid = false
            i += 1" -- \
    scripts/linkdiff.sh "compiler/link -strip is not the reference with its UUID" \
    scripts/reprotest.sh "no LC_UUID (build)"

control pathuuid compiler/link/src/image.gr \
    "crypto_hash.sha256_of(file.slice(0, sig_off))" \
    "crypto_hash.sha256_of(file.slice(0, sig_off).concat(l.out.to_bytes()))" -- \
    scripts/linkdiff.sh "compiler/link -strip is not the reference with its UUID" \
    scripts/reprotest.sh "NOT REPRODUCIBLE (build)"

control constuuid compiler/link/src/image.gr \
    "crypto_hash.sha256_of(file.slice(0, sig_off))" \
    "crypto_hash.sha256_of(file.slice(0, 0))" -- \
    scripts/linkdiff.sh "compiler/link -strip is not the reference with its UUID"

# shim NAME TOOL BODY -- GATE SYMPTOM ...: TOOL, a script with BODY, first on
# PATH while the gates run with the unmutated linker.
shim() {
    local name=$1 tool=$2 body=$3
    shift 4
    mkdir -p "$WORK/shim-$name"
    printf '#!/bin/bash\n%s\n' "$body" >"$WORK/shim-$name/$tool"
    chmod +x "$WORK/shim-$name/$tool"
    PATH="$WORK/shim-$name:$PATH" expect "$name" "$WORK/link-clean" "$@"
}

# Text stubs (docs/self-hosting.md §6.29).
control tbdnoarm64e compiler/link/src/dylib.gr \
    "        return \"arm64e-macos\"" \
    "        return \"arm64-macos\"" -- \
    scripts/linkdiff.sh "examples/hello.gr — against the arm64e-only SDK, compiler/link failed"

control tbdeither compiler/link/src/dylib.gr \
    "item_ok = target != \"\" and flow_items(value).contains(target)" \
    "item_ok = flow_items(value).contains(target) or (not x64 and (flow_items(value).contains(\"arm64-macos\") or flow_items(value).contains(\"arm64e-macos\")))" -- \
    scripts/linkdiff.sh "text stubs — compiler/link binds _t_both_e, which ld leaves undefined"

control tbdfirstdoc compiler/link/src/dylib.gr \
    "target = targets[d]" "target = targets[0]" -- \
    scripts/linkdiff.sh "text stubs — compiler/link leaves _t_sub_e undefined, which ld binds"

control tbdinline compiler/link/src/dylib.gr \
    "    if l.sdk_dir == \"\" {" "    if l.sdk_dir == \"\" or true {" -- \
    scripts/linkdiff.sh "text stubs — compiler/link binds _t_inl, which ld leaves undefined"

shim ccnouuid strip 'exec /usr/bin/strip -no_uuid "$@"' -- \
    scripts/linkdiff.sh "the shipped file has no LC_UUID" \
    scripts/reprotest.sh "no LC_UUID (cc)"

shim ccdebugmap cc 'a=(); for x in "$@"; do [ "$x" = -Wl,-S ] || a+=("$x"); done; exec /usr/bin/cc "${a[@]}"' -- \
    scripts/reprotest.sh "NOT REPRODUCIBLE (cc)"

mkdir -p "$WORK/killed"
cat >"$WORK/killed/killed.gr" <<'EOF'
extern fn raise(signal: i64) -> i64

fn main() {
    unsafe {
        raise(9)
    }
    print("done")
}
EOF
DIRS="$WORK/killed" LINK_PROGRAMS='' expect killed "$WORK/link-clean" \
    scripts/linktest.sh "killed.gr (Cranelift): the link by cc was ended by signal 9"

# The relocated install. grasm_cmd NAME: compiler/grasm from $WORK/src into
# $WORK/cmd-NAME/grasm, beside the rt.o the unmutated one made.
grasm_cmd() {
    local d="$WORK/cmd-$1"
    mkdir -p "$d"
    if ! "$GRASM" build "$WORK/src/compiler/grasm/src/main.gr" --native --no-incremental -o "$d/grasm" >"$WORK/build-cmd-$1.log" 2>&1; then
        return 1
    fi
    if [ "$1" = clean ]; then
        "$d/grasm" build compiler/rt/src/main.gr --native -o "$d/rt.o" >>"$WORK/build-cmd-$1.log" 2>&1 && [ -f "$d/rt.o" ]
    else
        cp "$WORK/cmd-clean/rt.o" "$d/rt.o"
    fi
}
# relocated NAME: reprotest with $WORK/cmd-NAME/grasm; its status, its log at
# $WORK/NAME-relocated.log.
relocated() {
    env -u LINK -u GRASM_RUNTIME GRASM="$WORK/cmd-$1/grasm" scripts/reprotest.sh >"$WORK/$1-relocated.log" 2>&1
}
rm -rf "$WORK/src"
pkg_copy "$WORK/src" compiler/grasm
if ! grasm_cmd clean; then
    echo "baseline: compiler/grasm and its rt.o do not build; the relocated control would prove nothing"
    sed 's/^/    /' "$WORK/build-cmd-clean.log" | tail -5
elif relocated clean && grep -cE 'relocated \(two other installs\): [1-9][0-9]*   differ: 0' "$WORK/clean-relocated.log" >/dev/null; then
    baseline=$((baseline + 1))
    echo "baseline: reprotest passes the unmutated Grasm command, relocated"
else
    echo "baseline: reprotest FAILS the unmutated Grasm command, or did not relocate it; the control below would prove nothing"
    tail -8 "$WORK/clean-relocated.log" | sed 's/^/    /'
fi
controls=$((controls + 1))
if ! python3 scripts/s3_mutate.py "$WORK/src/compiler/link/src/image.gr" \
    "crypto_hash.sha256_of(file.slice(0, sig_off))" \
    "crypto_hash.sha256_of(file.slice(0, sig_off).concat(l.in_arg.join(\" \").to_bytes()))"; then
    MISSED+=("rtpathuuid: the mutation does not apply")
elif ! grasm_cmd rtpathuuid; then
    MISSED+=("rtpathuuid: the mutated Grasm command does not build")
    sed 's/^/    /' "$WORK/build-cmd-rtpathuuid.log" | head -5
else
    relocated rtpathuuid
    code=$?
    if [ "$code" != 0 ] && grep -cF "NOT REPRODUCIBLE (relocated" "$WORK/rtpathuuid-relocated.log" >/dev/null &&
        ! grep -cF "NOT REPRODUCIBLE (build)" "$WORK/rtpathuuid-relocated.log" >/dev/null; then
        caught=$((caught + 1))
        echo "caught: rtpathuuid by reprotest (exit $code; \"NOT REPRODUCIBLE (relocated\", and not by the build pair)"
    elif [ "$code" != 0 ]; then
        MISSED+=("rtpathuuid: reprotest failed (exit $code) but not with \"NOT REPRODUCIBLE (relocated\" alone")
        tail -5 "$WORK/rtpathuuid-relocated.log" | sed 's/^/    /'
    else
        MISSED+=("rtpathuuid: reprotest passed with the fault in place")
    fi
fi

echo
echo "baseline: $baseline of 4   controls: $controls   caught: $caught"
if [ ${#MISSED[@]} -gt 0 ]; then
    echo
    echo "NOT CAUGHT:"
    printf '  %s\n' "${MISSED[@]}"
    exit 1
fi
[ "$baseline" = 4 ] && [ "$controls" -gt 0 ] && [ "$caught" = "$controls" ]
