#!/usr/bin/env bash
# `linkdiff` for Linux (docs/self-hosting.md §6.18, stage S7): the Grasm
# linker's ELF executables against GNU ld's, on the same inputs.
#
# For every fourth program of the subset (`scripts/s3_subset.py`), for each
# of `aarch64-linux` and `x86_64-linux`, two links: the Grasm backend's
# object (`s3 --target <t>`) and the Cranelift build's (`grasm build
# --native --target <triple>`), each with the Grasm runtime built for Linux
# (`linux_rt_build`) and `compiler/link`'s `_start`, glibc's `libm.so.6`
# and `libc.so.6`:
#
#   * `compiler/link -sysroot <root> <object> -interpose <runtime>
#     -dead_strip -strip` on the Mac, the C library read from the machine's
#     own root (arm64, through OrbStack's mount) or from `GRASM_X64_ROOT`;
#   * GNU ld in the machine, `-pie -z now -z relro --hash-style=gnu
#     --gc-sections --build-id=none -s`, the same files in the same order,
#     the runtime's names bound by `--defsym` (the x86-64 cross ld for
#     x86-64);
#
# and the two executables must be the same bytes. A difference is named
# part by part (`scripts/elfcmp.py`: the headers, the program headers, each
# section header and each section's bytes). Each link is made twice, and
# must be the same bytes both times.
#
# The glibc floor: the newest GLIBC_ version each of the linker's
# executables requires (`.gnu.version_r`) is the oldest glibc that runs it.
# It must be 2.34 (`__libc_start_main@@GLIBC_2.34`), but for an import of a
# function `scripts/glibc_floor.txt` lists with a newer default version
# (`linux_glibc_floor`); the gate prints the newest over its links and each
# listed function's count.
#
# The hash table's growth points (docs/self-hosting.md §6.30): ld writes
# `.dynsym` in the order of its symbol hash table, whose size depends on
# how many names the link enters, and compiler/link counts them by ld's
# rules to know it. So, for each target, `examples/hello.gr`'s Grasm-backend
# object is linked with a padding object of names (`scripts/elf_pad.py`),
# sized by compiler/link's own count (`-print-hash-count`) so that the link
# holds exactly the last count before ld's table grows and the first after,
# at the first two of its growth points hello does not already pass (on
# CI's glibc 2.39 that is 12285 and 12286 names, where the table grows to
# 32749 entries, and 24561 and 24562, where it grows to 65521), each count
# asserted, and each link must be ld's bytes. A count wrong by any amount,
# either way, makes one link of a pair differ.
#
# The exports (docs/self-hosting.md §6.32): `scripts/fixtures/link/
# export_uncalled.gr`, whose `export fn` nothing in the program calls, and
# `export_called.gr`, whose the program calls too, each linked by
# compiler/link with `-exported_symbol <name>` and by ld with
# `--export-dynamic-symbol=<name>`, twice the same and ld's bytes. The `grasm`
# command exports `unjournaled_host` so that its runtime never journals the
# command's own reads (§6.22, decision (2)); on Linux that export is this.
#
# What the linker does not link yet must be refused, never written wrong:
# the Rust runtime's archive (unwind tables, section groups) is linked once
# per target and must be refused with the reason; a link without `-strip`
# must be refused (no symbol table or debug sections yet); an executable
# that links no shared library (`-nostdlib`), and on x86-64 one of nothing
# but code (`scripts/elf_pad.py --start`), which `-z separate-code` would
# lay out with no read-only data after the code, must be refused by name
# -- each was a panic until 2026-11-30 (docs/self-hosting.md §6.30).
#
# Needs the OrbStack machine and `GRASM_X64_ROOT` (scripts/lib/linux.sh);
# without them it does not run (exit 77). Counts are derived and asserted.
# `LINK=` and `S3=` test those binaries; `ELF_TARGETS=`, `ELF_PROGRAMS=`
# (every matching program, not every fourth) and `ELF_RT_A64=`/`ELF_RT_X64=`
# as for `scripts/elfsubset.sh`; `S3_STOP_AT_FIRST=1` stops at the first
# difference (the controls, `scripts/elfcontrols.sh`).
#
# In two phases (scripts/lib/elfphase.sh, docs/self-hosting.md §6.30): the
# Mac's half (`ELF_PHASE=produce`) and GNU ld's links and the bytes
# compared (`ELF_PHASE=check`), with a bundle between them; unset, both in
# turn.
set -uo pipefail
cd "$(dirname "$0")/.."
GRASM=${GRASM:-./target/release/grasm}
. scripts/lib/linux.sh
. scripts/lib/elfphase.sh
elf_phase_require
. scripts/lib/fresh.sh
elf_produces && fresh_or_stop "./target/release/grasm"
# The Rust side -- the Cranelift build, the Rust runtime and its archives --
# is the Rust reference, named and checked, never the command under test
# (docs/self-hosting.md §6.36, decision (Q2)); GRASM builds the subject.
. "$(dirname "$0")/lib/rustfinal.sh"
# Only the produce phase builds anything; the check phase, on a Linux host
# with no Rust build, runs what was produced and needs no reference.
if elf_produces; then
    rustfinal_ref
    NATIVE_GRASM=$REF
