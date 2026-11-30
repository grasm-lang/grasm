# What the Linux gates share (docs/self-hosting.md §6.18, stage S7): the
# machine Linux runs in, the x86-64 C library and linker for it, and, on CI
# (§6.30), the Linux host a gate's check phase runs on.
#
# Linux runs in an OrbStack machine on this Mac (the owner's decision,
# 2026-11-03), `ubuntu` unless `GRASM_LINUX_MACHINE` names another: arm64,
# with OrbStack's Rosetta for x86-64. Everything is built on the Mac and run
# in the machine from where it lies, through OrbStack's mount of the Mac's
# `/Users` and `/private`, so nothing is written to the machine's own
# filesystem; a gate's work directory is `mktemp -d` resolved through
# `/private`, which the machine sees at the same path.
#
# A gate that needs the machine and cannot reach it does not run: it says
# why on its last line and exits 77, which `allgates.sh` counts as not run.
# The machine is never started or stopped by a gate -- it must be running --
# so OrbStack is left as it was found.
#
# The x86-64 half needs an x86-64 glibc to run on and an x86-64 GNU ld to
# link the reference with, which the machine does not have. They are
# Ubuntu's arm64 cross packages, unpacked into a directory on the Mac and
# not installed in the machine (the owner's decision, 2026-11-04), named by
# `GRASM_X64_ROOT`; `linux_x64_root_make <dir>` makes one.

LINUX_MACHINE=${GRASM_LINUX_MACHINE:-ubuntu}
LINUX_NOT_RUN=77
LINUX_TIMEOUT=""
command -v timeout >/dev/null 2>&1 && LINUX_TIMEOUT="timeout 60"

# The version of LLVM's readers (`llvm-readelf`, `llvm-objdump`,
# `llvm-dwarfdump`, `llvm-nm`) the Linux gates are held to: Homebrew's
# `llvm@21`, here and on the macOS runner (§6.30). A bundle made with
# another is refused.
LINUX_LLVM_VERSION=21.1.8

# Whether this is a Linux host: CI's runners, where a gate's check phase
# (scripts/lib/elfphase.sh) runs on the host itself, with its own C
# library and GNU tools, rather than in the OrbStack machine.
linux_host() {
    [ "$(uname -s)" = Linux ]
}

# Stops the gate as not run when the machine cannot be reached. On a Linux
# host the machine is the host, which needs gcc, ld, readelf, python3 and
# timeout.
linux_require() {
    if linux_host; then
        local tool
        for tool in gcc ld readelf python3 timeout; do
            if ! command -v "$tool" >/dev/null 2>&1; then
                echo "not run: this Linux host has no $tool (docs/self-hosting.md §6.30)"
                exit "$LINUX_NOT_RUN"
            fi
        done
        return 0
    fi
    if ! command -v orb >/dev/null 2>&1; then
        echo "not run: OrbStack's \`orb\` is not installed, and the Linux gates run in its machine \`$LINUX_MACHINE\` (docs/self-hosting.md §6.18)"
        exit "$LINUX_NOT_RUN"
    fi
    if ! orb list 2>/dev/null | awk -v m="$LINUX_MACHINE" '$1 == m && $2 == "running" { found = 1 } END { exit !found }'; then
        echo "not run: the OrbStack machine \`$LINUX_MACHINE\` is not running (a gate never starts it; docs/self-hosting.md §6.18)"
        exit "$LINUX_NOT_RUN"
    fi
    # Bounded: once, a first `orb` call hung for twenty minutes and answered
    # at once when tried again.
    local try
    for try in 1 2 3; do
        if $LINUX_TIMEOUT orb -m "$LINUX_MACHINE" true >/dev/null 2>&1; then
            return 0
        fi
    done
    echo "not run: the OrbStack machine \`$LINUX_MACHINE\` does not answer"
    exit "$LINUX_NOT_RUN"
}

# Runs a command in the machine: on a Linux host, here.
linux_run() {
    if linux_host; then
        "$@"
    else
        orb -m "$LINUX_MACHINE" "$@"
    fi
}

