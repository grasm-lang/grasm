# The oldest macOS a release archive's files start on. Sourced; bash 3.2,
# macOS only (`otool`).
#
# Every Mach-O file says it, in LC_BUILD_VERSION's `minos` or, below 10.14
# on x86-64, LC_VERSION_MIN_MACOSX's `version`. An archive's is its `grasm`'s:
# a `grasm-link` or a runtime that asks for more would let `grasm run` work
# on a Mac where `grasm build --native` does not. 1.1.2 nearly shipped one: a
# link that names no minimum takes it from the machine that links, and the
# release runner is macOS 26 (docs/self-hosting.md §6.42, *The archives'
# minimum macOS*).

# minos_of FILE: the highest minimum any object in FILE names, x.y.z; status
# 1 when FILE has none (not Mach-O, or an object that does not say).
minos_of() {
    otool -l "$1" 2>/dev/null | awk '
        $1 == "cmd" { want = ($2 == "LC_BUILD_VERSION") ? "minos" : ($2 == "LC_VERSION_MIN_MACOSX") ? "version" : "" }
        want != "" && $1 == want {
            split($2, p, "."); n = p[1] * 1000000 + p[2] * 1000 + p[3]
            if (n > top) { top = n; v = $2 }
            want = ""
        }
        END { if (v == "") exit 1; print v }'
}

# minos_check DIR: every Mach-O file in DIR (an archive's directory) asks for
# no newer a macOS than DIR/grasm does; says what each asks for.
minos_check() {
    local dir=$1 base f m bad=0
    base=$(minos_of "$dir/grasm") || { echo "error: $dir/grasm names no minimum macOS"; return 1; }
    for f in "$dir"/*; do
        case "$(basename "$f")" in
        grasm) echo "minimum macOS: grasm $base"; continue ;;
        *.a) ;;
        *) case "$(file -b "$f")" in Mach-O*) ;; *) continue ;; esac ;;
        esac
        if ! m=$(minos_of "$f"); then
            echo "error: $(basename "$f") names no minimum macOS"
            bad=1
            continue
        fi
        echo "minimum macOS: $(basename "$f") $m"
        if ! awk -v a="$m" -v b="$base" 'BEGIN {
            split(a, x, "."); split(b, y, ".")
            for (i = 1; i <= 3; i++) if (x[i] + 0 != y[i] + 0) exit (x[i] + 0 > y[i] + 0) }'; then
            echo "error: $(basename "$f") needs macOS $m, and grasm $base: the archive would run programs where it cannot build them"
            bad=1
        fi
    done
    return $bad
}
