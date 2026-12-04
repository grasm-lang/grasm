#!/usr/bin/env bash
# Mutation controls for the Linux gates (docs/self-hosting.md §6.18, stage
# S7): a gate that cannot fail checks nothing.
#
# Each control copies `compiler/` aside, plants one fault (`scripts/
# s3_mutate.py`, which refuses a mutation that matches nothing), builds that
# broken driver, and runs the gate named for it with `S3=` pointing at it,
# stopping at the first program with a problem. The gate must fail, and fail
# for the planted reason: its log must show the symptom that fault produces.
#
# The ELF object (step two), each caught by objtest_elf:
#
#   elf-addend     a call's PLT32 relocation is written with addend 0, not -4,
#                  so it would land four bytes past its function
#   elf-alloc      a function's section lacks SHF_ALLOC, so it would not be
#                  loaded
#   elf-bind       the global functions are written local, `main` among them
#   elf-locals     `.symtab`'s first global is said to be one later than it is
#   elf-lo12       an `add`'s low-twelve-bits relocation is a 64-bit load's,
#                  which scales the offset by eight
#   elf-tprel      the runtime's thread-local getter's high twelve bits of the
#                  offset from the thread pointer are relocated as the low
#                  twelve (the runtime's objects)
#   elf-abbrev     `.debug_info`'s offset into `.debug_abbrev` is left
#                  unrelocated, right in the object and wrong once ld
#                  concatenates the sections of several
#   elf-line       each line sequence starts four bytes into its function
#   elf-stack      no `.note.GNU-stack`, so ld would make the stack executable
#   elf-nondet     the driver writes the clock into every object
#
# The backend and the runtime for Linux (step three):
#
#   elf-pac        a Linux frame returns by `retab`, which is no hint and is
#                  undefined on a processor without pointer authentication
#                  -> objtest_elf (the machine's processor runs it, so no
#                  run would show it)
#   elf-errno      the runtime's `__error` keeps its Darwin name on Linux
#                  -> elfsubset (glibc has no `__error`: no link)
#   elf-tls        the runtime's thread-local getter on arm64 starts from 0
#                  rather than the thread pointer -> elfsubset
#   elf-variadic   `open`'s and `fcntl`'s variadic argument is passed on the
#                  stack, as on Apple's arm64, so each reads 0 from a
#                  register: `open`'s mode is 0, and the bytes conformance
#                  test cannot read back the file it wrote -> elfsubset.
#                  (It planted in `fcntl(F_SETFD, FD_CLOEXEC)` on a pipe, the
#                  processes' test then waiting past the limit, until both
#                  runtimes made Linux pipes with `pipe2(O_CLOEXEC)`,
#                  docs/self-hosting.md §6.35; and a file's mode was not seen
#                  while the programs ran in OrbStack, whose mount of the
#                  Mac's disk did not hold a file's owner to it. On CI's
#                  runners the programs run as a user who is not root.)
#   elf-creat      Linux's runtime takes Darwin's `O_CREAT` -> elfsubset
#   elf-dirent     Linux's runtime reads a directory entry's name where
#                  Darwin's is -> elfrtswap (the Cranelift build with each
#                  runtime)
#   elf-sockopt    Linux's runtime takes Darwin's `SOL_SOCKET` -> elfrtswap
#
# The ELF linker (step four), each caught by linkdiff_elf, against GNU ld's
# bytes:
#
#   link-call26    an arm64 call lands one instruction past its target
#   link-slot      a PLT slot's JUMP_SLOT relocation names the next import
#   link-version   an import's version index is the one before its own, so
#                  it requires the wrong version
#   link-relative  a pointer in arm64 data gets no RELATIVE relocation (its
#                  entry left empty), so it would keep its unrelocated
#                  address (on `examples/ranges.gr`: `hello`'s link has no
#                  such pointer)
#   link-tls       arm64's thread-local offsets are laid out as x86-64's
#                  variant, below the thread pointer
#   link-relro     PT_GNU_RELRO stops a word short of the GOT's end, so the
#                  last slot stays writable
#   link-hash-over compiler/link counts one name more than ld enters into its
#                  symbol hash table, so at a growth point it thinks the
#                  table grown where ld's is not, and writes .dynsym in
#                  another order (on each target, by linkdiff_elf's growth
#                  points, docs/self-hosting.md §6.30)
#   link-hash-under  one name fewer, the other way
#   link-export    `-exported_symbol` read and dropped, so an `export fn` is
#                  not in `.dynsym` where ld's `--export-dynamic-symbol`
#                  puts it (on each target, by linkdiff_elf's exporting
#                  links; the `grasm` command's own `unjournaled_host` is
#                  such an export, docs/self-hosting.md §6.32)
#
# And the glibc floor:
#
#   floor-list     `scripts/glibc_floor.txt` without `hypot`, so a program
#                  calling it requires glibc 2.35 unlisted -> linkdiff_elf
#                  (given the list as ELF_GLIBC_LIST)
#
# The runtime's faults are planted in a copy of `compiler/rt`, which the
# gates are given as `ELF_RT_SRC`; the linker's in a copy of `compiler/link`,
# built and given to the gates as `LINK`. Needs what the gates need
# (scripts/lib/linux.sh); without the machine or the x86-64 root it does
# not run (exit 77).
#
# In two phases (scripts/lib/elfphase.sh, docs/self-hosting.md §6.30). With
# `ELF_PHASE=produce`, on the Mac, each control's broken binary is built and
# its gate's produce phase run into a bundle of its own inside `ELF_BUNDLE`,
# with a row of `controls.tsv` saying which control, target, gate and
# symptom it is. With `ELF_PHASE=check`, on the target's machine, each row
# for the targets `ELF_TARGETS` names has its gate's check run from that
# bundle, and is caught only when the check fails and the symptom is in the
# gate's log, its produce phase's and its check's together. Unset, each
# gate runs both phases at once, as before.
set -uo pipefail
cd "$(dirname "$0")/.."
GRASM=${GRASM:-./target/release/grasm}
. scripts/lib/linux.sh
. scripts/lib/elfphase.sh
elf_phase_require
[ -z "$ELF_PHASE" ] && linux_x64_root_require
. scripts/lib/fresh.sh
elf_produces && fresh_or_stop "./target/release/grasm"

