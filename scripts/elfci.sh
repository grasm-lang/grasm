#!/usr/bin/env bash
# The five Linux gates on CI (docs/self-hosting.md §6.30,
# `.github/workflows/elf.yml`): each gate's produce phase on the macOS
# runner, its check phase on the Linux runner of its target, with the
# bundles between them.
#
#   scripts/elfci.sh sysroot <dir>           on a Linux runner: pack its
#                                            sysroot (linux_sysroot_pack)
#   scripts/elfci.sh produce <group> <dir>   on the macOS runner: the produce
#                                            phases of one group's gates,
#                                            each into <dir>/<gate>
#   scripts/elfci.sh check <target> <dir>    on the target's Linux runner:
#                                            the check phase of every gate
#                                            whose bundle is in <dir>
#
# The groups: `subset` (elfsubset), `objects` (objtest_elf, linkdiff_elf),
# `swap` (elfrtswap, elfcontrols), three macOS jobs of about the same time.
# Each gate runs as `allgates.sh` runs one -- the script itself, its output
# to a log, one line of its counts -- and here a gate that does not run
# (exit 77) fails the job, since on CI everything has to run.
#
# `ELF_CHECK_IMAGE=<image@sha256:...>` runs `sysroot` and `check` in that
# container instead of on the runner: the switch, one line of the
# workflow, to check against the toolchain of another Ubuntu release
# (decision 2 of §6.30). The packages it installs are the ones
# `scripts/elf_container_packages.txt` names, each with its version.
set -uo pipefail
cd "$(dirname "$0")/.."

gates_of() {
    case $1 in
    subset) echo "elfsubset" ;;
    objects) echo "objtest_elf linkdiff_elf" ;;
    swap) echo "elfrtswap elfcontrols" ;;
    *) return 1 ;;
    esac
}

# Runs `$@` in the container `ELF_CHECK_IMAGE` names, as this script with
# the same arguments, the checkout and the runner's temporary directory
# mounted where they are here, after installing the pinned packages; or
# answers 1 when no image is named.
in_container() {
    [ -n "${ELF_CHECK_IMAGE:-}" ] || return 1
    [ "${ELF_IN_CONTAINER:-}" = 1 ] && return 1
    docker run --rm --privileged -e ELF_IN_CONTAINER=1 -e ELF_TARGETS="${ELF_TARGETS:-}" \
        -v "$PWD:$PWD" -v "${RUNNER_TEMP:-/tmp}:${RUNNER_TEMP:-/tmp}" -w "$PWD" "$ELF_CHECK_IMAGE" \
        bash -c 'scripts/elfci.sh container-setup && scripts/elfci.sh "$@"' elfci "$@"
    exit $?
}

# Inside the container: the packages `scripts/elf_container_packages.txt`
# names, each at its version, and nothing else.
container_setup() {
    local -a pkgs=()
    local name ver
    while read -r name ver; do
        case "$name" in '' | '#'*) continue ;; esac
        if [ -z "$ver" ]; then
            echo "error: scripts/elf_container_packages.txt names $name without a version"
            return 1
        fi
        pkgs+=("$name=$ver")
    done <scripts/elf_container_packages.txt
    if [ ${#pkgs[@]} -eq 0 ]; then
        echo "error: scripts/elf_container_packages.txt pins no package; a container check needs its toolchain named"
        return 1
    fi
    apt-get update -q && DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends "${pkgs[@]}"
}

# One gate, as allgates runs it: its line, and its log in `$2`.
run_gate() {
    local name=$1 log=$2
    shift 2
    printf '%-14s ' "$name"
    "$@" >"$log" 2>&1
    local code=$?
    local note
    note=$(grep -hE '[a-z-]+: [0-9]+.*[a-z-]+: [0-9]+' "$log" | tail -1)
    if [ "$code" = 0 ]; then
        echo "PASS  ${note:-ok}"
    elif [ "$code" = 77 ]; then
        echo "NOT RUN  $(tail -1 "$log")"
    else
        echo "FAIL  (exit $code) $log"
    fi
    return "$code"
}

cmd=${1:-}
case "$cmd" in
container-setup)
    container_setup
    exit $?
    ;;
sysroot)
    [ $# -eq 2 ] || { echo "usage: scripts/elfci.sh sysroot <dir>"; exit 2; }
    in_container "$@"
    . scripts/lib/linux.sh
    linux_sysroot_pack "$2" || exit 1
    cat "$2/SYSROOT"
    ;;
produce)
    [ $# -eq 3 ] || { echo "usage: scripts/elfci.sh produce <group> <dir>"; exit 2; }
    gates=$(gates_of "$2") || { echo "no group $2: subset, objects or swap"; exit 2; }
    mkdir -p "$3"
    failed=0
    for g in $gates; do
        if ! run_gate "$g" "$3/$g.produce.log" env ELF_PHASE=produce ELF_BUNDLE="$3/$g" "scripts/$g.sh"; then
            failed=1
            tail -40 "$3/$g.produce.log"
        fi
    done
    exit "$failed"
    ;;
check)
    [ $# -eq 3 ] || { echo "usage: scripts/elfci.sh check <target> <dir>"; exit 2; }
    in_container "$@"
    t=$2
    dir=$(cd "$3" && pwd -P)
    failed=0
    ran=0
    : >"$dir/results-$t.txt"
    for g in objtest_elf elfsubset elfrtswap linkdiff_elf elfcontrols; do
        if [ ! -f "$dir/$g/MANIFEST" ]; then
            echo "$g: no bundle in $dir" | tee -a "$dir/results-$t.txt"
            failed=1
            continue
        fi
        ran=$((ran + 1))
        line=$(run_gate "$g" "$dir/$g-$t.log" env ELF_PHASE=check ELF_BUNDLE="$dir/$g" ELF_TARGETS="$t" "scripts/$g.sh")
        code=$?
        echo "$line" | tee -a "$dir/results-$t.txt"
        [ "$code" = 0 ] || failed=1
        # The whole log, folded, for whoever reads the run.
        echo "::group::$g ($t) log"
        cat "$dir/$g-$t.log"
        echo "::endgroup::"
    done
    echo "$t: gates run: $ran of 5   failed or not run: $(grep -cv ' PASS  ' "$dir/results-$t.txt")" | tee -a "$dir/results-$t.txt"
    exit "$failed"
    ;;
*)
    echo "usage: scripts/elfci.sh sysroot <dir> | produce <group> <dir> | check <target> <dir>"
    exit 2
    ;;
esac