# Stops the gate as not run when target `$1` cannot be checked in this
# machine: on a Linux host, a target of another instruction set. (In the
# OrbStack machine arm64 is native and x86-64 runs through the cross root
# and Rosetta.)
linux_native_require() {
    linux_host || return 0
    local m
    m=$(uname -m)
    if [ "${1%-linux}" != "$m" ]; then
        echo "not run: this Linux host is $m, and $1's programs are checked on a ${1%-linux} host (docs/self-hosting.md §6.30)"
        exit "$LINUX_NOT_RUN"
    fi
}

# The root of the C library the machine links target `$1`'s references
# against, as this shell reads it: the host's own on a Linux host, else the
# machine's root through OrbStack's mount (`A64_ROOT`) or `X64_ROOT`.
linux_machine_root() {
    if linux_host; then
        echo /
    elif [ "$1" = aarch64-linux ]; then
        echo "$A64_ROOT"
    else
        echo "$X64_ROOT"
    fi
}

# What a check phase run apart needs of the machine: `X64_*` as
# `linux_x64_root` sets them, and `A64_ROOT`. On a Linux host the x86-64
# commands keep their shape with the host's root: its ld, its crt files and
# libraries under /usr/lib/x86_64-linux-gnu, and a program run directly
# rather than through the cross loader (§6.30).
linux_machine_tools() {
    if linux_host; then
        X64_ROOT=""
        X64_LIB=/usr/lib/x86_64-linux-gnu
        X64_LD="$WORK/x64-ld"
        X64_RUN=""
        printf '#!/bin/sh\nexec ld "$@"\n' >"$X64_LD"
        chmod +x "$X64_LD"
        A64_ROOT=/
        return 0
    fi
    linux_x64_root
    linux_a64_root
}

# A work directory both the Mac and the machine see at the same path.
linux_workdir() {
    local d
    d=$(mktemp -d)
    (cd "$d" && pwd -P)
}

# Stops the gate as not run when `GRASM_X64_ROOT` does not name the
# unpacked x86-64 cross packages. A gate that only runs other gates (the
# controls) calls it too, so a missing root reads as not run there and not
# as every control missed.
linux_x64_root_require() {
    local root=${GRASM_X64_ROOT:-}
    if [ -z "$root" ] || [ ! -x "$root/usr/x86_64-linux-gnu/lib/ld-linux-x86-64.so.2" ] ||
        [ ! -x "$root/usr/bin/x86_64-linux-gnu-ld" ]; then
        echo "not run: GRASM_X64_ROOT does not name the unpacked x86-64 cross packages (make one with \`linux_x64_root_make <dir>\` from scripts/lib/linux.sh; docs/self-hosting.md §6.18)"
        exit "$LINUX_NOT_RUN"
    fi
}

# For a produce phase run apart (scripts/lib/elfphase.sh), which links on
# the Mac and runs nothing: `X64_ROOT` and `A64_ROOT`, the sysroots
# `compiler/link` reads, from `GRASM_X64_ROOT` and `GRASM_A64_ROOT` (what
# `linux_sysroot_pack` packs, or the roots the local path uses), for the
# targets `ELF_TARGETS` names. Stops the gate when one holds no `libc.so.6`
# where `compiler/link` looks.
linux_link_roots() {
    local v t root ma
    for v in ${ELF_TARGETS:-aarch64-linux x86_64-linux}; do
        case $v in
        aarch64-linux) t=A64; ma=aarch64-linux-gnu ;;
        x86_64-linux) t=X64; ma=x86_64-linux-gnu ;;
        *) echo "error: ELF_TARGETS names $v"; exit 1 ;;
        esac
        eval "root=\${GRASM_${t}_ROOT:-}"
        if [ -z "$root" ] || { [ ! -f "$root/lib/$ma/libc.so.6" ] && [ ! -f "$root/usr/lib/$ma/libc.so.6" ] &&
            [ ! -f "$root/usr/$ma/lib/libc.so.6" ]; }; then
            echo "error: GRASM_${t}_ROOT does not name a sysroot holding $ma's libc.so.6 (linux_sysroot_pack; docs/self-hosting.md §6.30)"
            exit 1
        fi
        eval "${t}_ROOT=\$(cd \"\$root\" && pwd -P)"
    done
}

