# How a release archive is written (docs/self-hosting.md §6.33, decision
# (R2)): by `tools/pack`, a Grasm program built by the command that builds
# the release, so that nothing of the host -- its tar and gzip, its users,
# its clock, its file attributes, the order its directories list in --
# reaches the archive's bytes.
#
# Sourced; bash 3.2.

# The commit a build is of, and whether the tree had uncommitted changes:
# git's answer, or GRASM_COMMIT and GRASM_DIRTY (yes/no) when a copy of the
# tree has no repository (`scripts/reproarchive.sh`'s second directory).
pack_commit() {
    if [ -n "${GRASM_COMMIT:-}" ]; then
        echo "$GRASM_COMMIT"
    else
        git rev-parse HEAD 2>/dev/null
    fi
}
pack_dirty() {
    if [ -n "${GRASM_DIRTY:-}" ]; then
        echo "$GRASM_DIRTY"
    elif [ -n "$(git status --porcelain --untracked-files=no 2>/dev/null)" ]; then
        echo yes
    else
        echo no
    fi
}

# The time every entry carries: SOURCE_DATE_EPOCH when set, else the
# commit's, else nothing (status 1).
pack_epoch() {
    if [ -n "${SOURCE_DATE_EPOCH:-}" ]; then
        echo "$SOURCE_DATE_EPOCH"
    else
        git log -1 --format=%ct 2>/dev/null
    fi
}

# pack_archive PACKER RUN PARENT NAME EPOCH: writes PARENT/NAME.tar.gz from
# the directory PARENT/NAME, every file in it, `grasm` and `grasm-link` mode
# 0755 and the rest 0644. RUN is the prefix the packer runs under ("" or
# "arch -x86_64"). Refuses a directory holding anything but plain files.
pack_archive() {
    local packer=$1 run=$2 parent=$3 name=$4 epoch=$5 f args
    args=""
    for f in $(cd "$parent/$name" && ls -A); do
        if [ ! -f "$parent/$name/$f" ] || [ -L "$parent/$name/$f" ]; then
            echo "error: $parent/$name/$f is not a plain file"
            return 1
        fi
        case "$f" in
        grasm | grasm-link) args="$args $f:755" ;;
        *) args="$args $f:644" ;;
        esac
    done
    rm -f "$parent/$name.tar.gz"
    # shellcheck disable=SC2086
    (cd "$parent" && $run "$packer" "$name.tar.gz" "$epoch" "$name" $args)
}