elf_workdir
BLD="$WORK/build"
TABLE="$WORK/controls.tsv"
mkdir -p "$BLD"

controls=0
caught=0
declare -a MISSED=()

# The verdict on one gate's run for control `$1`: gate `$2`, symptom `$3`,
# its exit status `$4` and its log `$5`.
judge() {
    local name=$1 gate=$2 symptom=$3 code=$4 log=$5
    if [ "$code" = 77 ]; then
        MISSED+=("$name: $gate did not run: $(tail -1 "$log")")
    elif [ "$code" != 0 ] && grep -cF -- "$symptom" "$log" >/dev/null; then
        caught=$((caught + 1))
        echo "caught: $name by $gate (exit $code; \"$symptom\")"
    elif [ "$code" != 0 ]; then
        MISSED+=("$name: $gate failed (exit $code) but not with \"$symptom\"; see its last lines below")
        tail -5 "$log" | sed 's/^/    /'
    else
        MISSED+=("$name: $gate passed with the fault in place")
    fi
}

# The target a gate's words name (`ELF_TARGETS=<t>`).
cmd_target() {
    local w
    for w in "$@"; do
        case $w in ELF_TARGETS=*) echo "${w#ELF_TARGETS=}" ;; esac
    done
}

# Runs gate `$2` (words, VAR=value ones first) for control `$1`, which
# must fail with symptom `$3`, the rest being the control's own VAR=value
# words for it. Both phases at once: run and judged here. Produce: the
# gate's produce phase into a bundle of its own, and a row of the table.
gate_run() {
    local name=$1 gatestr=$2 symptom=$3
    shift 3
    local -a cmd
    read -ra cmd <<<"$gatestr"
    local base
    base=$(basename "${cmd[${#cmd[@]} - 1]}" .sh)
    controls=$((controls + 1))
    if [ "$ELF_PHASE" = produce ]; then
        local b
        b="$name-$base-$(cmd_target "${cmd[@]}")"
        env "$@" ELF_PHASE=produce ELF_BUNDLE="$WORK/$b" "${cmd[@]}" >"$WORK/$b.produce.log" 2>&1
        local code=$?
        printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$name" "$(cmd_target "${cmd[@]}")" "$gatestr" "$symptom" "$code" "$b" >>"$TABLE"
        return
    fi
    local log="$WORK/$name-$base.log"
    env "$@" "${cmd[@]}" >"$log" 2>&1
    judge "$name" "$base" "$symptom" $? "$log"
}