# Packs, on a Linux host, the sysroot `compiler/link -sysroot` reads for
# the host's own triple into `$1`: `lib/<multiarch>/` holding `libc.so.6`,
# `libm.so.6` and the loader -- the two libraries it adds after its inputs
# and the one their DT_NEEDED entries name, which it reads as ld does and
# would skip without a word if missing -- copied with links resolved, and
# `$1/SYSROOT` saying what they are and what the host's tools are.
linux_sysroot_pack() {
    local m ma loader f
    m=$(uname -m)
    case $m in
    aarch64) ma=aarch64-linux-gnu; loader=ld-linux-aarch64.so.1 ;;
    x86_64) ma=x86_64-linux-gnu; loader=ld-linux-x86-64.so.2 ;;
    *) echo "error: no Linux target for $m"; return 1 ;;
    esac
    mkdir -p "$1/lib/$ma" || return 1
    for f in libc.so.6 libm.so.6 "$loader"; do
        cp -L "/lib/$ma/$f" "$1/lib/$ma/$f" || return 1
    done
    {
        echo "triple $m-linux"
        for f in libc.so.6 libm.so.6 "$loader"; do
            echo "sha256 $f $(sha256sum "$1/lib/$ma/$f" | cut -d' ' -f1)"
        done
        echo "os $(. /etc/os-release && echo "$PRETTY_NAME")"
        echo "kernel $(uname -r)"
        echo "glibc $(ldd --version 2>/dev/null | head -1)"
        echo "ld $(ld --version | head -1)"
        echo "readelf $(readelf --version | head -1)"
        echo "gcc $(gcc --version | head -1)"
        dpkg-query -W -f 'package ${Package} ${Version} ${Architecture}\n' libc6 libc6-dev binutils gcc libgcc-s1 2>/dev/null
    } >"$1/SYSROOT"
}

# Stops the gate as not run when the x86-64 root is missing; otherwise sets
# `X64_ROOT`, `X64_LIB` (its C library's directory, as the machine sees it
# under the root), `X64_LD` and `X64_RUN` (scripts that run, in the machine,
# its ld with the root as the system root, and a program through its
# dynamic loader).
linux_x64_root() {
    linux_x64_root_require
    X64_ROOT=$(cd "$GRASM_X64_ROOT" && pwd -P)
    X64_LIB=/usr/x86_64-linux-gnu/lib
    X64_LD="$WORK/x64-ld"
    X64_RUN="$WORK/x64-run"
    cat >"$X64_LD" <<EOF
#!/bin/sh
LD_LIBRARY_PATH=$X64_ROOT/usr/lib/aarch64-linux-gnu exec $X64_ROOT/usr/bin/x86_64-linux-gnu-ld --sysroot=$X64_ROOT "\$@"
EOF
    cat >"$X64_RUN" <<EOF
#!/bin/sh
exec $X64_ROOT$X64_LIB/ld-linux-x86-64.so.2 --library-path $X64_ROOT$X64_LIB "\$@"
EOF
    chmod +x "$X64_LD" "$X64_RUN"
}

# Stops the gate as not run when the machine's own root cannot be read from
# the Mac; otherwise sets `A64_ROOT` to it: the arm64 C library
# `compiler/link -sysroot` reads, the files the machine's ld reads.
# OrbStack mounts a machine's root at `~/OrbStack/<machine>`;
# `GRASM_A64_ROOT` names another.
linux_a64_root() {
    A64_ROOT=${GRASM_A64_ROOT:-$HOME/OrbStack/$LINUX_MACHINE}
    if [ ! -f "$A64_ROOT/lib/aarch64-linux-gnu/libc.so.6" ]; then
        echo "not run: the machine's root is not readable from the Mac at $A64_ROOT (GRASM_A64_ROOT; docs/self-hosting.md §6.18)"
        exit "$LINUX_NOT_RUN"
    fi
    A64_ROOT=$(cd "$A64_ROOT" && pwd -P)
}

