# The packages a program is built from, copied where their relative paths
# still hold -- for a control that plants a fault in a copy of the sources.
#
#   . scripts/lib/pkgcopy.sh
#   pkg_dirs compiler/front          the package and every package it reaches
#                                    by a `path` dependency, one a line, as
#                                    paths from the checkout's root
#   pkg_copy DEST compiler/front ... each of those copied to DEST/<path>,
#                                    but for one already there
#
# Derived from the manifests, not listed by hand: on 2026-11-30 the frontend
# began to import `compiler/host` (S9 part one), and three controls that
# copied `compiler/front` and `packages/toml` by name built nothing from then
# on -- every planted copy failed at "import host" and each control read as
# missed (docs/self-hosting.md §6.34).
pkg_dirs() {
    python3 - "$@" <<'PY'
import os, sys, tomllib
root = os.getcwd()
seen, todo = set(), [os.path.normpath(p) for p in sys.argv[1:]]
while todo:
    d = todo.pop()
    if d in seen:
        continue
    seen.add(d)
    man = os.path.join(root, d, "grasm.toml")
    if not os.path.isfile(man):
        sys.exit(f"pkg_dirs: {d} has no grasm.toml")
    with open(man, "rb") as f:
        deps = tomllib.load(f).get("dependencies", {})
    for v in deps.values():
        if isinstance(v, dict) and "path" in v:
            todo.append(os.path.relpath(os.path.normpath(os.path.join(root, d, v["path"])), root))
for d in sorted(seen):
    print(d)
PY
}

pkg_copy() {
    local dest=$1 d list
    shift
    list=$(pkg_dirs "$@") || return 1
    for d in $list; do
        # One already there (a caller that copied all of `compiler`) is kept.
        [ -e "$dest/$d" ] && continue
        mkdir -p "$dest/$(dirname "$d")" && cp -R "$d" "$dest/$d" || return 1
    done
}