# A control that cannot be planted: missed. In the produce phase a row for
# each of its gates says so, so the check counts it missed for its target.
plant_missed() {
    local name=$1 why=$2
    shift 2
    if [ "$ELF_PHASE" = produce ]; then
        local -a cmd
        while [ $# -ge 2 ]; do
            read -ra cmd <<<"$1"
            printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$name" "$(cmd_target "${cmd[@]}")" "$1" "$2" "missed: $why" - >>"$TABLE"
            controls=$((controls + 1))
            shift 2
        done
    fi
    MISSED+=("$name: $why")
}

# control NAME FILE OLD NEW -- GATE SYMPTOM [GATE SYMPTOM] ...
# A gate may start with VAR=value words, set for it alone.
control() {
    local name=$1 file=$2 old=$3 new=$4
    shift 5
    rm -rf "$BLD/src"
    mkdir -p "$BLD/src"
    cp -R compiler "$BLD/src/"
    ln -s "$PWD/packages" "$BLD/src/packages"
    if ! python3 scripts/s3_mutate.py "$BLD/src/$file" "$old" "$new"; then
        plant_missed "$name" "the mutation does not apply" "$@"
        return
    fi
    local driver="$BLD/s3-$name"
    local -a linker=()
    case $file in
    compiler/link/*)
        # The linker's fault: the backend is the checkout's, the linker the
        # mutated one.
        driver="$BLD/s3"
        if [ ! -x "$driver" ] && ! "$GRASM" build compiler/s3/src/main.gr --native -o "$driver" >"$BLD/build-s3.log" 2>&1; then
            plant_missed "$name" "compiler/s3 does not build" "$@"
            return
        fi
        if ! "$GRASM" build "$BLD/src/compiler/link/src/main.gr" --native -o "$BLD/link-$name" >"$BLD/build-$name.log" 2>&1; then
            plant_missed "$name" "the mutated linker does not build" "$@"
            sed 's/^/    /' "$BLD/build-$name.log" | head -5
            return
        fi
        linker=("LINK=$BLD/link-$name")
        ;;
    *)
        if ! "$GRASM" build "$BLD/src/compiler/s3/src/main.gr" --native -o "$driver" >"$BLD/build-$name.log" 2>&1; then
            plant_missed "$name" "the mutated backend does not build" "$@"
            sed 's/^/    /' "$BLD/build-$name.log" | head -5
            return
        fi
        ;;
    esac
    while [ $# -ge 2 ]; do
        gate_run "$name" "$1" "$2" S3="$driver" ELF_RT_SRC="$BLD/src/compiler/rt" S3_STOP_AT_FIRST=1 ${linker[@]+"${linker[@]}"}
        shift 2
    done
}

# The check phase run apart: each row of the produce phase's table for the
# targets named, its gate's check run from its bundle, and judged.
if [ "$ELF_PHASE" = check ]; then
    . "$WORK/state.sh"
    ELF_SYSROOT_CHECK=no
    elf_bundle_open elfcontrols none
    rows=$(grep -c . "$TABLE")
    expect=0
    while IFS=$'\t' read -r name target gatestr symptom status b; do
        elf_chk_target "$target" || continue
        expect=$((expect + 1))
        controls=$((controls + 1))
        read -ra cmd <<<"$gatestr"
        base=$(basename "${cmd[${#cmd[@]} - 1]}" .sh)
        case $status in
        missed:*)
            MISSED+=("$name: ${status#missed: }")
            continue
            ;;
        esac
        log="$WORK/$b.log"
        cp "$WORK/$b.produce.log" "$log"
        code=$status
        if [ "$code" = 0 ]; then
            env ELF_PHASE=check ELF_BUNDLE="$WORK/$b" "${cmd[@]}" >>"$log" 2>&1
            code=$?
        fi
        judge "$name" "$base" "$symptom" "$code" "$log"
    done <"$TABLE"
    echo
    echo "controls: $controls   caught: $caught   missed: ${#MISSED[@]}   (for ${ELF_CHECK_TARGETS:-${TG[*]}}, of $rows produced)"
    if [ ${#MISSED[@]} -gt 0 ]; then
        echo
        echo "MISSED:"
        printf '  %s\n' "${MISSED[@]}"
        exit 1
    fi
    if [ "$rows" -ne 30 ] || [ "$controls" -ne "$expect" ] || [ "$caught" -ne "$controls" ] || [ "$controls" -eq 0 ]; then
        echo "expected the produce phase's 30 controls, this target's caught; it made $rows, and ran $controls and caught $caught"
        exit 1
    fi
    exit 0
fi

E=compiler/elf/src/main.gr
D=compiler/macho/src/dwarf.gr
OBJ="DIRS=examples scripts/objtest_elf.sh"

control elf-addend $E \
    "        return (R_X86_64_PLT32, -4)" "        return (R_X86_64_PLT32, 0)" -- \
    "ELF_TARGETS=x86_64-linux $OBJ" "R_X86_64_PLT32 +0"

control elf-alloc $E \
    "add_sect(s, tn, SHT_PROGBITS, SHF_ALLOC + SHF_EXECINSTR," "add_sect(s, tn, SHT_PROGBITS, SHF_EXECINSTR," -- \
    "ELF_TARGETS=aarch64-linux $OBJ" "flags 0x4"

control elf-bind $E \
    "        sinfo.push(STB_GLOBAL.shl(4).bit_or(STT_FUNC))" "        sinfo.push(STB_LOCAL.shl(4).bit_or(STT_FUNC))" -- \
    "ELF_TARGETS=aarch64-linux $OBJ" "no global function main"

control elf-locals $E \
    "    s.info[stx - 1] = first_global" "    s.info[stx - 1] = first_global + 1" -- \
    "ELF_TARGETS=x86_64-linux $OBJ" "on the wrong side of"

control elf-lo12 $E \
    $'            return R_AARCH64_ADD_ABS_LO12_NC\n' $'            return R_AARCH64_LDST64_ABS_LO12_NC\n' -- \
    "ELF_TARGETS=aarch64-linux $OBJ" "R_AARCH64_LDST64_ABS_LO12_NC"

control elf-tprel $E \
    $'    if kind == macho.R_TPREL_HI12 {\n        return R_AARCH64_TLSLE_ADD_TPREL_HI12' \
    $'    if kind == macho.R_TPREL_HI12 {\n        return R_AARCH64_TLSLE_ADD_TPREL_LO12_NC' -- \
    "ELF_TARGETS=aarch64-linux $OBJ" "TLSLE_ADD_TPREL_LO12_NC"

control elf-abbrev $D \
    $'    d.o_off.push(info.len())\n    d.o_sect.push(DWS_ABBREV)\n    d.o_add.push(0)\n' "" -- \
    "ELF_TARGETS=aarch64-linux $OBJ" "that is not relocated"

control elf-line $D \
    $'        d.a_fn.push(lt.rel_fn[q])\n        d.a_add.push(0)' $'        d.a_fn.push(lt.rel_fn[q])\n        d.a_add.push(4)' -- \
    "ELF_TARGETS=x86_64-linux $OBJ" "ends at"

control elf-stack $E \
    '    let nx = add_sect(s, ".note.GNU-stack", SHT_PROGBITS, 0, 1, empty())' \
    '    let nx = add_sect(s, ".note.GNU-stck", SHT_PROGBITS, 0, 1, empty())' -- \
    "ELF_TARGETS=aarch64-linux $OBJ" "the stack would be executable"

control elf-nondet compiler/s3/src/main.gr \
    '    unit.producer = "grasm compiler/s3"' '    unit.producer = "grasm compiler/s3 at {now_millis()}"' -- \
    "ELF_TARGETS=aarch64-linux $OBJ" "two compilations differ"

# The backend and the runtime for Linux (step three):
SUB="DIRS=spec/conformance scripts/elfsubset.sh"
SWAP="DIRS=spec/conformance scripts/elfrtswap.sh"

control elf-pac compiler/aarch64/src/emit.gr \
    $'        try word(e, mach.A_AUTIASP, -1, -1, -1, 0, 0)\n        try word(e, mach.A_RET, -1, -1, -1, 0, 0)' \
    $'        try word(e, mach.A_RETAB, -1, -1, -1, 0, 0)' -- \
    "ELF_TARGETS=aarch64-linux $OBJ" "not the hint forms Linux frames use"

control elf-errno compiler/s3/src/main.gr \
    '    if linux and lib and name == "__error" {' '    if false and lib and name == "__error" {' -- \
    "ELF_TARGETS=x86_64-linux ELF_PROGRAMS=hello DIRS=examples scripts/elfsubset.sh" "undefined reference to"

control elf-tls compiler/aarch64/src/leaves.gr \
    "    try put(l, mach.A_MRS_TP, 0, -1, -1, 0)" "    try put(l, mach.A_MOVZ, 0, -1, -1, 0)" -- \
    "ELF_TARGETS=aarch64-linux ELF_PROGRAMS=hello DIRS=examples scripts/elfsubset.sh" "FAILED:"

control elf-variadic compiler/aarch64/src/isel.gr \
    "        fixed = variadic_fixed(vrt[f.imm[i]])" "        fixed = -1" -- \
    "ELF_TARGETS=aarch64-linux ELF_PROGRAMS=L-LIB-BYTES $SUB" "FAILED:"

control elf-creat compiler/rt/os/linux.gr \
    "pub let O_CREAT = 64" "pub let O_CREAT = 512" -- \
    "ELF_TARGETS=x86_64-linux ELF_PROGRAMS=L-LIB-FS $SUB" "FAILED:"

control elf-dirent compiler/rt/os/linux.gr \
    "pub let DIRENT_NAME = 19" "pub let DIRENT_NAME = 21" -- \
    "ELF_TARGETS=aarch64-linux ELF_PROGRAMS=L-LIB-FS $SWAP" "FAILED:"

control elf-sockopt compiler/rt/os/linux.gr \
    "pub let SOL_SOCKET = 1" "pub let SOL_SOCKET = 65535" -- \
    "ELF_TARGETS=x86_64-linux ELF_PROGRAMS=L-LIB-NET.gr $SWAP" "FAILED:"

# The ELF linker (step four):
L=compiler/link/src/elflink.gr
LD="DIRS=examples ELF_PROGRAMS=hello scripts/linkdiff_elf.sh"

control link-call26 $L \
    $'                        let disp = target - p\n' $'                        let disp = target - p + 4\n' -- \
    "ELF_TARGETS=aarch64-linux $LD" ".text: contents differ"

control link-slot $L \
    "rd.put64(out, e + 8, l.g_dyn[g].shl(32).bit_or(if x64 { X_JUMP_SLOT } else { A_JUMP_SLOT }))" \
    "rd.put64(out, e + 8, (l.g_dyn[g] + 1).shl(32).bit_or(if x64 { X_JUMP_SLOT } else { A_JUMP_SLOT }))" -- \
    "ELF_TARGETS=x86_64-linux $LD" ".rela.plt: contents differ"

control link-version $L \
    "        l.g_vidx[g] = found" "        l.g_vidx[g] = if found > 2 { found - 1 } else { found }" -- \
    "ELF_TARGETS=aarch64-linux $LD" ".gnu.version: contents differ"

control link-relative $L \
    $'                    if t == A_ABS64 {\n                        rd.put64(out, p_off, sv + a)\n                        if alloc {' \
    $'                    if t == A_ABS64 {\n                        rd.put64(out, p_off, sv + a)\n                        if false {' -- \
    "ELF_TARGETS=aarch64-linux DIRS=examples ELF_PROGRAMS=ranges scripts/linkdiff_elf.sh" ".rela.dyn: contents differ"

control link-tls $L \
    "                        let tp = sv + a - (l.tls_addr - align_up(16, first_tls_align(l, relro_secs)))" \
    "                        let tp = sv + a - l.tls_size - l.tls_addr" -- \
    "ELF_TARGETS=aarch64-linux $LD" ".text: contents differ"

control link-relro $L \
    "    l.relro_end = d2" "    l.relro_end = d2 - 8" -- \
    "ELF_TARGETS=x86_64-linux $LD" "GNU_RELRO"

control link-hash-over $L \
    "    let count = names.len()" "    let count = names.len() + 1" -- \
    "ELF_TARGETS=aarch64-linux $LD" ".dynsym: contents differ" \
    "ELF_TARGETS=x86_64-linux $LD" ".dynsym: contents differ"

control link-hash-under $L \
    "    let count = names.len()" "    let count = names.len() - 1" -- \
    "ELF_TARGETS=aarch64-linux $LD" ".dynsym: contents differ" \
    "ELF_TARGETS=x86_64-linux $LD" ".dynsym: contents differ"

control link-export compiler/link/src/elfmain.gr \
    "            l.exports.push(a[i + 1])" "            let _dropped = a[i + 1]" -- \
    "ELF_TARGETS=aarch64-linux $LD" "(exported) (export_uncalled) — not GNU ld's bytes" \
    "ELF_TARGETS=x86_64-linux $LD" "(exported) (export_uncalled) — not GNU ld's bytes"

# The glibc floor: a list without `hypot`, and a program that calls it.
grep -v '^hypot' scripts/glibc_floor.txt >"$WORK/floor-list.txt"
gate_run floor-list "ELF_GLIBC_LIST=$WORK/floor-list.txt ELF_TARGETS=x86_64-linux DIRS=spec/conformance ELF_PROGRAMS=L-LIB-MATH scripts/linkdiff_elf.sh" \
    "hypot@GLIBC_2.35 -- above the floor 2.34" S3_STOP_AT_FIRST=1

# The produce phase run apart ends with the table, sealed.
if [ "$ELF_PHASE" = produce ]; then
    TG=(aarch64-linux x86_64-linux)
    echo "controls produced: $controls   for aarch64-linux: $(awk -F'\t' '$2 == "aarch64-linux"' "$TABLE" | wc -l | tr -d ' ')   for x86_64-linux: $(awk -F'\t' '$2 == "x86_64-linux"' "$TABLE" | wc -l | tr -d ' ')   not planted: ${#MISSED[@]}"
    declare -a ROOT=()
    elf_bundle_seal elfcontrols none TG
    [ "$controls" -eq 30 ] || { echo "expected 30 controls, produced $controls"; exit 1; }
    exit 0
fi

echo
echo "controls: $controls   caught: $caught   missed: ${#MISSED[@]}"
if [ ${#MISSED[@]} -gt 0 ]; then
    echo
    echo "MISSED:"
    printf '  %s\n' "${MISSED[@]}"
    exit 1
fi
if [ "$controls" -ne 30 ] || [ "$caught" -ne 30 ]; then
    echo "expected 30 controls caught, ran $controls and caught $caught"
    exit 1
fi
exit 0