# Whether version `$1` (2.34) is newer than version `$2`.
linux_version_newer() {
    awk -v a="$1" -v b="$2" 'BEGIN {
        n = split(a, x, "."); m = split(b, y, ".")
        for (k = 1; k <= (n > m ? n : m); k++) {
            if ((x[k] + 0) != (y[k] + 0)) { exit !((x[k] + 0) > (y[k] + 0)) }
        }
        exit 1
    }'
}

# The glibc floor (docs/self-hosting.md §6.18): the oldest glibc a Linux
# executable of Grasm's runs on is the newest version among its imports'
# (`.gnu.version_r`), 2.34 for `__libc_start_main`; a newer one only for the
# functions `scripts/glibc_floor.txt` lists, each with its version
# (`ELF_GLIBC_LIST=` names another list: the controls').
LINUX_GLIBC_FLOOR=2.34
LINUX_GLIBC_LIST=${ELF_GLIBC_LIST:-scripts/glibc_floor.txt}

# Checks executable `$1` against the floor: answers 0, appending each listed
# import above the floor it needs to `$2` (`name version`) and setting
# `LINUX_GLIBC_NEWEST` to the newest version it requires; or 1, saying why
# on stdout -- an import above the floor that is not listed with its version,
# or no GLIBC_ version at all.
linux_glibc_floor() {
    local out
    LINUX_GLIBC_NEWEST=none
    if ! out=$(python3 scripts/elfcmp.py --floor "$LINUX_GLIBC_FLOOR" "$LINUX_GLIBC_LIST" "$1" 2>&1); then
        echo "its versions cannot be read: $out"
        return 1
    fi
    LINUX_GLIBC_NEWEST=$(awk '$1 == "newest" { print $2 }' <<<"$out")
    awk '$1 == "listed" { print $2, $3 }' <<<"$out" >>"$2"
    if grep -c '^above ' <<<"$out" >/dev/null; then
        echo "requires $(awk '$1 == "above" { printf "%s@GLIBC_%s ", $2, $3 }' <<<"$out")-- above the floor $LINUX_GLIBC_FLOOR, and not so listed in $LINUX_GLIBC_LIST"
        return 1
    fi
    if [ "$LINUX_GLIBC_NEWEST" = none ] || [ -z "$LINUX_GLIBC_NEWEST" ]; then
        echo "requires no GLIBC_ version: the floor cannot be read"
        return 1
    fi
}

# The listed imports file `$1` collected, summed: `fmod 2.38 in 13 links,
# hypot 2.35 in 3`; or "none".
linux_glibc_listed() {
    if [ ! -s "$1" ]; then
        echo none
        return
    fi
    sort "$1" | uniq -c | awk '{ printf "%s%s %s in %d link%s", (NR > 1 ? ", " : ""), $2, $3, $1, ($1 == 1 ? "" : "s") }'
}

# The packages `GRASM_X64_ROOT` holds, fetched by the machine's apt from its
# own sources (no root needed, nothing installed) and unpacked into `$1`.
LINUX_X64_PACKAGES="libc6-amd64-cross libc6-dev-amd64-cross linux-libc-dev-amd64-cross libgcc-s1-amd64-cross binutils-x86-64-linux-gnu"
linux_x64_root_make() {
    local dir
    mkdir -p "$1/debs" || return 1
    dir=$(cd "$1" && pwd -P)
    # shellcheck disable=SC2086
    linux_run sh -c "cd '$dir/debs' && apt-get download $LINUX_X64_PACKAGES && for d in *.deb; do dpkg-deb -x \"\$d\" ..; done"
}

