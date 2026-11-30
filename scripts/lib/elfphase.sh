# The two phases of a Linux gate (docs/self-hosting.md §6.30): what the
# Mac makes, and what the Linux machine runs and compares.
#
# `ELF_PHASE` chooses:
#
#   (unset)   both, in turn, in one process: produce into the gate's work
#             directory, then check from it. The local path, and
#             `allgates.sh`'s; the machine is the OrbStack one.
#   produce   the Mac's half alone, into `ELF_BUNDLE` (a new or empty
#             directory), sealed with a MANIFEST (`scripts/elfbundle.py`).
#             Needs no machine: the sysroots are `GRASM_A64_ROOT` and
#             `GRASM_X64_ROOT`.
#   check     the machine's half and the comparison alone, from the bundle
#             in `ELF_BUNDLE`, for the targets `ELF_TARGETS` names (all the
#             bundle's by default). On a Linux host the machine is the host.
#
# Each gate's check reads only the bundle, so the local path goes through
# the same hand-over CI does. Sourced after `linux.sh`, with `GRASM` set.

ELF_PHASE=${ELF_PHASE:-}
case "$ELF_PHASE" in
"" | produce | check) ;;
*)
    echo "error: ELF_PHASE=$ELF_PHASE: produce, check, or unset for both"
    exit 1
    ;;
esac

elf_produces() { [ "$ELF_PHASE" != check ]; }
elf_checks() { [ "$ELF_PHASE" != produce ]; }

# Stops the gate as not run when its phases cannot run here: the produce
# phase runs on macOS only (`compiler/s3` and `compiler/link` do), and the
# check needs a machine (`linux_require`).
elf_phase_require() {
    if linux_host && [ "$ELF_PHASE" != check ]; then
        echo "not run: compiler/s3 and compiler/link run on macOS only; on Linux a gate runs its check phase (ELF_PHASE=check ELF_BUNDLE=..., docs/self-hosting.md §6.30)"
        exit "$LINUX_NOT_RUN"
    fi
    if elf_checks; then
        linux_require
    fi
}

# `WORK`: a work directory of the gate's own, removed at the end, when both
# phases run; the bundle itself when one does.
elf_workdir() {
    case "$ELF_PHASE" in
    "")
        WORK=$(linux_workdir)
        trap 'rm -rf "$WORK"' EXIT
        ;;
    produce)
        if [ -z "${ELF_BUNDLE:-}" ]; then
            echo "error: ELF_PHASE=produce needs ELF_BUNDLE=<directory>"
            exit 1
        fi
        if [ -e "$ELF_BUNDLE" ] && [ -n "$(ls -A "$ELF_BUNDLE")" ]; then
            echo "error: ELF_BUNDLE=$ELF_BUNDLE is not empty"
            exit 1
        fi
        mkdir -p "$ELF_BUNDLE" || exit 1
        WORK=$(cd "$ELF_BUNDLE" && pwd -P)
        ;;
    check)
        if [ -z "${ELF_BUNDLE:-}" ] || [ ! -d "$ELF_BUNDLE" ]; then
            echo "error: ELF_PHASE=check needs ELF_BUNDLE=<the produce phase's directory>"
            exit 1
        fi
        WORK=$(cd "$ELF_BUNDLE" && pwd -P)
        ;;
    esac
}

# The LLVM version of the readers a gate uses (`LLVM_READELF=`, Homebrew's
# `llvm@21` by default), or "none".
elf_llvm_version() {
    local v
    v=$("${LLVM_READELF:-/opt/homebrew/opt/llvm@21/bin/llvm-readelf}" --version 2>/dev/null | sed -n 's/.*LLVM version \([0-9][0-9.]*\).*/\1/p' | head -1)
    echo "${v:-none}"
}

# Stops the produce phase of a gate that reads objects with LLVM's tools
# when they are not the version `LINUX_LLVM_VERSION` names: its lines would
# be another reader's.
elf_llvm_require() {
    local v
    v=$(elf_llvm_version)
    if [ "$v" != "$LINUX_LLVM_VERSION" ]; then
        echo "error: the LLVM readers are $v, and the Linux gates are held to LLVM $LINUX_LLVM_VERSION (LLVM_READELF=; docs/self-hosting.md §6.30)"
        exit 1
    fi
}

elf_tree_clean() {
    if git diff --quiet HEAD -- 2>/dev/null; then echo yes; else echo no; fi
}