fi
. scripts/lib/corpus.sh
CORPUS_DIRS=${DIRS:-$CORPUS_DIRS}
elf_produces && corpus_require

elf_workdir
case "$ELF_PHASE" in
"")
    linux_x64_root
    linux_a64_root
    ;;
produce) linux_link_roots ;;
esac
. scripts/lib/s3.sh
. scripts/lib/link.sh
if elf_produces; then
    s3_driver
    link_driver
    elf_llvm_require
    TARGETS=${ELF_TARGETS:-aarch64-linux x86_64-linux}
    # shellcheck disable=SC2206
    TG=($TARGETS)
    CARGO_OUT=${CARGO_TARGET_DIR:-./target}
    declare -a TRIPLE=() ROOT=() RUST_RT=() GRASM_RT=() START=()
    for i in "${!TG[@]}"; do
        t=${TG[$i]}
        case $t in
        aarch64-linux) triple=aarch64-unknown-linux-gnu; var=ELF_RT_A64; arch=aarch64; ROOT[$i]=$A64_ROOT ;;
        x86_64-linux) triple=x86_64-unknown-linux-gnu; var=ELF_RT_X64; arch=x86_64; ROOT[$i]=$X64_ROOT ;;
        *) echo "error: ELF_TARGETS names $t"; exit 1 ;;
        esac
        TRIPLE[$i]=$triple
        if [ -z "${!var:-}" ]; then
            if [ "$(rustfinal_mode)" = checkout ] && [ "${GRASM_NO_BUILD:-}" != 1 ] && ! cargo build --release -q -p grasm_rt_abi --target "$triple"; then
                echo "error: the runtime for $triple does not build (rustup target add $triple)"
                exit 1
            fi
            if [ "$(rustfinal_mode)" = kit ]; then
                RUST_RT[$i]=$(rustfinal_file "$triple/libgrasm_rt_abi.a") || exit 1
            else
                RUST_RT[$i]="$(cd "$CARGO_OUT/$triple/release" && pwd -P)/libgrasm_rt_abi.a"
            fi
        else
            RUST_RT[$i]=${!var}
        fi
        [ -f "${RUST_RT[$i]}" ] || { echo "error: ${RUST_RT[$i]} is missing"; exit 1; }
        GRASM_RT[$i]="$WORK/rt-$t.o"
        if ! linux_rt_build "$t" "${GRASM_RT[$i]}"; then
            echo "error: the Grasm runtime for $t does not build:"
            sed 's/^/  /' "${GRASM_RT[$i]}.log" | head -20
            exit 1
        fi
        if ! linux_defsyms "${GRASM_RT[$i]}" "$WORK/defsyms-$t.txt"; then
            echo "error: the Grasm runtime for $t defines no runtime name"
            exit 1
        fi
        START[$i]="$WORK/start-$t.o"
        if ! "$LINK" -start-object "$arch" -o "${START[$i]}" >"$WORK/start.log" 2>&1; then
            echo "error: compiler/link does not write _start for $arch: $(head -1 "$WORK/start.log")"
            exit 1
        fi
    done

    s3_collect
    linux_filter_programs
    STOP=${S3_STOP_AT_FIRST:-}
    stopped=0
    declare -a CHOSEN=() LINKED=() SAME=() DIFFER=() FLOOR_MAX=() REFUSED=() TWICE=()
    declare -a FAILED=()
    for i in "${!TG[@]}"; do
        CHOSEN[$i]=0; LINKED[$i]=0; SAME[$i]=0; DIFFER[$i]=0; FLOOR_MAX[$i]=none; REFUSED[$i]=0; TWICE[$i]=0
    done
    : >"$WORK/batch.txt"

    # The Mac's half: compile, and link with compiler/link.
    in_n=0
    for k in "${!S3_SRC[@]}"; do
        [ "${S3_RULE[$k]}" = in ] || continue
        in_n=$((in_n + 1))
        if [ -z "${ELF_PROGRAMS:-}" ] && [ $((in_n % 4)) -ne 1 ]; then
            continue
        fi
        src=${S3_SRC[$k]}
        for i in "${!TG[@]}"; do
            t=${TG[$i]}
            d="$WORK/p/$t/$k"
            mkdir -p "$d"
            CHOSEN[$i]=$((CHOSEN[$i] + 1))
            if ! "$S3" "${S3_TIR[$k]}" -o "$d/s.o" --target "$t" >"$d/s3.log" 2>&1; then
                FAILED+=("$t $src — the Grasm backend does not compile it: $(head -1 "$d/s3.log")")
                continue
            fi
            if ! "$REF" build "$src" --native --target "${TRIPLE[$i]}" -o "$d/c.o" >"$d/c.log" 2>&1 || [ ! -f "$d/c.o" ]; then
                FAILED+=("$t $src — the Cranelift build for ${TRIPLE[$i]} fails: $(head -1 "$d/c.log")")
                continue
            fi
            for w in s c; do
                if ! nice -n 10 "$LINK" -sysroot "${ROOT[$i]}" "$d/$w.o" -interpose "${GRASM_RT[$i]}" -dead_strip -strip \
                    -o "$d/$w.g" >"$d/$w.glog" 2>&1; then
                    FAILED+=("$t $src ($w) — compiler/link does not link it: $(head -2 "$d/$w.glog" | tr '\n' ' ')")
                    continue
                fi
                LINKED[$i]=$((LINKED[$i] + 1))
                if nice -n 10 "$LINK" -sysroot "${ROOT[$i]}" "$d/$w.o" -interpose "${GRASM_RT[$i]}" -dead_strip -strip \
                    -o "$d/$w.g2" >/dev/null 2>&1 && cmp -s "$d/$w.g" "$d/$w.g2"; then
                    TWICE[$i]=$((TWICE[$i] + 1))
                else
                    FAILED+=("$t $src ($w) — linked twice, two executables")
                fi
                rm -f "$d/$w.g2"
                if ! linux_glibc_floor "$d/$w.g" "$WORK/listed-$t.txt" >"$d/$w.floor"; then
                    FAILED+=("$t $src ($w) — $(cat "$d/$w.floor")")
                fi
                v=$LINUX_GLIBC_NEWEST
                if [ "$v" != none ] && { [ "${FLOOR_MAX[$i]}" = none ] || linux_version_newer "$v" "${FLOOR_MAX[$i]}"; }; then
                    FLOOR_MAX[$i]=$v
                fi
                printf '%s\t%s\t%s\t%s\n' "$i" "$k" "$d" "$w" >>"$WORK/batch.txt"
            done
        done
        if [ -n "$STOP" ] && [ "${#FAILED[@]}" -gt 0 ]; then
            stopped=1
            break
        fi
    done

    # What is not linked yet is refused: the Rust runtime's archive, and a link
    # without -strip.
    for i in "${!TG[@]}"; do
        t=${TG[$i]}
        obj=$(awk -F'\t' -v i="$i" '$1 == i && $4 == "c" { print $3 "/c.o"; exit }' "$WORK/batch.txt")
        [ -n "$obj" ] || continue
        "$LINK" -sysroot "${ROOT[$i]}" "$obj" "${RUST_RT[$i]}" -dead_strip -strip -o "$WORK/rust-$t.x" >"$WORK/rust-$t.log" 2>&1
        code=$?
        if [ "$code" = 1 ] && grep -q 'unwind tables (.eh_frame) are not linked yet' "$WORK/rust-$t.log" && [ ! -e "$WORK/rust-$t.x" ]; then
            REFUSED[$i]=$((REFUSED[$i] + 1))
        else
            FAILED+=("$t — the Rust runtime's archive was not refused for its unwind tables (exit $code: $(head -1 "$WORK/rust-$t.log"))")
        fi
        "$LINK" -sysroot "${ROOT[$i]}" "$obj" -interpose "${GRASM_RT[$i]}" -dead_strip -o "$WORK/nostrip-$t.x" >"$WORK/nostrip-$t.log" 2>&1
        code=$?
        if [ "$code" = 1 ] && grep -q 'written stripped only' "$WORK/nostrip-$t.log" && [ ! -e "$WORK/nostrip-$t.x" ]; then
            REFUSED[$i]=$((REFUSED[$i] + 1))
        else
            FAILED+=("$t — a link without -strip was not refused (exit $code: $(head -1 "$WORK/nostrip-$t.log"))")
        fi
        "$LINK" -nostdlib "$obj" -interpose "${GRASM_RT[$i]}" -dead_strip -strip -o "$WORK/nolib-$t.x" >"$WORK/nolib-$t.log" 2>&1
        code=$?
        if [ "$code" = 1 ] && grep -q 'an executable that links no shared library is not linked yet' "$WORK/nolib-$t.log" && [ ! -e "$WORK/nolib-$t.x" ]; then
            REFUSED[$i]=$((REFUSED[$i] + 1))
        else
            FAILED+=("$t — a link of no shared library was not refused (exit $code: $(head -1 "$WORK/nolib-$t.log"))")
        fi
        if [ "$t" = x86_64-linux ]; then
            if python3 scripts/elf_pad.py x86_64 0 "$WORK/codeonly-$t.o" --start >"$WORK/codeonly-$t.log" 2>&1; then
                "$LINK" -nostart -sysroot "${ROOT[$i]}" "$WORK/codeonly-$t.o" -dead_strip -strip -o "$WORK/codeonly-$t.x" >"$WORK/codeonly-$t.log" 2>&1
                code=$?
            else
                code=-1
            fi
            if [ "$code" = 1 ] && grep -q 'with no read-only section after the code is not written yet' "$WORK/codeonly-$t.log" && [ ! -e "$WORK/codeonly-$t.x" ]; then
                REFUSED[$i]=$((REFUSED[$i] + 1))
            else
                FAILED+=("$t — an executable of nothing but code was not refused (exit $code: $(head -1 "$WORK/codeonly-$t.log"))")
            fi
        fi
    done

    # The growth points: hello and a padding object, counted to each. ld's
    # table holds 4051, 4093, 8191, 16381, 32749, 65521, 131071 entries in
    # turn, each until more than three quarters full (bfd/hash.c).
    SIZES="4051 4093 8191 16381 32749 65521 131071"
    declare -a GROWN=() GPOINTS=()
    if ! "${FRONT:-$GRASM}" tir examples/hello.gr >"$WORK/hello.tir" 2>"$WORK/hello.tir.log"; then
        FAILED+=("examples/hello.gr emits no TIR for the growth points: $(head -1 "$WORK/hello.tir.log")")
    fi
    for i in "${!TG[@]}"; do
        t=${TG[$i]}
        GROWN[$i]=0
        d="$WORK/p/$t/growth"
        mkdir -p "$d"
        if ! "$S3" "$WORK/hello.tir" -o "$d/base.o" --target "$t" >"$d/s3.log" 2>&1; then
            FAILED+=("$t the growth points — the Grasm backend does not compile examples/hello.gr: $(head -1 "$d/s3.log")")
            continue
        fi
        c0=$("$LINK" -print-hash-count -sysroot "${ROOT[$i]}" "$d/base.o" -interpose "${GRASM_RT[$i]}" -dead_strip -strip -o "$d/base.x" 2>&1 |
            sed -n 's/^hash table: \([0-9]*\) names, size [0-9]*$/\1/p')
        if [ -z "$c0" ]; then
            FAILED+=("$t the growth points — compiler/link -print-hash-count says no count for hello")
            continue
        fi
        local_points=()
        prev=""
        for size in $SIZES; do
            if [ -n "$prev" ] && [ ${#local_points[@]} -lt 4 ] && [ $((prev * 3 / 4)) -ge "$c0" ]; then
                local_points+=("$((prev * 3 / 4)):$prev" "$((prev * 3 / 4 + 1)):$size")
            fi
            prev=$size
        done
        if [ ${#local_points[@]} -ne 4 ]; then
            FAILED+=("$t the growth points — hello holds $c0 names, past all but $((${#local_points[@]} / 2)) of ld's growth points")
            continue
        fi
        GPOINTS[$i]="${local_points[0]%%:*}, ${local_points[1]%%:*}, ${local_points[2]%%:*} and ${local_points[3]%%:*}"
        for gp in "${local_points[@]}"; do
            n=${gp%%:*}
            want=${gp#*:}
            w="h$n"
            k=$((n - c0))
            if [ "$k" -lt 0 ]; then
                FAILED+=("$t the growth point $n — hello alone holds $c0 names, past it")
                continue
            fi
            cp "$d/base.o" "$d/$w.o"
            if ! python3 scripts/elf_pad.py "${t%-linux}" "$k" "$d/$w.pad.o" >"$d/$w.padlog" 2>&1; then
                FAILED+=("$t the growth point $n — scripts/elf_pad.py: $(head -1 "$d/$w.padlog")")
                continue
            fi
            said=$("$LINK" -print-hash-count -sysroot "${ROOT[$i]}" "$d/$w.o" "$d/$w.pad.o" -interpose "${GRASM_RT[$i]}" -dead_strip -strip \
                -o "$d/$w.g" 2>&1)
            if [ "$said" != "hash table: $n names, size $want" ]; then
                FAILED+=("$t the growth point $n — compiler/link says \"$said\", not $n names in a table of $want")
                continue
            fi
            if "$LINK" -sysroot "${ROOT[$i]}" "$d/$w.o" "$d/$w.pad.o" -interpose "${GRASM_RT[$i]}" -dead_strip -strip -o "$d/$w.g2" >/dev/null 2>&1 &&
                cmp -s "$d/$w.g" "$d/$w.g2"; then
                GROWN[$i]=$((GROWN[$i] + 1))
            else
                FAILED+=("$t the growth point $n — linked twice, two executables")
            fi
            rm -f "$d/$w.g2"
            printf '%s\t%s\t%s\t%s\n' "$i" "growth" "$d" "$w" >>"$WORK/batch.txt"
        done
    done

    # The exports: each fixture's Grasm-backend object, linked exporting its
    # one `export fn`.
    declare -a EXPORTED=()
    for i in "${!TG[@]}"; do
        t=${TG[$i]}
        EXPORTED[$i]=0
        d="$WORK/p/$t/export"
        mkdir -p "$d"
        for pair in export_uncalled:fixture_uncalled export_called:fixture_called; do
            w=${pair%%:*}
            sym=${pair#*:}
            src=scripts/fixtures/link/$w.gr
            if ! "${FRONT:-$GRASM}" tir "$src" >"$d/$w.tir" 2>"$d/$w.tir.log" ||
                ! "$S3" "$d/$w.tir" -o "$d/$w.o" --target "$t" >"$d/$w.s3.log" 2>&1; then
                FAILED+=("$t $src (exported) — the Grasm backend does not compile it: $(cat "$d/$w.tir.log" "$d/$w.s3.log" 2>/dev/null | head -1)")
                continue
            fi
            if ! "$LINK" -sysroot "${ROOT[$i]}" "$d/$w.o" -interpose "${GRASM_RT[$i]}" -dead_strip -exported_symbol "$sym" -strip \
                -o "$d/$w.g" >"$d/$w.glog" 2>&1; then
                FAILED+=("$t $src (exported) — compiler/link does not link it: $(head -2 "$d/$w.glog" | tr '\n' ' ')")
                continue
            fi
            if "$LINK" -sysroot "${ROOT[$i]}" "$d/$w.o" -interpose "${GRASM_RT[$i]}" -dead_strip -exported_symbol "$sym" -strip \
                -o "$d/$w.g2" >/dev/null 2>&1 && cmp -s "$d/$w.g" "$d/$w.g2"; then
                EXPORTED[$i]=$((EXPORTED[$i] + 1))
            else
                FAILED+=("$t $src (exported) — linked twice, two executables")
            fi
            rm -f "$d/$w.g2"
            echo "$sym" >"$d/$w.export"
            printf '%s\t%s\t%s\t%s\n' "$i" "export" "$d" "$w" >>"$WORK/batch.txt"
        done
    done

    # The Mac's half ends here: its state into the bundle.
    DIRS=${DIRS:-}
    ELF_PROGRAMS=${ELF_PROGRAMS:-}
    elf_bundle_seal linkdiff_elf llvm TG TRIPLE STOP stopped CHOSEN LINKED SAME DIFFER FLOOR_MAX REFUSED TWICE \
        GROWN GPOINTS EXPORTED FAILED S3_SRC DIRS ELF_PROGRAMS
fi
elf_checks || exit 0

. "$WORK/state.sh"
[ "$ELF_PHASE" = check ] && linux_machine_tools
elf_bundle_open linkdiff_elf llvm
for i in "${!TG[@]}"; do
    GRASM_RT[$i]="$WORK/rt-${TG[$i]}.o"
    START[$i]="$WORK/start-${TG[$i]}.o"
done
elf_failed_select
elf_batch_select

# The machine's half, in one start of it: GNU ld's links.
{
    echo '#!/bin/bash'
    for i in $CHK; do
        echo "TG[$i]=${TG[$i]}; GRT[$i]='${GRASM_RT[$i]}'; ST[$i]='${START[$i]}'; DS[$i]='$WORK/defsyms-${TG[$i]}.txt'"
    done
    cat <<EOF
X64_LD='$X64_LD'; XR='$X64_ROOT'; XL='$X64_LIB'
FLAGS="-pie -z now -z relro --hash-style=gnu --gc-sections --build-id=none -s"
while IFS="\$(printf '\t')" read -r i k d w; do
    pad=""
    [ -f "\$d/\$w.pad.o" ] && pad="\$d/\$w.pad.o"
    exp=""
    [ -f "\$d/\$w.export" ] && exp="--export-dynamic-symbol=\$(cat "\$d/\$w.export")"
    if [ "\${TG[\$i]}" = aarch64-linux ]; then
        nice -n 10 ld \$FLAGS \$exp -dynamic-linker /lib/ld-linux-aarch64.so.1 "\${ST[\$i]}" "\$d/\$w.o" \$pad "\${GRT[\$i]}" /lib/aarch64-linux-gnu/libm.so.6 /lib/aarch64-linux-gnu/libc.so.6 @"\${DS[\$i]}" -o "\$d/\$w.ld" >"\$d/\$w.ldlog" 2>&1 || echo "exit \$?" >>"\$d/\$w.ldlog"
    else
        nice -n 10 "\$X64_LD" \$FLAGS \$exp -dynamic-linker /lib64/ld-linux-x86-64.so.2 -rpath-link "\$XR\$XL" "\${ST[\$i]}" "\$d/\$w.o" \$pad "\${GRT[\$i]}" "\$XR\$XL/libm.so.6" "\$XR\$XL/libc.so.6" @"\${DS[\$i]}" -o "\$d/\$w.ld" >"\$d/\$w.ldlog" 2>&1 || echo "exit \$?" >>"\$d/\$w.ldlog"
    fi
done <"$WORK/batch-check.txt"
EOF
} >"$WORK/machine.sh"
chmod +x "$WORK/machine.sh"
if [ "$stopped" = 0 ] && [ -s "$WORK/batch-check.txt" ]; then
    linux_run "$WORK/machine.sh"
fi

# The bytes.
declare -a GROWN_SAME=() EXPORT_SAME=()
for i in "${!TG[@]}"; do GROWN_SAME[$i]=0; EXPORT_SAME[$i]=0; done
while IFS=$'\t' read -r i k d w; do
    [ "$stopped" = 1 ] && break
    t=${TG[$i]}
    if [ "$k" = growth ]; then
        src="examples/hello.gr with ${w#h} names"
    elif [ "$k" = export ]; then
        src="scripts/fixtures/link/$w.gr (exported)"
    else
        src=${S3_SRC[$k]}
    fi
    if [ -s "$d/$w.ldlog" ] || [ ! -f "$d/$w.ld" ]; then
        FAILED+=("$t $src ($w) — GNU ld does not link it: $(head -2 "$d/$w.ldlog" | tr '\n' ' ')")
        continue
    fi
    if cmp -s "$d/$w.g" "$d/$w.ld"; then
        if [ "$k" = growth ]; then
            GROWN_SAME[$i]=$((GROWN_SAME[$i] + 1))
        elif [ "$k" = export ]; then
            EXPORT_SAME[$i]=$((EXPORT_SAME[$i] + 1))
        else
            SAME[$i]=$((SAME[$i] + 1))
        fi
    else
        [ "$k" = growth ] || [ "$k" = export ] || DIFFER[$i]=$((DIFFER[$i] + 1))
        FAILED+=("$t $src ($w) — not GNU ld's bytes")
        what="the Grasm backend's object"
        [ "$w" = c ] && what="the Cranelift object"
        [ "$k" = growth ] && what="the Grasm backend's object and a padding object, at a growth point of ld's hash table"
        [ "$k" = export ] && what="the Grasm backend's object, its export fn exported"
        echo "DIFFERENT: $t $src ($what)"
        python3 scripts/elfcmp.py "$d/$w.g" "$d/$w.ld" | head -12 | sed 's/^/  /'
        if [ -n "$STOP" ]; then
            stopped=1
        fi
    fi
done <"$WORK/batch-check.txt"

echo
for i in $CHK; do
    echo "${TG[$i]}: programs: ${CHOSEN[$i]} ($([ -z "${ELF_PROGRAMS:-}" ] && echo "every fourth of the subset" || echo "those ELF_PROGRAMS names"))   linked by compiler/link: ${LINKED[$i]}   twice the same: ${TWICE[$i]}   GNU ld's bytes: ${SAME[$i]}   different: ${DIFFER[$i]}   newest glibc required: ${FLOOR_MAX[$i]} (floor $LINUX_GLIBC_FLOOR; above it, as listed: $(linux_glibc_listed "$WORK/listed-${TG[$i]}.txt"))   refused as not linked yet: ${REFUSED[$i]} of $([ "${TG[$i]}" = x86_64-linux ] && echo 4 || echo 3)"
    echo "${TG[$i]}: at the hash table's growth points (hello padded to ${GPOINTS[$i]:-no} names by compiler/link's count): linked twice the same: ${GROWN[$i]:-0}   GNU ld's bytes: ${GROWN_SAME[$i]} of 4"
    echo "${TG[$i]}: exported (scripts/fixtures/link/export_uncalled.gr and export_called.gr, -exported_symbol and --export-dynamic-symbol): linked twice the same: ${EXPORTED[$i]:-0}   GNU ld's bytes: ${EXPORT_SAME[$i]} of 2"
done
# Which ld each target was compared against; a check of one target names
# its own alone.
against=""
for i in $CHK; do
    if [ "${TG[$i]}" = aarch64-linux ]; then
        against="$against${against:+ and }$(linux_run sh -c 'ld --version | head -1') (arm64)"
    else
        against="$against${against:+ and }$(linux_run sh -c "'$X64_LD' --version | head -1") (x86-64)"
    fi
done
echo "against $against"
if [ ${#FAILED[@]} -gt 0 ]; then
    echo
    echo "FAILED:"
    printf '  %s\n' "${FAILED[@]}" | head -80
fi
if [ "$stopped" = 1 ]; then
    echo
    echo "stopped at the first failure (S3_STOP_AT_FIRST); the counts above are partial"
    exit 1
fi
[ ${#FAILED[@]} -eq 0 ] || exit 1
for i in $CHK; do
    if [ "${LINKED[$i]}" -ne $((2 * CHOSEN[$i])) ] || [ "${SAME[$i]}" -ne "${LINKED[$i]}" ] || [ "${TWICE[$i]}" -ne "${LINKED[$i]}" ]; then
        echo "${TG[$i]}: ${SAME[$i]} of ${LINKED[$i]} links compared equal, of $((2 * CHOSEN[$i])) wanted"
        exit 1
    fi
    want=$([ "${TG[$i]}" = x86_64-linux ] && echo 4 || echo 3)
    if [ "${REFUSED[$i]}" -ne "$want" ]; then
        echo "${TG[$i]}: ${REFUSED[$i]} of $want refusals checked"
        exit 1
    fi
    if [ "${GROWN[$i]:-0}" -ne 4 ] || [ "${GROWN_SAME[$i]}" -ne 4 ]; then
        echo "${TG[$i]}: ${GROWN_SAME[$i]} of 4 growth-point links GNU ld's bytes"
        exit 1
    fi
    if [ "${EXPORTED[$i]:-0}" -ne 2 ] || [ "${EXPORT_SAME[$i]}" -ne 2 ]; then
        echo "${TG[$i]}: ${EXPORT_SAME[$i]} of 2 exporting links GNU ld's bytes"
        exit 1
    fi
    if [ -z "${ELF_PROGRAMS:-}" ] && [ "${CHOSEN[$i]}" -lt $((S3_SUBSET_FLOOR / 4)) ]; then
        echo "${TG[$i]}: only ${CHOSEN[$i]} programs linked; every fourth of the subset's floor is $((S3_SUBSET_FLOOR / 4))"
        exit 1
    fi
    [ "${SAME[$i]}" -gt 0 ] || { echo "${TG[$i]}: nothing was compared"; exit 1; }
done
exit 0
