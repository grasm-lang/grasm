#!/usr/bin/env bash
# The `grasm` command in Grasm against the Rust one (docs/self-hosting.md
# §6.17, §6.19, §6.20 and §6.21, S8 parts one to four): the same stdout,
# stderr, exit status and files.
#
# `compiler/grasm` runs `version`, `tokens`, `ast`, `toml`, `check`, `tir`,
# `run`, `build`, `links`, `fmt`, `lint`, `test`, `bench`, `doc`, `api`,
# `deps`, `add` and `publish` with the Grasm toolchain's own code, and reads
# every command line as the Rust command reads it. Eighteen sections, each
# both commands on the same input from the same directory -- six of part
# one:
#
#   lines   every command line in scripts/lib/clicases.txt, in an empty
#           directory of each command's own that links to the checkout's
#           entries, so the files a command writes are compared too; the
#           lines tagged there are the places §6.17 says the two differ, each
#           held to what the Grasm command must say instead
#   corpus  `tokens`, `ast`, `check`, `tir` and `links` of every corpus
#           program, the conformance negatives among them
#   toml    `toml` of every `.toml` file git tracks
#   run     `run` of every corpus program with a `main`, stdin closed; the
#           panic's stack trace is the one difference allowed
#           ([E-PANIC-TRACE]), and is stripped from the Rust side
#   build   `build --native --no-incremental` of every corpus program with a
#           `main` that links no system library: the command's output (the
#           size and the backend's name aside), then the two executables run
#           and compared as `linktest` compares them, then the Grasm build
#           made again under the same name, the same bytes
#   target  `build --native --target <triple>` of every tenth of those, for
#           x86_64-apple-darwin, x86_64-unknown-linux-gnu and
#           aarch64-unknown-linux-gnu: the same output, an object of the
#           triple's format (Mach-O, ELF) and machine, made twice the same
#
# and four for the subcommands of S8 part two (§6.19):
#
#   fmt     every `.gr` file git tracks and four rewrites of it
#           (scripts/lib/fmtmangle.py), each formatted in a directory of each
#           command's own: `fmt --check`, `fmt`, and the file left behind
#   lint    every `.gr` file git tracks, plain and `--json`, every tenth with
#           `--only` for each rule and for none
#   test    every corpus program, with a seed, a number of cases and a filter
#           where it has a property test, `--contracts` where it has a
#           contract, `--coverage` where it has a test and on every tenth;
#           then every program with a `main`, from a copy of the corpus,
#           with `test "main" { main() }` appended, so a test fails wherever
#           `run` panics or exits. A program with tasks or channels ends
#           as Rust's does: the TIR interpreter's scheduler is the
#           reference's (§6.23), so the host's panic §6.19 allowed is gone
#   bench   every corpus program, each timing line with its time and count
#           taken out and held to the format (scripts/lib/benchnorm.py); one
#           with a benchmark filtered to its first and to none
#
# and two for S8 part six (§6.23), the TIR interpreter's scheduler and stack:
#
#   schedules  `test --schedules` and `--schedule-seed` on the corpus
#              programs with tasks, `compiler/rttasks/taskfuzz.gr` as tests,
#              and scripts/fixtures/sched
#   stack      scripts/fixtures/stack and scripts/fixtures/io, and deep
#              operator and `else if` chains, under `run` and as tests
#
# and four for the subcommands of S8 part three (§6.20):
#
#   doc     every corpus program, `doc P`; every tenth and every package's
#           entry also `doc P -o F`, the file compared
#   api     every corpus program, `api P`; where it has a surface, `api P
#           --against` that surface and four baselines rewritten from it (CR
#           LF, no tabs, empty, not UTF-8); then, in a copy of the corpus, an
#           added, a removed and a changed public item (`api_probe`
#           appended), each against a baseline the Rust command made
#   bundle  every program with a `main`, `build P -o prog` without
#           `--native`: the output (the size aside), the Grasm bundle the
#           command's own executable followed by exactly the bytes that follow
#           the Rust command's executable in the Rust bundle, both bundles
#           run from the checkout with no argument and from empty
#           directories with arguments (the Rust trace stripped, the files
#           they leave compared), the Grasm one made twice the same
#   source  every corpus program, `build P --source -o F`: the output and
#           the file; every tenth with a `main` also run from that file by
#           both commands
#
# and four for the package commands of S8 part four (§6.21), each side in a
# copy of its own, the copies' paths taken out:
#
#   registry  the package graphs and registries scripts/lib/regcases.py
#             writes, its `deps`, `add` and `publish` lines in order, with
#             lockfile edits (scripts/lib/lockedit.py) between them: the
#             output, and every path, mode and byte of the case after each
#   deps      every package git tracks a manifest of, in a copy of the
#             checkout: `deps --locked`, `deps`, `deps --locked`, the
#             lockfile compared after each
#   add       every package: a registry dependency added, the manifest
#             compared
#   publish   every package, into a registry of each side's own: the output
#             and the registry, every path, mode and byte
#
# A registry is a directory: nothing here reaches the network.
#
# A section's floors hold only on a whole run.
#
# The Grasm command never starts another program: nothing in its package
# calls `proc_run` or `proc_pipeline` (counted here), and every command but
# `run` runs under a sandbox profile that lets it execute nothing but itself;
# `run`, whose programs may start others, may execute nothing from the Rust
# toolchain's directory. So a subcommand routed to the Rust `grasm` fails
# here even when its output would be the same.
#
# `CLI=<dir>` names a Grasm command to test, `grasm` with the runtime object
# `rt.o` beside it (a stage, docs/self-hosting.md §6.17); without it one is
# built here: by `$GRASM build --native`, and its `rt.o` by itself.
# `ONLY=<section>[,<section>]` runs those sections, `FILES=<list>` takes the
# corpus programs from a file, `PACKAGES=<list>` the package directories of
# `deps`, `add` and `publish`. A section's floors hold whenever it runs on
# the whole corpus and every package (no FILES=, no PACKAGES=), whatever
# other sections run beside it: so the suite can be split into slices of
# sections -- CI runs it so, `CLIDIFF_SECTIONS=<section>[,<section>]` naming
# each slice (docs/self-hosting.md §6.36, the decision of 2026-12-19) -- and
# the slices together check what one whole run checks. Each group of
# sections prints its time, `clidiff time: <sections> <seconds> s`.
# `CLI_SRC=<dir>` is the command's source to count `proc_run` in (a
# control's planted copy); `CLIDIFF_FAULT=nogrep` skips the count, for a
# control.
set -uo pipefail
cd "$(dirname "$0")/.."
# The journal section builds the corpus natively, and the SDL2 packages
# link a library a shell started without Homebrew's environment does not
# find: the search path scripts/sdltest.sh gives it.
if [ -z "${LIBRARY_PATH:-}" ] && command -v brew >/dev/null 2>&1; then
    LIBRARY_PATH="$(brew --prefix)/lib"
    export LIBRARY_PATH
fi
ROOT=$(pwd)
GRASM=${GRASM:-./target/release/grasm}
. "$(dirname "$0")/lib/fresh.sh"
fresh_or_stop "./target/release/grasm"
GRASM=$(cd "$(dirname "$GRASM")" && pwd)/$(basename "$GRASM")
# The reference is the Rust command, named and checked (docs/self-hosting.md
# §6.36, decision (Q2)). With RUST_FINAL given, the command under test is
# GRASM itself, with the rt.o beside it -- not a command GRASM builds -- and
# the two must be two programs; from here on GRASM names the reference.
. "$(dirname "$0")/lib/rustfinal.sh"
rustfinal_ref
if [ "$(rustfinal_mode)" = kit ] && [ -z "${CLI:-}" ]; then
    CLI=$(dirname "$GRASM")