# The Grasm runtime for Linux target `$1` (`aarch64-linux`, `x86_64-linux`)
# built into object `$2` with the Grasm backend (`$S3`): `compiler/rt` copied
# with `os/linux.gr` in `src/os.gr`'s place (docs/self-hosting.md §6.18), its
# TIR by `grasm tir` (or `$FRONT tir`), then `s3 --runtime --target $1`.
# With `$3` = poison, the poisoned build, its `build.gr` changed as
# `rtswap.sh` changes it. `ELF_RT_SRC=` names another copy of `compiler/rt`
# (the controls plant faults in one). Answers whether it built; why not goes to `$2.log`.
linux_rt_build() {
    local t=$1 obj=$2 flavour=${3:-} dir="$2.src"
    rm -rf "$dir"
    mkdir -p "$dir"
    cp -R "${ELF_RT_SRC:-compiler/rt}" "$dir/rt"
    cp "${ELF_RT_SRC:-compiler/rt}/os/linux.gr" "$dir/rt/src/os.gr"
    if [ "$flavour" = poison ]; then
        if [ "$(grep -c '^pub let POISON = false$' "$dir/rt/src/build.gr")" != 1 ]; then
            echo "compiler/rt/src/build.gr does not say \`pub let POISON = false\` once" >"$obj.log"
            return 1
        fi
        sed -i '' 's/^pub let POISON = false$/pub let POISON = true/' "$dir/rt/src/build.gr"
    fi
    "${FRONT:-$GRASM}" tir "$dir/rt/src/main.gr" >"$obj.tir" 2>"$obj.log" &&
        "$S3" "$obj.tir" -o "$obj" --runtime --target "$t" >>"$obj.log" 2>&1
}

# GNU ld's `--defsym` for each runtime name the Grasm runtime object `$1`
# defines, binding a program's `grasm_<name>` to its `grt_<name>`, as
# `compiler/link -interpose` binds them, one a line into `$2`.
linux_defsyms() {
    "${LLVM_NM:-/opt/homebrew/opt/llvm@21/bin/llvm-nm}" -g --defined-only "$1" |
        awk '$3 ~ /^grt_/ { n = $3; sub(/^grt_/, "", n); printf "--defsym=grasm_%s=grt_%s\n", n, n }' >"$2"
    [ -s "$2" ]
}

# How a gate runs a corpus program in the machine: with a /tmp of its own,
# a directory of the gate's (`scripts/lib/isolate.py`, given the directory
# and the program), so that what a program writes under /tmp -- fifteen of
# the subset's do -- lands in the gate's work directory and not in the
# machine's /tmp, which is the owner's, and two runs never share it. The
# program runs as the machine's user, with that user's permissions.
# Checked by `linux_isolate_check`.
LINUX_ISOLATE="python3 $PWD/scripts/lib/isolate.py"
linux_isolate_check() {
    mkdir -p "$WORK/isolate"
    if ! linux_run sh -c "$LINUX_ISOLATE '$WORK/isolate' sh -c 'echo probe >/tmp/grasm-isolate-probe'" ||
        [ ! -f "$WORK/isolate/grasm-isolate-probe" ]; then
        echo "error: the machine cannot run a program with a /tmp of its own (scripts/lib/isolate.py)"
        exit 1
    fi
    if linux_run test -e /tmp/grasm-isolate-probe; then
        echo "error: a program run with a /tmp of its own wrote into the machine's /tmp"
        exit 1
    fi
}

# Keeps, of what `s3_collect` found, only the programs whose path matches
# the regular expression `ELF_PROGRAMS`, when it is set (the controls run a
# few programs that reach what they break). A gate run so filtered is a
# partial one and holds no floor.
linux_filter_programs() {
    [ -n "${ELF_PROGRAMS:-}" ] || return 0
    local -a src=() tir=() rule=()
    local k
    for k in "${!S3_SRC[@]}"; do
        if [[ ${S3_SRC[$k]} =~ $ELF_PROGRAMS ]]; then
            src+=("${S3_SRC[$k]}")
            tir+=("${S3_TIR[$k]}")
            rule+=("${S3_RULE[$k]}")
        fi
    done
    S3_SRC=("${src[@]}")
    S3_TIR=("${tir[@]}")
    S3_RULE=("${rule[@]}")
    DIRS=${DIRS:-filtered}
}