# Writes the produce phase's state -- the variables named -- into
# `$WORK/state.sh`, and seals the bundle: `elf_bundle_seal GATE LLVM VAR...`,
# LLVM being `llvm` for a gate that reads objects with LLVM's tools or
# `none`. Reads `TG`, `TRIPLE`, `ROOT` and, when set, `RUST_RT`/`RUST_RTP`
# copied into the bundle by `elf_rust_copy`.
elf_bundle_seal() {
    local gate=$1 llvm=$2 i
    shift 2
    ELF_WORK_P=$WORK
    declare -p ELF_WORK_P "$@" >"$WORK/state.sh" || exit 1
    local -a args=(seal "$WORK" --gate "$gate" --targets "${TG[*]}" --commit "$(git rev-parse HEAD)"
        --clean "$(elf_tree_clean)" --macos "$(sw_vers -productVersion 2>/dev/null || echo unknown) $(sw_vers -buildVersion 2>/dev/null)"
        --llvm "$([ "$llvm" = llvm ] && elf_llvm_version || echo none)")
    for i in "${!TG[@]}"; do
        [ -n "${ROOT[$i]:-}" ] && args+=(--sysroot "${TG[$i]}=${ROOT[$i]}")
        # The Rust runtimes the check links with, copied in; a gate that
        # only reads one on the Mac (linkdiff_elf's refusal) ships none.
        case ${RUST_RT[$i]:-} in "$WORK"/*) args+=(--rust "${TG[$i]}=${RUST_RT[$i]}") ;; esac
        case ${RUST_RTP[$i]:-} in "$WORK"/*) args+=(--rust "${TG[$i]}=${RUST_RTP[$i]}") ;; esac
    done
    if ! python3 scripts/elfbundle.py "${args[@]}"; then
        echo "error: the bundle in $WORK cannot be sealed"
        exit 1
    fi
}

# Copies the Rust runtime archive `$2` for triple `$1` into the bundle, as
# `rust/<triple>/<flavour>/libgrasm_rt_abi.a` (`$3`: plain or poison), and
# prints its path there.
elf_rust_copy() {
    local d="$WORK/rust/$1/$3"
    mkdir -p "$d" && cp "$2" "$d/libgrasm_rt_abi.a" && echo "$d/libgrasm_rt_abi.a"
}

# Opens the bundle for the check: refuses it (exit 1) unless
# `scripts/elfbundle.py open` accepts it for gate `$1` (`$2` as for
# `elf_bundle_seal`), then sets `CHK`, the indices into the produce phase's
# `TG` of the targets this check runs. Call after `. "$WORK/state.sh"`, and
# after `linux_machine_tools` when the check runs apart.
elf_bundle_open() {
    local gate=$1 llvm=$2 i t want
    want=${ELF_CHECK_TARGETS:-${TG[*]}}
    CHK=""
    for i in "${!TG[@]}"; do
        for t in $want; do
            [ "$t" = "${TG[$i]}" ] && CHK="$CHK $i"
        done
    done
    for t in $want; do
        case " ${TG[*]} " in
        *" $t "*) ;;
        *)
            echo "error: the bundle was made for ${TG[*]}, not $t"
            exit 1
            ;;
        esac
    done
    local -a args=(open "$WORK" --gate "$gate" --targets "$want" --commit "$(git rev-parse HEAD)"
        --clean "$(elf_tree_clean)" --split "$([ "$ELF_PHASE" = check ] && echo yes || echo no)"
        --llvm "$([ "$llvm" = llvm ] && echo "$LINUX_LLVM_VERSION" || echo none)")
    for i in $CHK; do
        linux_native_require "${TG[$i]}"
        # A gate that links nothing on the Mac (objtest_elf) sets
        # ELF_SYSROOT_CHECK=no: no sysroot crossed.
        [ "${ELF_SYSROOT_CHECK:-yes}" = yes ] && args+=(--sysroot "${TG[$i]}=$(linux_machine_root "${TG[$i]}")")
    done
    python3 scripts/elfbundle.py "${args[@]}" || exit 1
}

# The check's targets: in a check run apart, `ELF_TARGETS` as given (read
# before the state, which holds the produce phase's own); otherwise all of
# the produce phase's.
ELF_CHECK_TARGETS=""
[ "$ELF_PHASE" = check ] && ELF_CHECK_TARGETS=${ELF_TARGETS:-}

# Whether target index `$1` is one this check runs.
elf_chk() {
    case " $CHK " in
    *" $1 "*) return 0 ;;
    esac
    return 1
}

# Whether target `$1` (a name) is one this check runs.
elf_chk_target() {
    local i
    for i in $CHK; do
        [ "${TG[$i]}" = "$1" ] && return 0
    done
    return 1
}

# Of the produce phase's failure lines (`FAILED`), those for the targets
# this check runs: each begins with its target, and a line that begins with
# none belongs to every check.
elf_failed_select() {
    local -a keep=()
    local f first i mine
    for f in ${FAILED[@]+"${FAILED[@]}"}; do
        first=${f%% *}
        mine=1
        for i in "${!TG[@]}"; do
            if [ "$first" = "${TG[$i]}" ]; then
                elf_chk "$i" || mine=0
            fi
        done
        [ "$mine" = 1 ] && keep+=("$f")
    done
    FAILED=(${keep[@]+"${keep[@]}"})
}

# The rows of `batch.txt` for the targets this check runs, into
# `batch-check.txt`, with the produce phase's work directory in them made
# this one's: the target's index is the row's first column, or column `$1`.
elf_batch_select() {
    local col=${1:-1} line
    local -a cols
    : >"$WORK/batch-check.txt"
    while IFS= read -r line; do
        IFS=$'\t' read -ra cols <<<"$line"
        elf_chk "${cols[$((col - 1))]}" || continue
        printf '%s\n' "${line//"$ELF_WORK_P"/$WORK}" >>"$WORK/batch-check.txt"
    done <"$WORK/batch.txt"
}