fi
GRASM=$(cd "$(dirname "$REF")" && pwd)/$(basename "$REF")
. "$(dirname "$0")/lib/corpus.sh"
. "$(dirname "$0")/lib/trace.sh"
corpus_require

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
ALL=lines,corpus,toml,run,fmt,lint,test,schedules,stack,bench,doc,api,bundle,source,build,target,registry,deps,add,publish,journal,dap,lsp,lspedit
ONLY=${ONLY:-${CLIDIFF_SECTIONS:-$ALL}}
want() { [[ ",$ONLY," == *",$1,"* ]]; }
# Every section named must be one of ALL's: a misspelt slice would run
# nothing and pass.
for sec in ${ONLY//,/ }; do
    [[ ",$ALL," == *",$sec,"* ]] || { echo "error: no section $sec (the sections: $ALL)"; exit 1; }
done
echo "sections: $ONLY"
# The time each group of sections takes, for splitting the suite.
TICK_NAME=
TICK_T=$SECONDS
tick() { # the sections of the group that starts here, comma-separated
    if [ -n "$TICK_NAME" ]; then
        echo "clidiff time: $TICK_NAME $((SECONDS - TICK_T)) s"
    fi
    TICK_NAME=
    TICK_T=$SECONDS
    local sec
    for sec in ${1//,/ }; do
        if want "$sec"; then TICK_NAME=$1; fi
    done
}

if ! command -v sandbox-exec >/dev/null 2>&1; then
    echo "error: sandbox-exec is missing, so whether the Grasm command starts another program cannot be checked"
    exit 1
fi

# The Grasm command.
CLI_GIVEN=${CLI:-}
if [ -n "${CLI:-}" ]; then
    CLI=$(cd "$CLI" && pwd) || exit 1
else
    CLI="$WORK/cli"
    mkdir -p "$CLI"
    if ! "$GRASM" build compiler/grasm/src/main.gr --native --no-incremental -o "$CLI/grasm" >"$WORK/cli.log" 2>&1 ||
        ! "$CLI/grasm" build compiler/rt/src/main.gr --native -o "$CLI/rt.o" >>"$WORK/cli.log" 2>&1; then
        echo "error: compiler/grasm and its runtime object do not build:"
        sed 's/^/  /' "$WORK/cli.log"
        exit 1
    fi
fi
G="$CLI/grasm"
rustfinal_roles "$G"
if [ ! -x "$G" ] || [ ! -f "$CLI/rt.o" ]; then
    echo "error: $CLI holds no grasm with rt.o beside it"
    exit 1
fi
# The command the `journal` section records and replays with: one whose
# runtime is the Grasm one, which leaves the command's own reads out of the
# journal (`unjournaled_host`, docs/self-hosting.md §6.22, decision (2)).
# The Rust runtime cannot, so a command built here by the Rust `grasm` is
# built again for this section as `scripts/rtswap.sh` builds a program on
# the Grasm runtime: the Cranelift object, linked by `compiler/link` with
# `rt.o` interposed. A `CLI=` command (a stage, built by the Grasm one) is
# on the Grasm runtime already, unless `CLI_JOURNAL_BUILD=1` says to build
# one so from `CLI_SRC` (the controls' planted copies);
# `CLI_JOURNAL=<file>` names one.
GJ=${CLI_JOURNAL:-}
if want journal && [ -z "$GJ" ]; then
    if [ -n "$CLI_GIVEN" ] && [ -z "${CLI_JOURNAL_BUILD:-}" ]; then
        GJ=$G
    else
        GJ="$WORK/gj/grasm"
        mkdir -p "$WORK/gj"
        if ! "$GRASM" build "${CLI_SRC:-compiler/grasm/src}/main.gr" --native --no-incremental --target aarch64-apple-darwin -o "$WORK/gj/grasm.o" >"$WORK/gj.log" 2>&1 ||
            ! "$GRASM" build compiler/link/src/main.gr --native -o "$WORK/gj/link" >>"$WORK/gj.log" 2>&1 ||
            ! "$WORK/gj/link" -interpose "$CLI/rt.o" "$WORK/gj/grasm.o" -dead_strip -exported_symbol _unjournaled_host -o "$GJ" >>"$WORK/gj.log" 2>&1; then
            echo "error: the command does not build on the Grasm runtime:"
            sed 's/^/  /' "$WORK/gj.log"
            exit 1
        fi
    fi
fi
G_REAL=$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$G")
RUST_DIR=$(dirname "$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$GRASM")")

# Nothing in the command's own package starts a process.
started=0
if [ "${CLIDIFF_FAULT:-}" != nogrep ]; then
    CLI_SRC=${CLI_SRC:-compiler/grasm/src}
    sources=$(find "$CLI_SRC" -name '*.gr' | grep -c .)
    started=$(cat "$CLI_SRC"/*.gr | grep -cE '\b(proc_run|proc_pipeline)\b')
    if [ "$sources" -lt 2 ]; then
        echo "error: $CLI_SRC holds $sources source files, which cannot be all of it"
        exit 1
    fi
fi

# The sandboxes: every command but `run` may execute itself alone; `run` may
# execute nothing in the Rust toolchain's directory. Both must be in effect.
NOEXEC="(version 1)(allow default)(deny process-exec)(allow process-exec (literal \"$G_REAL\"))"
NORUST="(version 1)(allow default)(deny process-exec (subpath \"$RUST_DIR\"))"
if sandbox-exec -p "$NOEXEC" /bin/echo >/dev/null 2>&1 ||
    sandbox-exec -p "$NORUST" "$GRASM" version >/dev/null 2>&1 ||
    ! sandbox-exec -p "$NOEXEC" "$G" version >/dev/null 2>&1; then
    echo "error: the sandbox is not in effect, so a command that started another program would go unseen"
    exit 1
fi
g() { sandbox-exec -p "$NOEXEC" "$G" "$@"; }
g_run() { sandbox-exec -p "$NORUST" "$G" "$@"; }

declare -a FAILED=()
fail() {
    FAILED+=("$1")
    echo "DIFF: $1"
}

# The `build --native` success line with the size and the backend taken out:
# the two commands' code is two compilers', so neither can be the other's.
# Only the backend the command is: a Grasm command that names Cranelift has
# been routed elsewhere, and its line stays as it is. And a bundle's line
# with its size taken out: each bundle starts with its own command.
norm_built() { # file backend
    sed -E -e "s/^(built \`.*\` natively \\()[0-9]+ bytes, $2\\)\$/\\1N bytes)/" \
        -e "s/^(built \`.*\` \\()[0-9]+ bytes, ([0-9]+ module\\(s\\))\\)\$/\\1N bytes, \\2)/" "$1"
}

# Every file and directory under `$1` but the links to the checkout and the
# Rust command's module cache, with whether each is executable.
listing() {
    (cd "$1" && find . -mindepth 1 ! -type l ! -path './.grasm-cache' ! -path './.grasm-cache/*' | sort | while IFS= read -r f; do
        if [ -d "$f" ]; then
            echo "d $f"
        elif [ -x "$f" ]; then
            echo "x $f"
        else
            echo "f $f"
        fi
    done)
}

# -------------------------------------------------------------------------
# lines
# -------------------------------------------------------------------------
lines=0
lines_same=0
lines_elsewhere=0
lines_runtime=0
lines_target=0
tick lines
if want lines; then
    while IFS= read -r line; do
        case "$line" in
        '' | '#'*) continue ;;
        esac
        lines=$((lines + 1))
        tag=
        rest=$line
        case "$line" in
        'elsewhere '* | 'runtime '* | 'target '*)
            tag=${line%% *}
            rest=${line#* }
            ;;
        esac
        if [ "$rest" = "(no arguments)" ]; then
            args=()
        else
            eval "args=($rest)"
        fi
        for side in r g; do
            rm -rf "$WORK/l/$side"
            mkdir -p "$WORK/l/$side"
            for e in "$ROOT"/*; do
                ln -s "$e" "$WORK/l/$side/$(basename "$e")"
            done
        done
        (cd "$WORK/l/r" && $RUN_LIMIT "$GRASM" ${args[@]+"${args[@]}"} >"$WORK/l/r.out" 2>"$WORK/l/r.err" </dev/null)
        r_rc=$?
        (cd "$WORK/l/g" && $RUN_LIMIT sandbox-exec -p "$NOEXEC" "$G" ${args[@]+"${args[@]}"} >"$WORK/l/g.out" 2>"$WORK/l/g.err" </dev/null)
        g_rc=$?
        listing "$WORK/l/r" >"$WORK/l/r.files"
        listing "$WORK/l/g" >"$WORK/l/g.files"
        case "$tag" in
        '')
            if cmp -s <(norm_built "$WORK/l/r.out" Cranelift) <(norm_built "$WORK/l/g.out" Grasm) &&
                cmp -s "$WORK/l/r.err" "$WORK/l/g.err" && [ "$r_rc" = "$g_rc" ] &&
                cmp -s "$WORK/l/r.files" "$WORK/l/g.files"; then
                lines_same=$((lines_same + 1))
            else
                fail "grasm $rest -- exit $r_rc (Rust) and $g_rc (Grasm)"
                diff "$WORK/l/r.out" "$WORK/l/g.out" | head -6 | sed 's/^/  /'
                diff "$WORK/l/r.err" "$WORK/l/g.err" | head -6 | sed 's/^/  /'
                diff "$WORK/l/r.files" "$WORK/l/g.files" | head -6 | sed 's/^/  /'
            fi
            ;;
        elsewhere)
            first=$(head -1 "$WORK/l/g.err")
            if [ "$g_rc" = 1 ] && [ ! -s "$WORK/l/g.out" ] && [ ! -s "$WORK/l/g.files" ] &&
                [[ "$first" == "error: \`grasm "* ]] && [[ "$first" == *" is not in the Grasm toolchain yet" ]]; then
                lines_elsewhere=$((lines_elsewhere + 1))
            else
                fail "grasm $rest -- not said to be elsewhere (exit $g_rc): $first"
            fi
            ;;
        runtime)
            out=$(cat "$WORK/l/g.out")
            obj=${args[${#args[@]} - 1]}
            if [ "$g_rc" = 0 ] && [ "$r_rc" = 1 ] && [ "$(cat "$WORK/l/r.err")" = "error: no \`main\` function" ] &&
                [[ "$out" == "built \`$obj\`, the runtime \`rt\` ($(wc -c <"$WORK/l/g/$obj" 2>/dev/null | tr -d ' ') bytes, Grasm)" ]]; then
                lines_runtime=$((lines_runtime + 1))
            else
                fail "grasm $rest -- the runtime's object not built (exit $g_rc): $out $(head -1 "$WORK/l/g.err")"
            fi
            ;;
        target)
            if [ "$g_rc" = 1 ] && [ ! -s "$WORK/l/g.files" ] &&
                [[ "$(cat "$WORK/l/g.err")" == "error: unsupported target \`"*"\`: the Grasm backend writes objects for x86_64 and aarch64 macOS and Linux (glibc) only" ]]; then
                lines_target=$((lines_target + 1))
            else
                fail "grasm $rest -- the target not refused (exit $g_rc): $(head -1 "$WORK/l/g.err")"
            fi
            ;;
        esac
    done <scripts/lib/clicases.txt
    echo "lines: $lines   the same: $lines_same   not here, as §6.17 says: $lines_elsewhere   the runtime built: $lines_runtime   a target refused: $lines_target"
fi

# The corpus programs, or the ones `FILES=` names.
if [ -n "${FILES:-}" ]; then
    cp "$FILES" "$WORK/programs"
else
    corpus_programs >"$WORK/programs"
fi
listed=$(grep -c . "$WORK/programs")

# -------------------------------------------------------------------------
# corpus
# -------------------------------------------------------------------------
corpus_runs=0
corpus_same=0
corpus_refused=0
tick corpus
if want corpus; then
    while IFS= read -r src; do
        for cmd in tokens ast check tir links; do
            corpus_runs=$((corpus_runs + 1))
            "$GRASM" "$cmd" "$src" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
            r_rc=$?
            g "$cmd" "$src" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
            g_rc=$?
            if cmp -s "$WORK/r.out" "$WORK/g.out" && cmp -s "$WORK/r.err" "$WORK/g.err" && [ "$r_rc" = "$g_rc" ]; then
                corpus_same=$((corpus_same + 1))
                [ "$r_rc" != 0 ] && corpus_refused=$((corpus_refused + 1))
            else
                fail "grasm $cmd $src -- exit $r_rc (Rust) and $g_rc (Grasm)"
                diff "$WORK/r.out" "$WORK/g.out" | head -4 | sed 's/^/  /'
                diff "$WORK/r.err" "$WORK/g.err" | head -4 | sed 's/^/  /'
            fi
        done
    done <"$WORK/programs"
    echo "corpus: $listed programs, $corpus_runs commands (tokens, ast, check, tir, links)   the same: $corpus_same, $corpus_refused of them refusals"
fi

# -------------------------------------------------------------------------
# toml
# -------------------------------------------------------------------------
tomls=0
toml_same=0
toml_refused=0
tick toml
if want toml; then
    while IFS= read -r f; do
        tomls=$((tomls + 1))
        "$GRASM" toml "$f" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
        r_rc=$?
        g toml "$f" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
        g_rc=$?
        if cmp -s "$WORK/r.out" "$WORK/g.out" && cmp -s "$WORK/r.err" "$WORK/g.err" && [ "$r_rc" = "$g_rc" ]; then
            toml_same=$((toml_same + 1))
            grep -c '^refused ' "$WORK/r.out" >/dev/null && toml_refused=$((toml_refused + 1))
        else
            fail "grasm toml $f -- exit $r_rc (Rust) and $g_rc (Grasm)"
            diff "$WORK/r.out" "$WORK/g.out" | head -4 | sed 's/^/  /'
        fi
    done < <(git ls-files '*.toml')
    echo "toml: $tomls files   the same: $toml_same, $toml_refused of them refused by both"
fi

# The programs with a `main` that are not meant to be refused.
: >"$WORK/mains"
while IFS= read -r src; do
    grep -c '^//! expect: error$' "$src" >/dev/null && continue
    grep -cE '^[[:space:]]*(pub )?fn main\(' "$src" >/dev/null || continue
    echo "$src" >>"$WORK/mains"
done <"$WORK/programs"
mains=$(grep -c . "$WORK/mains")

# -------------------------------------------------------------------------
# run
# -------------------------------------------------------------------------
runs=0
run_same=0
run_timed_out=0
tick run
if want run; then
    while IFS= read -r src; do
        runs=$((runs + 1))
        $RUN_LIMIT "$GRASM" run "$src" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
        r_rc=$?
        $RUN_LIMIT sandbox-exec -p "$NORUST" "$G" run "$src" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
        g_rc=$?
        if [ "$r_rc" = 124 ] || [ "$g_rc" = 124 ]; then
            run_timed_out=$((run_timed_out + 1))
            fail "grasm run $src -- timed out after ${RUN_LIMIT_SECONDS}s (Rust $r_rc, Grasm $g_rc)"
            continue
        fi
        if cmp -s "$WORK/r.out" "$WORK/g.out" && [ "$r_rc" = "$g_rc" ] &&
            [ "$(strip_trace "$(cat "$WORK/r.err")")" == "$(cat "$WORK/g.err")" ]; then
            run_same=$((run_same + 1))
        else
            fail "grasm run $src -- exit $r_rc (Rust) and $g_rc (Grasm)"
            diff "$WORK/r.out" "$WORK/g.out" | head -4 | sed 's/^/  /'
            diff <(strip_trace "$(cat "$WORK/r.err")") "$WORK/g.err" | head -4 | sed 's/^/  /'
        fi
    done <"$WORK/mains"
    echo "run: $runs programs with a main   the same: $run_same   timed out: $run_timed_out"
fi

# -------------------------------------------------------------------------
# fmt, lint, test, bench (docs/self-hosting.md §6.19)
# -------------------------------------------------------------------------

# Whether the last two runs, $WORK/r.* and $WORK/g.* with the statuses
# given, are the same bytes.
same3() { # r_rc g_rc
    [ "$1" = "$2" ] && cmp -s "$WORK/r.out" "$WORK/g.out" && cmp -s "$WORK/r.err" "$WORK/g.err"
}
show3() {
    diff "$WORK/r.out" "$WORK/g.out" | head -4 | sed 's/^/  /'
    diff "$WORK/r.err" "$WORK/g.err" | head -4 | sed 's/^/  /'
}

# The `.gr` files git tracks, or the programs `FILES=` names.
tracked_gr() {
    if [ -n "${FILES:-}" ]; then
        cat "$WORK/programs"
    else
        git ls-files '*.gr'
    fi
}

# fmt: every `.gr` file git tracks and four rewrites of it
# (scripts/lib/fmtmangle.py), each copied into a directory of each
# command's own as `x.gr`: `fmt --check`, then `fmt`, then the file left.
fmt_files=0
fmt_runs=0
fmt_same=0
fmt_rewritten=0
fmt_refused=0
tick fmt
if want fmt; then
    while IFS= read -r f; do
        fmt_files=$((fmt_files + 1))
        rm -rf "$WORK/fm"
        python3 scripts/lib/fmtmangle.py "$f" "$WORK/fm" || { fail "fmtmangle could not rewrite $f"; continue; }
        cp "$f" "$WORK/fm/orig.gr"
        for v in orig dedent spaced tight crlf; do
            for side in r g; do
                rm -rf "$WORK/f$side"
                mkdir -p "$WORK/f$side"
                cp "$WORK/fm/$v.gr" "$WORK/f$side/x.gr"
            done
            ok=1
            for step in check write; do
                fmt_runs=$((fmt_runs + 1))
                if [ "$step" = check ]; then set -- fmt --check x.gr; else set -- fmt x.gr; fi
                (cd "$WORK/fr" && "$GRASM" "$@" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null)
                r_rc=$?
                (cd "$WORK/fg" && g "$@" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null)
                g_rc=$?
                if same3 "$r_rc" "$g_rc"; then
                    fmt_same=$((fmt_same + 1))
                else
                    ok=0
                    fail "grasm $* -- $f ($v) -- exit $r_rc (Rust) and $g_rc (Grasm)"
                    show3
                fi
            done
            if ! cmp -s "$WORK/fr/x.gr" "$WORK/fg/x.gr"; then
                fail "grasm fmt -- $f ($v) -- the files left differ"
                diff "$WORK/fr/x.gr" "$WORK/fg/x.gr" | head -4 | sed 's/^/  /'
            elif [ "$ok" = 1 ]; then
                grep -c '^formatted `x.gr`$' "$WORK/r.out" >/dev/null && fmt_rewritten=$((fmt_rewritten + 1))
                grep -c 'does not parse' "$WORK/r.err" >/dev/null && fmt_refused=$((fmt_refused + 1))
            fi
        done
    done < <(tracked_gr)
    echo "fmt: $fmt_files files, each and four rewrites, $fmt_runs commands   the same: $fmt_same   rewritten alike: $fmt_rewritten   refused alike: $fmt_refused"
fi

# lint: every `.gr` file git tracks, plain and `--json`; every tenth with
# `--only` for each rule and one that is none.
lint_files=0
lint_runs=0
lint_same=0
lint_findings=0
lint_only=0
tick lint
if want lint; then
    k=0
    while IFS= read -r f; do
        lint_files=$((lint_files + 1))
        k=$((k + 1))
        lines_of=("$f" "$f --json")
        if [ $((k % 10)) = 0 ]; then
            for rule in unused-binding unused-parameter unused-import shadowing long-function shift-count no-such-rule; do
                lines_of+=("$f --only $rule")
            done
            lint_only=$((lint_only + 7))
        fi
        for l in "${lines_of[@]}"; do
            lint_runs=$((lint_runs + 1))
            # shellcheck disable=SC2086
            "$GRASM" lint $l >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
            r_rc=$?
            # shellcheck disable=SC2086
            g lint $l >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
            g_rc=$?
            if same3 "$r_rc" "$g_rc"; then
                lint_same=$((lint_same + 1))
                if [ "$l" = "$f" ]; then
                    n=$(sed -n 's/^findings: //p' "$WORK/r.out")
                    lint_findings=$((lint_findings + ${n:-0}))
                fi
            else
                fail "grasm lint $l -- exit $r_rc (Rust) and $g_rc (Grasm)"
                show3
            fi
        done
    done < <(tracked_gr)
    echo "lint: $lint_files files, $lint_runs commands ($lint_only with --only)   the same: $lint_same   findings: $lint_findings"
fi

# test: every corpus program; with a property test, again with a seed, a
# number of cases and a filter; with a contract, `--contracts`; with a test,
# and every tenth, `--coverage`. Then every program with a `main`, copied
# with `test "main" { main() }` appended, from a copy of the corpus.
test_runs=0
test_same=0
test_failed=0
test_props=0
test_cov=0
test_contracts=0
test_timed_out=0
tm_runs=0
tm_same=0
tm_failed=0
tick test
if want test; then
    k=0
    while IFS= read -r src; do
        k=$((k + 1))
        lines_of=("$src")
        if grep -cE '^[[:space:]]*test "[^"]*" *\(' "$src" >/dev/null; then
            lines_of+=("$src --seed 7 --cases 37" "--filter a $src")
            test_props=$((test_props + 1))
        fi
        if grep -cE '^[[:space:]]*(requires|ensures) ' "$src" >/dev/null; then
            lines_of+=("--contracts $src")
            test_contracts=$((test_contracts + 1))
        fi
        if [ $((k % 10)) = 0 ] || grep -cE '^[[:space:]]*test "' "$src" >/dev/null; then
            lines_of+=("--coverage $src")
            test_cov=$((test_cov + 1))
        fi
        for l in "${lines_of[@]}"; do
            test_runs=$((test_runs + 1))
            # `--contracts` runs every generated input to the end, and one
            # program's runs for hours under both commands: two minutes is
            # ample for the others (each takes under a second).
            limit=$RUN_LIMIT
            [[ "$l" == --contracts* ]] && [ -n "$RUN_LIMIT" ] && limit="timeout 120"
            # shellcheck disable=SC2086
            $limit "$GRASM" test $l >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
            r_rc=$?
            # shellcheck disable=SC2086
            $limit sandbox-exec -p "$NORUST" "$G" test $l >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
            g_rc=$?
            if [ "$r_rc" = 124 ] && [ "$g_rc" = 124 ] && [[ "$l" == --contracts* ]]; then
                # `T-CONTRACT-ENSURES`'s `good_sqrt` counts to the root of
                # `i64::MAX` for one input, under both (§6.19).
                test_timed_out=$((test_timed_out + 1))
            elif same3 "$r_rc" "$g_rc"; then
                test_same=$((test_same + 1))
                [ "$r_rc" = 1 ] && grep -c ' FAILED' "$WORK/r.out" >/dev/null && test_failed=$((test_failed + 1))
            else
                fail "grasm test $l -- exit $r_rc (Rust) and $g_rc (Grasm)"
                show3
            fi
        done
    done <"$WORK/programs"
    echo "test: $listed programs, $test_runs commands ($test_props with a property test, $test_contracts with a contract, $test_cov with --coverage)   the same: $test_same, $test_failed of them with a failing test   both timed out, --contracts: $test_timed_out"

    mkdir -p "$WORK/tm"
    for d in $CORPUS_DIRS; do
        mkdir -p "$WORK/tm/$(dirname "$d")"
        cp -R "$d" "$WORK/tm/$d"
    done
    while IFS= read -r src; do
        printf '\ntest "main" {\n    main()\n}\n' >>"$WORK/tm/$src"
        tm_runs=$((tm_runs + 1))
        (cd "$WORK/tm" && $RUN_LIMIT "$GRASM" test "$src" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null)
        r_rc=$?
        (cd "$WORK/tm" && $RUN_LIMIT sandbox-exec -p "$NORUST" "$G" test "$src" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null)
        g_rc=$?
        if same3 "$r_rc" "$g_rc"; then
            tm_same=$((tm_same + 1))
            grep -c '^test "main" \.\.\. FAILED' "$WORK/r.out" >/dev/null && tm_failed=$((tm_failed + 1))
        else
            fail "grasm test $src, main as a test -- exit $r_rc (Rust) and $g_rc (Grasm)"
            show3
        fi
    done <"$WORK/mains"
    rm -rf "$WORK/tm"
    echo "test, main as a test: $tm_runs programs   the same: $tm_same, $tm_failed of them failing"
fi

# -------------------------------------------------------------------------
# schedules and stack (docs/self-hosting.md §6.23)
# -------------------------------------------------------------------------

# Runs `$@` by both commands from directory $1 (the rest the command line),
# the Rust trace stripped under `run`; true when the two are the same bytes.
both_from() { # dir args...
    local dir=$1
    shift
    (cd "$dir" && $RUN_LIMIT "$GRASM" "$@" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null)
    r_rc=$?
    (cd "$dir" && $RUN_LIMIT sandbox-exec -p "$NORUST" "$G" "$@" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null)
    g_rc=$?
    if [ "$1" = run ]; then
        cmp -s "$WORK/r.out" "$WORK/g.out" && [ "$r_rc" = "$g_rc" ] &&
            [ "$(strip_trace "$(cat "$WORK/r.err")")" == "$(cat "$WORK/g.err")" ]
    else
        same3 "$r_rc" "$g_rc"
    fi
}

# schedules: `grasm test --schedules N` and `--schedule-seed S`. The five
# corpus programs whose tasks or channels clidiff's mains-as-tests run, each
# with `test "main" { main() }` appended; `compiler/rttasks/taskfuzz.gr` as
# a test of ten rounds for ten of its seeds, whose output changes with every
# schedule seed (none of the five's does); and `scripts/fixtures/sched`: a
# task's panic, exit and failures of channels, inside a task and outside;
# a test that fails only under some orders, whose replay seed is replayed by
# both; a channel made in a task and handed on; nested blocks. Each with
# `--schedules 20` and five `--schedule-seed`s, the fixtures plain and under
# `run` too.
SCHED_SEEDS="0 1 5 77 18446744073709551615"
sch_runs=0
sch_same=0
sch_programs=0
sch_failed=0
sch_tried=0
sch_replayed=0
sched_cmp() { # dir args...
    sch_runs=$((sch_runs + 1))
    if both_from "$@"; then
        sch_same=$((sch_same + 1))
        grep -c ' \.\.\. FAILED' "$WORK/r.out" >/dev/null && sch_failed=$((sch_failed + 1))
        grep -cE ' \.\.\. ok \([0-9]+ schedules\)$' "$WORK/r.out" >/dev/null && sch_tried=$((sch_tried + 1))
        return 0
    fi
    shift
    fail "grasm $* (schedules) -- exit $r_rc (Rust) and $g_rc (Grasm)"
    show3
    return 1
}
tick schedules
if want schedules; then
    mkdir -p "$WORK/sch"
    while IFS= read -r src; do
        grep -cE '\bconcurrent\b|\bchan_(new|send|recv|close|select)\b' "$src" >/dev/null || continue
        if grep -c '^import ' "$src" >/dev/null; then
            fail "schedules: $src imports a module, which a copy of the file alone cannot resolve"
            continue
        fi
        f="main-$(echo "$src" | tr '/' '_')"
        cp "$src" "$WORK/sch/$f"
        printf '\ntest "main" {\n    main()\n}\n' >>"$WORK/sch/$f"
        sch_programs=$((sch_programs + 1))
        sched_cmp "$WORK/sch" test "$f" --schedules 20
        for s in $SCHED_SEEDS; do
            sched_cmp "$WORK/sch" test "$f" --schedule-seed "$s"
        done
    done <"$WORK/mains"
    for fs in 1 2 3 4 5 6 7 8 9 10; do
        f="fuzz$fs.gr"
        cp compiler/rttasks/taskfuzz.gr "$WORK/sch/$f"
        printf '\ntest "rounds" {\n    var s = %d * 7919 + 43\n    for r in 0..10 {\n        scenario(s, r, true)\n    }\n}\n' "$fs" >>"$WORK/sch/$f"
        sch_programs=$((sch_programs + 1))
        sched_cmp "$WORK/sch" test "$f"
        sched_cmp "$WORK/sch" test "$f" --schedules 20
        for s in 1 77 18446744073709551615; do
            sched_cmp "$WORK/sch" test "$f" --schedule-seed "$s"
        done
    done
    for src in scripts/fixtures/sched/*.gr; do
        sch_programs=$((sch_programs + 1))
        sched_cmp . test "$src"
        sched_cmp . run "$src"
        sched_cmp . test "$src" --schedules 20
        replay=$(sed -n 's/^  replay: --schedule-seed //p' "$WORK/r.out" | head -1)
        for s in $SCHED_SEEDS; do
            sched_cmp . test "$src" --schedule-seed "$s"
        done
        if [ -n "$replay" ]; then
            sched_cmp . test "$src" --schedule-seed "$replay" && grep -c ' \.\.\. FAILED' "$WORK/r.out" >/dev/null && sch_replayed=$((sch_replayed + 1))
            sched_cmp . test "$src" --schedules 0
            sched_cmp . test "$src" --schedules 20 --filter first
        fi
    done
    echo "schedules: $sch_programs programs, $sch_runs commands   the same: $sch_same, $sch_failed of them with a failing test, $sch_tried with a test held under every schedule tried   a failing schedule's seed replayed alike: $sch_replayed"
fi

# stack: the depths the interpreter's own stack used to set (§6.23), each by
# both commands under `run` and as a test (`test "main"` in the file):
# `scripts/fixtures/stack` -- recursions inside a task and out, through a
# function value and an interface's method, the count, a value walked a
# million deep -- `scripts/fixtures/io` (an `IoFailed` printed, the system's words
# alone, [L-LIB-IO]), and operator and `else if` chains of 10,000 and
# 50,000 written here. Two kinds of fixture differ as §6.23 allows, each in
# one shape only and counted: `window-*` runs under the Grasm command and is
# refused by the Rust one, past its stack and within the count; `task-past`
# is refused by the Grasm command in the reference's words, past a task's
# spare stacks and within the Rust interpreter's stack.
st_runs=0
st_same=0
st_window=0
st_task=0
st_files=0
DEEP_MSG="stack overflow: recursion too deep"
tick stack
if want stack; then
    mkdir -p "$WORK/stk"
    python3 - "$WORK/stk" <<'PY'
import sys
d = sys.argv[1]
for n in (10000, 50000):
    with open("%s/chain-xor-%d.gr" % (d, n), "w") as f:
        f.write("fn main() {\n    let x = " + " ^ ".join(["1"] * n) + "\n    print(\"{x}\")\n}\n\ntest \"main\" {\n    main()\n}\n")
    with open("%s/chain-elseif-%d.gr" % (d, n), "w") as f:
        f.write("fn main() {\n    var x = 0\n    if x == 1 {\n        x = 1\n    }" + "".join(" else if x == %d {\n        x = %d\n    }" % (i, i) for i in range(2, n)) + "\n    print(\"{x}\")\n}\n\ntest \"main\" {\n    main()\n}\n")
PY
    for src in scripts/fixtures/stack/*.gr scripts/fixtures/io/*.gr "$WORK"/stk/*.gr; do
        st_files=$((st_files + 1))
        name=$(basename "$src" .gr)
        for how in run test; do
            st_runs=$((st_runs + 1))
            if both_from . "$how" "$src"; then
                st_same=$((st_same + 1))
                continue
            fi
            case "$name:$how" in
            window-*:run)
                if [ "$r_rc" = 101 ] && [ "$(head -1 "$WORK/r.err")" = "panic: $DEEP_MSG" ] && [ "$g_rc" = 0 ] && [ -s "$WORK/g.out" ]; then
                    st_window=$((st_window + 1))
                    echo "  past the Rust interpreter's stack, within the count: grasm run $src"
                    continue
                fi
                ;;
            window-*:test)
                if [ "$r_rc" = 1 ] && grep -cF "... FAILED: $DEEP_MSG" "$WORK/r.out" >/dev/null && [ "$g_rc" = 0 ]; then
                    st_window=$((st_window + 1))
                    echo "  past the Rust interpreter's stack, within the count: grasm test $src"
                    continue
                fi
                ;;
            task-past:run)
                if [ "$r_rc" = 0 ] && [ "$g_rc" = 101 ] && [ "$(cat "$WORK/g.err")" = "panic: $DEEP_MSG" ]; then
                    st_task=$((st_task + 1))
                    echo "  past a task's spare stacks, within the Rust interpreter's: grasm run $src"
                    continue
                fi
                ;;
            task-past:test)
                if [ "$r_rc" = 0 ] && [ "$g_rc" = 1 ] && grep -cF "... FAILED: $DEEP_MSG" "$WORK/g.out" >/dev/null; then
                    st_task=$((st_task + 1))
                    echo "  past a task's spare stacks, within the Rust interpreter's: grasm test $src"
                    continue
                fi
                ;;
            esac
            fail "grasm $how $src (stack) -- exit $r_rc (Rust) and $g_rc (Grasm)"
            show3
        done
    done
    echo "stack: $st_files programs, $st_runs commands   the same: $st_same   past the Rust interpreter's stack, within the count: $st_window   past a task's spare stacks: $st_task"
fi

# bench: every corpus program, its timing lines compared with the time and
# the count taken out and each held to the format (scripts/lib/benchnorm.py);
# a program with a benchmark again filtered to its first and to none.
bench_runs=0
bench_same=0
bench_timed=0
bench_files=0
tick bench
if want bench; then
    while IFS= read -r src; do
        lines_of=("$src")
        first=$(sed -nE 's/^[[:space:]]*bench "([^"]*)".*/\1/p' "$src" | head -1)
        if [ -n "$first" ]; then
            bench_files=$((bench_files + 1))
            lines_of+=("$src --filter $first" "$src --filter no-such-benchmark")
        fi
        for l in "${lines_of[@]}"; do
            bench_runs=$((bench_runs + 1))
            # shellcheck disable=SC2086
            $RUN_LIMIT "$GRASM" bench $l >"$WORK/r.raw" 2>"$WORK/r.err" </dev/null
            r_rc=$?
            # shellcheck disable=SC2086
            $RUN_LIMIT sandbox-exec -p "$NORUST" "$G" bench $l >"$WORK/g.raw" 2>"$WORK/g.err" </dev/null
            g_rc=$?
            python3 scripts/lib/benchnorm.py "$WORK/r.raw" >"$WORK/r.out" 2>/dev/null
            if ! python3 scripts/lib/benchnorm.py "$WORK/g.raw" >"$WORK/g.out" 2>"$WORK/g.bad"; then
                fail "grasm bench $l -- a timing line not in the format: $(head -1 "$WORK/g.bad")"
                continue
            fi
            if same3 "$r_rc" "$g_rc"; then
                bench_same=$((bench_same + 1))
                bench_timed=$((bench_timed + $(grep -c ' iterations)$' "$WORK/g.raw")))
            else
                fail "grasm bench $l -- exit $r_rc (Rust) and $g_rc (Grasm)"
                show3
            fi
        done
    done <"$WORK/programs"
    echo "bench: $listed programs, $bench_runs commands ($bench_files with a benchmark, each filtered twice)   the same: $bench_same   timing lines in the format: $bench_timed"
fi

# -------------------------------------------------------------------------
# doc, api, bundle, source (docs/self-hosting.md §6.20)
# -------------------------------------------------------------------------

# doc: every corpus program, `doc P`; every tenth and every package's
# entry also with `-o`, into a directory of each command's own.
doc_runs=0
doc_same=0
doc_refused=0
doc_written=0
doc_items=0
tick doc
if want doc; then
    mkdir -p "$WORK/d/r" "$WORK/d/g"
    k=0
    while IFS= read -r src; do
        k=$((k + 1))
        doc_runs=$((doc_runs + 1))
        "$GRASM" doc "$src" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
        r_rc=$?
        g doc "$src" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
        g_rc=$?
        if same3 "$r_rc" "$g_rc"; then
            doc_same=$((doc_same + 1))
            [ "$r_rc" != 0 ] && doc_refused=$((doc_refused + 1))
        else
            fail "grasm doc $src -- exit $r_rc (Rust) and $g_rc (Grasm)"
            show3
        fi
        if [ $((k % 10)) = 0 ] || [[ "$src" == packages/*/src/main.gr ]]; then
            doc_runs=$((doc_runs + 1))
            rm -f "$WORK/d/r/out.md" "$WORK/d/g/out.md"
            "$GRASM" doc "$src" -o "$WORK/d/r/out.md" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
            r_rc=$?
            g doc "$src" -o "$WORK/d/g/out.md" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
            g_rc=$?
            sed -i '' "s|$WORK/d/r/|$WORK/d/g/|g" "$WORK/r.out" "$WORK/r.err"
            if same3 "$r_rc" "$g_rc" &&
                { { [ ! -e "$WORK/d/r/out.md" ] && [ ! -e "$WORK/d/g/out.md" ]; } || cmp -s "$WORK/d/r/out.md" "$WORK/d/g/out.md"; } &&
                { [ "$g_rc" != 0 ] || [ -s "$WORK/d/g/out.md" ]; }; then
                doc_same=$((doc_same + 1))
                if [ "$r_rc" = 0 ]; then
                    doc_written=$((doc_written + 1))
                    n=$(sed -nE 's/^wrote .* \(([0-9]+) item\(s\)\)$/\1/p' "$WORK/g.out")
                    doc_items=$((doc_items + ${n:-0}))
                else
                    doc_refused=$((doc_refused + 1))
                fi
            else
                fail "grasm doc $src -o F -- exit $r_rc (Rust) and $g_rc (Grasm)"
                show3
                diff "$WORK/d/r/out.md" "$WORK/d/g/out.md" | head -4 | sed 's/^/  /'
            fi
        fi
    done <"$WORK/programs"
    echo "doc: $listed programs, $doc_runs commands ($doc_written written with -o, $doc_items items)   the same: $doc_same, $doc_refused of them refusals"
fi

# api: every corpus program; where it has a surface, against that surface
# and four baselines rewritten from it; then an added, a removed and a
# changed public item in a copy of the corpus.
api_runs=0
api_same=0
api_refused=0
api_surfaces=0
api_patch=0
api_baselines=0
api_added=0
api_removed=0
api_changed=0
tick api
if want api; then
    : >"$WORK/with_surface"
    while IFS= read -r src; do
        api_runs=$((api_runs + 1))
        "$GRASM" api "$src" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
        r_rc=$?
        g api "$src" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
        g_rc=$?
        if ! same3 "$r_rc" "$g_rc"; then
            fail "grasm api $src -- exit $r_rc (Rust) and $g_rc (Grasm)"
            show3
            continue
        fi
        api_same=$((api_same + 1))
        if [ "$r_rc" != 0 ]; then
            api_refused=$((api_refused + 1))
            continue
        fi
        [ -s "$WORK/r.out" ] || continue
        api_surfaces=$((api_surfaces + 1))
        echo "$src" >>"$WORK/with_surface"
        cp "$WORK/r.out" "$WORK/base.api"
        # The surface itself, then CR LF line ends, every tab a space, no
        # line at all, and a byte that is not UTF-8.
        sed 's/$/\r/' "$WORK/base.api" >"$WORK/crlf.api"
        tr '\t' ' ' <"$WORK/base.api" >"$WORK/notabs.api"
        : >"$WORK/empty.api"
        { printf '\377'; cat "$WORK/base.api"; } >"$WORK/binary.api"
        for b in base crlf notabs empty binary; do
            api_runs=$((api_runs + 1))
            "$GRASM" api "$src" --against "$WORK/$b.api" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
            r_rc=$?
            g api "$src" --against "$WORK/$b.api" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
            g_rc=$?
            if same3 "$r_rc" "$g_rc"; then
                api_same=$((api_same + 1))
                if [ "$b" = base ]; then
                    grep -c 'this is a PATCH release$' "$WORK/r.out" >/dev/null && api_patch=$((api_patch + 1))
                else
                    api_baselines=$((api_baselines + 1))
                fi
            else
                fail "grasm api $src --against ($b) -- exit $r_rc (Rust) and $g_rc (Grasm)"
                show3
            fi
        done
    done <"$WORK/programs"

    mkdir -p "$WORK/ac"
    for d in $CORPUS_DIRS; do
        mkdir -p "$WORK/ac/$(dirname "$d")"
        cp -R "$d" "$WORK/ac/$d"
    done
    # api_against SRC BASELINE KIND: both commands, from the copy.
    api_against() {
        api_runs=$((api_runs + 1))
        (cd "$WORK/ac" && "$GRASM" api "$1" --against "$2" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null)
        r_rc=$?
        (cd "$WORK/ac" && g api "$1" --against "$2" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null)
        g_rc=$?
        if same3 "$r_rc" "$g_rc"; then
            api_same=$((api_same + 1))
            case "$3" in
            added) grep -c '^ADDED    .*::api_probe$' "$WORK/r.out" >/dev/null && api_added=$((api_added + 1)) ;;
            removed) grep -c '^REMOVED  .*::api_probe$' "$WORK/r.out" >/dev/null && api_removed=$((api_removed + 1)) ;;
            changed) grep -c '^CHANGED  .*::api_probe$' "$WORK/r.out" >/dev/null && api_changed=$((api_changed + 1)) ;;
            esac
        else
            fail "grasm api $1 --against, an item $3 -- exit $r_rc (Rust) and $g_rc (Grasm)"
            show3
        fi
    }
    while IFS= read -r src; do
        f="$WORK/ac/$src"
        cp "$f" "$WORK/orig.gr"
        (cd "$WORK/ac" && "$GRASM" api "$src" >"$WORK/b0.api" 2>/dev/null </dev/null)
        printf '\npub fn api_probe() -> i64 {\n    1\n}\n' >>"$f"
        (cd "$WORK/ac" && "$GRASM" api "$src" >"$WORK/b1.api" 2>/dev/null </dev/null)
        api_against "$src" "$WORK/b0.api" added
        cp "$WORK/orig.gr" "$f"
        api_against "$src" "$WORK/b1.api" removed
        printf '\npub fn api_probe(n: i64) -> i64 {\n    n\n}\n' >>"$f"
        api_against "$src" "$WORK/b1.api" changed
        cp "$WORK/orig.gr" "$f"
    done <"$WORK/with_surface"
    rm -rf "$WORK/ac"
    echo "api: $listed programs, $api_runs commands ($api_surfaces with a surface)   the same: $api_same, $api_refused of them refusals   against its own surface, a patch: $api_patch   against a rewritten baseline: $api_baselines   an item added: $api_added, removed: $api_removed, changed: $api_changed"
fi

# bundle: every program with a `main`, built without `--native`; the Grasm
# bundle is the command followed by the Rust bundle's payload, byte for
# byte; both run; the Grasm one made twice.
bundles=0
bundle_same=0
bundle_refused=0
bundle_payload=0
bundle_ran=0
bundle_repro=0
tick bundle
if want bundle; then
    mkdir -p "$WORK/u/r" "$WORK/u/g" "$WORK/u/g2"
    r_exe=$(wc -c <"$GRASM" | tr -d ' ')
    g_exe=$(wc -c <"$G" | tr -d ' ')
    while IFS= read -r src; do
        bundles=$((bundles + 1))
        rm -f "$WORK/u/r/prog" "$WORK/u/g/prog" "$WORK/u/g2/prog"
        "$GRASM" build "$src" -o "$WORK/u/r/prog" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
        r_rc=$?
        g build "$src" -o "$WORK/u/g/prog" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
        g_rc=$?
        sed "s|$WORK/u/r/|$WORK/u/g/|g" "$WORK/r.out" >"$WORK/r.norm"
        sed "s|$WORK/u/r/|$WORK/u/g/|g" "$WORK/r.err" >"$WORK/r.enorm"
        size=$(wc -c <"$WORK/u/g/prog" 2>/dev/null | tr -d ' ')
        if ! cmp -s <(norm_built "$WORK/r.norm" Cranelift) <(norm_built "$WORK/g.out" Grasm) ||
            ! cmp -s "$WORK/r.enorm" "$WORK/g.err" || [ "$r_rc" != "$g_rc" ] ||
            { [ "$g_rc" = 0 ] && ! grep -c "^built \`$WORK/u/g/prog\` ($size bytes, [0-9]* module(s))\$" "$WORK/g.out" >/dev/null; }; then
            fail "grasm build $src (a bundle) -- exit $r_rc (Rust) and $g_rc (Grasm)"
            diff "$WORK/r.norm" "$WORK/g.out" | head -4 | sed 's/^/  /'
            diff "$WORK/r.enorm" "$WORK/g.err" | head -4 | sed 's/^/  /'
            continue
        fi
        bundle_same=$((bundle_same + 1))
        if [ "$r_rc" != 0 ]; then
            bundle_refused=$((bundle_refused + 1))
            continue
        fi
        r_size=$(wc -c <"$WORK/u/r/prog" | tr -d ' ')
        if [ -x "$WORK/u/g/prog" ] && [ $((size - g_exe)) = $((r_size - r_exe)) ] &&
            cmp -s <(head -c "$g_exe" "$WORK/u/g/prog") "$G" &&
            cmp -s <(tail -c "+$((r_exe + 1))" "$WORK/u/r/prog") <(tail -c "+$((g_exe + 1))" "$WORK/u/g/prog"); then
            bundle_payload=$((bundle_payload + 1))
        else
            fail "grasm build $src (a bundle) -- not the command followed by the Rust bundle's payload ($size and $r_size bytes)"
            continue
        fi
        # Run as `run` runs them, from the checkout with no argument; then
        # with arguments, each from an empty directory of its own, whose
        # files are compared too -- a program may take an argument for a
        # path to write, which from the checkout would be litter.
        ran_ok=1
        for how in plain args; do
            rm -rf "$WORK/u/rd" "$WORK/u/gd"
            mkdir -p "$WORK/u/rd" "$WORK/u/gd"
            if [ "$how" = plain ]; then
                $RUN_LIMIT "$WORK/u/r/prog" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
                r_rc=$?
                $RUN_LIMIT sandbox-exec -p "$NORUST" "$WORK/u/g/prog" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
                g_rc=$?
            else
                (cd "$WORK/u/rd" && $RUN_LIMIT "$WORK/u/r/prog" a "b c" -- -d >"$WORK/r.out" 2>"$WORK/r.err" </dev/null)
                r_rc=$?
                (cd "$WORK/u/gd" && $RUN_LIMIT sandbox-exec -p "$NORUST" "$WORK/u/g/prog" a "b c" -- -d >"$WORK/g.out" 2>"$WORK/g.err" </dev/null)
                g_rc=$?
            fi
            strip_trace "$(cat "$WORK/r.err")" >"$WORK/r.strip"
            if cmp -s "$WORK/r.out" "$WORK/g.out" && [ "$r_rc" = "$g_rc" ] && [ "$r_rc" != 124 ] &&
                [ "$(cat "$WORK/r.strip")" == "$(cat "$WORK/g.err")" ] &&
                [ "$(listing "$WORK/u/rd")" = "$(listing "$WORK/u/gd")" ]; then
                :
            else
                ran_ok=0
                fail "$src bundled by each runs otherwise ($how) -- exit $r_rc (Rust's bundle) and $g_rc (Grasm's)"
                diff "$WORK/r.out" "$WORK/g.out" | head -4 | sed 's/^/  /'
                diff "$WORK/r.strip" "$WORK/g.err" | head -4 | sed 's/^/  /'
                diff <(listing "$WORK/u/rd") <(listing "$WORK/u/gd") | head -4 | sed 's/^/  /'
            fi
        done
        rm -rf "$WORK/u/rd" "$WORK/u/gd"
        [ "$ran_ok" = 1 ] && bundle_ran=$((bundle_ran + 1))
        if g build "$src" -o "$WORK/u/g2/prog" >/dev/null 2>&1 </dev/null && cmp -s "$WORK/u/g/prog" "$WORK/u/g2/prog"; then
            bundle_repro=$((bundle_repro + 1))
        else
            fail "grasm build $src (a bundle) -- built twice, two bundles"
        fi
    done <"$WORK/mains"
    rm -rf "$WORK/u"
    echo "bundle: $bundles programs with a main   the same output: $bundle_same, $bundle_refused of them refusals   the command and Rust's payload: $bundle_payload   run alike, plain and with arguments: $bundle_ran   built twice the same: $bundle_repro"
fi

# source: every corpus program, `--source`; every tenth with a `main` run
# from the file the Grasm command wrote, by both.
sources=0
sources_beside=0
source_beside=0
source_same=0
source_refused=0
source_ran=0
tick source
if want source; then
    mkdir -p "$WORK/s/r" "$WORK/s/g"
    # Without `-o` the file is the source's stem, here; with an empty one it
    # goes beside the source, every trailing `.gr` taken off: tried on a
    # copy in each directory, every file left compared.
    for o in none empty; do
        sources_beside=$((sources_beside + 1))
        for side in r g; do
            rm -rf "$WORK/s/$side"/*
            cp examples/hello.gr "$WORK/s/$side/x.gr.gr"
        done
        if [ "$o" = none ]; then set -- build x.gr.gr --source; else set -- build x.gr.gr --source -o ""; fi
        (cd "$WORK/s/r" && "$GRASM" "$@" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null)
        r_rc=$?
        (cd "$WORK/s/g" && g "$@" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null)
        g_rc=$?
        if same3 "$r_rc" "$g_rc" && [ "$r_rc" = 0 ] && [ "$(listing "$WORK/s/r")" = "$(listing "$WORK/s/g")" ] &&
            [ "$(cd "$WORK/s/r" && find . -type f | sort | xargs cat | cksum)" = "$(cd "$WORK/s/g" && find . -type f | sort | xargs cat | cksum)" ] &&
            [ "$(find "$WORK/s/g" -type f | grep -c .)" = 2 ]; then
            source_beside=$((source_beside + 1))
        else
            fail "grasm $* -- exit $r_rc (Rust) and $g_rc (Grasm)"
            show3
        fi
    done
    rm -rf "$WORK/s/r"/* "$WORK/s/g"/*
    k=0
    while IFS= read -r src; do
        sources=$((sources + 1))
        rm -f "$WORK/s/r/x.bundle.gr" "$WORK/s/g/x.bundle.gr"
        "$GRASM" build "$src" --source -o "$WORK/s/r/x.bundle.gr" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
        r_rc=$?
        g build "$src" --source -o "$WORK/s/g/x.bundle.gr" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
        g_rc=$?
        sed -i '' "s|$WORK/s/r/|$WORK/s/g/|g" "$WORK/r.out" "$WORK/r.err"
        if ! same3 "$r_rc" "$g_rc" ||
            { { [ -e "$WORK/s/r/x.bundle.gr" ] || [ -e "$WORK/s/g/x.bundle.gr" ]; } &&
                ! cmp -s "$WORK/s/r/x.bundle.gr" "$WORK/s/g/x.bundle.gr"; } ||
            { [ "$g_rc" = 0 ] && [ ! -s "$WORK/s/g/x.bundle.gr" ]; }; then
            fail "grasm build $src --source -- exit $r_rc (Rust) and $g_rc (Grasm)"
            show3
            diff "$WORK/s/r/x.bundle.gr" "$WORK/s/g/x.bundle.gr" | head -4 | sed 's/^/  /'
            continue
        fi
        source_same=$((source_same + 1))
        if [ "$r_rc" != 0 ]; then
            source_refused=$((source_refused + 1))
            continue
        fi
        grep -qxF "$src" "$WORK/mains" || continue
        k=$((k + 1))
        [ $((k % 10)) = 1 ] || continue
        $RUN_LIMIT "$GRASM" run "$WORK/s/g/x.bundle.gr" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
        r_rc=$?
        $RUN_LIMIT sandbox-exec -p "$NORUST" "$G" run "$WORK/s/g/x.bundle.gr" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
        g_rc=$?
        if cmp -s "$WORK/r.out" "$WORK/g.out" && [ "$r_rc" = "$g_rc" ] && [ "$r_rc" != 124 ] &&
            [ "$(strip_trace "$(cat "$WORK/r.err")")" == "$(cat "$WORK/g.err")" ]; then
            source_ran=$((source_ran + 1))
        else
            fail "grasm run on $src's --source file -- exit $r_rc (Rust) and $g_rc (Grasm)"
            diff "$WORK/r.out" "$WORK/g.out" | head -4 | sed 's/^/  /'
            diff <(strip_trace "$(cat "$WORK/r.err")") "$WORK/g.err" | head -4 | sed 's/^/  /'
        fi
    done <"$WORK/programs"
    rm -rf "$WORK/s"
    echo "source: $sources programs   the same output and file: $source_same, $source_refused of them refusals   run from the file alike: $source_ran   written beside the source alike: $source_beside of $sources_beside"
fi

# -------------------------------------------------------------------------
# build, target
# -------------------------------------------------------------------------
builds=0
built_same=0
build_refused=0
ran_same=0
repro=0
external=0
targets=0
target_same=0
tick build,target
if want build || want target; then
    mkdir -p "$WORK/b/r" "$WORK/b/g" "$WORK/b/g2" "$WORK/t/r" "$WORK/t/g" "$WORK/t/g2"
    k=0
    while IFS= read -r src; do
        if corpus_external "$src"; then
            external=$((external + 1))
            continue
        fi
        k=$((k + 1))
        if want build; then
            builds=$((builds + 1))
            rm -f "$WORK/b/r/prog" "$WORK/b/g/prog" "$WORK/b/g2/prog"
            "$GRASM" build "$src" --native --no-incremental -o "$WORK/b/r/prog" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
            r_rc=$?
            g build "$src" --native --no-incremental -o "$WORK/b/g/prog" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
            g_rc=$?
            size=$(wc -c <"$WORK/b/g/prog" 2>/dev/null | tr -d ' ')
            # The two outputs' paths differ in their directory alone.
            sed "s|$WORK/b/r/|$WORK/b/g/|g" "$WORK/r.out" >"$WORK/r.norm"
            sed "s|$WORK/b/r/|$WORK/b/g/|g" "$WORK/r.err" >"$WORK/r.enorm"
            if ! cmp -s <(norm_built "$WORK/r.norm" Cranelift) <(norm_built "$WORK/g.out" Grasm) ||
                ! cmp -s "$WORK/r.enorm" "$WORK/g.err" || [ "$r_rc" != "$g_rc" ] ||
                { [ "$g_rc" = 0 ] && [ "$(cat "$WORK/g.out")" != "built \`$WORK/b/g/prog\` natively ($size bytes, Grasm)" ]; }; then
                fail "grasm build --native $src -- exit $r_rc (Rust) and $g_rc (Grasm)"
                diff "$WORK/r.out" "$WORK/g.out" | head -4 | sed 's/^/  /'
                diff "$WORK/r.err" "$WORK/g.err" | head -4 | sed 's/^/  /'
                continue
            fi
            built_same=$((built_same + 1))
            if [ "$r_rc" != 0 ]; then
                build_refused=$((build_refused + 1))
                continue
            fi
            $RUN_LIMIT "$WORK/b/r/prog" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
            r_rc=$?
            $RUN_LIMIT "$WORK/b/g/prog" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
            g_rc=$?
            if cmp -s "$WORK/r.out" "$WORK/g.out" && cmp -s "$WORK/r.err" "$WORK/g.err" && [ "$r_rc" = "$g_rc" ]; then
                ran_same=$((ran_same + 1))
            else
                fail "$src built by each runs otherwise -- exit $r_rc (Rust's build) and $g_rc (Grasm's)"
                diff "$WORK/r.out" "$WORK/g.out" | head -4 | sed 's/^/  /'
                diff "$WORK/r.err" "$WORK/g.err" | head -4 | sed 's/^/  /'
            fi
            if g build "$src" --native --no-incremental -o "$WORK/b/g2/prog" >/dev/null 2>&1 </dev/null &&
                cmp -s "$WORK/b/g/prog" "$WORK/b/g2/prog"; then
                repro=$((repro + 1))
            else
                fail "grasm build --native $src -- built twice, two executables"
            fi
        fi
        if want target && [ $((k % 10)) = 1 ]; then
            targets=$((targets + 1))
            # Each triple with the start of the object it must write: the
            # format's magic, then its class and machine (Mach-O's cputype;
            # ELF's class, data and version, and e_machine at offset 18).
            for tt in x86_64-apple-darwin:cffaedfe07000001: x86_64-unknown-linux-gnu:7f454c4602010100:3e00 \
                aarch64-unknown-linux-gnu:7f454c4602010100:b700; do
                IFS=: read -r triple want_header want_machine <<<"$tt"
                rm -f "$WORK/t/r/p.o" "$WORK/t/g/p.o" "$WORK/t/g2/p.o"
                "$GRASM" build "$src" --native --target "$triple" -o "$WORK/t/r/p.o" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
                r_rc=$?
                g build "$src" --native --target "$triple" -o "$WORK/t/g/p.o" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
                g_rc=$?
                g build "$src" --native --target "$triple" -o "$WORK/t/g2/p.o" >/dev/null 2>&1 </dev/null
                sed "s|$WORK/t/r/|$WORK/t/g/|g" "$WORK/r.out" >"$WORK/r.norm"
                header=$(head -c 8 "$WORK/t/g/p.o" 2>/dev/null | od -An -tx1 | tr -d ' \n')
                machine=$(dd if="$WORK/t/g/p.o" bs=1 skip=18 count=2 2>/dev/null | od -An -tx1 | tr -d ' \n')
                if cmp -s "$WORK/r.norm" "$WORK/g.out" && cmp -s "$WORK/r.err" "$WORK/g.err" && [ "$r_rc" = "$g_rc" ] &&
                    { [ "$g_rc" != 0 ] || { [ "$header" = "$want_header" ] && { [ -z "$want_machine" ] || [ "$machine" = "$want_machine" ]; } &&
                        cmp -s "$WORK/t/g/p.o" "$WORK/t/g2/p.o"; }; }; then
                    target_same=$((target_same + 1))
                else
                    fail "grasm build --native --target $triple $src -- exit $r_rc (Rust) and $g_rc (Grasm), object header $header, machine $machine"
                    diff "$WORK/r.norm" "$WORK/g.out" | head -4 | sed 's/^/  /'
                fi
            done
        fi
    done <"$WORK/mains"
    if want build; then
        echo "build: $builds programs with a main ($external link a system library)   the same output: $built_same, $build_refused of them refusals   run alike: $ran_same   built twice the same: $repro"
    fi
    if want target; then
        echo "target: $targets programs, each for x86_64-apple-darwin, x86_64-unknown-linux-gnu and aarch64-unknown-linux-gnu   the same output, the triple's object made twice the same: $target_same of $((3 * targets))"
    fi
fi

# -------------------------------------------------------------------------
# The package commands (§6.21). Each side works in a copy of its own -- the
# checkout's tracked files, or `regcases.py`'s trees -- because `deps`
# writes a lockfile into the package, `add` its manifest, `publish` a
# registry; the copies' own paths are taken out of the output (`@`). A
# registry is a directory in the copy: nothing reaches the network, and no
# `.grasm/registry` above the work directory, or `GRASM_REGISTRY` in the
# environment, can stand in for the one a case names.
# -------------------------------------------------------------------------
unset GRASM_REGISTRY
PK="$(cd "$WORK" && pwd -P)/pk"
tick registry,deps,add,publish
if want registry || want deps || want add || want publish; then
    up=$(dirname "$PK")
    while [ "$up" != / ]; do
        if [ -e "$up/.grasm/registry" ]; then
            echo "error: $up/.grasm/registry exists, and a package here without a registry of its own would find it"
            exit 1
        fi
        up=$(dirname "$up")
    done
fi

# Every entry under `$1`, with its mode, and each file's digest.
pk_tree() {
    (cd "$1" && find . -mindepth 1 | LC_ALL=C sort | while IFS= read -r f; do
        if [ -L "$f" ]; then
            echo "l $f"
        elif [ -d "$f" ]; then
            echo "d $(stat -f %Lp "$f") $f"
        else
            echo "f $(stat -f %Lp "$f") $f $(shasum -a 256 <"$f" | cut -c1-16)"
        fi
    done)
}

# pk_pair DIR ENV ARGS...: the Rust command in $PK/r/DIR and the Grasm one
# in $PK/g/DIR, ENV (`-` for none) set for both; their output with the
# copies' paths taken out, in $WORK/pk.{r,g}.{out,err,rc}.
pk_pair() {
    local dir=$1 env=$2
    shift 2
    local s
    for s in r g; do
        local -a run=("$GRASM")
        [ "$s" = g ] && run=(sandbox-exec -p "$NOEXEC" "$G")
        if [ "$env" = - ]; then
            (cd "$PK/$s/$dir" && $RUN_LIMIT "${run[@]}" "$@" >"$WORK/pk.$s.out" 2>"$WORK/pk.$s.err" </dev/null)
        else
            (cd "$PK/$s/$dir" && env "$env" $RUN_LIMIT "${run[@]}" "$@" >"$WORK/pk.$s.out" 2>"$WORK/pk.$s.err" </dev/null)
        fi
        echo $? >"$WORK/pk.$s.rc"
        sed -i '' -e "s|$PK/$s|@|g" "$WORK/pk.$s.out" "$WORK/pk.$s.err"
    done
}

# Whether the last pair answered alike; reported as $1 if not.
pk_same() {
    if cmp -s "$WORK/pk.r.out" "$WORK/pk.g.out" && cmp -s "$WORK/pk.r.err" "$WORK/pk.g.err" &&
        cmp -s "$WORK/pk.r.rc" "$WORK/pk.g.rc"; then
        return 0
    fi
    fail "$1 -- exit $(cat "$WORK/pk.r.rc") (Rust) and $(cat "$WORK/pk.g.rc") (Grasm)"
    diff "$WORK/pk.r.out" "$WORK/pk.g.out" | head -6 | sed 's/^/  /'
    diff "$WORK/pk.r.err" "$WORK/pk.g.err" | head -6 | sed 's/^/  /'
    return 1
}

# Whether file $1 (under each copy) is the same on both sides, or absent
# from both.
pk_file_same() {
    if [ -e "$PK/r/$1" ] || [ -e "$PK/g/$1" ]; then
        cmp -s "$PK/r/$1" "$PK/g/$1"
    fi
}

# A copy of the checkout's tracked files for each side.
pk_checkout() {
    rm -rf "$PK"
    mkdir -p "$PK/r" "$PK/g"
    git ls-files -z | (cd "$ROOT" && cpio -0pdm "$PK/r" 2>/dev/null)
    git ls-files -z | (cd "$ROOT" && cpio -0pdm "$PK/g" 2>/dev/null)
}

# -------------------------------------------------------------------------
# registry: `regcases.py`'s package graphs and registries, its commands in
# order on each side's copy, the output and every file of the case compared
# after each one
# -------------------------------------------------------------------------
reg_runs=0
reg_same=0
reg_deps=0
reg_add=0
reg_publish=0
reg_edits=0
reg_refused=0
if want registry; then
    rm -rf "$PK"
    python3 scripts/lib/regcases.py "$PK/r" >"$WORK/regcmds"
    python3 scripts/lib/regcases.py "$PK/g" >/dev/null
    while IFS=$'\t' read -r case_name cwd env line; do
        read -r -a args <<<"$line"
        if [ "${args[0]}" = @edit ]; then
            (cd "$PK/r/$case_name/$cwd" && python3 "$ROOT/scripts/lib/lockedit.py" "${args[1]}" "${args[2]}") &&
                (cd "$PK/g/$case_name/$cwd" && python3 "$ROOT/scripts/lib/lockedit.py" "${args[1]}" "${args[2]}") ||
                fail "registry $case_name: the edit ${args[1]} could not be made"
            reg_edits=$((reg_edits + 1))
            continue
        fi
        reg_runs=$((reg_runs + 1))
        case "${args[0]}" in
        deps) reg_deps=$((reg_deps + 1)) ;;
        add) reg_add=$((reg_add + 1)) ;;
        publish) reg_publish=$((reg_publish + 1)) ;;
        esac
        pk_pair "$case_name/$cwd" "$env" "${args[@]}"
        pk_tree "$PK/r/$case_name" >"$WORK/pk.r.tree"
        pk_tree "$PK/g/$case_name" >"$WORK/pk.g.tree"
        if pk_same "registry $case_name: grasm $line (in $cwd, $env)"; then
            if cmp -s "$WORK/pk.r.tree" "$WORK/pk.g.tree"; then
                reg_same=$((reg_same + 1))
                [ "$(cat "$WORK/pk.r.rc")" != 0 ] && reg_refused=$((reg_refused + 1))
            else
                fail "registry $case_name: grasm $line (in $cwd, $env) -- the files differ"
                diff "$WORK/pk.r.tree" "$WORK/pk.g.tree" | head -6 | sed 's/^/  /'
            fi
        fi
    done <"$WORK/regcmds"
    echo "registry: $reg_runs commands ($reg_deps deps, $reg_add add, $reg_publish publish; $reg_edits lockfile edits between them)   the same, files and all: $reg_same, $reg_refused of them refusals"
fi

# Every package in the checkout: the directories of the manifests git tracks.
if [ -n "${PACKAGES:-}" ]; then
    cp "$PACKAGES" "$WORK/packages"
else
    git ls-files '*grasm.toml' | sed -e 's|/grasm.toml$||' -e 's|^grasm.toml$|.|' >"$WORK/packages"
fi
packages=$(grep -c . "$WORK/packages")

# -------------------------------------------------------------------------
# deps: every package, `deps --locked` (the tracked lockfile or none), `deps`
# (the lockfile written), `deps --locked` over it; the lockfile compared
# after each
# -------------------------------------------------------------------------
deps_runs=0
deps_same=0
deps_written=0
deps_refused=0
if want deps; then
    pk_checkout
    while IFS= read -r p; do
        for flags in --locked "" --locked; do
            deps_runs=$((deps_runs + 1))
            pk_pair . - deps "$p" $flags
            if pk_same "grasm deps $p $flags"; then
                if pk_file_same "$p/grasm.lock"; then
                    deps_same=$((deps_same + 1))
                    [ "$(cat "$WORK/pk.r.rc")" != 0 ] && deps_refused=$((deps_refused + 1))
                    [ -z "$flags" ] && grep -q '^wrote ' "$WORK/pk.r.out" && deps_written=$((deps_written + 1))
                else
                    fail "grasm deps $p $flags -- the lockfiles differ"
                    diff "$PK/r/$p/grasm.lock" "$PK/g/$p/grasm.lock" | head -6 | sed 's/^/  /'
                fi
            fi
        done
    done <"$WORK/packages"
    echo "deps: $packages packages, $deps_runs commands   the same, lockfiles and all: $deps_same, $deps_refused of them refusals   lockfiles written: $deps_written"
fi

# -------------------------------------------------------------------------
# add: every package, a registry dependency added to its manifest
# -------------------------------------------------------------------------
add_runs=0
add_same=0
add_refused=0
if want add; then
    pk_checkout
    while IFS= read -r p; do
        add_runs=$((add_runs + 1))
        pk_pair . - add clidiff_probe ^1.2.3 "$p"
        if pk_same "grasm add clidiff_probe ^1.2.3 $p"; then
            if pk_file_same "$p/grasm.toml"; then
                add_same=$((add_same + 1))
                [ "$(cat "$WORK/pk.r.rc")" != 0 ] && add_refused=$((add_refused + 1))
            else
                fail "grasm add clidiff_probe ^1.2.3 $p -- the manifests differ"
            fi
        fi
    done <"$WORK/packages"
    echo "add: $packages packages   the same, manifests and all: $add_same, $add_refused of them refusals"
fi

# -------------------------------------------------------------------------
# publish: every package into a registry of each side's own; after each, the
# registry's every path and mode, and the bytes of what it just wrote; at
# the end every byte of the whole registry
# -------------------------------------------------------------------------
pub_runs=0
pub_same=0
pub_done=0
# Every path under `$1` and its mode, one `stat` for the lot: comparing
# every byte after each of 1,448 publishes would be quadratic.
pk_names() {
    (cd "$1" && find . -mindepth 1 -exec stat -f '%Lp %N' {} + | LC_ALL=C sort)
}
if want publish; then
    pk_checkout
    mkdir -p "$PK/r/clidiff-registry" "$PK/g/clidiff-registry"
    while IFS= read -r p; do
        pub_runs=$((pub_runs + 1))
        pk_pair . - publish "$p" --registry clidiff-registry
        if pk_same "grasm publish $p --registry clidiff-registry"; then
            dest=$(sed -n 's/^published .* to \(clidiff-registry\/.*\)$/\1/p' "$WORK/pk.r.out")
            if ! cmp -s <(pk_names "$PK/r/clidiff-registry") <(pk_names "$PK/g/clidiff-registry"); then
                fail "grasm publish $p --registry clidiff-registry -- the registries' paths differ"
                diff <(pk_names "$PK/r/clidiff-registry") <(pk_names "$PK/g/clidiff-registry") | head -6 | sed 's/^/  /'
            elif [ -n "$dest" ] && ! cmp -s <(pk_tree "$PK/r/$dest") <(pk_tree "$PK/g/$dest"); then
                fail "grasm publish $p --registry clidiff-registry -- what it wrote differs"
                diff <(pk_tree "$PK/r/$dest") <(pk_tree "$PK/g/$dest") | head -6 | sed 's/^/  /'
            else
                pub_same=$((pub_same + 1))
                [ "$(cat "$WORK/pk.r.rc")" = 0 ] && pub_done=$((pub_done + 1))
            fi
        fi
    done <"$WORK/packages"
    if ! cmp -s <(pk_tree "$PK/r/clidiff-registry") <(pk_tree "$PK/g/clidiff-registry"); then
        fail "publish: the two registries differ at the end"
        diff <(pk_tree "$PK/r/clidiff-registry") <(pk_tree "$PK/g/clidiff-registry") | head -6 | sed 's/^/  /'
    fi
    echo "publish: $packages packages   the same, registries and all: $pub_same, $pub_done of them published"
fi
rm -rf "$PK"

# -------------------------------------------------------------------------
# journal, dap, lsp (docs/self-hosting.md §6.22)
# -------------------------------------------------------------------------

# Whether the last two runs, $WORK/r.* and $WORK/g.*, said the same, a
# panic's stack trace taken out of the Rust side's stderr as in `run`.
same_run() { # r_rc g_rc
    [ "$1" = "$2" ] && cmp -s "$WORK/r.out" "$WORK/g.out" &&
        [ "$(strip_trace "$(cat "$WORK/r.err")")" == "$(strip_trace "$(cat "$WORK/g.err")")" ]
}

# journal: every corpus program with a `main`, run by each command under
# `GRASM_RECORD`, each into a file of its own: the same output and status,
# the same file or none, and the two the same bytes but for the values of
# the built-ins that answer differently each time (scripts/lib/jnorm.py).
# Every recording is then replayed by both commands, the Grasm command's
# replayed by Rust too, and Rust's printed by both with and without
# `--full`; and from every one that holds more than `args`, and every tenth
# other, the journals scripts/lib/jmangle.py makes, each replayed and
# printed by both (every one at first: five hours, most of it on the 140
# that hold `args` alone); and the same for
# scripts/fixtures/journal/, which journal from tasks. Then each program whose
# recording holds more than `args` is built natively by the Grasm command,
# recorded by the executable, and replayed by both commands' `run`.
j_runs=0
j_same=0
j_files=0
j_replayed=0
j_shown=0
j_mangled=0
j_iofailed=0
j_handles=0
declare -a J_HANDLES=()
j_native=0
j_native_same=0
mkdir -p "$WORK/jrec"
: >"$WORK/jrich"
# Each side of a recording starts from the same files (docs/self-hosting.md
# §6.36). The two run here one after the other, so what the first leaves
# the second finds: on a fresh runner the Rust side met no scratch files and
# the Grasm side met the Rust side's, and seven file-system programs'
# journals differed in what `file_exists`, `remove_tree` and their kin
# found, where this Mac, which keeps every run's leftovers, gave both sides
# the same ones and all 653 agreed. So each side records with an empty
# TMPDIR -- the same path both times, since the journal records what `env`
# answers -- and the paths directly under /tmp that the program's sources
# name ("/tmp/<name>", in its file, or in its package for one under src/)
# are taken away before each side and after the second, leaving nothing.
JTMP="$WORK/jtmp"
JSCRATCH=
j_scratch() { # SRC
    local where=$1
    case "$1" in */src/*) where=${1%%/src/*} ;; esac
    grep -rhoE '"/tmp/[A-Za-z0-9._-]+' "$where" --include='*.gr' 2>/dev/null | sed 's/^"//' |
        grep -E '^/tmp/[A-Za-z0-9._-]*[A-Za-z0-9][A-Za-z0-9._-]*$' | sort -u
}
j_clean() {
    rm -rf "$JTMP"
    mkdir -p "$JTMP"
    local p
    for p in $JSCRATCH; do rm -rf "$p"; done
}
# What a recording that differs leaves, so a run elsewhere -- a CI runner --
# shows the difference itself: both journals as written, and as the Rust
# command prints them with --full, and both sides' output and text, each
# cut at 256 KiB, for the first 16 such programs, under
# CLIDIFF_KEEP (by default clidiff-kept/ beside the gate's log, when
# allgates names a LOGS); and the first 40 lines that differ between the two
# printed journals, in this log, whatever is kept.
JKEEP=${CLIDIFF_KEEP:-${LOGS:+$LOGS/clidiff-kept}}
j_kept=0
j_keep() { # SRC
    local d="$WORK/jdiff" f
    rm -rf "$d"
    mkdir -p "$d"
    for f in jr jg; do
        if [ -f "$WORK/$f.jrnl" ]; then
            "$GRASM" journal "$WORK/$f.jrnl" --full >"$d/$f.txt" 2>&1
        else
            echo "(no journal)" >"$d/$f.txt"
        fi
    done
    echo "  the journals as the Rust command prints them, Rust's (<) and the Grasm command's (>):"
    diff "$d/jr.txt" "$d/jg.txt" | head -40 | cut -c1-240 | sed 's/^/    /'
    echo "  scratch paths: ${JSCRATCH:-none}"
    [ -n "$JKEEP" ] && [ "$j_kept" -lt 16 ] || return 0
    j_kept=$((j_kept + 1))
    local k
    k="$JKEEP/journal-$j_kept-$(echo "$1" | tr '/' '_')"
    mkdir -p "$k"
    echo "$1" >"$k/program.txt"
    for f in jr.jrnl jg.jrnl r.out r.err g.out g.err; do
        [ -f "$WORK/$f" ] && head -c 262144 "$WORK/$f" >"$k/$f"
    done
    head -c 262144 "$d/jr.txt" >"$k/jr.txt"
    head -c 262144 "$d/jg.txt" >"$k/jg.txt"
    echo "  kept: $k"
}
tick journal
if want journal; then
    n=0
    while IFS= read -r src; do
        n=$((n + 1))
        j_runs=$((j_runs + 1))
        rm -f "$WORK/jr.jrnl" "$WORK/jg.jrnl"
        JSCRATCH=$(j_scratch "$src")
        j_clean
        GRASM_RECORD="$WORK/jr.jrnl" TMPDIR="$JTMP" $RUN_LIMIT "$GRASM" run "$src" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
        r_rc=$?
        j_clean
        GRASM_RECORD="$WORK/jg.jrnl" TMPDIR="$JTMP" $RUN_LIMIT sandbox-exec -p "$NORUST" "$GJ" run "$src" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
        g_rc=$?
        j_clean
        if ! same_run "$r_rc" "$g_rc"; then
            fail "GRASM_RECORD grasm run $src -- exit $r_rc (Rust) and $g_rc (Grasm)"
            diff "$WORK/r.out" "$WORK/g.out" | head -4 | sed 's/^/  /'
            diff "$WORK/r.err" "$WORK/g.err" | head -4 | sed 's/^/  /'
            j_keep "$src"
            continue
        fi
        if { [ -f "$WORK/jr.jrnl" ] && [ ! -f "$WORK/jg.jrnl" ]; } || { [ ! -f "$WORK/jr.jrnl" ] && [ -f "$WORK/jg.jrnl" ]; }; then
            fail "GRASM_RECORD grasm run $src -- a journal written by one command and not the other"
            j_keep "$src"
            continue
        fi
        if [ ! -f "$WORK/jr.jrnl" ]; then
            j_same=$((j_same + 1))
            continue
        fi
        j_files=$((j_files + 1))
        why=$(python3 scripts/lib/jnorm.py "$WORK/jr.jrnl" "$WORK/jg.jrnl")
        case $? in
        0) ;;
        # A failed name lookup, which the Grasm runtime reports as ENOENT,
        # the code `getaddrinfo` gave dropped, where the Rust command says
        # "failed to lookup address information: ..."
        # (docs/known-issues.md; the coordinator's decision, §6.23): counted,
        # printed, held to one. Every other IoFailed text is the reference's.
        2)
            j_iofailed=$((j_iofailed + 1))
            echo "  a failed lookup's IoFailed text: $src -- $why"
            ;;
        # Socket handles numbered otherwise after a `net_close`, and only
        # them, as one renumbering. The Rust interpreter never gave a handle
        # out twice until 2026-12-26 (docs/known-issues.md); now none may be
        # numbered otherwise, and the count, held to 0 below, says so.
        3)
            j_handles=$((j_handles + 1))
            J_HANDLES+=("$src -- $why")
            ;;
        *)
            fail "GRASM_RECORD grasm run $src -- the journals differ: $why"
            j_keep "$src"
            continue
            ;;
        esac
        cp "$WORK/jr.jrnl" "$WORK/jrec/$n.jrnl"
        ok=1
        # Replayed: Rust's recording by both, the Grasm command's by Rust.
        for pair in "jr.jrnl:G" "jg.jrnl:R"; do
            j=${pair%%:*}
            GRASM_REPLAY="$WORK/$j" $RUN_LIMIT "$GRASM" run "$src" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
            r_rc=$?
            if [ "${pair#*:}" = G ]; then
                GRASM_REPLAY="$WORK/$j" $RUN_LIMIT sandbox-exec -p "$NORUST" "$GJ" run "$src" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
            else
                GRASM_REPLAY="$WORK/jr.jrnl" $RUN_LIMIT sandbox-exec -p "$NORUST" "$GJ" run "$src" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
            fi
            g_rc=$?
            if same_run "$r_rc" "$g_rc"; then
                j_replayed=$((j_replayed + 1))
            else
                fail "GRASM_REPLAY=$j grasm run $src -- exit $r_rc (Rust) and $g_rc (Grasm)"
                diff "$WORK/r.out" "$WORK/g.out" | head -4 | sed 's/^/  /'
                diff "$WORK/r.err" "$WORK/g.err" | head -4 | sed 's/^/  /'
                ok=0
            fi
        done
        # Printed, as the file is, by both.
        for j in jr.jrnl; do
            for full in "" --full; do
                (cd "$WORK" && "$GRASM" journal "$j" $full >r.out 2>r.err)
                r_rc=$?
                (cd "$WORK" && g journal "$j" $full >g.out 2>g.err)
                g_rc=$?
                if [ "$r_rc" = "$g_rc" ] && cmp -s "$WORK/r.out" "$WORK/g.out" && cmp -s "$WORK/r.err" "$WORK/g.err"; then
                    j_shown=$((j_shown + 1))
                else
                    fail "grasm journal $j $full (of $src) -- exit $r_rc (Rust) and $g_rc (Grasm)"
                    diff "$WORK/r.out" "$WORK/g.out" | head -4 | sed 's/^/  /'
                    ok=0
                fi
            done
        done
        # More than `args`: built natively below, and mangled.
        rich=0
        if "$GRASM" journal "$WORK/jr.jrnl" | tail -1 | grep -cvE 'builtin\(s\): args [0-9]+$' >/dev/null; then
            echo "$n $src" >>"$WORK/jrich"
            rich=1
        fi
        # The mangled journals, replayed and printed by both: of every
        # recording that holds more than `args`, and of every tenth other.
        rm -rf "$WORK/jm"
        if [ "$rich" = 0 ] && [ $((j_files % 10)) != 1 ]; then
            [ "$ok" = 1 ] && j_same=$((j_same + 1))
            continue
        fi
        for k in $(python3 scripts/lib/jmangle.py "$WORK/jr.jrnl" "$WORK/jm"); do
            GRASM_REPLAY="$WORK/jm/$k.jrnl" $RUN_LIMIT "$GRASM" run "$src" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
            r_rc=$?
            GRASM_REPLAY="$WORK/jm/$k.jrnl" $RUN_LIMIT sandbox-exec -p "$NORUST" "$GJ" run "$src" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
            g_rc=$?
            if ! same_run "$r_rc" "$g_rc"; then
                fail "GRASM_REPLAY=$k.jrnl grasm run $src -- exit $r_rc (Rust) and $g_rc (Grasm)"
                diff "$WORK/r.err" "$WORK/g.err" | head -4 | sed 's/^/  /'
                ok=0
                continue
            fi
            (cd "$WORK/jm" && "$GRASM" journal "$k.jrnl" --full >../r.out 2>../r.err)
            r_rc=$?
            (cd "$WORK/jm" && g journal "$k.jrnl" --full >../g.out 2>../g.err)
            g_rc=$?
            if [ "$r_rc" = "$g_rc" ] && cmp -s "$WORK/r.out" "$WORK/g.out" && cmp -s "$WORK/r.err" "$WORK/g.err"; then
                j_mangled=$((j_mangled + 1))
            else
                fail "grasm journal $k.jrnl --full (of $src) -- exit $r_rc (Rust) and $g_rc (Grasm)"
                diff "$WORK/r.out" "$WORK/g.out" | head -4 | sed 's/^/  /'
                ok=0
            fi
        done
        [ "$ok" = 1 ] && j_same=$((j_same + 1))
    done < <(cat "$WORK/mains"; ls scripts/fixtures/journal/*.gr)
    # A native recording replayed under `grasm run`, which is what a
    # recording is for (docs/replay.md).
    while read -r n src; do
        j_native=$((j_native + 1))
        rm -rf "$WORK/jn"
        mkdir -p "$WORK/jn"
        if ! "$G" build "$src" --native -o "$WORK/jn/p" >"$WORK/jn/build.log" 2>&1; then
            fail "grasm build $src --native -- does not build, to record it"
            continue
        fi
        JSCRATCH=$(j_scratch "$src")
        j_clean
        GRASM_RECORD="$WORK/jn/p.jrnl" TMPDIR="$JTMP" $RUN_LIMIT "$WORK/jn/p" >"$WORK/jn/live.out" 2>/dev/null </dev/null
        j_clean
        GRASM_REPLAY="$WORK/jn/p.jrnl" $RUN_LIMIT "$GRASM" run "$src" >"$WORK/r.out" 2>"$WORK/r.err" </dev/null
        r_rc=$?
        GRASM_REPLAY="$WORK/jn/p.jrnl" $RUN_LIMIT sandbox-exec -p "$NORUST" "$GJ" run "$src" >"$WORK/g.out" 2>"$WORK/g.err" </dev/null
        g_rc=$?
        if same_run "$r_rc" "$g_rc"; then
            j_native_same=$((j_native_same + 1))
        else
            fail "a native recording of $src replayed -- exit $r_rc (Rust) and $g_rc (Grasm)"
            diff "$WORK/r.out" "$WORK/g.out" | head -4 | sed 's/^/  /'
            diff "$WORK/r.err" "$WORK/g.err" | head -4 | sed 's/^/  /'
        fi
    done <"$WORK/jrich"
    echo "journal: $j_runs programs recorded   the same: $j_same, $j_files of them with a journal ($j_iofailed differing only in a failed lookup's IoFailed text, $j_handles only in socket handles after a net_close)   replays alike: $j_replayed   printed alike: $j_shown   mangled journals alike: $j_mangled   native recordings replayed alike: $j_native_same of $j_native"
    if [ ${#J_HANDLES[@]} -gt 0 ]; then
        printf '  socket handles after a net_close: %s\n' "${J_HANDLES[@]}"
    fi
fi

# dap: the sessions scripts/lib/dapscript.py writes -- every corpus program
# with a `main` stepped into 200 times, every fourth also stepped over and
# out and run to breakpoints -- and its fixed sessions; each answer stream
# compared as it arrives by length and SHA-256 (scripts/lib/streamsum.py),
# with the status and stderr. A program that reads stdin is left out (the
# protocol is its stdin, decision (5)); a session the Rust adapter does not
# finish in 60 s is counted and not compared; a program whose stepping took
# Rust more than 10 s gets no other session. The one difference let through
# is how many times an endless recursion's frame is in its trace: where each
# command stops one is its own ([E-RECURSION-DEPTH]). Until 2026-12-26 the
# Rust adapter ran a program without the checker's facts and on a shallow
# stack (docs/known-issues.md), and up to 30 sessions were let through for it.
d_runs=0
d_same=0
d_reads_stdin=0
d_rust_long=0
d_fixed=0
d_skipped=0
d_depth=0
d_replayed=0
d_slow=0
d_slow_s=0
d_slow_at=""
declare -a D_REPLAYED=()
declare -a D_DEPTH=()
DAP_LIMIT=${DAP_LIMIT:-60}
dap_compare() { # label input
    local t0 t1
    t0=$(date +%s)
    timeout "$DAP_LIMIT" "$GRASM" dap <"$2" 2>"$WORK/r.err" | python3 scripts/lib/streamsum.py >"$WORK/r.sum"
    local r_rc=${PIPESTATUS[0]}
    t1=$(date +%s)
    D_RUST_SECONDS=$((t1 - t0))
    if [ "$r_rc" = 124 ]; then
        d_rust_long=$((d_rust_long + 1))
        return 0
    fi
    d_runs=$((d_runs + 1))
    timeout $((DAP_LIMIT * 4)) sandbox-exec -p "$NORUST" "$G" dap <"$2" 2>"$WORK/g.err" | python3 scripts/lib/streamsum.py >"$WORK/g.sum"
    local g_rc=${PIPESTATUS[0]}
    if [ "$r_rc" = "$g_rc" ] && cmp -s "$WORK/r.sum" "$WORK/g.sum" && cmp -s "$WORK/r.err" "$WORK/g.err"; then
        d_same=$((d_same + 1))
        return 0
    fi
    # A corpus session the Grasm side did not end in its limit: once more,
    # given the program's own run time -- that command's plain `grasm run` of
    # it, timed here -- on top of the limit (the coordinator's decision,
    # §6.22: most of a heavy program's session is the program running to its
    # end once the input stops, and the stage-2 interpreter runs parmap in
    # 157 s). Still a finite limit, so a hang fails; counted and printed, and
    # held to a ceiling below, so a general slowdown fails too.
    # The limit is also at least twenty times what the Rust adapter took on
    # the same session: a stepping session's cost is its events, not the
    # program's run (benchmarks/grasm/sieve.gr's step session streams
    # 2.4 GB), and a runner's speed varies by half from one run to the next
    # (gc-demo's step session 413 s on one CI run, 620 s on the next), so on
    # CI's run on d547226a sieve's step session ran out of 240 s and run
    # time with 2.26 of its 2.38 GB written, the same bytes so far.
    # Eight times was the first figure, and below what that session costs:
    # the stage-2 adapter takes 13 times the Rust one's time on it (207 s and
    # 16 s on one machine), so on b6cdf72f it was stopped 283 bytes from the
    # end. Twenty is 13 and the half a runner's speed varies by.
    if [ "$g_rc" = 124 ] && [ -n "${3:-}" ]; then
        local s0 s1 run_s took lim
        s0=$(date +%s)
        timeout $((DAP_LIMIT * 20)) sandbox-exec -p "$NORUST" "$G" run "$3" >/dev/null 2>&1 </dev/null
        s1=$(date +%s)
        run_s=$((s1 - s0))
        lim=$((DAP_LIMIT * 4))
        [ $((D_RUST_SECONDS * 20)) -gt "$lim" ] && lim=$((D_RUST_SECONDS * 20))
        timeout $((lim + run_s)) sandbox-exec -p "$NORUST" "$G" dap <"$2" 2>"$WORK/g.err" | python3 scripts/lib/streamsum.py >"$WORK/g.sum"
        g_rc=${PIPESTATUS[0]}
        took=$(($(date +%s) - s1))
        if [ "$r_rc" = "$g_rc" ] && cmp -s "$WORK/r.sum" "$WORK/g.sum" && cmp -s "$WORK/r.err" "$WORK/g.err"; then
            d_slow=$((d_slow + 1))
            if [ "$took" -gt "$d_slow_s" ]; then
                d_slow_s=$took
                d_slow_at="$3 ${1%% *} $took s, run $run_s s"
            fi
            return 0
        fi
    fi
    # A program that asks outside itself -- random bytes, the clock, a port
    # -- may take another path through itself from one run to the next
    # (L-LIB-RANDOM's rejection sampling stops at a breakpoint as many times
    # as it draws again): both adapters once more, launched with one
    # recording of it the Rust command made, so both see the same answers.
    # Counted.
    if [ -n "${3:-}" ] && [[ " step next bp " == *" ${1%% *} "* ]]; then
        rm -f "$WORK/once.jrnl"
        GRASM_RECORD="$WORK/once.jrnl" timeout $((DAP_LIMIT * 4)) "$GRASM" run "$3" >/dev/null 2>&1 </dev/null
        local jhead=""
        if [ -s "$WORK/once.jrnl" ]; then
            jhead=$("$GRASM" journal "$WORK/once.jrnl" 2>/dev/null | head -1)
        fi
        if [ -s "$WORK/once.jrnl" ] && [[ "$jhead" != *" 0 record(s)"* ]]; then
            python3 scripts/lib/dapscript.py "${1%% *}" "$3" "$WORK/once.in" "$WORK/once.jrnl"
            timeout "$DAP_LIMIT" "$GRASM" dap <"$WORK/once.in" 2>"$WORK/r.err" | python3 scripts/lib/streamsum.py >"$WORK/r.sum"
            r_rc=${PIPESTATUS[0]}
            timeout $((DAP_LIMIT * 4)) sandbox-exec -p "$NORUST" "$G" dap <"$WORK/once.in" 2>"$WORK/g.err" | python3 scripts/lib/streamsum.py >"$WORK/g.sum"
            g_rc=${PIPESTATUS[0]}
            if [ "$r_rc" = "$g_rc" ] && cmp -s "$WORK/r.sum" "$WORK/g.sum" && cmp -s "$WORK/r.err" "$WORK/g.err"; then
                d_replayed=$((d_replayed + 1))
                D_REPLAYED+=("$1")
                return 0
            fi
            fail "grasm dap $1 -- under one recording, exit $r_rc (Rust) and $g_rc (Grasm), $(cat "$WORK/r.sum") and $(cat "$WORK/g.sum")"
            diff "$WORK/r.err" "$WORK/g.err" | head -4 | sed 's/^/  /'
            return 1
        fi
    fi
    # An endless recursion's trace, which names one frame as many times as the
    # command went down it, and nothing else: counted and printed. The answers
    # are kept for this, up to 100 MB each.
    if [ "$r_rc" = "$g_rc" ] && cmp -s "$WORK/r.err" "$WORK/g.err"; then
        timeout "$DAP_LIMIT" "$GRASM" dap <"$2" 2>/dev/null | head -c 100000000 >"$WORK/r.ans"
        timeout $((DAP_LIMIT * 4)) sandbox-exec -p "$NORUST" "$G" dap <"$2" 2>/dev/null | head -c 100000000 >"$WORK/g.ans"
        if why=$(python3 scripts/lib/dapmask.py "$WORK/r.ans" "$WORK/g.ans"); then
            d_depth=$((d_depth + 1))
            D_DEPTH+=("$1 -- $why")
            rm -f "$WORK/r.ans" "$WORK/g.ans"
            return 0
        fi
        rm -f "$WORK/r.ans" "$WORK/g.ans"
    fi
    fail "grasm dap $1 -- exit $r_rc (Rust) and $g_rc (Grasm), $(cat "$WORK/r.sum") and $(cat "$WORK/g.sum")"
    diff "$WORK/r.err" "$WORK/g.err" | head -4 | sed 's/^/  /'
    return 1
}

tick dap
if want dap; then
    n=0
    while IFS= read -r src; do
        n=$((n + 1))
        if grep -q 'input()' "$src"; then
            d_reads_stdin=$((d_reads_stdin + 1))
            continue
        fi
        python3 scripts/lib/dapscript.py step "$src" "$WORK/d.in"
        dap_compare "step $src" "$WORK/d.in" "$src"
        [ $((n % 4)) = 0 ] || continue
        if [ "$D_RUST_SECONDS" -gt 10 ]; then
            d_skipped=$((d_skipped + 2))
            continue
        fi
        for kind in next bp; do
            python3 scripts/lib/dapscript.py "$kind" "$src" "$WORK/d.in"
            dap_compare "$kind $src" "$WORK/d.in" "$src"
        done
    done <"$WORK/mains"
    # Constants read for the first time under the debugger, a block of
    # statements each: read beside the reader's own variables, by another
    # constant, in a condition, a loop's and a `match`'s head, first in a
    # task (which does not stop), with a closure made in the block, and with
    # a fault inside it. No corpus program had but one of these, and the
    # Grasm command showed the reader's names there until 2026-12-29
    # (docs/known-issues.md). Not under `FILES`, which names what is run.
    if [ -z "${FILES:-}" ]; then
        mkdir -p "$WORK/dapconst"
        cat >"$WORK/dapconst/reader.gr" <<'GR'
let TOTAL = {
    let half = 4
    var sum = 0
    sum = sum + half
    sum
}

fn main() {
    let x = 1
    let total = TOTAL
    let after = 2
    print("{x} {total} {after} {TOTAL}")
}
GR
        cat >"$WORK/dapconst/nested.gr" <<'GR'
let INNER = {
    let x = 3
    let y = x * x
    y
}

let OUTER = {
    let x = 10
    let sum = x + INNER
    let more = sum + INNER
    more
}

fn twice(n: i64) -> i64 {
    let total = n * 2
    total
}

let CALLED = {
    let xs = [1, 2, 3]
    var total = 0
    for x in xs {
        let t = twice(x)
        total = total + t
    }
    total
}

fn main() {
    let name = "reader"
    if OUTER > 5 {
        let total = CALLED
        print("{name} {total}")
    }
    var i = 0
    while i < INNER {
        i = i + 4
    }
    match Some(OUTER) {
        Some(x) -> print("{x} {i}")
        None -> print("none")
    }
}
GR
        cat >"$WORK/dapconst/closure.gr" <<'GR'
let ADDED = {
    let base = 5
    let add: fn(i64) -> i64 = |k| {
        let total = k + base
        total
    }
    let first = add(1)
    first + add(2)
}

let STEP: fn(i64) -> i64 = |k| {
    let x = k + 1
    x * 2
}

fn main() {
    let x = 7
    let total = ADDED
    let f = STEP
    let y = f(x)
    print("{x} {total} {y}")
}
GR
        cat >"$WORK/dapconst/task.gr" <<'GR'
let TOTAL = {
    let half = 4
    let whole = half * 2
    whole
}

let OTHER = {
    let x = TOTAL
    x + 1
}

fn main() / {io, async} {
    let x = 1
    concurrent {
        go {
            print(TOTAL + x)
        }
        go {
            print(TOTAL + OTHER)
        }
    }
    let total = TOTAL
    let more = OTHER
    print("{total} {more}")
}
GR
        cat >"$WORK/dapconst/fault.gr" <<'GR'
let XS = [1, 2]

let BAD = {
    let at = 5
    let total = XS[at]
    total
}

fn show(name: str) {
    let total = BAD
    print("{name} {total}")
}

fn main() {
    let x = 1
    show("n{x}")
}
GR
        for src in "$WORK"/dapconst/*.gr; do
            for kind in step next bp; do
                python3 scripts/lib/dapscript.py "$kind" "$src" "$WORK/d.in"
                dap_compare "$kind $src" "$WORK/d.in" "$src"
            done
            python3 scripts/lib/dapscript.py fixed evaluate "$src" "$WORK/d.in"
            dap_compare "evaluate $src" "$WORK/d.in" && d_fixed=$((d_fixed + 1))
        done
    fi
    # The fixed sessions, on `examples/hello.gr`; launches that fail, on
    # every tenth conformance program that must not compile and the
    # registry app; a journal given to launch, on the recordings above.
    for f in $(python3 scripts/lib/dapscript.py list-fixed); do
        python3 scripts/lib/dapscript.py fixed "$f" examples/hello.gr "$WORK/d.in"
        dap_compare "fixed $f" "$WORK/d.in" && d_fixed=$((d_fixed + 1))
    done
    k=0
    for src in $(grep -l '^//! expect: error$' spec/conformance/*.gr) examples/registry/app/src/main.gr; do
        k=$((k + 1))
        [ $((k % 10)) = 1 ] || [ "$src" = examples/registry/app/src/main.gr ] || continue
        python3 scripts/lib/dapscript.py fixed launch "$src" "$WORK/d.in"
        dap_compare "launch $src" "$WORK/d.in" && d_fixed=$((d_fixed + 1))
    done
    printf 'GRASMJRNL1' >"$WORK/notajournal.jrnl"
    for j in "$WORK/nosuch.jrnl" "$WORK/notajournal.jrnl"; do
        python3 scripts/lib/dapscript.py fixed journal examples/hello.gr "$WORK/d.in" "$j"
        dap_compare "journal $j" "$WORK/d.in" && d_fixed=$((d_fixed + 1))
    done
    while read -r jn src; do
        python3 scripts/lib/dapscript.py fixed journal "$src" "$WORK/d.in" "$WORK/jrec/$jn.jrnl"
        dap_compare "journal $src" "$WORK/d.in" "$src" && d_fixed=$((d_fixed + 1))
    done <"$WORK/jrich"
    echo "dap: $d_runs sessions compared   the same: $d_same, $d_fixed of them fixed   differing in the length of an endless recursion's trace: $d_depth   the same under one recording: $d_replayed   reading stdin, left out: $d_reads_stdin   past ${DAP_LIMIT}s for Rust: $d_rust_long   long, not stepped again: $d_skipped"
    if [ ${#D_REPLAYED[@]} -gt 0 ]; then
        printf '  the same under one recording: %s\n' "${D_REPLAYED[@]}"
    fi
    if [ "$d_slow" -gt 0 ]; then
        echo "  given the program's own run time: $d_slow (slowest: $d_slow_at)"
    else
        echo "  given the program's own run time: 0"
    fi
    if [ ${#D_DEPTH[@]} -gt 0 ]; then
        printf "  an endless recursion's trace: %s\n" "${D_DEPTH[@]}"
    fi
fi

# lsp: a scripted session per tracked `.gr` file (scripts/lib/lspscript.py)
# and its fixed sessions, every byte of the answers compared.
l_runs=0
l_same=0
l_fixed=0
tick lsp
if want lsp; then
    while IFS= read -r f; do
        l_runs=$((l_runs + 1))
        python3 scripts/lib/lspscript.py file "$f" "$WORK/l.in"
        "$GRASM" lsp <"$WORK/l.in" >"$WORK/r.out" 2>"$WORK/r.err"
        r_rc=$?
        g lsp <"$WORK/l.in" >"$WORK/g.out" 2>"$WORK/g.err"
        g_rc=$?
        if same3 "$r_rc" "$g_rc"; then
            l_same=$((l_same + 1))
        else
            fail "grasm lsp on $f -- exit $r_rc (Rust) and $g_rc (Grasm)"
            python3 - "$WORK/r.out" "$WORK/g.out" <<'PY' | head -6 | sed 's/^/  /'
import sys
a, b = open(sys.argv[1], 'rb').read(), open(sys.argv[2], 'rb').read()
i = next((k for k in range(min(len(a), len(b))) if a[k] != b[k]), min(len(a), len(b)))
print("first difference at byte %d:" % i)
print(" Rust:  %r" % a[max(0, i - 80):i + 120])
print(" Grasm: %r" % b[max(0, i - 80):i + 120])
PY
        fi
    done < <(tracked_gr)
    for f in $(python3 scripts/lib/lspscript.py list-fixed); do
        l_runs=$((l_runs + 1))
        python3 scripts/lib/lspscript.py fixed "$f" "$WORK/l.in"
        "$GRASM" lsp <"$WORK/l.in" >"$WORK/r.out" 2>"$WORK/r.err"
        r_rc=$?
        g lsp <"$WORK/l.in" >"$WORK/g.out" 2>"$WORK/g.err"
        g_rc=$?
        if same3 "$r_rc" "$g_rc"; then
            l_same=$((l_same + 1))
            l_fixed=$((l_fixed + 1))
        else
            fail "grasm lsp, fixed session $f -- exit $r_rc (Rust) and $g_rc (Grasm)"
            show3
        fi
    done
    echo "lsp: $l_runs sessions   the same: $l_same, $l_fixed of them fixed"
fi

# lspedit: sessions of edits (scripts/lib/lspedits.py; docs/self-hosting.md
# §6.27, step four), driven step by step against the Rust server and the
# Grasm one -- the query engine with its verify switch and its stats -- and
# after every step each answer compared with the other server's and with a
# fresh Grasm server's on the step's text: every 25th tracked `.gr` file, the
# command's `main.gr` and `lsp.gr`, front's `sema.gr`, and the fixture
# packages of scripts/fixtures/lspedit/, whose other modules are changed on
# disk between two requests. Then one server opens files in turn, and keeps
# at most four programs; and the `main.gr` session's peak memory, by
# `/usr/bin/time -l`, is held to 544 MB (the coordinator's budget, twice the
# stage-2 server's peak before the engine).
e_runs=0
e_same=0
e_steps=0
e_diag=0
e_reused=0
e_unordered=0
tick lspedit
if want lspedit; then
    mkdir -p "$WORK/lspedit"
    if [ -n "${FILES:-}" ]; then
        cp "$WORK/programs" "$WORK/lspedit.list"
    else
        git ls-files '*.gr' | awk 'NR % 25 == 1' >"$WORK/lspedit.list"
        printf '%s\n' compiler/grasm/src/main.gr compiler/grasm/src/lsp.gr compiler/front/src/sema.gr >>"$WORK/lspedit.list"
        git ls-files 'scripts/fixtures/lspedit/*/main.gr' >>"$WORK/lspedit.list"
    fi
    while IFS= read -r f; do
        e_runs=$((e_runs + 1))
        out=$(python3 scripts/lib/lspedits.py run "$f" "$WORK/lspedit" "$GRASM" sandbox-exec -p "$NOEXEC" "$G" -- 2>&1)
        re='^same: ([0-9]+) steps, ([0-9]+) with a diagnostic, ([0-9]+) modules reused, ([0-9]+) checked, ([0-9]+) alike but for the order of a hash-ordered "did you mean"$'
        if [[ "$out" =~ $re ]] && [[ "$f" == scripts/fixtures/lspedit/* ]] && [ "${BASH_REMATCH[3]}" -eq 0 ]; then
            # A fixture's other modules are not edited by most steps: a
            # session that reused none of them had no engine.
            fail "grasm lsp edit session on $f -- the engine reused nothing: $out"
        elif [[ "$out" =~ $re ]]; then
            e_same=$((e_same + 1))
            e_steps=$((e_steps + BASH_REMATCH[1]))
            e_diag=$((e_diag + BASH_REMATCH[2]))
            e_reused=$((e_reused + BASH_REMATCH[3]))
            e_unordered=$((e_unordered + BASH_REMATCH[5]))
        else
            line=$(echo "$out" | grep -E '^(same|DIFF): ' | tail -1)
            fail "grasm lsp edit session on $f -- $(echo "${line:-$(echo "$out" | tail -1)}" | head -c 400)"
        fi
    done <"$WORK/lspedit.list"
    echo "lspedit: $e_runs sessions   the same: $e_same   steps compared: $e_steps, $e_diag with a diagnostic   modules reused: $e_reused   alike but for a hash-ordered \"did you mean\": $e_unordered"
    if [ "$(grep -c . "$WORK/lspedit.list")" -ge 8 ]; then
        bound=$(python3 scripts/lib/lspedits.py bound "$WORK/lspedit" sandbox-exec -p "$NOEXEC" "$G" -- $(head -8 "$WORK/lspedit.list"))
        echo "lspedit bound: $bound"
        if ! [[ "$bound" =~ ^opened\ 8,\ programs\ kept\ 4,\ parses\ kept\ [0-9]+,\ exit\ 0$ ]]; then
            fail "grasm lsp kept more programs than four, or fewer, after eight: $bound"
        fi
    fi
    if [ -z "${FILES:-}" ]; then
        python3 scripts/lib/lspedits.py script compiler/grasm/src/main.gr "$WORK/lspedit/mem.in"
        /usr/bin/time -l sandbox-exec -p "$NOEXEC" "$G" lsp <"$WORK/lspedit/mem.in" >"$WORK/lspedit/mem.out" 2>"$WORK/lspedit/mem.err"
        peak=$(awk '/maximum resident set size/ {print $1}' "$WORK/lspedit/mem.err")
        echo "lspedit memory: the main.gr edit session's peak $peak bytes, the budget 570425344"
        if [ -z "$peak" ] || [ "$peak" -gt 570425344 ]; then
            fail "grasm lsp's main.gr edit session passed its memory budget: ${peak:-no measure}"
        fi
        # Floors, a margin below the first whole section (2026-11-27,
        # 5d5a9e8d, stage 1, 16 minutes: 88 sessions, 1,094 steps, 412 with a
        # diagnostic, 1,417 modules reused; one step, a rename in
        # packages/regression, alike but for a hash-ordered "did you mean"),
        # and the set-aside held to a few. The sessions are every 25th
        # tracked .gr file, so a file added shifts the sample: at 3244f323
        # (2,082 files to 2,091, 79 of the 84 sampled files other ones) the
        # section gave 1,087 steps, 410 with a diagnostic and 1,218 modules
        # reused -- the same with stage 1 and stage 2 here and on CI, so the
        # engine's, not either build's (docs/self-hosting.md §6.36). At
        # 7135e0a2 (2,457 files) it is 103 sessions, 1,296 steps, 499 with a
        # diagnostic and 1,053 modules reused, and session by session the same
        # with 795199cd, the toolchain before the engine was last changed
        # (§6.98), and with 26bebb4f, the one after; the 84 files sampled at
        # 3244f323 and the four sessions beside them reuse 1,229 there. The
        # reuse floor is as far below the 1,053 as 1,100 was below the 1,218:
        # a tenth.
        if [ "$e_runs" -lt 85 ] || [ "$e_steps" -lt 1000 ] || [ "$e_diag" -lt 370 ] || [ "$e_reused" -lt 950 ] || [ "$e_unordered" -gt 5 ]; then
            fail "lspedit compared too little, or set too much aside: $e_runs sessions, $e_steps steps, $e_diag with a diagnostic, $e_reused modules reused, $e_unordered alike but for a hash-ordered \"did you mean\""
        fi
    fi
fi

echo "the Grasm command's package calls proc_run or proc_pipeline: $started time(s)"
if [ "$started" != 0 ]; then
    FAILED+=("compiler/grasm calls proc_run or proc_pipeline $started time(s): the command must start no process")
fi
if [ ${#FAILED[@]} -gt 0 ]; then
    echo
    echo "FAILED: ${#FAILED[@]}"
    printf '  %s\n' "${FAILED[@]}" | head -60
    exit 1
fi

tick ""

# The counts add up, and a section run on the whole corpus compared enough
# to mean something. Its floors are its own: they hold whenever the section
# runs with no FILES= and no PACKAGES=, alone or beside others, so a slice
# of sections checks what a whole run checks of them.
whole=$([ -z "${FILES:-}" ] && [ -z "${PACKAGES:-}" ] && echo 1)
if want lines && [ $((lines_same + lines_elsewhere + lines_runtime + lines_target)) -ne "$lines" ]; then
    echo "lines: the counts do not add up to $lines"
    exit 1
fi
if want lines && { [ "$lines" -lt 140 ] || [ "$lines_elsewhere" != 0 ] || [ "$lines_runtime" != 2 ] || [ "$lines_target" != 3 ]; }; then
    echo "lines: too few compared ($lines, $lines_elsewhere not here, $lines_runtime runtime, $lines_target target)"
    exit 1
fi
if want corpus && [ "$corpus_same" -ne $((5 * listed)) ]; then
    echo "corpus: $corpus_same of $((5 * listed)) commands compared"
    exit 1
fi
if want run && [ "$run_same" -ne "$mains" ]; then
    echo "run: $run_same of $mains programs compared"
    exit 1
fi
if want fmt && { [ "$fmt_same" -ne "$fmt_runs" ] || [ "$fmt_runs" -ne $((10 * fmt_files)) ]; }; then
    echo "fmt: the counts do not add up ($fmt_same of $fmt_runs, $fmt_files files)"
    exit 1
fi
if want lint && { [ "$lint_same" -ne "$lint_runs" ] || [ "$lint_runs" -ne $((2 * lint_files + lint_only)) ]; }; then
    echo "lint: the counts do not add up ($lint_same of $lint_runs, $lint_files files, $lint_only with --only)"
    exit 1
fi
if want test && { [ $((test_same + test_timed_out)) -ne "$test_runs" ] || [ "$tm_same" -ne "$tm_runs" ] || [ "$tm_runs" -ne "$mains" ]; }; then
    echo "test: the counts do not add up ($test_same + $test_timed_out of $test_runs; $tm_same of $tm_runs, $mains with a main)"
    exit 1
fi
if want schedules && [ "$sch_same" -ne "$sch_runs" ]; then
    echo "schedules: $sch_same of $sch_runs commands compared"
    exit 1
fi
if want stack && { [ $((st_same + st_window + st_task)) -ne "$st_runs" ] || [ "$st_window" -gt 2 ] || [ "$st_task" -gt 2 ]; }; then
    echo "stack: the counts do not add up, or too many differences of the kinds §6.23 allows ($st_same + $st_window + $st_task of $st_runs)"
    exit 1
fi
if want bench && [ "$bench_same" -ne "$bench_runs" ]; then
    echo "bench: $bench_same of $bench_runs commands compared"
    exit 1
fi
if want doc && [ "$doc_same" -ne "$doc_runs" ]; then
    echo "doc: $doc_same of $doc_runs commands compared"
    exit 1
fi
if want api && { [ "$api_same" -ne "$api_runs" ] || [ "$api_patch" -ne "$api_surfaces" ] ||
    [ "$api_baselines" -ne $((4 * api_surfaces)) ] || [ "$api_runs" -ne $((listed + 8 * api_surfaces)) ]; }; then
    echo "api: the counts do not add up ($api_same of $api_runs, $listed programs, $api_surfaces with a surface, $api_patch patches, $api_baselines rewritten baselines)"
    exit 1
fi
if want bundle && { [ "$bundle_same" -ne "$bundles" ] || [ "$bundle_payload" -ne $((bundles - bundle_refused)) ] ||
    [ "$bundle_ran" -ne "$bundle_payload" ] || [ "$bundle_repro" -ne "$bundle_payload" ] || [ "$bundles" -ne "$mains" ]; }; then
    echo "bundle: the counts do not add up ($bundle_same, $bundle_payload, $bundle_ran, $bundle_repro of $bundles; $bundle_refused refused; $mains with a main)"
    exit 1
fi
if want source && { [ "$source_same" -ne "$sources" ] || [ "$sources" -ne "$listed" ] || [ "$source_beside" != 2 ]; }; then
    echo "source: $source_same of $sources programs compared ($listed listed)"
    exit 1
fi
if want build && { [ "$built_same" -ne "$builds" ] || [ "$ran_same" -ne $((builds - build_refused)) ] || [ "$repro" -ne "$ran_same" ] ||
    [ $((builds + external)) -ne "$mains" ]; }; then
    echo "build: the counts do not add up ($built_same, $ran_same, $repro of $builds; $external external of $mains)"
    exit 1
fi
if want registry && { [ "$reg_same" -ne "$reg_runs" ] || [ $((reg_deps + reg_add + reg_publish)) -ne "$reg_runs" ]; }; then
    echo "registry: the counts do not add up ($reg_same of $reg_runs; $reg_deps deps, $reg_add add, $reg_publish publish)"
    exit 1
fi
if want deps && { [ "$deps_same" -ne "$deps_runs" ] || [ "$deps_runs" -ne $((3 * packages)) ]; }; then
    echo "deps: the counts do not add up ($deps_same of $deps_runs, $packages packages)"
    exit 1
fi
if want add && { [ "$add_same" -ne "$add_runs" ] || [ "$add_runs" -ne "$packages" ]; }; then
    echo "add: the counts do not add up ($add_same of $add_runs, $packages packages)"
    exit 1
fi
if want publish && { [ "$pub_same" -ne "$pub_runs" ] || [ "$pub_runs" -ne "$packages" ]; }; then
    echo "publish: the counts do not add up ($pub_same of $pub_runs, $packages packages)"
    exit 1
fi
if want journal && [ "$j_same" -ne "$j_runs" ]; then
    echo "journal: $j_same of $j_runs programs compared"
    exit 1
fi
if want journal && [ "$j_iofailed" -gt 1 ]; then
    echo "journal: $j_iofailed programs whose journals differ in a failed lookup's IoFailed text -- more than the one (§6.23)"
    exit 1
fi
if want dap && [ $((d_same + d_depth + d_replayed + d_slow)) -ne "$d_runs" ]; then
    echo "dap: $d_same of $d_runs sessions compared"
    exit 1
fi
# The sessions given their program's own run time are a few heavy programs,
# not a slower adapter: past three, something is.
if want dap && [ "$d_slow" -gt 3 ]; then
    echo "dap: $d_slow sessions needed their program's own run time on top of the limit -- more than 3"
    exit 1
fi
if want lsp && [ "$l_same" -ne "$l_runs" ]; then
    echo "lsp: $l_same of $l_runs sessions compared"
    exit 1
fi
if [ -n "$whole" ]; then
    # The corpus every section but lines, toml and the package ones reads.
    if { want corpus || want run || want test || want bench || want doc || want api || want bundle ||
        want source || want build || want target || want journal || want dap || want lsp; } && [ "$listed" -lt 1700 ]; then
        echo "too little compared for this to mean anything: $listed programs"
        exit 1
    fi
    if { want corpus && [ "$corpus_refused" -lt 120 ]; } || { want toml && [ "$tomls" -lt 600 ]; } ||
        { want run && [ "$run_same" -lt 640 ]; } || { want build && [ "$ran_same" -lt 640 ]; } ||
        { want target && { [ "$targets" -lt 60 ] || [ "$target_same" -ne $((3 * targets)) ]; }; }; then
        echo "too little compared for this to mean anything: $listed programs, $corpus_refused refusals, $tomls manifests, $run_same runs, $ran_same builds run, $target_same of $targets targets"
        exit 1
    fi
    # The floors of §6.19's sections, a margin below the first whole run
    # (2026-11-06): 2,007 files tracked, 7,638 rewrites formatted alike and
    # 385 refused alike; 1,001 findings; 6 programs with a property test, 3
    # with a contract, 209 with --coverage, 12 with a failing test; 651 mains
    # as tests, 13 failing (2 of them ended by the host's panic then,
    # E-CHANNEL and E-DEADLOCK, reported as Rust reports them since §6.23);
    # 3 programs with a benchmark, 6 timing lines.
    if { want fmt && { [ "$fmt_files" -lt 1900 ] || [ "$fmt_rewritten" -lt 7000 ] || [ "$fmt_refused" -lt 300 ]; }; } ||
        { want lint && { [ "$lint_files" -lt 1900 ] || [ "$lint_findings" -lt 900 ]; }; } ||
        { want test && { [ "$test_props" -lt 6 ] || [ "$test_contracts" -lt 3 ] || [ "$test_cov" -lt 200 ] || [ "$test_failed" -lt 10 ] ||
            [ "$tm_runs" -lt 640 ] || [ "$tm_failed" -lt 11 ]; }; } ||
        { want bench && { [ "$bench_files" -lt 3 ] || [ "$bench_timed" -lt 6 ]; }; }; then
        echo "too little compared in fmt, lint, test or bench: $fmt_files files, $fmt_rewritten rewritten, $fmt_refused refused; $lint_files linted, $lint_findings findings; $test_props, $test_contracts, $test_cov, $test_failed failing; $tm_runs mains as tests, $tm_failed failing; $bench_files with a benchmark, $bench_timed timing lines"
        exit 1
    fi
    # The floors of §6.23's sections, from their first run (2026-11-19, the
    # stage-1 command, the five corpus programs with tasks): `schedules` 19
    # programs, 115 commands, 24 with a failing test, 16 with a test held
    # under every schedule tried, 1 failing schedule replayed; `stack` 13
    # programs, and its two allowed differences twice each, run and test.
    if { want schedules && { [ "$sch_programs" -lt 19 ] || [ "$sch_runs" -lt 110 ] || [ "$sch_failed" -lt 20 ] ||
        [ "$sch_tried" -lt 12 ] || [ "$sch_replayed" -lt 1 ]; }; } ||
        { want stack && { [ "$st_files" -lt 13 ] || [ "$st_window" -ne 2 ] || [ "$st_task" -ne 2 ]; }; }; then
        echo "too little compared in schedules or stack: $sch_programs programs, $sch_runs commands, $sch_failed failing, $sch_tried held, $sch_replayed replayed; $st_files programs, $st_window past Rust's stack, $st_task past a task's spares"
        exit 1
    fi
    # The floors of §6.20's sections, a margin below the first runs of the
    # whole corpus (2026-11-13 and 14, the stage-1 command): `doc` 1,426
    # documents written and 66,515 items, 71 refusals; `api` 1,132 programs
    # with a surface, each an item added, removed and changed, 66 refusals;
    # `bundle` 651 run alike;
    # `source` 1,086 refusals (no `main`) and 66 run from the file.
    if { want doc && { [ "$doc_written" -lt 1300 ] || [ "$doc_items" -lt 60000 ] || [ "$doc_refused" -lt 60 ]; }; } ||
        { want api && { [ "$api_surfaces" -lt 1050 ] || [ "$api_added" -lt 1050 ] || [ "$api_removed" -lt 1050 ] ||
            [ "$api_changed" -lt 1050 ] || [ "$api_refused" -lt 55 ]; }; } ||
        { want bundle && [ "$bundle_ran" -lt 640 ]; } ||
        { want source && { [ "$source_refused" -lt 1000 ] || [ "$source_ran" -lt 60 ]; }; }; then
        echo "too little compared in doc, api, bundle or source: $doc_written documents, $doc_items items, $doc_refused refused; $api_surfaces surfaces, $api_added added, $api_removed removed, $api_changed changed, $api_refused refused; $bundle_ran bundles run alike; $source_refused refused, $source_ran run"
        exit 1
    fi
    # The floors of §6.21's sections, a margin below the first whole run
    # (2026-11-15, the stage-1 command): `registry` 129 commands, 75 of them
    # refusals; `deps` 1,448 packages, 1,448 lockfiles written, 1,447
    # refusals (the first `--locked`, where no lockfile was); `add` 1,448;
    # `publish` 635 published.
    if { want registry && { [ "$reg_runs" -lt 120 ] || [ "$reg_refused" -lt 60 ]; }; } ||
        { { want deps || want add || want publish; } && [ "$packages" -lt 1400 ]; } ||
        { want deps && { [ "$deps_written" -lt 1400 ] || [ "$deps_refused" -lt 1400 ]; }; } ||
        { want add && [ "$add_same" -lt 1400 ]; } || { want publish && [ "$pub_done" -lt 600 ]; }; then
        echo "too little compared in registry, deps, add or publish: $reg_runs registry commands, $reg_refused refused; $packages packages, $deps_written lockfiles written, $deps_refused refused; $add_same added; $pub_done published"
        exit 1
    fi
    # The floors of §6.22's sections, a margin below the runs of 2026-11-17
    # to 19 (the stage-1 and stage-2 commands): `journal` 652 programs, 185
    # with a journal, 370 replays and prints, 330 mangled journals, 45 native
    # recordings, 7 in the IoFailed wording and 1 in socket handles; `dap`
    # 1,002 and 1,004 sessions (the count moves with how many Rust sessions
    # pass 60 s or 10 s), 51 fixed, 25 run otherwise by the Rust adapter (a fault mended on 2026-12-26), 13
    # the same under one recording, 4 ended by the host's channel panic (0
    # since §6.23, which also took the IoFailed wording to the one failed
    # lookup, held to at most 1 below), none in the variables pane alone;
    # `lsp` 2,036 sessions, 17 fixed. The exceptions are held from above.
    if { want journal && { [ "$j_runs" -lt 640 ] || [ "$j_files" -lt 170 ] || [ "$j_replayed" -lt 340 ] || [ "$j_shown" -lt 340 ] ||
        [ "$j_mangled" -lt 300 ] || [ "$j_native" -lt 40 ] || [ "$j_handles" -gt 0 ]; }; } ||
        { want dap && { [ "$d_runs" -lt 950 ] || [ "$d_fixed" -lt 45 ] || [ "$d_depth" -gt 3 ] || [ "$d_replayed" -gt 20 ]; }; } ||
        { want lsp && { [ "$l_runs" -lt 1900 ] || [ "$l_fixed" -lt 15 ]; }; }; then
        echo "too little compared in journal, dap or lsp, or too many exceptions: $j_runs recorded, $j_files with a journal, $j_replayed replays, $j_shown printed, $j_mangled mangled, $j_native native, $j_handles socket handles; $d_runs sessions, $d_fixed fixed, $d_depth with a trace of another length, $d_replayed under one recording; $l_runs lsp sessions, $l_fixed fixed"
        exit 1
    fi
fi
exit 0
